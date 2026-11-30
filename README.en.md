# sup2srt — PGS to SRT Converter

[简体中文](README.md)

Convert Blu-ray PGS image subtitles (`.sup`, commonly found in REMUXes, disc rips, or subtitle tracks extracted from MKV files) into editable SRT text subtitles. The project includes a graphical interface, a single-file CLI, and a batch script, with optional English-only SRT generation.

> Typical input: `Movie_track3_[chi].sup`
>
> Typical output: `Movie.srt` and `Movie_english.srt`

## Features

- **Local offline OCR**: Recognize Chinese and English with RapidOCR / PP-OCRv4 ONNX models. No GPU is required.
- **PGS parsing and rendering**: Parse PGS segments, display events, object caches, fragmented ODS objects, palettes, RLE data, and cropping information, then render RGB bitmaps.
- **Karaoke grouping**: Merge repeated same-shape states from character-by-character highlighting into one subtitle and prefer the most complete state for OCR.
- **Animation grouping**: Merge consecutive title-card animation frames with highly similar shapes, avoiding large numbers of fragment subtitles.
- **OCR text cleanup**: Remove bogus spaces between CJK characters, common misread symbols, stray edge characters, and arrange multiple text lines in reading order.
- **English spacing repair**: Re-run OCR on suspicious English lines with several scaling settings and keep the result with more plausible word tokenization.
- **Sensitive-word replacement**: Built-in entries cover common violence, drug, firearm, explosive, gambling, and sexual-content terms. Longer words are replaced first, locally, with pinyin, homophones, or alternative wording. This can be disabled in the GUI.
- **Chinese translation for English cues**: Append Chinese to translatable English-only cues that have no overlapping Chinese counterpart, using Bing translation.
- **English-only SRT**: Keep English lines from bilingual cues, translate Chinese cues without an English counterpart, and remove duplicate or blank cues.
- **Three usage modes**: Tkinter GUI, single-file CLI, and Bash multi-process batch processing.
- **Bilingual UI**: Switch between Chinese and English. The choice is stored in the current user's configuration directory and locked during conversion to avoid mixed status and log messages.

## Processing Pipeline

```text
gui.py / pipeline.py / run_batch.sh
        │
        ▼
pgs_parse.py ──► convert.py ──► postprocess_srt.py ──► make_english_srt.py
  Parse PGS       Local OCR      Replace / translate      English-only
                                      │
                                      ▼
                              Main SRT + optional English SRT
```

Whether the main SRT is bilingual depends on the source and selected post-processing:

- **Chinese source**: The main SRT normally remains Chinese. When generating the English version, Chinese cues without an English counterpart are translated into English where possible.
- **English source**: The main SRT normally remains English. With translation enabled, eligible English cues receive an appended Chinese line.
- **Bilingual source**: The main SRT preserves recognized content. The English-only version keeps English lines and removes duplicate Chinese cues.

**The main `.srt` is not guaranteed to be bilingual, and an English-only file is not guaranteed to be created.**

## Installation

Python **3.9+** is required. Windows offers the best experience; the GUI also runs on Linux when Tkinter is available.

### Windows

Run the following from the project root:

```bat
python -m venv venv
venv\Scripts\python -m pip install --upgrade pip
venv\Scripts\python -m pip install -r requirements.txt
```

After dependencies are installed, RapidOCR uses the PP-OCRv4 ONNX models supplied by its package. OCR runs locally and does not call a remote OCR service.

### Linux / macOS

```bash
python3 -m venv venv
venv/bin/python -m pip install --upgrade pip
venv/bin/python -m pip install -r requirements.txt
```

If Linux reports that `tkinter` is missing, install the corresponding system package, such as `python3-tk` on Debian/Ubuntu.

In the commands below, `python` means an activated virtual environment. Alternatively, replace it with `venv\Scripts\python` or `venv/bin/python`.

## Graphical Interface

### Launch

On Windows, double-click `启动字幕转换工具.bat`. The launcher uses `pythonw.exe` from the project venv and does not open a console window.

You can also launch it manually:

```bash
# Windows
venv\Scripts\pythonw.exe gui.py

# Use python.exe when console diagnostics are needed
venv\Scripts\python gui.py

# Linux / macOS
venv/bin/python gui.py
```

### Workflow

1. Click “Select .sup files…” to choose multiple files, or “Select folder…” to choose a folder.
2. You can also drag `.sup` files or folders into the window. Folder scanning is non-recursive.
3. Keep the default output folder or click “Change…” to select a shared output directory.
4. Select the desired post-processing options.
5. Click “Start” and monitor the progress bar and log. Click “Stop” to request cancellation.
6. By default, output files are written next to the source subtitles.

### Interface Options

| Option | Default | Description |
| --- | --- | --- |
| Sensitive-word replacement | On | Applies the replacement tables in `postprocess_srt.py` to Chinese lines. This changes the original text and should be reviewed before publishing. |
| Translation | On | Attempts to append Chinese to English cues without a Chinese counterpart. Requires network access; failed translations are not written. |
| Generate English-only SRT | On | Creates `*_english.srt`. Chinese cues require network translation; an English-only source does not get a duplicate copy. |

“Stop” is checked only between OCR cues and before each file. Sensitive-word processing, Chinese translation, and English-only generation do not check for cancellation, and an in-progress OCR call or network translation cannot be interrupted. If post-processing has already started, the current file may continue for several minutes before processing stops.

### UI Language

Use the selector in the top-right corner to switch between Chinese and English. Chinese is the default. The choice is stored in the current user's configuration directory, not in the project directory. The selector is disabled while conversion is running.

## Command Line

### Single-File Pipeline

```bash
python pipeline.py "movie_track3_[chi].sup"
```

The default sequence is: OCR → sensitive-word replacement → Chinese translation for English cues → English-only SRT generation.

Common options:

```bash
# Select an output directory
python pipeline.py "movie.sup" --outdir "D:/subtitles"

# Keep the OCR text without sensitive-word replacement
python pipeline.py "movie.sup" --no-replace

# Do not append Chinese to English cues
python pipeline.py "movie.sup" --no-translate

# Do not generate an English-only SRT
python pipeline.py "movie.sup" --no-english

# Local OCR only, with no post-processing
python pipeline.py "movie.sup" --no-replace --no-translate --no-english
```

`pipeline.py` prints a message when no file is provided, `--outdir` has no value, or no text is recognized. Other unknown options are currently ignored, so check option spelling carefully. It does not create an SRT when OCR finds no text.

### Step-by-Step Execution

```bash
# 1. SUP → SRT
python convert.py "movie.sup" -o "movie.srt"

# 2. Sensitive-word replacement + Chinese translation for English cues
python postprocess_srt.py "movie.srt"

# 3. Generate an English-only SRT
python make_english_srt.py "movie.srt" "movie_english.srt"
```

Note: `postprocess_srt.py` does **not** support `--no-replace` or `--no-translate` when run directly. To disable either step, use the corresponding `pipeline.py` option or the GUI checkbox.

`convert.py` also provides debugging options:

```bash
# Recognize only the first 50 captions and save the first 20 bitmaps
python convert.py "movie.sup" --limit 50 --dump 20 --dump-dir "debug_images"

# Suppress processing logs
python convert.py "movie.sup" --quiet
```

`--dump` requires `--dump-dir` to save PNG files. `--limit` is intended for testing and truncates the output.

### Batch Processing

`run_batch.sh` launches multiple `pipeline.py` processes, with a default maximum of 5 concurrent files. It uses `venv/Scripts/python.exe` and is primarily intended for **Windows + Git Bash**. On Linux/macOS, adjust the Python path in the script first.

```bash
# Process every .sup in the folder's current level
bash run_batch.sh "D:/Season 1"

# Process only .sup files whose names contain E02, E03, or E05
bash run_batch.sh "D:/Season 1" 02 03 05

# Change concurrency
MAXPAR=8 bash run_batch.sh "D:/Season 1"

# Change ONNX Runtime threads per OCR process
ORT_THREADS=2 MAXPAR=8 bash run_batch.sh "D:/Season 1"
```

Per-file logs are written to the project's `logs/` directory. Episode matching uses the pattern `*E02*.sup`, so the `E` prefix and episode-number format matter.

## Output Files

### Naming

Output is written next to the input subtitle by default. A trailing `_trackN_[language]` suffix is removed:

```text
Movie_track3_[chi].sup  →  Movie.srt
                          Movie_english.srt
```

When `--outdir` or a GUI output folder is selected, files are written there instead.

### Format

- SRT files use **UTF-8 with BOM** encoding.
- Line endings are **CRLF** for compatibility with Windows players and editors.
- Timestamps have millisecond precision.
- The English-only version is renumbered and merges identical cues that overlap or are adjacent within 100 ms.

### English-Only Behavior

- Bilingual cue: keep non-Chinese lines only.
- Duplicate Chinese cue with an English counterpart: drop it.
- Chinese cue without an English counterpart: attempt Bing translation into English.
- Failed translation: omit that cue from the English-only file.
- English-only source: skip generation instead of creating a duplicate `_english.srt`.

## Sensitive-Word Replacement

Sensitive-word replacement runs after OCR and before translation or English-only generation. It is entirely local and does not call a network service. It is enabled by default, applies to the main SRT, and also affects English SRT content generated from Chinese cues.

### Replacement Rules

- Only lines containing Chinese are processed; English-only lines remain unchanged.
- `WORD_MAP` replaces multi-character terms first, then `CHAR_MAP` handles individual characters.
- Longer terms must appear before shorter terms so a short match cannot break a longer word, such as matching “恐怖分子” before “恐怖”.
- Replacement text may be pinyin, a homophone, alternative wording, or a mix that retains some Chinese characters.
- Logs show the number of changed lines and the hit count for each term.
- Replacement changes the source text and may alter meaning or mix pinyin with Chinese. Always review the result before publishing.

### Built-In Common Terms

The tables cover the categories below. These are examples only; the complete lists are defined in `WORD_MAP` and `CHAR_MAP` near the top of `postprocess_srt.py`.

| Category | Example Replacements |
| --- | --- |
| Violence and crime | `谋杀 → móushā`, `自杀 → zìshā`, `尸体 → shītǐ`, `绑架 → bǎngjià`, `抢劫 → qiǎngjié` |
| Drugs | `贩毒 → fàndú`, `吸毒 → xīdú`, `冰毒 → bīngdú`, `可卡因 → kěkǎyīn` |
| Firearms and explosives | `枪支 → qiāngzhī`, `手枪 → shǒuqiāng`, `子弹 → zǐdàn`, `炸药 → zhàyào` |
| Gambling | `赌博 → dǔbó`, `赌场 → dǔchǎng`, `赌钱 → dǔqián` |
| Sexual content | `色情 → sèqíng`, `情色 → qíngsè`, `嫖娼 → piáochāng`, `猥亵 → wěixiè` |
| Extremist organizations | `纳粹 → nàcuì`, `希特勒 → xītèlè` |

### Enable or Disable

Clear the “Sensitive-word replacement” checkbox in the GUI to disable it. The CLI enables it by default; use `--no-replace` to preserve the OCR text:

```bash
python pipeline.py "movie.sup" --no-replace
```

Running `python postprocess_srt.py "movie.srt"` directly performs both sensitive-word replacement and Chinese translation for English cues. That script does not support command-line flags for disabling either step individually.

### Customizing the Tables

1. Open `postprocess_srt.py` and locate `WORD_MAP` and `CHAR_MAP` near the top of the file.
2. Add `"source term": "replacement text"` entries to `WORD_MAP`, keeping longer terms before shorter terms.
3. Add single characters to `CHAR_MAP` only when false positives are acceptable; a character such as “血” also appears in normal words such as “血型”.
4. Save the file and rerun post-processing or the full conversion pipeline.
5. Review hit counts in the log and spot-check the output subtitles.

There is currently no separate configuration file or GUI table editor. The tables cannot guarantee approval on every platform. Only process subtitles you are authorized to use and follow the target platform's rules.

## Network and Privacy

- **OCR runs entirely locally**; subtitle bitmaps are not uploaded to a remote OCR service.
- **Sensitive-word replacement runs entirely locally**.
- Only when translation is enabled, or English must be generated from Chinese, is the relevant cue text sent to Bing through the `translators` library.
- Translation does not require an API key, but depends on network access, service availability, and rate limits. Failures are retried; if translation still fails, the affected content is skipped.

Make sure you are authorized to process the subtitles. Review OCR, replacement, and translation results before publishing, and follow the rules of the target platform.

## Project Structure

```text
sup2srt/
├── gui.py                    # Tkinter interface and background worker
├── i18n.py                   # Chinese/English UI strings and language setting
├── pipeline.py               # Single-file end-to-end pipeline
├── convert.py                # SUP → SRT, OCR, and text cleanup
├── pgs_parse.py              # PGS parsing, state grouping, and rendering
├── postprocess_srt.py        # Sensitive words and Chinese translation gaps
├── make_english_srt.py       # English-only SRT generation
├── run_batch.sh              # Bash multi-process batch script
├── 启动字幕转换工具.bat        # Windows GUI launcher
├── requirements.txt
├── README.md
├── README.en.md
└── LICENSE
```

## Troubleshooting

### The BAT file reports a missing venv

Create the virtual environment and install dependencies as described in “Installation,” then confirm these files exist:

```text
venv\Scripts\pythonw.exe
venv\Scripts\pip.exe
```

### RapidOCR, NumPy, or Pillow import errors

Reinstall dependencies with the Python interpreter from the project venv:

```bash
venv\Scripts\python -m pip install --upgrade -r requirements.txt
```

On Linux/macOS, use `venv/bin/python` instead.

### No text is recognized

Decorative fonts, handwriting, low contrast, and heavy effects may prevent recognition. Export a small sample to inspect the rendered bitmaps:

```bash
python convert.py "movie.sup" --limit 20 --dump 20 --dump-dir "debug_images"
```

If the bitmaps look correct but OCR still fails, try a cleaner subtitle source or replace the OCR model.

### Translation is slow or the English SRT is incomplete

Bing translation requires network access and may rate-limit requests. You can:

- Check the network and proxy settings;
- Disable unnecessary translation and retry;
- Allow several minutes for a fully Chinese subtitle track;
- Accept missing cues caused by failed translation and fill them manually.

### Drag-and-drop is unavailable

Windows first uses native `WM_DROPFILES`, then falls back to `tkinterdnd2`. If both are unavailable, use the file/folder selection buttons.

### The batch script cannot find Python

Confirm that `venv/Scripts/python.exe` exists in the project root. On non-Windows systems, update the `PY` path in `run_batch.sh`.

## Known Limitations

- OCR is not perfectly accurate; complex fonts, effects, and low-quality bitmaps may be missed or misread.
- The project outputs text SRT only, not subtitle positioning, fonts, or colors.
- Multi-window Chinese and English are mainly compared by time overlap to prevent redundant translation; the windows are not fused into one bilingual cue.
- The main SRT is not guaranteed to be bilingual, and an English-only SRT is not guaranteed to be generated.
- Translation depends on the free Bing endpoint and has no availability guarantee.
- Replacement tables are embedded in Python source code.
- Stop is checked only between OCR cues and before each file; post-processing cannot be cancelled.
- `run_batch.sh` is not cross-platform by default.

## Dependencies and Credits

- [RapidOCR](https://github.com/RapidAI/RapidOCR) / PP-OCRv4: local OCR.
- ONNX Runtime: model inference.
- Pillow and NumPy: image and array processing.
- `translators`: Bing translation.
- Tkinter and `tkinterdnd2`: GUI and drag-and-drop support.
- PGS segment structures and RLE decoding reference ffmpeg's implementation.

Each dependency is distributed under its own license.

## License

This project is licensed under the [MIT License](LICENSE).
