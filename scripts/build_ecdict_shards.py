#!/usr/bin/env python3
"""Build compact a~z ECDICT JSON shards for Prism Read v3.0."""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import sys
import urllib.request
from typing import Dict, Set

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from import_gutenberg_books import SSL_CTX, UA  # noqa: E402

ECDICT_URL = "https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv"
CACHE_DIR = os.path.join(ROOT_DIR, ".cache_dict")
OUT_DIR = os.path.join(ROOT_DIR, "data", "dict")
TARGET_TAGS = {"zk", "gk", "cet4", "cet6", "ky", "ielts", "toefl", "gre"}


def collect_site_words(articles_path: str) -> Set[str]:
    with open(articles_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    words: Set[str] = set()
    for art in data.get("articles") or []:
        for txt in (art.get("title") or "",):
            words.update(w.lower() for w in re.findall(r"[A-Za-z]+", txt))
        for ed in ("full", "concise"):
            for p in art.get(ed) or []:
                words.update(w.lower() for w in re.findall(r"[A-Za-z]+", p.get("en") or ""))
        for v in art.get("vocab") or []:
            words.update(w.lower() for w in re.findall(r"[A-Za-z]+", v.get("word") or ""))
    return words


def download_ecdict(dest: str) -> None:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest) and os.path.getsize(dest) > 10_000_000:
        return
    req = urllib.request.Request(ECDICT_URL, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120, context=SSL_CTX) as resp, open(dest, "wb") as out:
        shutil.copyfileobj(resp, out)


def parse_int(val: str) -> int:
    try:
        return int(val)
    except Exception:
        return 0


def format_tags(tag_raw: str) -> str:
    if not tag_raw:
        return ""
    parts = [t.lower() for t in tag_raw.split() if t.lower() in TARGET_TAGS]
    return "/".join(t.upper() for t in parts[:4])


def compact_lines(text: str, max_lines: int) -> str:
    lines = [ln.strip() for ln in (text or "").replace("\\n", "\n").splitlines() if ln.strip()]
    return "; ".join(lines[:max_lines])


def main() -> None:
    articles_path = os.path.join(ROOT_DIR, "data", "articles.json")
    site_words = collect_site_words(articles_path)
    print(f"Site unique words: {len(site_words)}")

    csv_path = os.path.join(CACHE_DIR, "ecdict.csv")
    print(f"Downloading ECDICT CSV to {csv_path}...")
    download_ecdict(csv_path)
    print(f"Downloaded: {os.path.getsize(csv_path) / (1024 * 1024):.1f} MB")

    shards: Dict[str, Dict[str, Dict[str, str]]] = {chr(c): {} for c in range(ord("a"), ord("z") + 1)}
    variants: Dict[str, str] = {}

    with open(csv_path, "r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            raw_word = (row.get("word") or "").strip()
            if not raw_word or not raw_word.isascii() or not raw_word.isalpha():
                continue
            w = raw_word.lower()
            if w[0] not in shards:
                continue

            tag_raw = row.get("tag") or ""
            has_tag = any(t.lower() in TARGET_TAGS for t in tag_raw.split())
            oxford = parse_int(row.get("oxford") or "") == 1
            collins = parse_int(row.get("collins") or "") >= 1
            bnc = parse_int(row.get("bnc") or "")
            frq = parse_int(row.get("frq") or "")
            in_freq = (1 <= bnc <= 15000) or (1 <= frq <= 15000)

            if not (w in site_words or has_tag or oxford or collins or in_freq):
                continue

            zh = compact_lines(row.get("translation") or "", 2)
            en = compact_lines(row.get("definition") or "", 1)
            if not zh and not en:
                continue

            entry: Dict[str, str] = {}
            phon = (row.get("phonetic") or "").strip()
            if phon:
                entry["p"] = phon
            if zh:
                entry["z"] = zh
            if en:
                entry["e"] = en
            tags = format_tags(tag_raw)
            if tags:
                entry["t"] = tags

            # Prefer non-capitalized entry if both exist, or fill missing
            if w not in shards[w[0]] or (raw_word.islower() and "z" in entry):
                shards[w[0]][w] = entry

            ex = row.get("exchange") or ""
            if ex:
                for seg in ex.split("/"):
                    if ":" not in seg:
                        continue
                    kind, form = seg.split(":", 1)
                    form = form.strip().lower()
                    if kind in ("p", "d", "i", "3", "s", "r", "t") and form.isascii() and form.isalpha():
                        if form != w and form[0] in shards:
                            variants.setdefault(form, w)

    # Map inflected variants to base word if variant doesn't already have its own entry
    mapped_variants = 0
    for form, base in variants.items():
        if form not in shards[form[0]] and base in shards[base[0]]:
            shards[form[0]][form] = {"r": base}
            mapped_variants += 1

    os.makedirs(OUT_DIR, exist_ok=True)
    total_entries = 0
    max_bytes = 0
    max_file = ""
    for letter, data in shards.items():
        out_path = os.path.join(OUT_DIR, f"{letter}.json")
        with open(out_path, "w", encoding="utf-8") as out:
            json.dump(data, out, ensure_ascii=False, separators=(",", ":"))
        sz = os.path.getsize(out_path)
        total_entries += len(data)
        if sz > max_bytes:
            max_bytes = sz
            max_file = f"{letter}.json"

    shutil.rmtree(CACHE_DIR, ignore_errors=True)
    print(f"Shards built: 26 files in data/dict/, total_entries={total_entries} (variants_mapped={mapped_variants}), max_shard={max_file} ({max_bytes / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
