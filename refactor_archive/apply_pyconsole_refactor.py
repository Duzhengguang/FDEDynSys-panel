# -*- coding: utf-8 -*-
"""把「通用计算」页(pyconsole)搬进 PyConsolePanel。

迁移范围：18 个方法 364 行（本批最大的一块）
  _build_pyconsole_tab 120 / _py_on_tab_shown 28 / _py_dispatch 23 /
  py_file_open 23 / py_file_save_as 22 / _py_default_snippet 20 /
  py_file_save 16 / py_run_selection 15 / _py_apply_btn_state 15 /
  py_file_new 11 / py_run_all 6 / _py_ensure_session 6 / _py_write 5 /
  py_clear_output 4 / py_reset_session 3 / _py_on_modified 9 / _py_tip 38

外部接缝（群外→ 本页，需改写为 self.pyc.*）:
  _poll            -> _py_apply_btn_state / _py_write / _py_btn_probing / py_run_btn / py_stop_btn
  _build_menubar   -> py_file_new / _open / _save / _save_as
  _build_layout    -> _build_pyconsole_tab

群内→ 群外（走 self.app.）:
  msgq / worker（Panel 基类的self.put / self.app.worker）
  nb（_py_on_tab_shown 切页签）-> self.app.nb
  _py_btn_probing 由 _poll 写入 -> self.app.pyc._py_btn_probing

⚠️ 顺序（ocont 翻车三次换来的）：
  1) 先按行号替换 _build_layout 的调用点（保留行尾注释）
  2) 再改写群外接缝 self.X -> self.pyc.X（**排除被删方法行段**）
  3) 再按 AST 删除方法
  4) 最后插 import
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys1.0重构/dynsys50")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_pyconsole.py"

MOVED = ("_build_pyconsole_tab", "_py_dispatch", "_py_on_modified",
         "_py_on_tab_shown", "_py_apply_btn_state", "_py_ensure_session",
         "_py_write", "py_insert_template", "py_file_new", "py_file_open",
         "py_file_save", "py_file_save_as", "py_run_all", "py_run_selection",
         "py_clear_output", "py_reset_session", "_py_default_snippet",
         "_py_tip", "py_stop")

# 面板控件（沿用原名：它们被 _poll / _build_menubar 读取）
PAGE_VARS = ("py_code", "py_out", "py_buttons", "py_btn_lbl", "py_file_lbl",
             "py_run_btn", "py_stop_btn", "_py_session", "_py_file_path",
             "_py_btn_state", "_py_btn_probing", "pyconsole_tab")
# 群内方法（群外要改成 self.pyc.<name>）
PAGE_METHODS = tuple(m for m in MOVED if m != "_build_pyconsole_tab")
# _build_menubar 在 _build_layout **之前**执行, 此时 self.pyc 还不存在。
# command= 存的是绑定方法对象(求值即取属性), 故菜单项必须改 lambda 延迟到点击时。
MENU_DEFER = ("py_file_new", "py_file_open", "py_file_save", "py_file_save_as")

CALL_PREFIX = "self._build_pyconsole_tab(nb)"
NEW_CALL = "self.pyc = PyConsolePanel(self, nb)"

# 群内引用群外的属性 -> self.app.
APP_ATTRS = ("nb",)
# 群内引用群外的方法 -> self.app.
APP_METHODS = ("_build_layout",)

DOC = '''"""通用计算页面板（Python 交互计算台）

从 `run_gui.py` 搬出 18 个方法（364 行，本批最大的一块）。**代码逐行原样搬迁**。

外部接缝
--------
群外→ 本页（App 侧已改为 self.pyc.*）:
  _poll          _py_apply_btn_state / _py_write / _py_btn_probing / py_run_btn / py_stop_btn
  _build_menubar py_file_new / py_file_open / py_file_save / py_file_save_as

本页→ 群外:
  self.app.nb        切页签时定位 Notebook
  self.app.worker    后台执行
  self.put(...)      经基类写 msgq

控件沿用原名（py_*/_py_*）—— 它们被 _poll 与 _build_menubar 读取，
改名会波及这两处。
"""'''

HEADER = '''# -*- coding: utf-8 -*-
{DOC}
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from dynanasys import pyconsole as _pc
from dynanasys.gui_panel import Panel


class PyConsolePanel(Panel):
    """通用计算页（Python 交互计算台）。"""

    tag = "pyrun"
    prefix = "py_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

{BODY}
'''


def main() -> int:
    src = GUI.read_text(encoding="utf-8")
    if "PyConsolePanel" in src:
        print("已处于重构态, 跳过")
        return 0

    tree = ast.parse(src)
    cls = next(n for n in tree.body
               if isinstance(n, ast.ClassDef) and n.name == "App")
    funcs = {f.name: f for f in cls.body if isinstance(f, ast.FunctionDef)}
    missing = [m for m in MOVED if m not in funcs]
    if missing:
        print(f"X 未找到方法: {missing}")
        return 1

    lines = src.split("\n")

    # ---- ① 先替换 _build_layout 的调用点（保留行尾注释） ----
    ci = [i for i, ln in enumerate(lines)
          if ln.strip().startswith(CALL_PREFIX)]
    if len(ci) != 1:
        print(f"X 调用点定位失败 ({len(ci)} 处)")
        return 1
    pre = list(lines)
    _old = pre[ci[0]]
    _cmt = _old[_old.index("#"):] if "#" in _old else ""
    _ind = len(_old) - len(_old.lstrip())
    pre[ci[0]] = " " * _ind + NEW_CALL + ("   " + _cmt if _cmt else "")

    # ---- ② 提取方法体 ----
    parts = []
    for name in MOVED:
        f = funcs[name]
        txt = "\n".join(lines[f.lineno - 1:f.end_lineno])
        if name == "_build_pyconsole_tab":
            txt = re.sub(r"^[ \t]*def _build_pyconsole_tab\(self, nb\):",
                         "    def build(self, nb):", txt, count=1, flags=re.M)
        # staticmethod 的 @decorator 要去掉（Panel 不需要）
        txt = re.sub(r"^[ \t]*@staticmethod\n", "", txt, flags=re.M)
        # self.msgq.put( -> self.put(
        txt = re.sub(r"\bself\.msgq\.put\(", "self.put(", txt)
        # self.worker -> self.app.worker
        txt = re.sub(r"\bself\.worker\b", "self.app.worker", txt)
        # self.nb -> self.app.nb（但 self.nb_xxx 不动）
        txt = re.sub(r"\bself\.nb\b(?![_\w])", "self.app.nb", txt)
        parts.append(txt.rstrip())
    body = "\n\n".join(parts)
    OUT.write_text(HEADER.replace("{DOC}", DOC).replace("{BODY}", body),
                   encoding="utf-8")
    print(f"gui_pyconsole.py: "
          f"{len(OUT.read_text(encoding='utf-8').splitlines())} 行")

    # ---- ③ 改写群外接缝 self.X -> self.pyc.X ----
    tree2 = ast.parse("\n".join(pre))
    cls2 = next(n for n in tree2.body
                if isinstance(n, ast.ClassDef) and n.name == "App")
    drop = set()
    for f in cls2.body:
        if isinstance(f, ast.FunctionDef) and f.name in MOVED:
            # ⚠️ ast 的 f.lineno 指向 **def 行**, 但装饰器(@staticmethod)在它**上面** ——
            #   不连带删除会留下孤立的 "@staticmethod", 后面跟注释块再跟
            #   MENU_FONT = ... 就成了语法错误(pyconsole 踩过)。
            s = f.lineno - 1
            while s - 1 >= 0 and pre[s - 1].lstrip().startswith("@"):
                s -= 1
            # 只并入**紧邻**的注释/装饰器, 遇其他内容立即停 ——
            # 否则会把"下一个分节"的注释块当成本方法的前置注释吞掉。
            while s - 1 >= 0 and (pre[s - 1].lstrip().startswith("#")
                                  or pre[s - 1].lstrip().startswith("@")):
                s -= 1
            e = f.end_lineno
            drop.update(range(s, e))

    pat_m = re.compile(r"\bself\.(" + "|".join(PAGE_METHODS) + r")\b")
    pat_v = re.compile(r"\bself\.(" + "|".join(PAGE_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(pre):
        if i in drop:                       # ← 关键: 不动被删方法
            continue
        ln2, k1 = pat_m.subn(r"self.pyc.\1", ln)
        ln2, k2 = pat_v.subn(r"self.pyc.\1", ln2)
        if k1 or k2:
            pre[i] = ln2
            n_ref += k1 + k2
    print(f"群外接缝改写 {n_ref} 处")

    src2 = "\n".join(ln for i, ln in enumerate(pre) if i not in drop)

    # ---- ③b 菜单项改 lambda 延迟绑定 ----
    for _m in MENU_DEFER:
        _old_c = f"command=self.pyc.{_m})"
        _new_c = f'command=lambda _m="{_m}": self.pyc.{_m}())'
        if _old_c in src2:
            src2 = src2.replace(_old_c, _new_c, 1)
            print(f"  菜单项延迟绑定: {_m}")
        else:
            print(f"  X 菜单项未匹配: {_m}")
            return 1

    # ---- ④ import ----
    imp = [i for i, ln in enumerate(src2.split("\n"))
           if ln.startswith("from dynanasys.gui_ext import ExtPanel")]
    if len(imp) != 1:
        print("X import 锚点失败")
        return 1
    olines = src2.split("\n")
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_pyconsole import PyConsolePanel"
                  "       # 通用计算页")
    src2 = "\n".join(olines)

    GUI.write_text(src2, encoding="utf-8")
    print(f"run_gui.py: {len(lines)} -> {len(src2.split(chr(10)))} 行")

    for f in (GUI, OUT):
        r = subprocess.run([sys.executable, "-m", "py_compile", str(f)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(f"X py_compile 失败 {f.name}:\n"
                  + (r.stderr or "")[-1500:])
            return 1
    print("py_compile OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())