# -*- coding: utf-8 -*-
"""把「扩展分析」页搬进 ExtPanel。

迁移范围：`_build_ext_tab`（152 行）
本页 9 个控件全部随之搬到面板；App 侧引用点改为 self.ext.xxx。

⚠️ 与前两页不同：本页控件**被 App 其他方法读取**
  _collect_config(L3598附近) 读 do_power/do_basin/do_boxdim/do_scan2d
  .dses 保存(L5228 附近)     读同样 4 个
故搬迁后必须把这些引用改成 self.ext.xxx, 否则 AttributeError。

⚠️ 顺序（ocont翻车三次换来的）：
  1) 先按行号替换调用点（保留行尾注释）
  2) 再改App 侧引用点 self.X -> self.ext.X（**排除被删方法内**）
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
OUT = ROOT / "dynanasys" / "gui_ext.py"

MOVED = ("_build_ext_tab",)
# 本页创建、搬进面板的控件
PAGE_VARS = ("do_power", "do_basin", "do_boxdim", "do_scan2d",
             "pl_pos_color_var", "pl_neg_color_var",
             "pl_pos_color_cb", "pl_neg_color_cb", "pw_style_cols")
CALL_PREFIX = "self._build_ext_tab(nb)"
NEW_CALL = "self.ext = ExtPanel(self, nb)"
# 留在 App 的依赖
APP_DEPS = ("_grid_row",)

DOC = '''"""扩展分析页面板 —— 功率谱 / 吸引子盆 / 双参数扫描 / 盒计数维

从 `run_gui.py` 搬出`_build_ext_tab`（152 行）。**代码逐行原样搬迁**。

⚠️ 本页控件是**跨面板访问**的：
  `do_power` / `do_basin` / `do_boxdim` / `do_scan2d` 四个开关被
  `App._collect_config` 与 `.dses` 会话保存读取, 故 App 侧一律经
  `self.ext.<name>` 访问, 不可改为局部变量。
  另有 `pl_*_color_var/cb` 被「绘图设置」页的 `_collect_style` 读取。

外部依赖: 仅 `self.app._grid_row()`（全局行号计数器）。
控件沿用原名（do_*/pl_*），因它们是既有对外契约，不改名以免波及跨面板读取。
"""'''

HEADER = '''# -*- coding: utf-8 -*-
{DOC}
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from dynanasys.gui_panel import Panel


class ExtPanel(Panel):
    """扩展分析页。"""

    tag = "ext"
    prefix = "ext_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

{BODY}
'''


def main() -> int:
    src = GUI.read_text(encoding="utf-8")
    if "ExtPanel" in src:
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
    fn = funcs["_build_ext_tab"]

    # ---- ① 先按行号替换调用点（保留行尾注释） ----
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

    # ---- ② 提取方法体（原样，仅 _grid_row 走 self.app.） ----
    body_txt = "\n".join(lines[fn.lineno - 1:fn.end_lineno])
    body_txt = re.sub(r"^[ \t]*def _build_ext_tab\(self, nb\):",
                      "    def build(self, nb):", body_txt, count=1,
                      flags=re.M)
    for d in APP_DEPS:
        body_txt = re.sub(rf"\bself\.{re.escape(d)}\b",
                          f"self.app.{d}", body_txt)
    OUT.write_text(HEADER.replace("{DOC}", DOC).replace("{BODY}", body_txt),
                   encoding="utf-8")
    print(f"gui_ext.py: {len(OUT.read_text(encoding='utf-8').splitlines())} 行")

    # ---- ③ App 侧引用点 self.X -> self.ext.X（**排除被删方法所在行段**） ----
    tree2 = ast.parse("\n".join(pre))
    cls2 = next(n for n in tree2.body
                if isinstance(n, ast.ClassDef) and n.name == "App")
    drop = set()
    for f in cls2.body:
        if isinstance(f, ast.FunctionDef) and f.name in MOVED:
            s, e = f.lineno - 1, f.end_lineno
            while s - 1 >= 0 and pre[s - 1].lstrip().startswith("#"):
                s -= 1
            drop.update(range(s, e))

    pat = re.compile(r"\bself\.(" + "|".join(PAGE_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(pre):
        if i in drop:
            continue
        new_ln, k = pat.subn(r"self.ext.\1", ln)
        if k:
            pre[i] = new_ln
            n_ref += k
    print(f"App 侧引用改写 {n_ref} 处")

    src2 = "\n".join(ln for i, ln in enumerate(pre) if i not in drop)

    # ---- ④ import ----
    imp = [i for i, ln in enumerate(src2.split("\n"))
           if ln.startswith("from dynanasys.gui_homo import HomoPanel")]
    if len(imp) != 1:
        print("X import 锚点失败")
        return 1
    olines = src2.split("\n")
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_ext import ExtPanel"
                  "           # 扩展分析页")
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