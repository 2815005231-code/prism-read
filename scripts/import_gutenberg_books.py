#!/usr/bin/env python3
"""
Prism Read v3.0 — 开源公有领域英文经典书籍批量导入脚本（专为 Antigravity 协同设计）
用途：
  从 Project Gutenberg 获取 100% 公有领域（作者逝世超 70 年、开源可商用）英文名著原文，
  自动切分为 500-750 词的黄金精读章节，并调用国产备案大模型生成：
  1) 精准中文书名与章节导读
  2) AI 精简版 (concise) + 完整原版双语对照 (full)
  3) 精选地道词汇卡 (vocab)
  4) 可选：使用 edge-tts 一键合成高保真播客级英语/中文睡眠听书 MP3

使用示例（让 Antigravity 在本地终端直接执行）：
  export LLM_API_KEY="你的智谱或DeepSeek密钥"
  export LLM_PROVIDER="zhipu"   # 可选: zhipu | deepseek | qwen | doubao
  python3 scripts/import_gutenberg_books.py --gid 14474 --category 科学 --author "Michael Faraday (1861)" --book-cn "蜡烛的化学史" --chapters 3
"""

import argparse
import asyncio
import json
import os
import re
import ssl
import sys
import urllib.request
from typing import Dict, List, Optional

UA = "Mozilla/5.0 (compatible; PrismReadBookImporter/3.0; +https://read.prism-english-yin.site)"


def _build_ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if hasattr(ssl, "enum_certificates"):
        for store_name in ("ROOT", "CA"):
            try:
                for cert, encoding, _ in ssl.enum_certificates(store_name):
                    if encoding == "x509_asn":
                        try:
                            ctx.load_verify_locations(cadata=cert)
                        except Exception:
                            pass
            except Exception:
                pass
    return ctx


SSL_CTX = _build_ssl_context()

DOMESTIC_LLM_PRESETS = {
    "zhipu": ("https://open.bigmodel.cn/api/paas/v4", "glm-4-flash"),
    "deepseek": ("https://api.deepseek.com/v1", "deepseek-chat"),
    "qwen": ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus"),
    "doubao": ("https://ark.cn-beijing.volces.com/api/v3", "doubao-1-5-pro-32k-250115"),
}

CATEGORY_SPINE_COLORS = {
    "科学": "#1d4ed8",
    "科技": "#0369a1",
    "AI": "#6d28d9",
    "自我提升": "#b45309",
    "心理": "#7c3aed",
    "健康": "#0f766e",
    "运动": "#c2410c",
    "商业与金融": "#047857",
    "自然与户外": "#15803d",
}


def fetch_gutenberg_text(gid: int) -> str:
    urls = [
        f"https://www.gutenberg.org/cache/epub/{gid}/pg{gid}.txt",
        f"https://www.gutenberg.org/files/{gid}/{gid}-0.txt",
    ]
    for u in urls:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20, context=SSL_CTX) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception:
            continue
    raise RuntimeError(f"无法下载 Project Gutenberg #{gid}，请检查书籍编号或网络。")


def extract_clean_paragraphs(raw_text: str) -> List[str]:
    start = re.search(r"\*\*\*\s*START OF (?:THE|THIS) PROJECT GUTENBERG.*?\*\*\*", raw_text, flags=re.I)
    end = re.search(r"\*\*\*\s*END OF (?:THE|THIS) PROJECT GUTENBERG.*?\*\*\*", raw_text, flags=re.I)
    body = raw_text[start.end():end.start()] if (start and end) else raw_text
    blocks = re.split(r"\r?\n\s*\r?\n", body)
    paras = []
    for b in blocks:
        clean = re.sub(r"\s+", " ", b).strip()
        clean = re.sub(r"https?://\S+", "", clean).strip()
        if len(clean) < 110:
            continue
        if re.match(r"^(CHAPTER|LECTURE|SECTION|CONTENTS|PREFACE|ILLUSTRATION|FOOTNOTE|PROJECT GUTENBERG)", clean, flags=re.I):
            continue
        paras.append(clean)
    return paras


def chunk_paragraphs(paras: List[str], target_words: int = 580, max_chunks: int = 3) -> List[List[str]]:
    chunks: List[List[str]] = []
    cur: List[str] = []
    wc = 0
    for p in paras:
        w = len(p.split())
        if cur and wc + w > target_words + 160:
            chunks.append(cur)
            if len(chunks) >= max_chunks:
                break
            cur, wc = [p], w
        else:
            cur.append(p)
            wc += w
    if cur and len(chunks) < max_chunks:
        chunks.append(cur)
    return chunks


def translate_chunk_domestic(paras: List[str], book_cn: str, category: str, chapter_idx: int) -> Dict:
    provider = os.environ.get("LLM_PROVIDER", "zhipu").strip().lower()
    default_url, default_model = DOMESTIC_LLM_PRESETS.get(provider, DOMESTIC_LLM_PRESETS["zhipu"])
    base_url = os.environ.get("LLM_BASE_URL", default_url).strip().rstrip("/")
    model = os.environ.get("LLM_MODEL", default_model).strip()
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("请先设置国产大模型环境变量 LLM_API_KEY（推荐使用智谱免费 glm-4-flash 或 DeepSeek）。")

    prompt = f"""你是经典英文名著双语出版编辑。请将公有领域书籍《{book_cn}》第 {chapter_idx} 节选（共 {len(paras)} 段英文）加工为标准双语精读 JSON（纯 JSON，无 Markdown 围栏）：
要求：
1. topic_safe (boolean): 确认内容健康正向、无任何敏感争议。
2. title: 简洁优雅的英文小节标题
3. cnTitle: 形式为「《{book_cn}》第{chapter_idx}讲：一句话核心亮点」
4. level: B2 或 C1
5. pickReason: 35字以内的经典导读推荐语
6. keyInsights: 3 条核心思想中文数组
7. concise: 3 段精简版，每段含 {{"en": "...", "zh": "..."}}（总英文 80-120 词）
8. fullZh: 长度严格为 {len(paras)} 的中文翻译数组（一一对应下方第 0 至第 {len(paras)-1} 段，严禁合并或遗漏任何一段），信达雅、适合睡前听读
9. vocab: 4 个地道精选词，含 word, phonetic, pos, zh, enDef, ctx

英文段落（共 {len(paras)} 段）：
{json.dumps([{"index": i, "en": p} for i, p in enumerate(paras)], ensure_ascii=False)}
"""
    body_dict = {
        "model": model,
        "temperature": 0.25,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": prompt}],
    }
    last_err: Optional[Exception] = None
    for attempt in range(1, 4):
        body = json.dumps(body_dict).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}", "User-Agent": UA},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=75, context=SSL_CTX) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            content = raw["choices"][0]["message"]["content"].strip()
            content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.S)
            m = re.search(r"\{.*\}", content, flags=re.S)
            if m:
                content = m.group(0)
            data = json.loads(content)
            if len(data.get("fullZh") or []) != len(paras):
                raise ValueError(f"fullZh length {len(data.get('fullZh') or [])} != {len(paras)}")
            return data
        except Exception as e:
            last_err = e
            print(f"  ! 第 {chapter_idx} 节第 {attempt} 次尝试失败: {e}")
    raise RuntimeError(f"第 {chapter_idx} 节重试 3 次仍失败: {last_err}")


def main() -> None:
    parser = argparse.ArgumentParser(description="批量导入开源公有领域英文经典书籍到 Prism Read")
    parser.add_argument("--gid", type=int, required=True, help="Project Gutenberg 书籍编号（如 14474）")
    parser.add_argument("--category", required=True, choices=list(CATEGORY_SPINE_COLORS.keys()), help="所属 9 大分类")
    parser.add_argument("--author", required=True, help="作者与出版年份，如 'Michael Faraday (1861)'")
    parser.add_argument("--book-cn", required=True, help="中文书名，如 '蜡烛的化学史'")
    parser.add_argument("--chapters", type=int, default=2, help="本次导入的精读章节数（默认 2）")
    parser.add_argument("--skip-paras", type=int, default=0, help="跳过正文前 N 段（默认 0）")
    parser.add_argument("--data", default="data/articles.json", help="目标数据文件路径")
    args = parser.parse_args()

    print(f"[1/3] 正在获取开源公有领域书籍 #{args.gid}《{args.book_cn}》...")
    raw_text = fetch_gutenberg_text(args.gid)
    paras = extract_clean_paragraphs(raw_text)
    if args.skip_paras > 0:
        paras = paras[args.skip_paras:]
    chunks = chunk_paragraphs(paras, target_words=580, max_chunks=args.chapters)
    print(f"[2/3] 共切分 {len(chunks)} 个黄金精读章节，开始调用国产备案大模型加工...")

    store = json.load(open(args.data, encoding="utf-8")) if os.path.exists(args.data) else {"version": "3.0.0", "articles": []}
    existing_ids = {a["id"] for a in store.get("articles", [])}
    year_match = re.search(r"(1\d{3}|20\d{2})", args.author)
    book_year = year_match.group(1) if year_match else "经典"
    added = 0

    for idx, ch_paras in enumerate(chunks, start=1):
        item_id = f"book-pg{args.gid}-ch{idx}"
        if item_id in existing_ids:
            print(f"  - 跳过已存在章节 {item_id}")
            continue
        res = translate_chunk_domestic(ch_paras, args.book_cn, args.category, idx)
        if not res.get("topic_safe", False):
            print(f"  - 第 {idx} 节未通过内容适配检验，已自动跳过")
            continue
        full_zh = res.get("fullZh") or []
        if len(full_zh) != len(ch_paras):
            print(f"  - 第 {idx} 节段落数不匹配（{len(full_zh)} vs {len(ch_paras)}），跳过")
            continue
        full_pairs = [{"en": e, "zh": z} for e, z in zip(ch_paras, full_zh)]
        concise_pairs = res.get("concise") or []
        cw = sum(len(p["en"].split()) for p in concise_pairs)
        fw = sum(len(p["en"].split()) for p in full_pairs)
        item = {
            "id": item_id,
            "category": args.category,
            "sourceType": "book",
            "source": f"开源书籍 · {args.author.split('(')[0].strip()}",
            "author": args.author,
            "bookYear": book_year,
            "spineColor": CATEGORY_SPINE_COLORS[args.category],
            "license": "公有领域 · 开源可商用",
            "licenseType": "public_domain",
            "date": "经典开源书",
            "level": res.get("level", "B2"),
            "title": res.get("title", f"{args.book_cn} (Part {idx})"),
            "cnTitle": res.get("cnTitle", f"《{args.book_cn}》第 {idx} 节选"),
            "url": "",
            "totalScore": 96,
            "pickReason": res.get("pickReason", ""),
            "keyInsights": res.get("keyInsights", [])[:3],
            "conciseWords": cw,
            "fullWords": fw,
            "conciseMin": max(2, round(cw / 55)),
            "fullMin": max(4, round(fw / 85)),
            "concise": concise_pairs,
            "full": full_pairs,
            "vocab": res.get("vocab", [])[:5],
        }
        def _strip_urls(v):
            if isinstance(v, str):
                return re.sub(r"https?://\S+", "", v).strip()
            if isinstance(v, list):
                return [_strip_urls(x) for x in v]
            if isinstance(v, dict):
                return {k: _strip_urls(val) for k, val in v.items()}
            return v
        item = _strip_urls(item)
        item["url"] = ""
        store["articles"].append(item)
        existing_ids.add(item_id)
        added += 1
        with open(args.data, "w", encoding="utf-8") as f:
            json.dump(store, f, ensure_ascii=False, indent=2)
        print(f"  + 已导入 {item_id} ({fw} 词)")

    print(f"[3/3] 完成！新增 {added} 个开源书籍双语精读章节。")


if __name__ == "__main__":
    main()
