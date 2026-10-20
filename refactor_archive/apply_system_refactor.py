# -*- coding: utf-8 -*-
"""把「系统定义」页搬进 SystemPanel（最干净的一页）。

迁移 `_build_system_tab` 91 行 + 12 个控件。
该页不用 `_grid_row`，但控件被多个页面读取 —— 引用一律改走 self.app.sys.*。
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys1.0重构/dynsys50")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_system.py"
MARK = "    # @@BODY@@"

MOVED = ("_build_system_tab",)
RENAME = {"_build_system_tab": "build"}
PAGE_VARS = ("dpi_var", "eq_info", "eq_text", "fig_h_var", "fig_w_var",
             "ic_text", "note_text", "npts_var", "param_frame",
             "sys_info", "t_end_var", "var_var")
CALL_PREFIX = "self._build_system_tab(nb)"
NEW_CALL = "self.sys = SystemPanel(self, nb)"
# 本页内引用的 App 方法/属性
APP_DEPS = ("_example_dir", "on_pick_outdir", "_log")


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

    f = funcs["_build_system_tab"]
    txt = "\n".join(lines[f.lineno - 1:f.end_lineno])
    txt = re.sub(r"^([ \t]*)def _build_system_tab\(self, nb\):",
                 r"\g<1>def build(self, nb):", txt, count=1, flags=re.M)
    for d in APP_DEPS:
        txt = re.sub(rf"\bself\.{re.escape(d)}\b", f"self.app.{d}", txt)

    skel = OUT.read_text(encoding="utf-8")
    if MARK not in skel:
        print("X 骨架缺占位符")
        return 1
    OUT.write_text(skel.replace(MARK, txt.rstrip()), encoding="utf-8")
    print(f"gui_system.py: "
          f"{len(OUT.read_text(encoding='utf-8').splitlines())} 行")

    # ---- 调用点 + 删除 + 引用改写 ----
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

    tree2 = ast.parse("\n".join(nl))
    cls2 = next(n for n in tree2.body
                if isinstance(n, ast.ClassDef) and n.name == "App")
    kill = set()
    for g in cls2.body:
        if isinstance(g, ast.FunctionDef) and g.name in MOVED:
            kill.update(range(g.lineno - 1, g.end_lineno))
            j = g.lineno - 2
            while j >= 0 and lines[j].lstrip().startswith("#"):
                kill.add(j)
                j -= 1
    for _ in range(2):
        if max(kill) + 1 < len(lines) and not lines[max(kill) + 1].strip():
            kill.add(max(kill) + 1)
    print(f"删除区间 {len(kill)} 行")

    pat = re.compile(r"\bself\.(" + "|".join(PAGE_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        nl[i], k = pat.subn(r"self.sys.\1", ln)
        n_ref += k
    print(f"群外引用改写 {n_ref} 处")

    out = "\n".join(ln for i, ln in enumerate(nl) if i not in kill)

    imp = [i for i, ln in enumerate(out.split("\n"))
           if ln.startswith("from dynanasys.gui_complexity import ComplexityPanel")]
    if len(imp) != 1:
        print("X import 锚点失败")
        return 1
    olines = out.split("\n")
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_system import SystemPanel"
                  "         # 系统定义页")
    out = "\n".join(olines)

    GUI.write_text(out, encoding="utf-8")
    print(f"run_gui.py: {len(lines)} -> {len(out.split(chr(10)))} 行")

    for fn in (GUI, OUT):
        r = subprocess.run([sys.executable, "-m", "py_compile", str(fn)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(f"X py_compile 失败 {fn.name}:\n"
                  + (r.stderr or "")[-1500:])
            return 1
    print("py_compile OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())