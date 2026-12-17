#!/usr/bin/env python3
"""Batch podcast-quality MP3 synthesizer using edge-tts for Prism Read v3.0."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from typing import Any, Dict, List, Tuple

# Ensure site-packages is discoverable on embeddable Python installations.
for _base in (sys.prefix, os.path.dirname(os.path.abspath(sys.executable))):
    _sp = os.path.join(_base, "Lib", "site-packages")
    if os.path.isdir(_sp) and _sp not in sys.path:
        sys.path.append(_sp)

import edge_tts  # noqa: E402

VOICE_MAP: Dict[str, Tuple[str, str]] = {
    "en": ("en-US-AndrewNeural", "-6%"),
    "zh": ("zh-CN-XiaoxiaoNeural", "-4%"),
}
MIN_VALID_BYTES = 1024
MAX_CONCURRENCY = 3


async def synthesize_one(
    sem: asyncio.Semaphore,
    key: str,
    text: str,
    lang: str,
    out_path: str,
) -> bool:
    """Synthesize a single MP3 track with concurrency limit and retry."""
    if os.path.exists(out_path) and os.path.getsize(out_path) > MIN_VALID_BYTES:
        return True

    voice, rate = VOICE_MAP[lang]
    async with sem:
        for attempt in range(1, 4):
            try:
                tmp_path = f"{out_path}.tmp"
                await edge_tts.Communicate(text, voice=voice, rate=rate).save(tmp_path)
                if os.path.exists(tmp_path) and os.path.getsize(tmp_path) > MIN_VALID_BYTES:
                    os.replace(tmp_path, out_path)
                    print(f"[OK] {key}")
                    return True
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except Exception as exc:
                if os.path.exists(f"{out_path}.tmp"):
                    os.remove(f"{out_path}.tmp")
                if attempt == 3:
                    print(f"[FAIL] {key}: {exc}", file=sys.stderr)
                else:
                    await asyncio.sleep(1.5 * attempt)
    return False


def build_manifest(out_dir: str) -> List[str]:
    """Scan valid MP3 files in out_dir and write audio/manifest.json."""
    keys: List[str] = []
    for name in sorted(os.listdir(out_dir)):
        if not name.endswith(".mp3"):
            continue
        full_path = os.path.join(out_dir, name)
        if os.path.getsize(full_path) > MIN_VALID_BYTES:
            keys.append(name[:-4])
    manifest_path = os.path.join(out_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(keys, fh, ensure_ascii=False, indent=2)
    return keys


async def run(args: argparse.Namespace) -> None:
    with open(args.data, "r", encoding="utf-8") as fh:
        data: Dict[str, Any] = json.load(fh)

    articles: List[Dict[str, Any]] = data.get("articles") or []
    os.makedirs(args.out_dir, exist_ok=True)

    editions = ("full", "concise") if args.all else ("full",)
    sem = asyncio.Semaphore(MAX_CONCURRENCY)
    tasks = []
    skipped = 0

    for art in articles:
        art_id = art.get("id", "")
        if not art_id:
            continue
        for edition in editions:
            pairs = art.get(edition) or []
            for lang in ("en", "zh"):
                text = " ".join((p.get(lang) or "").strip() for p in pairs).strip()
                if not text:
                    continue
                key = f"{art_id}_{edition}_{lang}"
                out_path = os.path.join(args.out_dir, f"{key}.mp3")
                if os.path.exists(out_path) and os.path.getsize(out_path) > MIN_VALID_BYTES:
                    skipped += 1
                    continue
                tasks.append(synthesize_one(sem, key, text, lang, out_path))

    print(f"Total queued: {len(tasks)}, skipped (cached >1KB): {skipped}")
    if tasks:
        await asyncio.gather(*tasks)

    keys = build_manifest(args.out_dir)
    print(f"Manifest written: {os.path.join(args.out_dir, 'manifest.json')} ({len(keys)} tracks)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prism Read v3.0 播客级真人听书 MP3 批量合成")
    parser.add_argument("--data", default="data/articles.json", help="文章与书籍数据 JSON 路径")
    parser.add_argument("--out-dir", default="audio", help="音频输出目录")
    parser.add_argument("--all", action="store_true", help="同时合成 concise 精简版音频")
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
