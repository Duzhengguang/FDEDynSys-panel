# -*- coding: utf-8 -*-
"""把「系统定义」页搬进 SystemPanel（dynsys60 · 2.0 分数阶）。

迁移 `_build_system_tab` 135 行 + 16 个控件。
本页不用 `_grid_row`，但控件被多个页面读取 —— 引用一律改走 self.app.sys.*。

⚠️ 与 dynsys50 版的三处差异（见 verify_sys60_panel.py 的说明）：
  · 有 alpha_var（分数阶阶次）
  · plot_t0/plot_t1/ts_ypad **仍在本页**（1.0 已归位，本版未做）
    → 这三个变量的 PAGE_VARS 归属与 1.0 不同
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys2.0重构/dynsys60")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_system.py"
MARK = "    # @@BODY@@"

MOVED = ("_build_system_tab",)
RENAME = {"_build_system_tab": "build"}
PAGE_VARS = (
    # 本页创建的 16 个控件
    "eq_text", "ic_text", "sys_info", "note_text", "eq_info",
    "param_frame", "t_end_var", "npts_var", "dpi_var",
    "fig_w_var", "fig_h_var", "alpha_var", "var_var",
    "plot_t0_var", "plot_t1_var", "ts_ypad_var",
    "_plot_t1_manual", "_t1_syncing",
)
CALL_PREFIX = "self._build_system_tab(nb)"
NEW_CALL = "self.sys = SystemPanel(self, nb)"
# 本页内引用的 App 方法（全局动作, 多页共用）
APP_DEPS = ("on_parse", "on_identify")
# 惰性 import 的 App 顶层函数（模块级 import 会成环）
LAZY = ("_example_dir",)

# import 插入锚点: 60 有这一行面板/引擎 import, 插在它之后
IMP_ANCHOR = "from dynanasys.engine import CancelToken"


def main() -> int:
    src = GUI.read_text(encoding="utf-8")
    lines = src.split("\n")

    tree = ast.parse(src)
    cls = next(n for n in tree.body
               if isinstance(n, ast.ClassDef) and n.name == "App")
    funcs = {f.name: f for f in cls.body if isinstance(f, ast.FunctionDef)}
    missing = [m for m in MOVED if m not in funcs]
    if missing:
        print(f"X 未找到方法: {missing}")
        return 1

    # ---- ① 提取方法体并改名 ----
    f = funcs["_build_system_tab"]
    txt = "\n".join(lines[f.lineno - 1:f.end_lineno])
    txt = re.sub(r"^([ \t]*)def _build_system_tab\(self, nb\):",
                 r"\g<1>def build(self, nb):", txt, count=1, flags=re.M)
    # 回调指向 App 的全局动作
    n_dep = 0
    for d in APP_DEPS:
        txt, k = re.subn(rf"\bself\.{re.escape(d)}\b", f"self.app.{d}", txt)
        n_dep += k
    # 惰性 import: 提到方法体开头(不能插在关键字参数中间)
    for fn in LAZY:
        txt = re.sub(rf"\b{re.escape(fn)}\(\)", f"__LAZY_{fn}()", txt)
        txt = (f'        # {fn} 是 run_gui 的顶层函数, 惰性 import 避免循环依赖\n'
               f"        from run_gui import {fn}\n" + txt)
    # 还原成真实调用
    for fn in LAZY:
        txt = txt.replace(f"__LAZY_{fn}()", f"{fn}()")

    skel = OUT.read_text(encoding="utf-8")
    if MARK not in skel:
        print("X 骨架缺占位符")
        return 1
    OUT.write_text(skel.replace(MARK, txt.rstrip()), encoding="utf-8")
    print(f"gui_system.py: {len(OUT.read_text(encoding='utf-8').splitlines())} 行"
          f"（App 依赖改写 {n_dep} 处）")

    # ---- ② 调用点（按行号, 保留行尾注释）----
    ci = [i for i, ln in enumerate(lines)
          if ln.strip().startswith(CALL_PREFIX)]
    if len(ci) != 1:
        print(f"X 调用点定位失败 ({len(ci)} 处)")
        return 1
    nl = list(lines)
    _old = nl[ci[0]]
    _cmt = _old[_old.index("#"):] if "#" in _old else ""
    _ind = len(_old) - len(_old.lstrip())
    nl[ci[0]] = " " * _ind + NEW_CALL + ("   " + _cmt if _cmt else "")
    print(f"调用点 L{ci[0] + 1} -> SystemPanel")

    # ---- ③ AST 删除方法（连带装饰器与紧邻注释）----
    tree2 = ast.parse("\n".join(nl))
    cls2 = next(n for n in tree2.body
                if isinstance(n, ast.ClassDef) and n.name == "App")
    kill = set()
    for g in cls2.body:
        if isinstance(g, ast.FunctionDef) and g.name in MOVED:
            s0 = g.lineno - 1
            # ⚠️ ast 的 lineno 指向 def 行, 装饰器/@staticmethod 在它**上面**
            while s0 - 1 >= 0 and nl[s0 - 1].lstrip().startswith("@"):
                s0 -= 1
            # ⚠️ 只并入**紧邻**的连续注释, 遇其他内容立即停
            while s0 - 1 >= 0 and nl[s0 - 1].lstrip().startswith("#"):
                s0 -= 1
            kill.update(range(s0, g.end_lineno))
    print(f"删除区间 {len(kill)} 行")

    # ---- ④ 群外引用改写（排除被删行段）----
    pat = re.compile(r"\bself\.(" + "|".join(PAGE_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        nl[i], k = pat.subn(r"self.sys.\1", ln)
        n_ref += k
    print(f"群外引用改写 {n_ref} 处")

    out = "\n".join(ln for i, ln in enumerate(nl) if i not in kill)

    # ---- ⑤ import 插入 ----
    olines = out.split("\n")
    imp = [i for i, ln in enumerate(olines) if ln.startswith(IMP_ANCHOR)]
    if len(imp) != 1:
        print(f"X import 锚点失败 ({len(imp)} 处): {IMP_ANCHOR}")
        return 1
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_system import SystemPanel"
                  "           # 系统定义页")
    out = "\n".join(olines)

    GUI.write_text(out, encoding="utf-8")
    print(f"run_gui.py: {len(lines)} -> {len(out.split(chr(10)))} 行")

    for fn in (GUI, OUT):
        r = subprocess.run([sys.executable, "-m", "py_compile", str(fn)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(f"X py_compile 失败 {fn.name}:\n" + (r.stderr or "")[-1500:])
            return 1
    print("py_compile OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
