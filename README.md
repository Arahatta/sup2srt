# sup2srt — PGS 字幕转 SRT 工具

[English](README.en.md)

把蓝光 PGS 图形字幕（`.sup`，常见于 REMUX、原盘或从 MKV 抽取的字幕轨）转换为可编辑的 SRT 文本字幕。项目提供图形界面、单文件命令行和批量脚本，并可选生成纯英文字幕。

> 典型输入：`Movie_track3_[chi].sup`
>
> 典型输出：`Movie.srt` 和 `Movie_english.srt`

## 功能概览

- **本地离线 OCR**：使用 RapidOCR / PP-OCRv4 ONNX 模型识别中文和英文，不要求 GPU。
- **PGS 解析与还原**：解析 PGS 段、显示事件、对象缓存、分段 ODS、调色板、RLE 和裁剪信息，并还原为 RGB 位图。
- **卡拉 OK 字幕归组**：将逐字高亮时反复发送的同形状态合并为一条字幕，优先识别较完整的状态。
- **动画字幕归并**：合并连续出现、形状高度相似的片头动画帧，避免输出大量碎片字幕。
- **OCR 文本清理**：清理中文字符间的伪空格、常见误读符号、行首误识别字符，并整理多行文字顺序。
- **英文分词修复**：对疑似缺少空格的英文行使用多组缩放参数重新识别，选择分词更合理的结果。
- **敏感词替换**：内置暴力、毒品、枪支、爆炸、赌博、性内容等常见词条，按长词优先规则在本地替换为拼音、谐音或其他表达，可在 GUI 中关闭。
- **英文补中文**：为没有中文配对的可翻译英文 cue 调用 Bing 翻译追加中文，使部分单语言源形成双语内容。
- **纯英文 SRT**：保留双语 cue 中的英文行，翻译没有英文对应的中文 cue，并去除重复或空白 cue。
- **三种使用方式**：Tkinter 图形界面、单文件 CLI、Bash 多进程批量脚本。
- **中英文界面**：可切换“中文 / English”，选择保存在用户配置目录；转换过程中锁定语言，避免状态和日志混用。

## 工作流程

```text
gui.py / pipeline.py / run_batch.sh
        │
        ▼
pgs_parse.py ──► convert.py ──► postprocess_srt.py ──► make_english_srt.py
  解析 PGS       本地 OCR        敏感词替换 / 补翻译      纯英文版
                                      │
                                      ▼
                              主 SRT + 可选英文 SRT
```

主 SRT 是否双语取决于源字幕和所选后处理：

- 中文源：主 SRT 通常仍为中文；生成英文版时，没有英文对应的中文 cue 会尝试翻译成英文。
- 英文源：主 SRT 通常仍为英文；开启补翻译后，符合条件的英文 cue 会追加中文。
- 中英双语源：主 SRT 保留识别出的内容；纯英文版只保留英文行，并清理重复中文 cue。

**主 `.srt` 不保证一定是双语文件，纯英文文件也不保证一定生成。**

## 安装

需要 Python **3.9+**。Windows 体验最佳；Linux 也可以运行 GUI，但需要系统提供 Tkinter。

### Windows

在项目根目录执行：

```bat
python -m venv venv
venv\Scripts\python -m pip install --upgrade pip
venv\Scripts\python -m pip install -r requirements.txt
```

依赖安装完成后，RapidOCR 会使用其包内提供的 PP-OCRv4 ONNX 模型。OCR 在本机执行，不需要调用远程 OCR 服务。

### Linux / macOS

```bash
python3 -m venv venv
venv/bin/python -m pip install --upgrade pip
venv/bin/python -m pip install -r requirements.txt
```

如果 Linux 提示缺少 `tkinter`，请通过系统包管理器安装对应的 Tkinter 包，例如 Debian/Ubuntu 的 `python3-tk`。

下文命令中的 `python` 表示已经激活虚拟环境，或替换为 `venv\Scripts\python` / `venv/bin/python`。

## 图形界面

### 启动

Windows 可双击 `启动字幕转换工具.bat`。脚本会使用项目 venv 中的 `pythonw.exe` 启动，不显示控制台窗口。

也可以手动启动：

```bash
# Windows
venv\Scripts\pythonw.exe gui.py

# 需要查看控制台错误时使用 python.exe
venv\Scripts\python gui.py

# Linux / macOS
venv/bin/python gui.py
```

### 操作步骤

1. 点击“选择 .sup 文件…”选择多个文件，或点击“选择整个文件夹…”选择文件夹。
2. 也可以把 `.sup` 文件或文件夹直接拖入窗口。文件夹只扫描当前层级，不递归子目录。
3. 在“保存路径”处保留默认目录，或点击“更改…”指定统一输出目录。
4. 按需勾选后处理选项。
5. 点击“开始转换”，在进度条和日志区查看状态；需要中断时点击“停止”。
6. 转换完成后，文件默认与源字幕位于同一目录。

### 界面选项

| 选项 | 默认 | 说明 |
| --- | --- | --- |
| 敏感词替换 | 开启 | 对中文行应用 `postprocess_srt.py` 中的替换表；会改变原文，发布前应检查。 |
| 翻译 | 开启 | 为没有中文配对的英文 cue 尝试追加中文；需要联网，失败时不会写入该条翻译。 |
| 生成纯英文版 | 开启 | 生成 `*_english.srt`；中文 cue 需要联网翻译，纯英文源不会生成重复副本。 |

“停止”只在 OCR 的字幕 cue 之间和文件开始前检查。敏感词处理、英文补中文和纯英文版生成阶段不会检查取消，也不会中断正在进行的 OCR 或网络翻译。如果已经进入后处理，当前文件可能继续处理数分钟，直到该文件完成后才停止。

### 界面语言

窗口右上角可切换“中文 / English”。默认语言为中文，选择保存在当前用户的配置目录，不会写入项目目录。正在转换时语言选择器会禁用。

## 命令行

### 单文件完整流程

```bash
python pipeline.py "movie_track3_[chi].sup"
```

默认依次执行：OCR → 敏感词替换 → 英文补中文 → 生成纯英文版。

常用参数：

```bash
# 指定输出目录
python pipeline.py "movie.sup" --outdir "D:/subtitles"

# 保留 OCR 原文，不做敏感词替换
python pipeline.py "movie.sup" --no-replace

# 不为英文 cue 追加中文
python pipeline.py "movie.sup" --no-translate

# 不生成纯英文版
python pipeline.py "movie.sup" --no-english

# 只做本地 OCR，不做任何后处理
python pipeline.py "movie.sup" --no-replace --no-translate --no-english
```

未提供文件、`--outdir` 缺少值或未识别到文本时，`pipeline.py` 会输出提示。其他未知参数目前不会报错，请仔细核对选项拼写；未识别到文本时不会创建 SRT。

### 分步执行

```bash
# 1. SUP → SRT
python convert.py "movie.sup" -o "movie.srt"

# 2. 敏感词替换 + 英文补中文
python postprocess_srt.py "movie.srt"

# 3. 生成纯英文版
python make_english_srt.py "movie.srt" "movie_english.srt"
```

注意：`postprocess_srt.py` 单独运行时**不支持** `--no-replace` 或 `--no-translate`。需要关闭其中某一步，请使用 `pipeline.py` 的参数或图形界面选项。

`convert.py` 还提供调试参数：

```bash
# 只识别前 50 条字幕，并保存前 20 条位图用于检查
python convert.py "movie.sup" --limit 50 --dump 20 --dump-dir "debug_images"

# 不输出处理日志
python convert.py "movie.sup" --quiet
```

`--dump` 需要同时提供 `--dump-dir` 才会保存 PNG。`--limit` 仅用于测试，会截断输出内容。

### 批量处理

`run_batch.sh` 会调用多个 `pipeline.py` 进程，默认最多并行 5 个文件。该脚本使用 `venv/Scripts/python.exe`，主要面向 **Windows + Git Bash**；Linux/macOS 需要先调整脚本中的 Python 路径。

```bash
# 处理文件夹当前层级下的全部 .sup
bash run_batch.sh "D:/Season 1"

# 只处理文件名包含 E02、E03、E05 的 .sup
bash run_batch.sh "D:/Season 1" 02 03 05

# 调整并行数
MAXPAR=8 bash run_batch.sh "D:/Season 1"

# 调整每个 OCR 进程的 ONNX Runtime 线程数
ORT_THREADS=2 MAXPAR=8 bash run_batch.sh "D:/Season 1"
```

每个文件的日志写入项目的 `logs/` 目录。剧集匹配模式为 `*E02*.sup`，注意文件名中的 `E` 和剧集号格式。

## 输出文件

### 文件命名

默认输出与输入字幕同目录。文件名末尾的 `_trackN_[language]` 会被去除：

```text
Movie_track3_[chi].sup  →  Movie.srt
                          Movie_english.srt
```

指定 `--outdir` 或 GUI 输出目录后，文件会写入该目录。

### 格式

- SRT 使用 **UTF-8 with BOM** 编码。
- 换行为 **CRLF**，便于 Windows 播放器和编辑器识别。
- 时间戳精确到毫秒。
- 纯英文版会重新编号，并合并时间重叠或紧邻且文本相同的 cue。

### 纯英文版行为

- 双语 cue：只保留非中文行。
- 已经配对的重复中文 cue：丢弃。
- 没有英文对应的中文 cue：尝试通过 Bing 翻译为英文。
- 翻译失败：该 cue 不会写入英文版。
- 纯英文源：直接跳过，不创建 `_english.srt` 副本。

## 敏感词替换

敏感词替换会在 OCR 完成后、补翻译和纯英文版生成前执行。整个过程完全本地，不调用网络服务。默认开启，适用于主 SRT，也会影响后续基于中文内容生成的英文 SRT。

### 替换规则

- 只处理包含中文的行，纯英文行保持不变。
- 先使用 `WORD_MAP` 替换多字词，再使用 `CHAR_MAP` 替换单字。
- 长词必须放在短词之前，避免短词先命中而破坏长词，例如先匹配“恐怖分子”，再匹配“恐怖”。
- 替换文本可以是拼音、谐音、改写表达，也可以保留部分中文。
- 日志会显示修改行数，以及每个词条的命中次数。
- 替换会改变原文，可能造成语义变化或拼音与中文混排，发布前必须人工复核。

### 内置常见词条

词表覆盖以下常见类别，以下仅列示例；完整内容以 `postprocess_srt.py` 中的 `WORD_MAP` 和 `CHAR_MAP` 为准。

| 类别 | 替换示例 |
| --- | --- |
| 暴力与犯罪 | `谋杀 → móushā`、`自杀 → zìshā`、`尸体 → shītǐ`、`绑架 → bǎngjià`、`抢劫 → qiǎngjié` |
| 毒品 | `贩毒 → fàndú`、`吸毒 → xīdú`、`冰毒 → bīngdú`、`可卡因 → kěkǎyīn` |
| 枪支与爆炸 | `枪支 → qiāngzhī`、`手枪 → shǒuqiāng`、`子弹 → zǐdàn`、`炸药 → zhàyào` |
| 赌博 | `赌博 → dǔbó`、`赌场 → dǔchǎng`、`赌钱 → dǔqián` |
| 性内容 | `色情 → sèqíng`、`情色 → qíngsè`、`嫖娼 → piáochāng`、`猥亵 → wěixiè` |
| 极端组织 | `纳粹 → nàcuì`、`希特勒 → xītèlè` |

### 启用与关闭

图形界面中取消勾选“敏感词替换”即可关闭。命令行默认开启，可用 `--no-replace` 保留 OCR 原文：

```bash
python pipeline.py "movie.sup" --no-replace
```

单独运行 `python postprocess_srt.py "movie.srt"` 时，敏感词替换和英文补中文都会执行；该脚本不支持通过命令行参数单独关闭其中一步。

### 自定义词表

1. 打开 `postprocess_srt.py`，找到文件顶部的 `WORD_MAP` 和 `CHAR_MAP`。
2. 在 `WORD_MAP` 中添加 `"原词": "替换文本"`，并遵守长词优先的顺序。
3. 只有在确定不会误伤常见词时，才把单字加入 `CHAR_MAP`，例如“血”可能出现在“血型”等正常词中。
4. 保存后重新运行后处理或完整转换流程。
5. 查看日志中的命中次数，并抽样检查输出字幕。

项目目前没有独立的词表配置文件或 GUI 词表编辑器。词表不能保证通过所有平台的审核；请仅处理你有权使用的字幕，并遵守目标平台规则。

## 网络与隐私

- **OCR 完全本地执行**，字幕位图不会上传到远程 OCR 服务。
- **敏感词替换完全本地执行**。
- 只有开启翻译，或需要从中文生成英文版时，相关 cue 文本才会通过 `translators` 库发送到 Bing 翻译端点。
- 翻译不需要 API key，但受网络、服务可用性和请求频率限制；失败会自动重试，仍失败则跳过对应内容。

请确保你有权处理相关字幕，并在发布前检查 OCR、替换和翻译结果，遵守目标平台规则。

## 项目结构

```text
sup2srt/
├── gui.py                    # Tkinter 图形界面与后台任务
├── i18n.py                   # 中英文界面文案与语言设置
├── pipeline.py               # 单文件完整处理流程
├── convert.py                # SUP → SRT、OCR 与文本清理
├── pgs_parse.py              # PGS 解析、状态归组和位图还原
├── postprocess_srt.py        # 敏感词替换、英文补中文
├── make_english_srt.py       # 生成纯英文 SRT
├── run_batch.sh              # Bash 多进程批量脚本
├── 启动字幕转换工具.bat        # Windows GUI 启动器
├── requirements.txt
├── README.md
├── README.en.md
└── LICENSE
```

## 故障排查

### 双击 BAT 提示找不到 venv

先按“安装”一节创建虚拟环境并安装依赖，确认存在：

```text
venv\Scripts\pythonw.exe
venv\Scripts\pip.exe
```

### 启动时报 RapidOCR、NumPy 或 Pillow 相关错误

重新安装依赖，并确认使用的是项目 venv 中的 Python：

```bash
venv\Scripts\python -m pip install --upgrade -r requirements.txt
```

Linux/macOS 将路径改为 `venv/bin/python`。

### 没有识别出文本

花体、手写体、低对比度或过度特效的字幕可能无法识别。可先用小样本导出位图检查：

```bash
python convert.py "movie.sup" --limit 20 --dump 20 --dump-dir "debug_images"
```

如果位图正常但文字仍识别失败，可以调整字幕源、更换更清晰的轨道，或自行更换 OCR 模型。

### 翻译很慢或英文版不完整

Bing 翻译需要联网，并可能限流。可以：

- 检查网络和代理设置；
- 关闭不需要的翻译选项后重试；
- 对纯中文字幕预留数分钟处理时间；
- 接受翻译失败导致的部分 cue 缺失，并人工补齐。

### 拖拽不可用

Windows 优先使用原生 `WM_DROPFILES`，失败时尝试 `tkinterdnd2`。如果两种方式都不可用，请使用文件/文件夹选择按钮。

### 批量脚本找不到 Python

确认已经在项目根目录创建 `venv/Scripts/python.exe`。非 Windows 环境需要修改 `run_batch.sh` 中的 `PY` 路径。

## 已知限制

- OCR 不是百分之百准确，复杂字体、特效字和低质量位图可能漏识或误识。
- 项目不输出字幕位置、字体、颜色等图形样式，只生成文本 SRT。
- 多窗口中英文主要做时间重叠判断，用于避免重复补翻译；不会把两个窗口合成为一条双语 cue。
- 主 SRT 不保证双语，纯英文版也不保证生成。
- 翻译依赖 Bing 免费端点，没有可用性保证。
- 敏感词表固定在 Python 代码中。
- 停止操作只检查 OCR cue 之间和文件开始前；后处理阶段无法取消。
- `run_batch.sh` 默认不是跨平台脚本。

## 依赖与致谢

- [RapidOCR](https://github.com/RapidAI/RapidOCR) / PP-OCRv4：本地 OCR。
- ONNX Runtime：模型推理。
- Pillow、NumPy：图像处理与数组运算。
- `translators`：Bing 翻译。
- Tkinter、`tkinterdnd2`：图形界面和拖拽支持。
- PGS 段结构与 RLE 解码参考 ffmpeg 的实现。

各依赖遵循各自许可证。

## License

本项目使用 [MIT License](LICENSE)。
