"""SUP -> SRT 字幕转换工具 (GUI)

流水线: convert.py (OCR 转换) -> postprocess_srt.py (敏感词/补翻译)
       -> make_english_srt.py (纯英文版)
输出与字幕文件同目录。用法: python gui.py [--selftest]
"""

import os
import sys
import queue
import threading
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# under pythonw.exe stdout/stderr are None; keep prints harmless
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext

if os.name == "nt":
    import ctypes
    from ctypes import wintypes as _wt

    _user32 = ctypes.windll.user32
    _shell32 = ctypes.windll.shell32
    _GWL_WNDPROC = -4
    _WM_DROPFILES = 0x0233
    _WNDPROC = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t, _wt.HWND, ctypes.c_uint,
        _wt.WPARAM, _wt.LPARAM)
    _user32.CallWindowProcW.argtypes = (
        ctypes.c_ssize_t, _wt.HWND, ctypes.c_uint, _wt.WPARAM, _wt.LPARAM)
    _user32.CallWindowProcW.restype = ctypes.c_ssize_t
    _user32.SetWindowLongPtrW.argtypes = (
        _wt.HWND, ctypes.c_int, ctypes.c_void_p)
    _user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    _user32.GetWindowLongPtrW.argtypes = (_wt.HWND, ctypes.c_int)
    _user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    _shell32.DragAcceptFiles.argtypes = (_wt.HWND, _wt.BOOL)
    _shell32.DragQueryFileW.argtypes = (
        ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint)
    _shell32.DragQueryFileW.restype = ctypes.c_uint
    _shell32.DragFinish.argtypes = (ctypes.c_void_p,)
    _user32.SendMessageW.argtypes = (
        _wt.HWND, ctypes.c_uint, _wt.WPARAM, _wt.LPARAM)

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:  # drag & drop is optional
    TkinterDnD = None
    DND_FILES = None

from convert import convert, default_out_path
from pathlib import Path
import postprocess_srt
import make_english_srt
from i18n import I18n, load_language, save_language


def _dpi_aware():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


class App(TkinterDnD.Tk if TkinterDnD else tk.Tk):
    def __init__(self, language=None):
        super().__init__()
        self.i18n = I18n(language or load_language())
        self.tr = self.i18n.t
        self.title(self.tr("app_title"))
        self.geometry("860x640")
        self.minsize(820, 540)

        self.files = []
        self.q = queue.Queue()
        self.stop_flag = threading.Event()
        self.worker = None

        self._build_ui()
        self.after(100, self._poll_queue)

    # ------------------------------------------------------------- UI
    def _build_ui(self):
        pad = {"padx": 8, "pady": 4}

        top = ttk.Frame(self)
        top.pack(fill="x", padx=8, pady=(8, 2))
        self.btn_pick_files = ttk.Button(top, command=self.pick_files)
        self.btn_pick_files.pack(side="left")
        self.btn_pick_folder = ttk.Button(top, command=self.pick_folder)
        self.btn_pick_folder.pack(side="left", padx=6)
        self.btn_clear = ttk.Button(top, command=self.clear_files)
        self.btn_clear.pack(side="left")
        self.lbl_language = ttk.Label(top)
        self.lang_combo = ttk.Combobox(
            top, values=["中文", "English"], state="readonly", width=10)
        self.lang_combo.pack(side="right")
        self.lbl_language.pack(side="right", padx=(0, 4))
        self.lang_combo.current(0 if self.i18n.language == "zh" else 1)
        self.lang_combo.bind("<<ComboboxSelected>>", self._change_language)

        self.hint_var = tk.StringVar()
        ttk.Label(self, textvariable=self.hint_var,
                  foreground="#666").pack(anchor="w", padx=8, pady=(0, 4))

        outfr = ttk.Frame(self)
        outfr.pack(fill="x", **pad)
        self.lbl_out = ttk.Label(outfr)
        self.lbl_out.pack(side="left")
        self.out_dir = None
        self.out_var = tk.StringVar()
        ttk.Label(outfr, textvariable=self.out_var,
                  foreground="#333").pack(side="left", padx=6)
        self.btn_browse_out = ttk.Button(outfr, command=self.choose_out_dir)
        self.btn_browse_out.pack(side="left", padx=4)
        self.btn_reset_out = ttk.Button(outfr, command=self.reset_out_dir,
                                        state="disabled")
        self.btn_reset_out.pack(side="left")

        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True, **pad)
        self.listbox = tk.Listbox(mid, height=8, activestyle="none")
        lb_scroll = ttk.Scrollbar(mid, command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=lb_scroll.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        lb_scroll.pack(side="left", fill="y")

        opts = ttk.Frame(self)
        opts.pack(fill="x", **pad)
        self.var_replace = tk.BooleanVar(value=True)
        self.var_trans = tk.BooleanVar(value=True)
        self.var_en = tk.BooleanVar(value=True)
        self.chk_replace = ttk.Checkbutton(opts, variable=self.var_replace)
        self.chk_replace.pack(side="left")
        self.chk_trans = ttk.Checkbutton(opts, variable=self.var_trans)
        self.chk_trans.pack(side="left", padx=8)
        self.chk_en = ttk.Checkbutton(opts, variable=self.var_en)
        self.chk_en.pack(side="left", padx=8)

        act = ttk.Frame(self)
        act.pack(fill="x", **pad)
        self.btn_start = ttk.Button(act, command=self.start)
        self.btn_start.pack(side="left")
        self.btn_stop = ttk.Button(act, command=self.stop, state="disabled")
        self.btn_stop.pack(side="left", padx=6)
        self.status_var = tk.StringVar()
        ttk.Label(act, textvariable=self.status_var,
                  foreground="#333").pack(side="left", padx=12)

        self.progress = ttk.Progressbar(self, maximum=100)
        self.progress.pack(fill="x", **pad)

        self.logbox = scrolledtext.ScrolledText(self, height=12,
                                                state="disabled",
                                                font=("Consolas", 9))
        self.logbox.pack(fill="both", expand=True, **pad)

        self._retranslate()
        # drag & drop (optional): prefer Windows native WM_DROPFILES,
        # fall back to tkdnd
        self.drop_backend = self._enable_dragdrop()

    def _retranslate(self):
        self.title(self.tr("app_title"))
        self.btn_pick_files.configure(text=self.tr("select_files"))
        self.btn_pick_folder.configure(text=self.tr("select_folder"))
        self.btn_clear.configure(text=self.tr("clear_list"))
        self.lbl_language.configure(text=self.tr("ui_language"))
        self.hint_var.set(self.tr("drag_hint"))
        self.lbl_out.configure(text=self.tr("save_path"))
        self.out_var.set(self.out_dir or self.tr("out_same_dir"))
        self.btn_browse_out.configure(text=self.tr("change"))
        self.btn_reset_out.configure(text=self.tr("default"))
        self.chk_replace.configure(text=self.tr("replace_sensitive"))
        self.chk_trans.configure(text=self.tr("translate"))
        self.chk_en.configure(text=self.tr("generate_english"))
        self.btn_start.configure(text=self.tr("start"))
        self.btn_stop.configure(text=self.tr("stop"))
        self._sync_status()

    def _change_language(self, _event=None):
        if self.worker:
            self.lang_combo.current(0 if self.i18n.language == "zh" else 1)
            return
        index = self.lang_combo.current()
        if index not in (0, 1):
            return
        language = "zh" if index == 0 else "en"
        if language == self.i18n.language:
            return
        self.i18n = I18n(language)
        self.tr = self.i18n.t
        save_language(language)
        self._retranslate()

    def choose_out_dir(self):
        d = filedialog.askdirectory(title=self.tr("dialog_out_title"))
        if not d:
            return
        self.out_dir = d
        self.out_var.set(d)
        self.btn_reset_out.configure(state="normal")

    def reset_out_dir(self):
        self.out_dir = None
        self.out_var.set(self.tr("out_same_dir"))
        self.btn_reset_out.configure(state="disabled")

    def _resolve_out(self, sup):
        out = default_out_path(Path(sup))
        if self.out_dir:
            out = Path(self.out_dir) / out.name
        return out

    def pick_files(self):
        paths = filedialog.askopenfilenames(
            title=self.tr("dialog_files_title"),
            filetypes=[(self.tr("dialog_pgs_files"), "*.sup"),
                       (self.tr("dialog_all_files"), "*.*")])
        self._add_files(paths)

    def pick_folder(self):
        d = filedialog.askdirectory(title=self.tr("dialog_folder_title"))
        if not d:
            return
        sups = sorted(
            os.path.join(d, f) for f in os.listdir(d)
            if f.lower().endswith(".sup"))
        self._add_files(sups)

    def _add_files(self, paths):
        for p in paths:
            if p not in self.files:
                self.files.append(p)
                self.listbox.insert("end", p)
        self._sync_status()

    def clear_files(self):
        self.files = []
        self.listbox.delete(0, "end")
        self._sync_status()

    def _enable_dragdrop(self):
        """Return the active drag & drop backend name, or None."""
        if os.name == "nt":
            try:
                return self._install_wm_dropfiles()
            except Exception as e:
                self._log(self.tr("log_native_drop_failed", error=e))
        if TkinterDnD:
            try:
                for widget in (self, self.listbox, self.logbox):
                    widget.drop_target_register(DND_FILES)
                    widget.bind("<<Drop>>", self._on_drop)
                return "tkdnd"
            except Exception as e:
                self._log(self.tr("log_tkdnd_failed", error=e))
        self._log(self.tr("log_drop_unavailable"))
        return None

    def _install_wm_dropfiles(self):
        """Subclass the Tk window proc to receive WM_DROPFILES ourselves."""
        hwnd = self.winfo_id()
        self._old_wndproc = _user32.GetWindowLongPtrW(hwnd, _GWL_WNDPROC)
        # keep a reference for the whole window lifetime (GC would crash it)
        self._wndproc_ref = _WNDPROC(self._wndproc)
        _user32.SetWindowLongPtrW(
            hwnd, _GWL_WNDPROC, ctypes.cast(self._wndproc_ref, ctypes.c_void_p))
        _shell32.DragAcceptFiles(hwnd, True)
        return "WM_DROPFILES"

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == _WM_DROPFILES:
                self._handle_hdrop(wparam)
        except Exception:
            pass  # never raise inside a window proc
        try:
            return _user32.CallWindowProcW(self._old_wndproc, hwnd, msg,
                                           wparam, lparam)
        except Exception:
            return 0

    def _handle_hdrop(self, hdrop):
        n = _shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
        paths = []
        for i in range(n):
            ln = _shell32.DragQueryFileW(hdrop, i, None, 0)
            buf = ctypes.create_unicode_buffer(ln + 1)
            _shell32.DragQueryFileW(hdrop, i, buf, ln + 1)
            paths.append(buf.value)
        _shell32.DragFinish(hdrop)
        # no tkinter calls here (this runs inside the window proc);
        # the 100ms poll loop applies it on the UI side
        self.q.put(("dropped", paths))

    def _on_drop(self, event):
        try:
            paths = list(self.tk.splitlist(event.data))
        except Exception:
            paths = [event.data]
        self._add_dropped(paths)

    def _add_dropped(self, paths):
        files = []
        skipped = 0
        for p in paths:
            p = p.strip("{}").strip()
            if not p:
                continue
            if os.path.isdir(p):
                files.extend(sorted(
                    os.path.join(p, f) for f in os.listdir(p)
                    if f.lower().endswith(".sup")))
            elif p.lower().endswith(".sup"):
                files.append(p)
            else:
                skipped += 1
        if skipped:
            self._log(self.tr("log_skipped_non_sup", count=skipped))
        if files:
            self._add_files(files)
        else:
            self._log(self.tr("log_no_sup_dropped"))

    def _sync_status(self):
        if not self.worker:
            self.status_var.set(self.tr(
                "ready_count", count=len(self.files)))

    # ----------------------------------------------------------- actions
    def start(self):
        if not self.files:
            self._log(self.tr("log_select_first"))
            return
        if self.worker:
            return
        self.stop_flag.clear()
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.btn_browse_out.configure(state="disabled")
        self.btn_reset_out.configure(state="disabled")
        self.lang_combo.configure(state="disabled")
        do_replace = self.var_replace.get()
        do_trans = self.var_trans.get()
        do_en = self.var_en.get()
        files = list(self.files)
        self.worker = threading.Thread(
            target=self._work,
            args=(files, do_replace, do_trans, do_en), daemon=True)
        self.worker.start()

    def stop(self):
        self.stop_flag.set()
        self._log(self.tr("log_stop_requested"))

    # ------------------------------------------------------------ worker
    def _work(self, files, do_replace, do_trans, do_en):
        q = self.q
        tr = self.tr
        total = len(files)
        q.put(("log", tr("log_start", total=total)))
        for n, sup in enumerate(files, 1):
            if self.stop_flag.is_set():
                q.put(("log", tr("log_stopped")))
                break
            name = os.path.basename(sup)
            q.put(("file", n, total, name))
            try:
                out = self._resolve_out(sup)
                q.put(("log", tr("log_converting", current=n,
                                 total=total, name=name)))
                if self.out_dir:
                    q.put(("log", tr("log_saving_to", current=n,
                                     total=total, path=out)))

                def mlog(*a, _n=n):
                    q.put(("log", f"[{_n}/{total}] " + " ".join(
                        str(x) for x in a)))

                r = convert(
                    sup, out_path=str(out),
                    log=mlog,
                    progress=lambda d, t: q.put(
                        ("progress", n, total, name, d, t)),
                    cancelled=self.stop_flag.is_set,
                )
                if r < 0:
                    q.put(("log", tr("log_cancelled_no_write",
                                     current=n, total=total)))
                    continue
                if r == 0:
                    q.put(("log", tr("log_no_text_skip",
                                     current=n, total=total)))
                    continue

                if do_replace or do_trans:
                    q.put(("log", tr("log_postprocess",
                                     current=n, total=total)))
                    postprocess_srt.main(str(out), log=mlog,
                                         do_replace=do_replace,
                                         do_translate=do_trans)
                if do_en:
                    en = Path(str(out).replace(".srt", "_english.srt"))
                    q.put(("log", tr("log_generate_english",
                                     current=n, total=total)))
                    make_english_srt.main(str(out), str(en), log=mlog)
                q.put(("log", tr("log_complete", current=n, total=total)))
            except Exception:
                q.put(("log", tr(
                    "log_error", current=n, total=total,
                    details=traceback.format_exc(limit=4))))
        q.put(("done", None))

    # ------------------------------------------------------- queue drain
    def _poll_queue(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "log":
                    self._log(msg[1])
                elif kind == "dropped":
                    self._add_dropped(msg[1])
                elif kind == "file":
                    _, n, total, name = msg
                    self.status_var.set(self.tr(
                        "status_file", current=n, total=total, name=name))
                    self.progress.configure(value=0)
                elif kind == "progress":
                    _, n, total, name, d, t = msg
                    pct = 100.0 * d / max(t, 1)
                    self.progress.configure(value=pct)
                    self.status_var.set(self.tr(
                        "status_progress", current=n, total=total,
                        name=name, done=d, captions=t))
                elif kind == "done":
                    self.worker = None
                    self.btn_start.configure(state="normal")
                    self.btn_stop.configure(state="disabled")
                    self.btn_browse_out.configure(state="normal")
                    self.btn_reset_out.configure(
                        state="normal" if self.out_dir else "disabled")
                    self.lang_combo.configure(state="readonly")
                    self.progress.configure(value=0)
                    self._sync_status()
                    self._log(self.tr("log_all_done"))
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def _log(self, text):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", text + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")


def main():
    _dpi_aware()
    if "--selftest" in sys.argv:
        import tempfile
        app = App()
        print("SELFTEST_DROP_BACKEND", app.drop_backend)
        d = tempfile.mkdtemp()
        sup = os.path.join(d, "drop_test.sup")
        open(sup, "w").close()
        if os.name == "nt" and app.drop_backend == "WM_DROPFILES":
            # synthesize a real HDROP (DROPFILES + wide path list) and send
            # an actual WM_DROPFILES message through the window proc
            import ctypes as _ct

            class _DROPFILES(_ct.Structure):
                _fields_ = [("pFiles", _ct.c_uint32),
                            ("pt", _wt.POINT), ("fNC", _ct.c_int32),
                            ("fWide", _ct.c_int32)]

            s = _ct.sizeof(_DROPFILES)
            lst = sup + "\0\0"
            total = s + len(lst) * 2
            kernel32 = _ct.windll.kernel32
            kernel32.GlobalAlloc.argtypes = (_ct.c_uint, _ct.c_size_t)
            kernel32.GlobalAlloc.restype = ctypes.c_void_p
            kernel32.GlobalLock.argtypes = (ctypes.c_void_p,)
            kernel32.GlobalLock.restype = ctypes.c_void_p
            kernel32.GlobalUnlock.argtypes = (ctypes.c_void_p,)
            g = kernel32.GlobalAlloc(0x0042, total)  # MOVEABLE|ZEROINIT
            ptr = kernel32.GlobalLock(g)
            buf = (_ct.c_char * total).from_address(ptr)
            df = _DROPFILES(pFiles=s, fWide=1)
            buf[:s] = bytes(df)
            buf[s:s + len(lst) * 2] = lst.encode("utf-16-le")
            kernel32.GlobalUnlock(g)
            _user32.SendMessageW(app.winfo_id(), _WM_DROPFILES, g, 0)
        elif TkinterDnD:
            class _E:
                data = "{" + sup.replace("\\", "/") + "}"
                action = "copy"
            app._on_drop(_E())
        app._poll_queue()
        print("SELFTEST_DROP_COUNT", app.listbox.size())
        d2 = tempfile.mkdtemp()
        app.out_dir = d2
        p = str(app._resolve_out(r"D:\videos\S01E01 - test _track3_[chi].sup"))
        print("SELFTEST_OUTDIR_OK",
              os.path.dirname(p) == d2
              and os.path.basename(p) == "S01E01 - test .srt")
        app.after(1200, app.destroy)
        app.mainloop()
        print("SELFTEST_OK")
        return
    App().mainloop()


if __name__ == "__main__":
    main()
