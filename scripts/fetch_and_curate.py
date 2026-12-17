#!/usr/bin/env python3
"""
Prism Read v3.0 (棱镜严选) — 每日双语精选与静默内容筛选管线
- 9 大垂类: 科学、科技、AI、自我提升、心理、健康、运动、商业与金融、自然与户外
- 100% 国产备案大模型驱动（默认智谱 GLM-4-Flash 免费档，支持 DeepSeek / 通义千问 / 豆包）
- 双版本双语输出: 同时生成「AI 精简版 (concise)」与「完整原版 (full)」
- 输出净化: 自动移除正文内所有外部链接，站点不提供任何外部链接与访问建议
- 静默后台筛选: 仅在后台管线与私有 PR 摘要中运行，不对外展示任何审核界面
"""

import argparse
import asyncio
import datetime
import html
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional

UA = "Mozilla/5.0 (compatible; PrismReadCurator/3.0; +https://read.prism-english-yin.site)"

# 国产备案大模型预设（均支持标准 OpenAI 兼容协议）
DOMESTIC_LLM_PRESETS = {
    "zhipu": ("https://open.bigmodel.cn/api/paas/v4", "glm-4-flash"),
    "deepseek": ("https://api.deepseek.com/v1", "deepseek-chat"),
    "qwen": ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus"),
    "doubao": ("https://ark.cn-beijing.volces.com/api/v3", "doubao-1-5-pro-32k-250115"),
}

# 公开英文科普/技术/教育白名单信息源（仅限垂直学科）
RSS_WHITELIST = [
    {"category": "科学", "source": "NASA Science", "license": "公有领域 · 开源可商用", "licenseType": "public_domain", "url": "https://www.nasa.gov/rss/dyn/breaking_news.rss"},
    {"category": "科技", "source": "MIT News", "license": "精选摘编 · 仅供英语学习", "licenseType": "study_excerpt", "url": "https://news.mit.edu/rss/feed"},
    {"category": "AI", "source": "Simon Willison", "license": "精选摘编 · 仅供英语学习", "licenseType": "study_excerpt", "url": "https://simonwillison.net/atom/entries/"},
    {"category": "自我提升", "source": "James Clear", "license": "精选摘编 · 仅供英语学习", "licenseType": "study_excerpt", "url": "https://jamesclear.com/feed"},
    {"category": "心理", "source": "Barking Up The Wrong Tree", "license": "精选摘编 · 仅供英语学习", "licenseType": "study_excerpt", "url": "https://bakadesuyo.com/feed/"},
    {"category": "健康", "source": "PLOS Medicine", "license": "CC BY 4.0 · 开源可商用", "licenseType": "public_domain", "url": "https://journals.plos.org/plosmedicine/feed/atom"},
    {"category": "运动", "source": "Stronger By Science", "license": "精选摘编 · 仅供英语学习", "licenseType": "study_excerpt", "url": "https://www.strongerbyscience.com/feed/"},
    {"category": "商业与金融", "source": "Stratechery", "license": "精选摘编 · 仅供英语学习", "licenseType": "study_excerpt", "url": "https://stratechery.com/feed/"},
    {"category": "自然与户外", "source": "Outside Online", "license": "精选摘编 · 仅供英语学习", "licenseType": "study_excerpt", "url": "https://www.outsideonline.com/feed/"},
]

# 静默低质软文过滤规则
SLOP_PATTERNS = [
    r"\bbest gifts\b", r"\bgift guide\b", r"\bblack friday\b", r"\bcyber monday\b",
    r"\bfeatured tool\b", r"\bsponsored\b", r"\baffiliate\b", r"\bpromo code\b",
    r"^stat\+:", r"\bsubscribe to read\b", r"\bweekly roundup\b", r"\bdiscount\b",
    r"\byou won't believe\b", r"\bshocking truth\b", r"\b10x your\b",
]

# 静默垂直领域安全过滤规则（仅限纯科学/技术/自我提升/健康/运动/自然等非时政内容）
TOPIC_GUARD_PATTERNS = [
    r"\b(geopolitic|election|partisan|presidential campaign|parliament|congressional vote|sanctions|tariff war)\b",
    r"\b(military strike|regime change|protest movement|coup|propaganda|censorship|dissident)\b",
    r"\b(gambling|casino|pornograph|erotica|narcotics|methamphetamine|suicide method)\b",
    r"(政治|选举|地缘冲突|意识形态|政权|涉政|色情|赌博|非法荐股|违禁品)",
]


def http_get(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def clean_no_urls(text: str) -> str:
    """移除正文中的所有 URL，确保发布内容不含任何外部链接。"""
    text = re.sub(r"\s*\(\s*https?://[^\s)]+\s*\)", "", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def strip_html_to_paragraphs(raw_html: str) -> List[str]:
    text = re.sub(r"<script[^>]*>.*?</script>", "", raw_html, flags=re.S | re.I)
    text = re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.S | re.I)
    text = re.sub(r"</(p|div|h[1-6]|li|blockquote)>", "\n\n", text, flags=re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    paras = [clean_no_urls(p) for p in text.split("\n\n")]
    return [p for p in paras if len(p) >= 45 and not p.lower().startswith(("the post ", "read more", "subscribe"))]


def extract_fulltext_fallback(url: str) -> List[str]:
    try:
        import trafilatura  # type: ignore
        downloaded = trafilatura.fetch_url(url)
        if not downloaded:
            return []
        extracted = trafilatura.extract(downloaded, include_comments=False, include_tables=False)
        if not extracted:
            return []
        paras = [clean_no_urls(p) for p in extracted.split("\n") if len(p.strip()) >= 45]
        return paras[:22]
    except Exception:
        return []


def check_internal_rules(title: str, text: str, min_words: int = 240) -> Optional[str]:
    combo = f"{title}\n{text}".lower()
    for pat in TOPIC_GUARD_PATTERNS:
        if re.search(pat, combo, flags=re.I):
            return f"非垂直学习主题过滤 ({pat})"
    for pat in SLOP_PATTERNS:
        if re.search(pat, combo, flags=re.I):
            return f"软文/营销内容过滤 ({pat})"
    words = len(text.split())
    if words < min_words:
        return f"篇幅偏短过滤 ({words} 词 < {min_words} 词)"
    return None


def fetch_rss_candidates() -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    ns = {"content": "http://purl.org/rss/1.0/modules/content/", "atom": "http://www.w3.org/2005/Atom"}
    for feed in RSS_WHITELIST:
        try:
            xml_txt = http_get(feed["url"])
            root = ET.fromstring(xml_txt)
            items = root.findall(".//item") or root.findall(".//atom:entry", ns)
            for it in items[:5]:
                title = clean_no_urls(it.findtext("title") or it.findtext("atom:title", namespaces=ns) or "")
                link = it.findtext("link")
                if not link:
                    el = it.find("atom:link", ns)
                    link = el.attrib.get("href", "") if el is not None else ""
                c_enc = it.findtext("content:encoded", namespaces=ns) or it.findtext("atom:content", namespaces=ns) or ""
                desc = it.findtext("description") or it.findtext("atom:summary", namespaces=ns) or ""
                paras = strip_html_to_paragraphs(c_enc if len(c_enc) > len(desc) else desc)
                if sum(len(p.split()) for p in paras) < 260 and link:
                    full_paras = extract_fulltext_fallback(link)
                    if sum(len(p.split()) for p in full_paras) > sum(len(p.split()) for p in paras):
                        paras = full_paras
                candidates.append({
                    "category": feed["category"],
                    "sourceType": "periodical",
                    "source": feed["source"],
                    "author": feed["source"],
                    "license": feed["license"],
                    "licenseType": feed["licenseType"],
                    "title": title,
                    "paragraphs": paras[:20],
                })
        except Exception as exc:
            print(f"[WARN] Feed fetch skipped for {feed['source']}: {exc}", file=sys.stderr)
    return candidates


def resolve_domestic_llm_config() -> tuple[str, str, str]:
    provider = os.environ.get("LLM_PROVIDER", "zhipu").strip().lower()
    default_url, default_model = DOMESTIC_LLM_PRESETS.get(provider, DOMESTIC_LLM_PRESETS["zhipu"])
    base_url = os.environ.get("LLM_BASE_URL", default_url).strip().rstrip("/")
    model = os.environ.get("LLM_MODEL", default_model).strip()
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    return base_url, model, api_key


def call_domestic_llm(candidate: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """使用国产备案大模型（智谱 GLM / DeepSeek / 通义千问 / 豆包）完成质量评估与双版本双语加工。"""
    base_url, model, api_key = resolve_domestic_llm_config()
    if not api_key:
        return None

    full_text = "\n\n".join(candidate["paragraphs"])
    prompt = f"""你是 Prism Read (棱镜严选) 的英文学习编辑。
请对以下英文长文完成质量评估与双语加工，并严格返回纯 JSON（不要包含 Markdown 代码块）：

【评估规则】
- topic_safe (boolean): 仅保留纯科学、科技、AI、自我提升、心理、健康、运动、商业思维、自然与户外等积极正向的语言学习内容；涉及时政争议、政策评论、敏感事件、暴力低俗、医疗偏方、非法荐股等内容一律返回 false。
- scores: density(0-25), originality(0-25), signal(0-25), clarity(0-25)，总分低于 80 分不予收录。

【若 topic_safe=true 且总分>=80，输出字段】
- cnTitle: 精准克制的中文标题（禁止标题党）
- level: B1 / B2 / C1
- pickReason: 一句话入选理由（35字以内，不要出现任何网站链接或平台名）
- keyInsights: 3 条核心要点中文数组
- concise: 3 段 AI 精简版，每段含 {{"en": "...", "zh": "..."}}（共 120-180 英文词，严禁包含任何 URL）
- fullZh: 字符串数组，长度严格等于原文段落数（{len(candidate["paragraphs"])}），逐段自然流畅中文翻译
- vocab: 4-5 个精选难词，含 word, phonetic, pos, zh, enDef, ctx

标题: {candidate["title"]}
分类: {candidate["category"]}
原文段落数: {len(candidate["paragraphs"])}
正文:
{full_text[:9000]}
"""
    body = json.dumps({
        "model": model,
        "temperature": 0.2,
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")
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
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        content = raw["choices"][0]["message"]["content"].strip()
        content = re.sub(r"^```json\s*|\s*```$", "", content, flags=re.S)
        return json.loads(content)
    except Exception as exc:
        print(f"[WARN] Domestic LLM call failed ({model}): {exc}", file=sys.stderr)
        return None


async def synthesize_audio_assets(articles: List[Dict[str, Any]], out_dir: str) -> None:
    try:
        import edge_tts  # type: ignore
    except ImportError:
        print("[WARN] edge-tts not installed. Run: pip install edge-tts", file=sys.stderr)
        return
    os.makedirs(out_dir, exist_ok=True)
    for art in articles:
        for edition in ("concise", "full"):
            pairs = art.get(edition) or []
            en_text = " ".join(p["en"] for p in pairs)
            zh_text = " ".join(p["zh"] for p in pairs)
            en_file = os.path.join(out_dir, f"{art['id']}_{edition}_en.mp3")
            zh_file = os.path.join(out_dir, f"{art['id']}_{edition}_zh.mp3")
            if en_text and not os.path.exists(en_file):
                await edge_tts.Communicate(en_text, voice="en-US-AndrewNeural", rate="-6%").save(en_file)
            if zh_text and not os.path.exists(zh_file):
                await edge_tts.Communicate(zh_text, voice="zh-CN-XiaoxiaoNeural", rate="-4%").save(zh_file)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prism Read v3.0 每日双语严选管线（纯国产大模型）")
    parser.add_argument("--data", default="data/articles.json", help="文章与书籍数据 JSON 路径")
    parser.add_argument("--max-new", type=int, default=3, help="单次最多新增篇数")
    parser.add_argument("--tts", action="store_true", help="使用 edge-tts 离线合成高保真 MP3 音频")
    parser.add_argument("--audio-dir", default="audio", help="音频输出目录")
    parser.add_argument("--pr-summary", default="PR_REVIEW_SUMMARY.md", help="私有 PR 核对摘要文件")
    args = parser.parse_args()

    existing = json.load(open(args.data, encoding="utf-8")) if os.path.exists(args.data) else {"version": "3.0.0", "articles": []}
    existing_titles = {a.get("title", "").lower() for a in existing.get("articles", [])}

    candidates = fetch_rss_candidates()
    accepted: List[Dict[str, Any]] = []
    skipped_count = 0

    for cand in candidates:
        if len(accepted) >= args.max_new:
            break
        if cand["title"].lower() in existing_titles:
            continue
        full_text = "\n\n".join(cand["paragraphs"])
        reason = check_internal_rules(cand["title"], full_text)
        if reason:
            skipped_count += 1
            continue

        llm_res = call_domestic_llm(cand)
        if not llm_res:
            continue
        if not llm_res.get("topic_safe", False):
            skipped_count += 1
            continue
        scores = llm_res.get("scores", {})
        total = sum(int(scores.get(k, 0)) for k in ("density", "originality", "signal", "clarity"))
        if total < 80:
            skipped_count += 1
            continue
        full_zh = llm_res.get("fullZh") or []
        if len(full_zh) != len(cand["paragraphs"]):
            continue

        concise_pairs = [
            {"en": clean_no_urls(p["en"]), "zh": clean_no_urls(p["zh"])}
            for p in llm_res.get("concise", []) if p.get("en") and p.get("zh")
        ]
        full_pairs = [
            {"en": clean_no_urls(en), "zh": clean_no_urls(zh)}
            for en, zh in zip(cand["paragraphs"], full_zh)
        ]
        concise_words = sum(len(p["en"].split()) for p in concise_pairs)
        full_words = sum(len(p["en"].split()) for p in full_pairs)
        slug = re.sub(r"[^a-z0-9]+", "-", cand["title"].lower()).strip("-")[:36]

        accepted.append({
            "id": f"art-{datetime.date.today().strftime('%m%d')}-{slug}",
            "category": cand["category"],
            "sourceType": cand["sourceType"],
            "source": cand["source"],
            "author": cand["author"],
            "license": cand["license"],
            "licenseType": cand["licenseType"],
            "date": datetime.date.today().isoformat(),
            "level": llm_res.get("level", "B2"),
            "title": cand["title"],
            "cnTitle": llm_res.get("cnTitle", cand["title"]),
            "url": "",
            "totalScore": total,
            "pickReason": clean_no_urls(llm_res.get("pickReason", "")),
            "keyInsights": [clean_no_urls(k) for k in llm_res.get("keyInsights", [])[:3]],
            "conciseWords": concise_words,
            "fullWords": full_words,
            "conciseMin": max(2, round(concise_words / 55)),
            "fullMin": max(3, round(full_words / 85)),
            "concise": concise_pairs,
            "full": full_pairs,
            "vocab": llm_res.get("vocab", [])[:5],
        })

    if accepted:
        existing["articles"] = accepted + existing.get("articles", [])
        existing["generatedAt"] = datetime.date.today().isoformat()
        with open(args.data, "w", encoding="utf-8") as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)

    lines = [
        f"# Prism Read 每日精选更新核对 ({datetime.date.today().isoformat()})",
        f"- 本次新增：{len(accepted)} 篇 | 已跳过过滤：{skipped_count} 篇",
        "- 核对无误后点击 **Merge Pull Request** 即可自动同步上线。",
        "",
    ]
    for a in accepted:
        lines.append(f"- **[{a['category']}] {a['cnTitle']}**（{a['source']} · {a['fullWords']} 词 · {a['totalScore']} 分）")
    with open(args.pr_summary, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    if args.tts:
        asyncio.run(synthesize_audio_assets(existing.get("articles", [])[:15], args.audio_dir))

    print(f"[OK] Added {len(accepted)} items (skipped {skipped_count}).")


if __name__ == "__main__":
    main()
