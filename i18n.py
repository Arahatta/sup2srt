import os
import sys
from pathlib import Path


TRANSLATIONS = {
    "zh": {
        "app_title": "字幕转换工具 · SUP → SRT",
        "select_files": "选择 .sup 文件…",
        "select_folder": "选择整个文件夹…",
        "clear_list": "清空列表",
        "ui_language": "界面语言:",
        "drag_hint": "输出目录 = 字幕所在目录 · 可拖拽文件或文件夹到窗口",
        "save_path": "保存路径:",
        "out_same_dir": "与字幕文件所在目录相同",
        "change": "更改…",
        "default": "默认",
        "replace_sensitive": "敏感词替换",
        "translate": "翻译",
        "generate_english": "生成纯英文版",
        "start": "开始转换",
        "stop": "停止",
        "ready": "就绪",
        "ready_count": "就绪 · 已选 {count} 个文件",
        "dialog_out_title": "选择保存目录",
        "dialog_files_title": "选择 PGS 字幕文件",
        "dialog_pgs_files": "PGS 字幕",
        "dialog_all_files": "所有文件",
        "dialog_folder_title": "选择包含 .sup 的文件夹",
        "log_native_drop_failed": "原生拖拽初始化失败: {error}",
        "log_tkdnd_failed": "tkdnd 拖拽初始化失败: {error}",
        "log_drop_unavailable": "拖拽功能不可用，请使用文件选择按钮",
        "log_skipped_non_sup": "已跳过 {count} 个非 .sup 文件",
        "log_no_sup_dropped": "拖入的内容中没有 .sup 文件",
        "log_select_first": "请先选择 .sup 文件或文件夹",
        "log_stop_requested": ">> 停止请求已发出，等待当前字幕完成…",
        "log_start": "===== 开始处理 {total} 个文件 =====",
        "log_stopped": ">> 已停止",
        "log_converting": "[{current}/{total}] 转换: {name}",
        "log_saving_to": "[{current}/{total}] 保存到: {path}",
        "log_cancelled_no_write": "[{current}/{total}] 已取消，未写入文件",
        "log_no_text_skip": "[{current}/{total}] 未识别出文本，跳过后续步骤",
        "log_postprocess": "[{current}/{total}] 后处理（敏感词/补翻译）…",
        "log_generate_english": "[{current}/{total}] 生成纯英文版…",
        "log_complete": "[{current}/{total}] ✔ 完成",
        "log_error": "[{current}/{total}] ✖ 出错:\n{details}",
        "log_all_done": "===== 全部完成 =====",
        "status_file": "文件 {current}/{total} · {name}",
        "status_progress": "文件 {current}/{total} · {name} ({done}/{captions})",
    },
    "en": {
        "app_title": "Subtitle Converter · SUP → SRT",
        "select_files": "Select .sup files…",
        "select_folder": "Select folder…",
        "clear_list": "Clear list",
        "ui_language": "UI language:",
        "drag_hint": "Default output: subtitle folder · Drag files or folders here",
        "save_path": "Save to:",
        "out_same_dir": "Same folder as the subtitle file",
        "change": "Change…",
        "default": "Default",
        "replace_sensitive": "Sensitive-word replacement",
        "translate": "Translation",
        "generate_english": "Generate English-only SRT",
        "start": "Start",
        "stop": "Stop",
        "ready": "Ready",
        "ready_count": "Ready · {count} file(s) selected",
        "dialog_out_title": "Select output folder",
        "dialog_files_title": "Select PGS subtitle files",
        "dialog_pgs_files": "PGS subtitles",
        "dialog_all_files": "All files",
        "dialog_folder_title": "Select a folder containing .sup files",
        "log_native_drop_failed": "Native drag-and-drop initialization failed: {error}",
        "log_tkdnd_failed": "tkdnd initialization failed: {error}",
        "log_drop_unavailable": "Drag-and-drop is unavailable; use the file selection buttons",
        "log_skipped_non_sup": "Skipped {count} non-.sup file(s)",
        "log_no_sup_dropped": "No .sup files were found in the dropped items",
        "log_select_first": "Select .sup files or a folder first",
        "log_stop_requested": ">> Stop requested; waiting for the current caption to finish…",
        "log_start": "===== Processing {total} file(s) =====",
        "log_stopped": ">> Stopped",
        "log_converting": "[{current}/{total}] Converting: {name}",
        "log_saving_to": "[{current}/{total}] Saving to: {path}",
        "log_cancelled_no_write": "[{current}/{total}] Cancelled; no file was written",
        "log_no_text_skip": "[{current}/{total}] No text recognized; skipping further processing",
        "log_postprocess": "[{current}/{total}] Post-processing (sensitive words / translation)…",
        "log_generate_english": "[{current}/{total}] Generating English-only SRT…",
        "log_complete": "[{current}/{total}] ✔ Done",
        "log_error": "[{current}/{total}] ✖ Error:\n{details}",
        "log_all_done": "===== All done =====",
        "status_file": "File {current}/{total} · {name}",
        "status_progress": "File {current}/{total} · {name} ({done}/{captions})",
    },
}


class I18n:
    def __init__(self, language="zh"):
        self.language = language if language in TRANSLATIONS else "zh"

    def t(self, key, **kwargs):
        template = TRANSLATIONS[self.language].get(key)
        if template is None:
            template = TRANSLATIONS["en"].get(key, key)
        return template.format(**kwargs)


def _config_path():
    if os.name == "nt":
        base = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "sup2srt" / "language"


def load_language():
    try:
        language = _config_path().read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return "zh"
    return language if language in TRANSLATIONS else "zh"


def save_language(language):
    if language not in TRANSLATIONS:
        return
    try:
        path = _config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(language, encoding="utf-8")
    except OSError:
        pass
