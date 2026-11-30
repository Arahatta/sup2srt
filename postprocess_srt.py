"""Post-process a converted SRT for anti-filter review and translation gaps.

1. Chinese sensitive words -> homophone / pinyin substitutions (anti-filter).
2. English-only cues with NO overlapping Chinese cue get a machine
   translation appended (Bing via the `translators` lib; Google endpoints
   rate-limit 429 from this network).

Usage: python -I postprocess_srt.py <file.srt>
"""

import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# Multi-char substitutions first (chars not covered by the char map), then
# char-level homophones for the core filter-triggering characters.
WORD_MAP = {
    "雷酸汞": "léisuāngǒng",
    "爆炸物": "bàozhà物",
    "爆炸": "bàozhà",
    "引爆": "yǐnbào",
    "炸弹": "zhàdàn",
    "炸药": "zhàyào",
    "恐怖分子": "kǒngbùfènzǐ",
    "恐怖袭击": "kǒngbùxíjī",
    "恐怖": "kǒngbù",
    "被剁成小块喂秃鹰了": "早就喂了秃鹰了",
    "站街女": "流莺",
    "打一炮": "睡一觉",
    "自杀": "zìshā",
    "他杀": "tāshā",
    "谋杀": "móushā",
    "杀人": "shārén",
    "杀死": "shāsǐ",
    "杀掉": "shādiào",
    "打死": "dǎsǐ",
    "砍死": "kǎnsǐ",
    "捅死": "tǒngsǐ",
    "割喉": "gēhóu",
    "斩首": "zhǎnshǒu",
    "分尸": "fēnshī",
    "尸体": "shītǐ",
    "血腥": "xuèxīng",
    "流血": "liúxuè",
    "凶手": "xiōngshǒu",
    "绑架": "bǎngjià",
    "勒索": "lèsuǒ",
    "诈骗": "zhàpiàn",
    "抢劫": "qiǎngjié",
    "盗窃": "dàoquè",
    "黑社会": "hēishèhuì",
    "黑帮": "hēibāng",
    "犯罪": "fànzuì",
    "罪犯": "fànzuì",
    "大麻": "dàmá",
    "海洛因": "hǎiluòyīn",
    "白粉": "bái粉",
    "鸦片": "yāpiàn",
    "吗啡": "mǎfēi",
    "贩毒": "fàndú",
    "吸毒": "xīdú",
    "毒品": "dúpǐn",
    "冰毒": "bīngdú",
    "可卡因": "kěkǎyīn",
    "罂粟": "yīngsù",
    "卖淫": "màiyín",
    "强奸": "qiángjiān",
    "轮奸": "lúnjiān",
    "做爱": "zuòài",
    "妓女": "jì女",
    "裸体": "luǒ体",
    "色情": "sèqíng",
    "情色": "qíngsè",
    "性爱": "xìngài",
    "嫖娼": "piáochāng",
    "猥亵": "wěixiè",
    "赌博": "dǔbó",
    "赌场": "dǔchǎng",
    "赌钱": "dǔqián",
    "枪支": "qiāngzhī",
    "手枪": "shǒuqiāng",
    "步枪": "bùqiāng",
    "子弹": "zǐdàn",
    "弹药": "dànyào",
    "纳粹": "nàcuì",
    "希特勒": "xītèlè",
}
CHAR_MAP = {
    "毒": "dú",
    "杀": "sā",
    "死": "sǐ",
    "枪": "qiāng",
    "赌": "dǔ",
}

SCAT_RE = re.compile(r"scoobi|doobidoo|doo-doo|ooh|laa-?laa|yeah[- ]yeah", re.I)


def replace_sensitive(line):
    """Apply substitutions to a line; returns (new_line, {word: count})."""
    if not CJK_RE.search(line):
        return line, {}
    counts = {}
    new = line
    for w, r in WORD_MAP.items():
        n = new.count(w)
        if n:
            new = new.replace(w, r)
            counts[w + "→" + r] = n
    for ch, r in CHAR_MAP.items():
        n = new.count(ch)
        if n:
            new = new.replace(ch, r)
            counts[ch + "→" + r] = n
    return new, counts


def parse_srt(path):
    raw = open(path, encoding="utf-8-sig").read().replace("\r", "")
    blocks = [b for b in raw.split("\n\n") if b.strip()]
    cues = []
    for b in blocks:
        lines = b.strip().split("\n")
        if len(lines) < 2:
            continue
        m = re.match(
            r"(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)",
            lines[1],
        )
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = g[0] * 3600000 + g[1] * 60000 + g[2] * 1000 + g[3]
        end = g[4] * 3600000 + g[5] * 60000 + g[6] * 1000 + g[7]
        cues.append({"idx": lines[0], "start": start, "end": end,
                     "lines": lines[2:]})
    return cues


def fmt_ts(ms):
    h, rem = divmod(max(0, int(ms)), 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(path, cues):
    out = []
    for c in cues:
        out.append(f"{c['idx']}\n{fmt_ts(c['start'])} --> {fmt_ts(c['end'])}\n"
                   + "\n".join(c["lines"]) + "\n\n")
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write("".join(out).replace("\n", "\r\n"))


def is_translatable(text):
    t = text.strip()
    if not re.search(r"[A-Za-z]", t):
        return False
    if len(t) <= 4 and len(t.split()) <= 1:
        return False  # rating cards, stray letters
    if SCAT_RE.search(t):
        return False  # song scat syllables
    return True


def overlap(a0, a1, b0, b1):
    return max(0, min(a1, b1) - max(a0, b0))


def translate(engine, text, cache, log=print, from_lang="en",
              to_lang="zh-Hans"):
    if text in cache:
        return cache[text]
    last = None
    for attempt in range(3):
        try:
            out = engine(text, translator="bing", from_language=from_lang,
                         to_language=to_lang).strip()
            if out:
                cache[text] = out
                return out
        except Exception as e:  # noqa: BLE001 - retry any transient failure
            last = e
            time.sleep(1.5 * (attempt + 1))
    log(f"WARNING: translation failed for {text!r}: {last}")
    cache[text] = None
    return None


def main(path, log=print, do_replace=True, do_translate=True):
    cues = parse_srt(path)
    log(f"{len(cues)} cues")
    # snapshot the original text BEFORE any edits: translation candidacy and
    # Chinese-pairing must both be judged on what the source actually had
    for c in cues:
        c["orig"] = "\n".join(c["lines"]).strip()

    # 1. sensitive-word substitutions
    if do_replace:
        all_counts = {}
        changed = 0
        for c in cues:
            new_lines = []
            for line in c["lines"]:
                new, counts = replace_sensitive(line)
                for k, v in counts.items():
                    all_counts[k] = all_counts.get(k, 0) + v
                if new != line:
                    changed += 1
                new_lines.append(new)
            c["lines"] = new_lines
        log(f"sensitive replacements: {changed} lines changed")
        for k in sorted(all_counts, key=all_counts.get, reverse=True):
            log(f"   {k}: {all_counts[k]}")
    else:
        log("sensitive-word replacement: skipped (original text kept)")

    # 2. translate English-only cues (judged on the ORIGINAL text) that have
    # no overlapping cue with Chinese (also judged on original text)
    if do_translate:
        engine = None
        cache = {}
        translated = 0
        skipped_pairs = 0
        for c in cues:
            text = c["orig"]
            if CJK_RE.search(text) or not is_translatable(text):
                continue
            dur = max(c["end"] - c["start"], 1)
            paired = any(
                CJK_RE.search(o["orig"])
                and o is not c
                and overlap(c["start"], c["end"], o["start"], o["end"])
                >= 0.4 * dur
                for o in cues
            )
            if paired:
                skipped_pairs += 1
                continue
            if engine is None:
                import translators as ts
                engine = ts.translate_text
            zh = translate(engine, text.replace("\n", " "), cache, log=log)
            if zh:
                c["lines"].append(zh)
                translated += 1
                log(f"[{c['idx']}] {text!r} -> {zh!r}")
        log(f"english-only cues: {translated} translated, "
            f"{skipped_pairs} already paired with a Chinese cue")
    else:
        log("english translation: skipped")

    write_srt(path, cues)
    log(f"written: {path}")


if __name__ == "__main__":
    main(sys.argv[1])
