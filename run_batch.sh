#!/usr/bin/env bash
# Batch-convert .sup files: OCR -> sensitive-word/translation -> english-only.
#
# Usage:
#   ./run_batch.sh <folder-with-sup>                # every .sup in folder
#   ./run_batch.sh <folder-with-sup> 02 03 05       # only matching episodes
#
# Files are processed by pipeline.py with MAXPAR parallel workers
# (default 5). Per-file logs land in ./logs/.
set -u

if [ $# -lt 1 ]; then
  echo "usage: $0 <folder-with-sup> [episode numbers, e.g. 02 03 05]"
  exit 1
fi
FOLDER="$1"; shift
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HERE/logs"

PY="$HERE/venv/Scripts/python.exe"
command -v cygpath >/dev/null 2>&1 && PY="$(cygpath -w "$PY")"
export ORT_THREADS="${ORT_THREADS:-2}"
MAXPAR="${MAXPAR:-5}"

files=()
if [ $# -gt 0 ]; then
  for ep in "$@"; do
    for f in "$FOLDER"/*E"$ep"*.sup; do
      [ -f "$f" ] && files+=("$f")
    done
  done
else
  for f in "$FOLDER"/*.sup; do
    [ -f "$f" ] && files+=("$f")
  done
fi
[ ${#files[@]} -gt 0 ] || { echo "no .sup files found in: $FOLDER"; exit 1; }

for f in "${files[@]}"; do
  b="$(basename "$f")"
  if command -v cygpath >/dev/null 2>&1; then w="$(cygpath -w "$f")"; else w="$f"; fi
  echo "start: $b"
  PYTHONIOENCODING=utf-8 "$PY" -u -I "$HERE/pipeline.py" "$w" \
    > "$HERE/logs/$b.log" 2>&1 &
  while [ "$(jobs -rp | wc -l)" -ge "$MAXPAR" ]; do wait -n; done
done
wait

echo "=== results ==="
grep -h 'wrote\|WARNING\|Error\|Traceback' "$HERE"/logs/*.log 2>/dev/null
echo "BATCH_DONE"
