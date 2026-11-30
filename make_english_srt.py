"""Produce an English-only SRT from a converted SRT.

Handles every source kind:
- bilingual cues        -> keep only the English lines
- english-only cues     -> keep as-is
- chinese-only cues that overlap an English cue -> dropped (duplicate)
- chinese-only cues with NO English counterpart -> Bing-translated zh->en
- pure Chinese source   -> the whole track is translated zh->en
- pure English source   -> skipped (already English)

Usage: python -I make_english_srt.py <in.srt> [out.srt]
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from postprocess_srt import parse_srt, write_srt, CJK_RE, translate


def _overlap(a0, a1, b0, b1):
    return max(0, min(a1, b1) - max(a0, b0))


def main(src, dst, log=print):
    cues = parse_srt(src)
    if not cues:
        log("WARNING: empty source, nothing to do")
        return
    for c in cues:
        c["orig"] = "\n".join(c["lines"]).strip()
    if not any(CJK_RE.search(c["orig"]) for c in cues):
        log("source is already English-only; skip generating a copy")
        return

    out = []
    dropped = 0
    # spans of every English-bearing cue, for duplicate detection
    en_spans = []
    for c in cues:
        en_lines = [l for l in c["lines"] if l.strip() and not CJK_RE.search(l)]
        if en_lines:
            en_spans.append((c["start"], c["end"]))
    for c in cues:
        en_lines = [l for l in c["lines"] if l.strip() and not CJK_RE.search(l)]
        if en_lines:
            out.append({"start": c["start"], "end": c["end"],
                        "lines": en_lines, "orig": c["orig"]})
            continue
        zh_text = c["orig"]
        if not zh_text:
            dropped += 1  # blank cue
            continue
        # Chinese-only: keep only when no English cue covers this time span
        dur = max(c["end"] - c["start"], 1)
        paired = any(
            _overlap(c["start"], c["end"], s, e) >= 0.4 * dur
            for s, e in en_spans
        )
        if paired:
            dropped += 1
        else:
            out.append({"start": c["start"], "end": c["end"],
                        "lines": [zh_text], "orig": zh_text, "zh": True})

    engine = None
    cache = {}
    zh_cues = [c for c in out if c.get("zh")]
    if out and zh_cues:
        if len(zh_cues) == len(out):
            log(f"pure Chinese source: translating all {len(out)} cues "
                f"to English via Bing (this can take a few minutes)…")
        else:
            log(f"translating {len(zh_cues)} Chinese-only cues to English…")
        for c in zh_cues:
            if engine is None:
                import translators as ts
                engine = ts.translate_text
            en = translate(engine, c["orig"].replace("\n", " "), cache,
                           log=log, from_lang="zh-Hans", to_lang="en")
            if en:
                c["lines"] = [l for l in en.split("\n") if l.strip()]
        kept = [c for c in out if not CJK_RE.search("\n".join(c["lines"]))]
        dropped += len(out) - len(kept)  # cues whose translation failed
        out = kept

    # merge identical texts that overlap (or touch) in time
    merged = []
    for c in out:
        text = "\n".join(c["lines"])
        if merged:
            p = merged[-1]
            if text == "\n".join(p["lines"]) and c["start"] - p["end"] <= 100:
                p["end"] = max(p["end"], c["end"])
                continue
        merged.append(c)

    for i, c in enumerate(merged, 1):
        c["idx"] = str(i)

    write_srt(dst, merged)
    log(f"source cues={len(cues)} -> english cues={len(merged)} "
        f"(dropped {dropped} chinese duplicates/blank)")
    log(f"written: {dst}")


if __name__ == "__main__":
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else re.sub(
        r"\.srt$", "_english.srt", src)
    main(src, dst)
