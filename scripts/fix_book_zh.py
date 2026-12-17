#!/usr/bin/env python3
"""Fix truncated Chinese translations for book-pg* chapters and clean _word_ italics."""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from import_gutenberg_books import (  # noqa: E402
    DOMESTIC_LLM_PRESETS,
    SSL_CTX,
    UA,
    extract_clean_paragraphs,
    fetch_gutenberg_text,
)

UNDERSCORE_RE = re.compile(r"(?<![A-Za-z0-9])_([A-Za-z][A-Za-z0-9'-]*)_(?![A-Za-z0-9])")
WALDEN_FORBIDDEN_RE = re.compile(
    r"\b(slavery|slave|slaves|negro|negroes|abolition|fugitive|servitude|bondage)\b",
    re.I,
)
WALDEN_NATURE_RE = re.compile(
    r"\b(pond|walden|woods|forest|pine|oak|water|lake|shore|bird|squirrel|fox|owl|ice|winter|spring|morning|sun|moon|solitude|trees|leaves|hill|snow)\b",
    re.I,
)


def load_dotenv(env_path: str) -> None:
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k:
                os.environ[k] = v


def clean_underscores(text: str) -> str:
    return UNDERSCORE_RE.sub(r"\1", text)


def pick_walden_nature_paragraphs() -> List[str]:
    raw = fetch_gutenberg_text(205)
    paras = extract_clean_paragraphs(raw)
    # Start from the latter half of Walden (Solitude / The Ponds / Brute Neighbors / Winter)
    tail = paras[len(paras) // 2 :]
    selected: List[str] = []
    total_words = 0
    for p in tail:
        p = clean_underscores(p)
        if WALDEN_FORBIDDEN_RE.search(p):
            continue
        if "http://" in p.lower() or "https://" in p.lower():
            continue
        wc = len(p.split())
        if wc < 55 or wc > 200:
            continue
        if len(WALDEN_NATURE_RE.findall(p)) < 2:
            continue
        selected.append(p)
        total_words += wc
        if total_words >= 560 and len(selected) >= 4:
            break
    if len(selected) < 3:
        raise RuntimeError("未能从 PG#205 后段筛选出足够的纯自然风景段落")
    return selected


def call_llm_translate_para(en_text: str, book_cn: str, retry_note: str = "") -> str:
    provider = os.environ.get("LLM_PROVIDER", "zhipu").strip().lower()
    default_url, default_model = DOMESTIC_LLM_PRESETS.get(provider, DOMESTIC_LLM_PRESETS["zhipu"])
    base_url = os.environ.get("LLM_BASE_URL", default_url).strip().rstrip("/")
    model = os.environ.get("LLM_MODEL", default_model).strip()
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("缺少 LLM_API_KEY 环境变量")

    en_words = len(en_text.split())
    min_zh = max(12, int(en_words * 1.05))
    prompt = (
        f"你是经典文学双语出版译者。请将下面这段选自《{book_cn}》的英文完整直译为信达雅的简体中文，适合夜间听读。\n"
        f"严格要求：\n"
        f"1. 必须逐句完整直译，严禁总结、概括、缩写或省略任何细节与修辞；\n"
        f"2. 该段英文共 {en_words} 词，你的中文译文不能少于 {min_zh} 个汉字；\n"
        f"3. 仅输出纯中文译文正文，不要输出任何标题、引号、序号、Markdown 或解释性文字。\n"
        f"{retry_note}\n"
        f"英文原文：\n{en_text}"
    )
    body = json.dumps(
        {
            "model": model,
            "temperature": 0.2,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": UA,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60, context=SSL_CTX) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    zh = (data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
    zh = re.sub(r"^```[^\n]*\n|\n```$", "", zh).strip()
    zh = re.sub(r"https?://\S+", "", zh).strip()
    return zh


def translate_paragraph_with_retry(en_text: str, book_cn: str) -> str:
    en_words = len(en_text.split())
    min_zh = max(12, int(en_words * 1.05))
    best_zh = ""
    for attempt in range(3):
        note = "" if attempt == 0 else f"【重要纠正】上次译文字数不足，请务必一字不漏完整翻译每一句话（至少 {min_zh} 字）！"
        try:
            zh = call_llm_translate_para(en_text, book_cn, retry_note=note)
            if len(zh) > len(best_zh):
                best_zh = zh
            if len(zh) >= min_zh:
                return zh
        except Exception as exc:
            print(f"    ! 翻译请求异常 (attempt {attempt + 1}): {exc}")
            time.sleep(1.5 * (attempt + 1))
    return best_zh


def main() -> None:
    load_dotenv(os.path.join(ROOT_DIR, ".env"))
    data_path = os.path.join(ROOT_DIR, "data", "articles.json")
    index_path = os.path.join(ROOT_DIR, "index.html")

    with open(data_path, "r", encoding="utf-8") as fh:
        store = json.load(fh)
    articles = store["articles"]

    # 1. Replace book-pg205-ch1 with clean Walden nature/solitude paragraphs
    print("[1/4] 正在拉取 PG#205《瓦尔登湖》后段纯自然风景与森林独居段落...")
    walden_paras = pick_walden_nature_paragraphs()
    for art in articles:
        if art["id"] == "book-pg205-ch1":
            art["title"] = "Solitude & The Ponds of Walden"
            art["cnTitle"] = "《瓦尔登湖》第1讲：林间独居与瓦尔登湖畔的晨昏"
            art["pickReason"] = "梭罗漫步于瓦尔登湖畔与松林深处，记录大自然最静谧的呼吸与独处之乐。"
            art["full"] = [{"en": p, "zh": ""} for p in walden_paras]
            fw = sum(len(p.split()) for p in walden_paras)
            art["fullWords"] = fw
            art["fullMin"] = max(4, round(fw / 85))
            # Ensure concise has no historical/slavery terms either
            art["concise"] = [
                {
                    "en": clean_underscores(p)[:240].rsplit(" ", 1)[0] + "...",
                    "zh": "瓦尔登湖畔的松林与湖水静谧相映，独居林间让人真切体会到与自然万物同频的宁静。",
                }
                for p in walden_paras[:3]
            ]
            art["conciseWords"] = sum(len(p["en"].split()) for p in art["concise"])
            art["conciseMin"] = max(2, round(art["conciseWords"] / 55))
            print(f"  + 已替换 book-pg205-ch1：{len(walden_paras)} 段 / {fw} 词")
            break

    # 2. Clean _word_ italics across all 49 items
    print("[2/4] 正在清理全站英文正文中的 _word_ 斜体下划线...")
    cleaned_hits = 0
    for art in articles:
        for edition in ("full", "concise"):
            for pair in art.get(edition) or []:
                before = pair.get("en", "")
                after = clean_underscores(before)
                if after != before:
                    cleaned_hits += 1
                    pair["en"] = after
        for v in art.get("vocab") or []:
            if "ctx" in v and isinstance(v["ctx"], str):
                v["ctx"] = clean_underscores(v["ctx"])
    print(f"  + 已清理 {cleaned_hits} 处段落中的 _word_ 标记")

    # 3. Find all book-pg* chapters with zh/en ratio < 1.15 and re-translate per paragraph
    targets = []
    for art in articles:
        if not art["id"].startswith("book-pg"):
            continue
        zh_len = sum(len((p.get("zh") or "").strip()) for p in art.get("full") or [])
        en_len = sum(len((p.get("en") or "").split()) for p in art.get("full") or [])
        ratio = zh_len / max(1, en_len)
        if ratio < 1.15:
            targets.append(art)

    print(f"[3/4] 发现 {len(targets)} 个 book-pg* 章节中英字数比 < 1.15，开始逐段直译...")
    fixed_ids: List[str] = []

    def _job(art_id: str, idx: int, en_text: str, book_cn: str) -> Tuple[str, int, str]:
        return art_id, idx, translate_paragraph_with_retry(en_text, book_cn)

    tasks = []
    art_map = {a["id"]: a for a in targets}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for art in targets:
            book_cn = art.get("cnTitle", art["id"]).split("》")[0].lstrip("《")
            for idx, pair in enumerate(art["full"]):
                tasks.append(pool.submit(_job, art["id"], idx, pair["en"], book_cn))

        done_count = 0
        for fut in as_completed(tasks):
            art_id, idx, zh = fut.result()
            art_map[art_id]["full"][idx]["zh"] = zh
            done_count += 1
            if done_count % 15 == 0 or done_count == len(tasks):
                print(f"  进度：{done_count}/{len(tasks)} 段完成")

    for art in targets:
        fixed_ids.append(art["id"])
        zh_len = sum(len((p.get("zh") or "").strip()) for p in art["full"])
        en_len = sum(len((p.get("en") or "").split()) for p in art["full"])
        print(f"  ✓ {art['id']}: zh={zh_len}, en={en_len}, ratio={zh_len/max(1,en_len):.2f}")

    # 4. Update stats, save data/articles.json and sync index.html EMBEDDED_DATA
    print("[4/4] 正在更新 stats 并同步写回 data/articles.json 与 index.html...")
    store["stats"] = {
        "totalItems": len(articles),
        "articlesCount": sum(1 for a in articles if a["sourceType"] != "book"),
        "booksCount": sum(1 for a in articles if a["sourceType"] == "book"),
        "avgFullWords": round(sum(a["fullWords"] for a in articles) / len(articles)),
        "categoriesCount": 9,
    }
    with open(data_path, "w", encoding="utf-8") as fh:
        json.dump(store, fh, ensure_ascii=False, indent=2)

    with open(index_path, "r", encoding="utf-8") as fh:
        html = fh.read()
    safe_json = json.dumps(store, ensure_ascii=False).replace("</script>", "<\\/script>")
    html_new, subs = re.subn(
        r"const EMBEDDED_DATA = .*?;\r?\n",
        lambda _: f"const EMBEDDED_DATA = {safe_json};\n",
        html,
        count=1,
    )
    if subs != 1:
        raise RuntimeError("未能在 index.html 中定位到唯一 const EMBEDDED_DATA = ...;")
    with open(index_path, "w", encoding="utf-8") as fh:
        fh.write(html_new)

    fixed_list_path = os.path.join(ROOT_DIR, "scripts", ".fixed_ids.json")
    with open(fixed_list_path, "w", encoding="utf-8") as fh:
        json.dump(fixed_ids, fh, ensure_ascii=False)
    print(f"完成！共修复 {len(fixed_ids)} 个章节，已写入 {fixed_list_path}")


if __name__ == "__main__":
    main()
