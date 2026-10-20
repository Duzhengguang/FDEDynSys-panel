# -*- coding: utf-8 -*-
"""把同宿/异宿轨检测页搬进 HomoPanel（4 个方法, 109 行）。

迁移范围:
  _build_homoclinic_tab  51 行  建控件 -> build
  on_homoclinic_run      31 行  入口   -> run
  _run_homoclinic        22 行  worker -> _run（保持 msgq 不变）
  _set_hc_result          5 行  结果区 -> set_result

外部依赖（走 self.app.）:
  _require_idle / _set_running / _log / worker / msgq / on_parse / _get_ic_list

⚠️ 顺序（ocont 翻车三次换来的）:
  1) 先按行号替换调用点
  2) 再按 AST 删除方法
  3) 最后插 import
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys1.0重构/dynsys50")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_homo.py"

# 调用点**行尾带注释**, 故按"以调用开头"匹配, 并保留原注释
CALL_PREFIX = "self._build_homoclinic_tab(nb)"
NEW_CALL = "self.homo = HomoPanel(self, nb)"

# 方法名 -> 面板内新名（None 表示不改）
RENAME = {
    "_build_homoclinic_tab": "build",
    "on_homoclinic_run": "run",
    "_run_homoclinic": "_run",
    "_set_hc_result": "set_result",
}
ORDER = ("_build_homoclinic_tab", "_set_hc_result",
         "on_homoclinic_run", "_run_homoclinic")

# 留在 App 的依赖 -> self.app.
APP_DEPS = ("_require_idle", "_set_running", "_log", "on_parse",
            "_get_ic_list")

DOC = '''"""同宿 / 异宿轨检测页面板（B7）

从 `run_gui.py` 搬出 4 个方法(109 行)。**代码逐行原样搬迁**, 只改缩进与
外部依赖的访问路径。

外部依赖（均留在 App, 经 self.app. 访问）:
  _require_idle / _set_running / _log / worker / msgq / on_parse / _get_ic_list
凡是 self.app. 开头处就是本页与全局的接缝。

控件一律带 `hc_` 前缀 —— 2026-10-19 那次 `on_cont_run` 重名导致面板被
静默覆盖的教训。
"""'''

HEADER = '''# -*- coding: utf-8 -*-
{DOC}
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from dynanasys.gui_panel import Panel


class HomoPanel(Panel):
    """同宿 / 异宿轨检测页（B7 同宿 / 异宿轨）。"""

    tag = "homoclinic"
    prefix = "hc_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

{BODY}
'''


def main() -> int:
    src = GUI.read_text(encoding="utf-8")
    if "HomoPanel" in src:
        print("已处于重构态, 跳过")
        return 0

    tree = ast.parse(src)
    cls = next(n for n in tree.body
               if isinstance(n, ast.ClassDef) and n.name == "App")
    funcs = {f.name: f for f in cls.body if isinstance(f, ast.FunctionDef)}
    missing = [m for m in ORDER if m not in funcs]
    if missing:
        print(f"X 未找到方法: {missing}")
        return 1

    lines = src.split("\n")

    # ---- ① 先按行号替换调用点 ----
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

    # ---- ② 收集方法体 ----
    def body_of(name: str) -> str:
        f = funcs[name]
        # ast 的 lineno 指向 def 行, 故切片从 lineno-1 起
        txt = "\n".join(lines[f.lineno - 1:f.end_lineno])
        new = RENAME[name]
        txt = re.sub(rf"^[ \t]*def {re.escape(name)}\(self(, nb)?\):",
                     f"    def {new}(self\\1):", txt, count=1, flags=re.M)
        for d in APP_DEPS:
            txt = re.sub(rf"\bself\.{re.escape(d)}\b", f"self.app.{d}", txt)
        # self.worker / self.msgq -> self.app.worker / self.put
        txt = re.sub(r"\bself\.msgq\.put\(", "self.put(", txt)
        txt = re.sub(r"\bself\.worker\b", "self.app.worker", txt)
        return txt.rstrip()

    parts = [body_of(m) for m in ORDER]
    body = "\n\n".join(p for p in parts if p.strip())
    OUT.write_text(HEADER.replace("{DOC}", DOC).replace("{BODY}", body),
                   encoding="utf-8")
    print(f"gui_homo.py: {len(OUT.read_text(encoding='utf-8').splitlines())} 行")

    # ---- ③ 删除 4 个方法（用替换后的 pre 重新解析） ----
    tree2 = ast.parse("\n".join(pre))
    cls2 = next(n for n in tree2.body
                if isinstance(n, ast.ClassDef) and n.name == "App")
    drop = set()
    for f in cls2.body:
        if isinstance(f, ast.FunctionDef) and f.name in ORDER:
            s, e = f.lineno - 1, f.end_lineno
            while s - 1 >= 0 and pre[s - 1].lstrip().startswith("#"):
                s -= 1
            drop.update(range(s, e))
    src2 = "\n".join(ln for i, ln in enumerate(pre) if i not in drop)

    # ---- ④ import ----
    imp = [i for i, ln in enumerate(src2.split("\n"))
           if ln.startswith("from dynanasys.gui_ocont import OcontPanel")]
    if len(imp) != 1:
        imp = [i for i, ln in enumerate(src2.split("\n"))
               if ln.startswith("from dynanasys.gui_style import StylePanel")]
    if len(imp) != 1:
        print("X import 锚点失败")
        return 1
    olines = src2.split("\n")
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_homo import HomoPanel"
                  "           # 同宿 / 异宿轨检测页")
    src2 = "\n".join(olines)

    # ---- ⑤ _poll 的 homoclinic 分支改转发（精确文本, 不用正则） ----
    OLD_BRANCH = (
        '                elif kind == "homoclinic":\n'
        '                    _, figs, txt = msg\n'
        '                    self._set_hc_result(txt)\n'
        '                    self._set_running(False)\n'
        '                    self.hc_run_btn.configure(state=tk.NORMAL)\n'
        '                    self._log("[同宿/异宿轨检测] " + (txt.splitlines()[0]\n'
        '                                                     if txt else ""))')
    NEW_BRANCH = (
        '                elif kind == "homoclinic":\n'
        '                    # 面板自行更新结果区与按钮; 进度/日志是全局的, 这里代劳\n'
        '                    _, _figs, _txt = msg\n'
        '                    self.homo.on_result(_txt)\n'
        '                    self._set_running(False)\n'
        '                    self._log("[同宿/异宿轨检测] " + (_txt.splitlines()[0]\n'
        '                                                     if _txt else ""))')
    if OLD_BRANCH not in src2:
        print("X homoclinic msgq 分支未匹配")
        return 1
    src2 = src2.replace(OLD_BRANCH, NEW_BRANCH, 1)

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