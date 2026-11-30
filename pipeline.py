"""Run the full pipeline for one .sup file:

    convert (OCR) -> postprocess (sensitive words / translation) -> english-only

Usage:
    python -I pipeline.py <file.sup> [--no-replace] [--no-translate] [--no-english]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pathlib import Path

from convert import convert, default_out_path
import postprocess_srt
import make_english_srt


def main(argv):
    if not argv:
        print("usage: python pipeline.py <file.sup> [--outdir DIR] "
              "[--no-replace] [--no-translate] [--no-english]")
        return 2
    sup = argv[0]
    outdir = None
    if "--outdir" in argv:
        i = argv.index("--outdir")
        if i + 1 >= len(argv):
            print("--outdir requires a directory argument")
            return 2
        outdir = argv[i + 1]
        del argv[i:i + 2]
    do_replace = "--no-replace" not in argv
    do_translate = "--no-translate" not in argv
    do_en = "--no-english" not in argv

    out = default_out_path(Path(sup))
    if outdir:
        os.makedirs(outdir, exist_ok=True)
        out = Path(outdir) / out.name

    r = convert(sup, out_path=str(out), log=print)
    if r < 0:
        print("cancelled, nothing written")
        return 1
    if r == 0:
        print("no text recognized, nothing written")
        return 0

    if do_replace or do_translate:
        postprocess_srt.main(str(out), log=print,
                             do_replace=do_replace,
                             do_translate=do_translate)
    if do_en:
        en = Path(str(out).replace(".srt", "_english.srt"))
        make_english_srt.main(str(out), str(en), log=print)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
