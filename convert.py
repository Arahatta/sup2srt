"""Convert Blu-ray PGS (.sup) subtitles to SRT via RapidOCR (Chinese + English).

Usage:
    python -I convert.py <file.sup> [-o out.srt] [--dump N --dump-dir DIR]
                         [--limit N] [--quiet]
"""

import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

from pgs_parse import parse_sup, render_state

MAX_STATE_FALLBACKS = 4  # try earlier karaoke states if the last one reads empty

# --------------------------------------------------------------- text helpers

# Ranges: CJK ideographs, radicals, kana, punctuation, full-width forms, etc.
_CJK = (
    "\u2e80-\u2eff\u3000-\u303f\u3130-\u318f\u31c0-\u31ef\u3200-\u33ff"
    "\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\ufe30-\ufe4f\uff00-\uffef"
)
_CJK_SPACE_RE = re.compile(f"(?<=[{_CJK}])[ \\t]+(?=[{_CJK}])")
_MULTI_SPACE_RE = re.compile(" {2,}")
_CJK_DOT_RE = re.compile(f"(?<=[{_CJK}])\\?(?=[{_CJK}])")
# a leading 'r' glued to '(' or a space is the misread musical note glyph
_LEAD_R_RE = re.compile(r"^r(?=[(（\s])")

# The musical-note glyphs flanking lyric lines are not in the OCR dictionary
# and come back as stray short tokens ("J", "!", "！"...) at line edges.
# Only strip them as isolated tokens (must be followed/preceded by whitespace)
# so real words starting/ending with these letters are untouched.
_EDGE_JUNK_RE = re.compile(
    r"^(?:(?:[Jl1!！♪♫]{1,2})(?=\s)\s*){1,3}|(?:\s(?:[Jl1!！♪♫]{1,2})){1,3}\s*$"
)


def clean_line(s):
    s = s.strip()
    # OCR often inserts bogus spaces between CJK characters
    s = _CJK_SPACE_RE.sub("", s)
    # the CJK name-separator '·' is often misread as '?'
    s = _CJK_DOT_RE.sub("·", s)
    for _ in range(3):  # strip edge junk from both ends
        new = _EDGE_JUNK_RE.sub("", s, count=1)
        if new == s:
            break
        s = new
    s = _MULTI_SPACE_RE.sub(" ", s)
    s = _LEAD_R_RE.sub("", s, count=1)
    return s.strip(" \t　")


def clean_text(s):
    return "\n".join(l for l in (clean_line(x) for x in s.split("\n")) if l)


def order_lines(items):
    """items: [(cx, cy, h, text, score, box)] -> (text, line_boxes)."""
    if not items:
        return "", []
    items = sorted(items, key=lambda t: t[1])
    clusters = []
    for it in items:
        if clusters:
            base = clusters[-1][-1][1]
            tol = max(20.0, 0.7 * max(it[2], clusters[-1][-1][2]))
            if abs(it[1] - base) <= tol:
                clusters[-1].append(it)
                continue
        clusters.append([it])
    clusters.sort(key=lambda cl: min(t[1] for t in cl))
    lines = []
    boxes = []
    for cl in clusters:
        cl.sort(key=lambda t: t[0])
        lines.append(" ".join(t[3] for t in cl))
        xs = [p for t in cl for p in (t[5][0], t[5][2])]
        ys = [p for t in cl for p in (t[5][1], t[5][3])]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
    return "\n".join(lines), boxes


def make_engine():
    # small PP-OCR models run faster with few intra-op threads; parallelism
    # comes from running several converter processes instead
    threads = int(os.environ.get("ORT_THREADS", "2"))
    return RapidOCR(det_limit_side_len=1280, det_limit_type="max",
                    intra_op_num_threads=threads)


def ocr_image(engine, img, upscale=1.5):
    if upscale != 1.0:
        img = img.resize((int(img.width * upscale), int(img.height * upscale)),
                         Image.NEAREST)
    arr = np.asarray(img, dtype=np.uint8)  # RGB
    result, _ = engine(arr[:, :, ::-1].copy())  # RapidOCR wants BGR
    if not result:
        return "", 0.0, []
    items = []
    for box, text, score in result:
        if score < 0.3:
            continue
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append((sum(xs) / 4.0, sum(ys) / 4.0,
                      max(max(ys) - min(ys), 1.0), text, score,
                      (min(xs), min(ys), max(xs), max(ys))))
    if not items:
        return "", 0.0, []
    text, boxes = order_lines(items)
    # boxes were computed on the upscaled image; map back to source coords
    if upscale != 1.0:
        boxes = [(x0 / upscale, y0 / upscale, x1 / upscale, y1 / upscale)
                 for x0, y0, x1, y1 in boxes]
    score = sum(t[4] for t in items) / len(items)
    return text, score, boxes


# --- English word-spacing repair ---------------------------------------------
# PP-OCR sometimes reads italic serif English with no word spaces. Re-OCR the
# line region at other scales and keep the variant that yields more real
# (>=2-char) tokens; never accept a candidate with fewer tokens than we had.

_SPACE_FIX_MIN_ALPHA = 8  # a run of >=8 letters without a space looks wrong
_VARIANTS = ((1.0, None), (1.5, Image.LANCZOS), (2.0, Image.LANCZOS),
             (2.0, Image.NEAREST))


def _token_score(line):
    return sum(1 for t in line.split() if len(t) >= 2)


def _needs_space_fix(line):
    return any(re.fullmatch(rf"[A-Za-z]{{{_SPACE_FIX_MIN_ALPHA},}}", t)
               for t in line.split())


def refine_line(engine, img, box, base_score):
    x0 = max(0, int(box[0]) - 6)
    y0 = max(0, int(box[1]) - 6)
    x1 = min(img.width, int(box[2]) + 6)
    y1 = min(img.height, int(box[3]) + 6)
    if x1 - x0 < 10 or y1 - y0 < 6:
        return None
    crop = img.crop((x0, y0, x1, y1))
    best = None
    for up, interp in _VARIANTS:
        c = crop
        if up != 1.0:
            c = crop.resize((int(crop.width * up), int(crop.height * up)),
                            interp)
        arr = np.asarray(c, dtype=np.uint8)
        result, _ = engine(arr[:, :, ::-1].copy())
        if not result:
            continue
        items = sorted(result, key=lambda r: min(p[0] for p in r[0]))
        cand = clean_line(" ".join(r[1] for r in items))
        sc = _token_score(cand)
        if best is None or sc > best[0]:
            best = (sc, cand)
    if best and best[0] > base_score:
        return best[1]
    return None


# ------------------------------------------------------------------- srt bits

def fmt_ts(ms):
    ms = max(0, int(round(ms)))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(path, cues):
    out = []
    for n, (a, b, text) in enumerate(cues, 1):
        if b <= a:
            b = a + 500
        out.append(f"{n}\n{fmt_ts(a)} --> {fmt_ts(b)}\n{text}\n\n")
    with open(path, "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write("".join(out))


# -------------------------------------------------------------------- convert

def default_out_path(sup_path):
    # "... _track3_[chi].sup" -> "... .srt" (matches the video file name)
    base = re.sub(r"_track\d+_\[[^\]]+\]$", "", sup_path.stem)
    return sup_path.with_name(base + ".srt")


def convert(sup_path, out_path=None, dump=0, dump_dir=None, quiet=False,
            limit=0, log=None, progress=None, cancelled=None):
    sup_path = Path(sup_path)
    if out_path is None:
        out_path = default_out_path(sup_path)
    out_path = Path(out_path)

    if log is None:
        log = (lambda *a: None) if quiet else print
    log(f"parsing {sup_path.name} ...")
    captions, objects, stats = parse_sup(str(sup_path))
    log(f"  segments={stats['segments']} display_sets={stats['display_sets']} "
        f"captions={len(captions)} states={stats['states']} "
        f"clears={stats['clears']} missing={stats['missing_objects']}")
    if limit:
        captions = captions[:limit]

    engine = make_engine()

    cues = []
    render_empty = 0
    ocr_empty = 0
    t0 = time.time()
    for i, cap in enumerate(captions):
        if cancelled is not None and cancelled():
            log("  cancelled")
            return -1
        if progress:
            progress(i, len(captions))
        text = ""
        score = 0.0
        used_img = None
        for k, (wcomps, pal) in enumerate(reversed(cap["states"])):
            if k >= MAX_STATE_FALLBACKS:
                break
            img = render_state(wcomps, pal)
            if img is None:
                continue
            t, score, boxes = ocr_image(engine, img)
            lines = [clean_line(l) for l in t.split("\n")]
            for li, line in enumerate(lines):
                if line and _needs_space_fix(line) and li < len(boxes):
                    fixed = refine_line(engine, img, boxes[li],
                                        _token_score(line))
                    if fixed:
                        lines[li] = fixed
            t = "\n".join(l for l in lines if l)
            if t:
                text = t
                if dump and i < dump and dump_dir:
                    used_img = img
                break
        if dump and i < dump and dump_dir:
            if used_img is not None:
                used_img.save(dump_dir / f"{sup_path.stem}_{i:04d}.png")
            log(f"  [{i}] {fmt_ts(cap['start'])} --> {fmt_ts(cap['end'])} "
                f"(score={score:.2f})\n{text!r}")
        if not text:
            ocr_empty += 1
            continue
        cues.append((cap["start"], cap["end"], text))
        if not quiet and i % 200 == 0 and i:
            log(f"  {i}/{len(captions)} captions, {time.time()-t0:.0f}s, "
                f"cues={len(cues)}")

    if not cues:
        log(f"  WARNING: no text recognized for {sup_path.name}")
        return 0

    if progress:
        progress(len(captions), len(captions))

    write_srt(out_path, cues)
    log(f"  wrote {out_path.name}: {len(cues)} cues "
        f"({fmt_ts(cues[0][0])} -> {fmt_ts(cues[-1][1])}), "
        f"render_empty={render_empty} ocr_empty={ocr_empty}, "
        f"{time.time()-t0:.0f}s")
    return len(cues)


def main(argv):
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("sup")
    p.add_argument("-o", "--out")
    p.add_argument("--dump", type=int, default=0,
                   help="save the first N caption bitmaps as PNG")
    p.add_argument("--dump-dir", default=None)
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--limit", type=int, default=0,
                   help="only OCR the first N captions (test mode)")
    a = p.parse_args(argv)

    dump_dir = None
    if a.dump_dir:
        dump_dir = Path(a.dump_dir)
        dump_dir.mkdir(parents=True, exist_ok=True)
    convert(a.sup, a.out, a.dump, dump_dir, a.quiet, a.limit)


if __name__ == "__main__":
    main(sys.argv[1:])
