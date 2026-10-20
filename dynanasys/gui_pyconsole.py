# -*- coding: utf-8 -*-
"""通用计算页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 19 个方法（264 行）+ 12 个控件 + 2 个类级常量。
**代码逐行原样搬迁**。

本页是**历史坑最多**的一页（都在搬迁时踩过，手册 §3 已记）：

1. **菜单项必须 lambda 延迟绑定** ——
   `_build_menubar` 在 `_build_layout` **之前**执行，那时 `app.pyc`
   还不存在。而 `command=` 存的是**绑定方法对象**（求值即取属性），
   写 `command=self.pyc.file_new` 会在**建菜单那一刻**就 AttributeError。
2. **`@staticmethod` 必须成对保留** ——
   `_py_tip(widget, text)` / `_py_default_snippet()` 原本是静态方法
   （签名**无 self**）。剥掉装饰器会让它们多一个 self 位置参数。
3. **类级常量会跟着走** ——
   `PY_CODE_FONT` / `PY_OUT_FONT` 原本是 `run_gui` 的类级常量，
   定义在 `_build_pyconsole_tab` **前面**两行。漏搬直接 AttributeError。
4. **`run_gui` 顶层函数要惰性 import** ——
   `_example_dir` 在文件对话框里用，模块级 import 会形成
   `gui_pyconsole → run_gui → gui_pyconsole` 循环依赖。

本页**不用** `_grid_row`（12 个控件全部直接创建）。
"""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from dynanasys import pyconsole as _pc
from dynanasys.gui_panel import Panel


class PyConsolePanel(Panel):
    # 通用计算

    tag = "pyc"
    prefix = "py_"

    # 代码区/输出区等宽字体(原为 run_gui 的类级常量, 随本页一起搬来)
    PY_CODE_FONT = ("Consolas", 10)
    PY_OUT_FONT = ("Consolas", 10)

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    def build(self, nb):
        """构建「通用计算」页签: 左侧代码编辑区 + 右侧两列功能按钮。

        布局刻意做成"代码占主、按钮占辅": 代码区权重 3、按钮区权重 1。
        按钮与 pyconsole.button_defs() 一一对应, 点击即把该功能的模板
        插入光标处(Shift+点击 直接运行)。
        """
        from dynanasys import pyconsole as _pc

        f = ttk.Frame(nb, padding=6)
        nb.add(f, text="通用计算")
        self.pyconsole_tab = f
        self._py_session = None      # 懒建: 首次运行脚本时才建, 避免拖慢启动
        self._py_file_path = None

        ttk.Label(
            f,
            text="Python 通用计算窗口：支持标准库与已装的科学计算库"
                 "（numpy / scipy / sympy / matplotlib 等）。"
                 "运行产生的图不另开窗口，会并入右侧「分析结果 (点击查看)」列表。"
                 "  快捷键：Ctrl+Enter 运行选中行，Ctrl+Shift+Enter 运行全部。",
            foreground="#555", justify=tk.LEFT, wraplength=900
        ).pack(anchor=tk.W, pady=(0, 6))

        split = ttk.PanedWindow(f, orient=tk.HORIZONTAL)
        split.pack(fill=tk.BOTH, expand=True)

        # ---------------- 左：代码编辑 ----------------
        left = ttk.Frame(split, padding=(0, 0, 6, 0))
        split.add(left, weight=3)

        bar = ttk.Frame(left)
        bar.pack(fill=tk.X, pady=(0, 4))
        self.py_run_btn = ttk.Button(bar, text="▶ 运行全部 (Ctrl+Shift+Enter)",
                                     width=26, command=self.run_all)
        self.py_run_btn.pack(side=tk.LEFT)
        ttk.Button(bar, text="运行选中行", width=12,
                   command=self.run_selection).pack(side=tk.LEFT, padx=(4, 0))
        self.py_stop_btn = ttk.Button(bar, text="■ 中止", width=8,
                                      state=tk.DISABLED, command=self.py_stop)
        self.py_stop_btn.pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(bar, text="清空输出", width=9,
                   command=self.clear_output).pack(side=tk.LEFT, padx=(12, 0))
        ttk.Button(bar, text="重置会话", width=9,
                   command=self.reset_session).pack(side=tk.LEFT, padx=(4, 0))
        self.py_file_lbl = ttk.Label(bar, text="(未保存的脚本)",
                                     foreground="#1565c0")
        self.py_file_lbl.pack(side=tk.RIGHT)

        code_wrap = ttk.Frame(left)
        code_wrap.pack(fill=tk.BOTH, expand=True)
        csb = ttk.Scrollbar(code_wrap, orient=tk.VERTICAL)
        self.py_code = tk.Text(code_wrap, height=22, font=self.PY_CODE_FONT,
                               wrap=tk.NONE, undo=True, yscrollcommand=csb.set,
                               insertbackground="#000000")
        csb.configure(command=self.py_code.yview)
        self.py_code.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        csb.pack(side=tk.RIGHT, fill=tk.Y)
        self.py_code.bind("<Control-Return>", lambda e: self.run_selection())
        self.py_code.bind("<Control-Shift-Return>", lambda e: self.run_all())
        self.py_code.edit_modified(False)
        self.py_code.bind("<<Modified>>", self._py_on_modified)

        ttk.Label(left, text="输出 (stdout / stderr / 异常):").pack(
            anchor=tk.W, pady=(6, 2))
        out_wrap = ttk.Frame(left)
        out_wrap.pack(fill=tk.BOTH, expand=False)
        osb = ttk.Scrollbar(out_wrap, orient=tk.VERTICAL)
        self.py_out = tk.Text(out_wrap, height=10, font=self.PY_OUT_FONT,
                              wrap=tk.NONE, state=tk.DISABLED,
                              yscrollcommand=osb.set)
        osb.configure(command=self.py_out.yview)
        self.py_out.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        osb.pack(side=tk.RIGHT, fill=tk.Y)

        # ---------------- 右：功能按钮（两列） ----------------
        right = ttk.Frame(split, padding=(6, 0, 0, 0))
        split.add(right, weight=1)
        ttk.Label(right, text="功能按钮",
                  foreground="#555").pack(anchor=tk.W)
        ttk.Label(right, text="单击插入模板 / Shift+单击 直接运行",
                  foreground="#888").pack(anchor=tk.W, pady=(0, 4))

        btn_wrap = ttk.Frame(right)
        btn_wrap.pack(fill=tk.BOTH, expand=True)
        cols = 2
        for c in range(cols):
            btn_wrap.columnconfigure(c, weight=1, uniform="pybtn")

        # 按钮可用性探测放到「首次切入本页」时再做, 避免把 17 次 import
        # 探测算进主界面启动耗时。
        self._py_btn_state = None
        self._py_btn_probing = False
        self.py_btn_lbl = ttk.Label(btn_wrap, text=f"共 {len(_pc.button_defs())} 项",
                                    foreground="#2e7d32")
        self.py_btn_lbl.grid(row=0, column=0, columnspan=cols,
                             sticky=tk.W, pady=(0, 4))

        self.py_buttons = {}
        for i, (name, _mod, _tpl, tip) in enumerate(_pc.button_defs()):
            r = 1 + i // cols
            c = i % cols
            # 先一律按"可用"外观建出来, 探测完再统一刷新配色
            b = tk.Button(
                btn_wrap, text=name, relief=tk.RAISED, bd=1,
                font=("Consolas", 9, "bold"),
                bg="#cfe3f7", fg="#0d3b66",
                activebackground="#b5d4ee",
                command=lambda n=name, ins=False: self.insert_template(n, ins),
                width=15)
            b.grid(row=r, column=c, sticky=tk.EW, padx=(0, 3), pady=1)
            self._py_tip(b, tip)
            b.bind("<Shift-Button-1>",
                   lambda e, n=name: self.insert_template(n, True))
            self.py_buttons[name] = b

        # 用户切到本页时才探测(空闲期做, 不阻塞启动)
        nb.bind("<<NotebookTabChanged>>", self._py_on_tab_shown, add="+")

        self.py_code.insert("1.0", self._py_default_snippet())
        self.py_code.edit_modified(False)

    @staticmethod
    def _py_tip(widget, text):
        """极简 tooltip: 悬停 1 秒后弹出, 移开即消失（不引第三方 tooltip 库）。"""
        tip_win = {"w": None, "after": None}

        def show(_e=None):
            hide()
            def _show():
                try:
                    x = widget.winfo_rootx() + 12
                    y = widget.winfo_rooty() + widget.winfo_height() + 2
                    win = tk.Toplevel(widget)
                    win.wm_overrideredirect(True)
                    win.wm_geometry(f"+{x}+{y}")
                    tk.Label(win, text=text, justify=tk.LEFT, wraplength=260,
                             background="#ffffe0", relief=tk.SOLID, bd=1,
                             font=("Microsoft YaHei", 9),
                             padx=6, pady=3).pack()
                    tip_win["w"] = win
                except Exception:
                    pass
            tip_win["after"] = widget.after(900, _show)

        def hide(_e=None):
            if tip_win["after"]:
                try:
                    widget.after_cancel(tip_win["after"])
                except Exception:
                    pass
                tip_win["after"] = None
            if tip_win["w"]:
                try:
                    tip_win["w"].destroy()
                except Exception:
                    pass
                tip_win["w"] = None

        widget.bind("<Enter>", show, add="+")
        widget.bind("<Leave>", hide, add="+")

    def _py_on_tab_shown(self, _event=None):
        """切到「通用计算」页时才探测按钮可用性(只做一次)。

        ⚠ 后台线程**绝不能**直接调 self.after()/任何 Tk 方法 —— Tk 不是线程
        安全的, Windows 上会在主线程处理 Tcl 事件时直接闪退。故这里与本项目
        其余计算一致: 线程只往 msgq 投递, 由主线程 _poll 统一消费。
        """
        if getattr(self, "_py_btn_state", None) is not None:
            return
        if getattr(self, "_py_btn_probing", False):
            return                      # 防重入: 探测期间再切页不再起新线程
        try:
            if self.app.nb.select() != str(self.pyconsole_tab):
                return
        except Exception:
            return
        from dynanasys import pyconsole as _pc

        self._py_btn_probing = True

        def work():
            try:
                state = _pc.button_state()
            except Exception:
                state = {}
            self.msgq.put(("pybtnstate", state))

        threading.Thread(target=work, daemon=True).start()

    def _py_dispatch(self, code):
        """后台线程执行代码, 结果回主线程显示。"""
        if not self.app._require_idle():
            return
        from dynanasys import pyconsole as _pc
        session = self._py_ensure_session()

        def work():
            try:
                res = _pc.run_code(session, code)
            except Exception:
                import traceback
                res = {"stdout": "", "stderr": "", "ok": False,
                       "error": traceback.format_exc(limit=6),
                       "figs": [], "interrupted": False, "vars": 0}
            self.msgq.put(("pyconsole", res))

        self.app._set_running(True)
        self.py_run_btn.configure(state=tk.DISABLED)
        self.py_stop_btn.configure(state=tk.NORMAL)
        self._py_write("▶ 运行中 …\n")
        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    @staticmethod
    def _py_default_snippet():
        return (
            "# ===== 通用计算 · DynAnaSys =====\n"
            "# 支持全部 Python 功能；下列名字已预置, 可直接用:\n"
            "#   np / numpy  数值计算        sp / sympy  符号计算\n"
            "#   plt         绘图            integrate / linalg / optimize / signal\n"
            "#   pi  e  inf  nan            console    (console.stopped 可用于中断)\n"
            "#\n"
            "# 画出的图会自动出现在右侧「分析结果 (点击查看)」列表中。\n"
            "\n"
            "import numpy as np\n"
            "import matplotlib.pyplot as plt\n"
            "\n"
            "x = np.linspace(0, 4*np.pi, 400)\n"
            "plt.plot(x, np.sin(x), label='sin x')\n"
            "plt.plot(x, np.cos(x), label='cos x')\n"
            "plt.xlabel('x'); plt.ylabel('y'); plt.legend(); plt.grid(True)\n"
            "plt.suptitle('示例曲线')\n"
            "plt.show()\n"
            "print('hello, 通用计算')\n")

    def _py_ensure_session(self):
        """懒建计算会话(首次真正使用时)。启动阶段不建, 免得预载科学库。"""
        if getattr(self, "_py_session", None) is None:
            from dynanasys import pyconsole as _pc
            self._py_session = _pc.PySession()
        return self._py_session

    def _py_write(self, text):
        self.py_out.configure(state=tk.NORMAL)
        self.py_out.insert(tk.END, text)
        self.py_out.see(tk.END)
        self.py_out.configure(state=tk.DISABLED)

    def insert_template(self, name, run_now=False):
        """把某按钮对应的模板插入光标处; run_now=True 时插入后立即运行。"""
        from dynanasys import pyconsole as _pc
        tpl = next((t for n, _m, t, _ti in _pc.button_defs() if n == name), None)
        if tpl is None:
            return
        self.py_code.insert(tk.INSERT, tpl.strip("\n") + "\n\n")
        self.py_code.edit_modified(True)
        self.py_code.see(tk.INSERT)
        if run_now:
            self.run_all()

    def file_new(self):
        if not self.app._require_idle():
            return
        self.py_code.delete("1.0", tk.END)
        self.py_code.insert("1.0", self._py_default_snippet())
        self.py_code.edit_reset()
        self.py_code.edit_modified(False)
        self._py_file_path = None
        self.py_file_lbl.configure(text="(未保存的脚本)")
        self.clear_output()
        self._py_write("已新建脚本\n")

    def file_open(self):
        # _example_dir 是 run_gui 的顶层函数, 惰性 import 避免循环依赖
        from run_gui import _example_dir
        if not self.app._require_idle():
            return
        path = filedialog.askopenfilename(
            title="打开 Python 脚本",
            initialdir=_example_dir(),
            filetypes=[("Python 脚本", "*.py"),
                       ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
        except Exception as exc:
            messagebox.showerror("打开失败", f"无法读取文件:\n{exc}")
            return
        self.py_code.delete("1.0", tk.END)
        self.py_code.insert("1.0", text)
        self.py_code.edit_reset()
        self.py_code.edit_modified(False)
        self._py_file_path = path
        self.py_file_lbl.configure(text=os.path.basename(path))
        self.app._log(f"[通用计算] 已打开: {path}")

    def file_save(self):
        if not self.app._require_idle():
            return
        if not self._py_file_path:
            self.file_save_as()
            return
        try:
            with open(self._py_file_path, "w", encoding="utf-8",
                      newline="\n") as fh:
                fh.write(self.py_code.get("1.0", tk.END))
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc))
            return
        self.py_code.edit_modified(False)
        self.py_file_lbl.configure(text=os.path.basename(self._py_file_path))
        self.app._log(f"[通用计算] 已保存: {self._py_file_path}")

    def file_save_as(self):
        # _example_dir 是 run_gui 的顶层函数, 惰性 import 避免循环依赖
        from run_gui import _example_dir
        if not self.app._require_idle():
            return
        path = filedialog.asksaveasfilename(
            title="另存为 Python 脚本",
            initialdir=_example_dir(),
            initialfile="script.py",
            defaultextension=".py",
            filetypes=[("Python 脚本", "*.py"),
                       ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(self.py_code.get("1.0", tk.END))
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc))
            return
        self.py_code.edit_modified(False)
        self._py_file_path = path
        self.py_file_lbl.configure(text=os.path.basename(path))
        self.app._log(f"[通用计算] 已保存: {path}")

    def run_all(self, _event=None):
        code = self.py_code.get("1.0", tk.END)
        if not code.strip():
            self._py_write("（脚本为空）")
            return
        self._py_dispatch(code)

    def run_selection(self, _event=None):
        """运行当前选中行; 若无选中, 则运行光标所在那一行(自动带缩进)。"""
        try:
            sel = self.py_code.get(tk.SEL_FIRST, tk.SEL_LAST)
        except Exception:
            sel = ""
        if not sel.strip():
            idx = self.py_code.index(tk.INSERT)
            line = int(idx.split(".")[0])
            start = f"{line}.0"
            end = f"{line}.end"
            sel = self.py_code.get(start, end)
            indent = self.py_code.get(start, f"{line}.0")
            sel = indent + sel.lstrip()
        self._py_dispatch(sel)

    def _py_apply_btn_state(self, state):
        """把探测结果刷到按钮配色与说明上(主线程执行)。"""
        self._py_btn_state = state
        avail = sum(1 for v in state.values() if v[0])
        try:
            self.py_btn_lbl.configure(text=f"共 {len(state)} 项 · 本机可用 {avail} 项")
        except Exception:
            pass
        for name, b in (getattr(self, "py_buttons", {}) or {}).items():
            ok, _tip = state.get(name, (True, ""))
            try:
                b.configure(bg="#cfe3f7" if ok else "#e8e8e8",
                            fg="#0d3b66" if ok else "#8a8a8a")
            except Exception:
                pass

    def clear_output(self):
        self.py_out.configure(state=tk.NORMAL)
        self.py_out.delete("1.0", tk.END)
        self.py_out.configure(state=tk.DISABLED)

    def reset_session(self):
        self._py_ensure_session().reset()
        self._py_write("会话已重置（命名空间回到初始预置库）\n")

    def _py_on_modified(self, _event=None):
        """内容改动 -> 文件标题标 *; 同时把 Ctrl+S 导向脚本保存。"""
        if not self.py_code.edit_modified():
            return
        if self._py_file_path:
            base = os.path.basename(self._py_file_path)
            self.py_file_lbl.configure(text=("● " if self._py_file_path else "") + base)
        else:
            self.py_file_lbl.configure(text="(未保存的脚本) *")

    def py_stop(self):
        s = getattr(self, "_py_session", None)
        if s is not None:
            s.request_stop()
        self._py_write("（已请求中止；请在脚本循环里检查 console.stopped）\n")
