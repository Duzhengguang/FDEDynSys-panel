# -*- coding: utf-8 -*-
"""把「扩展分析」页搬进 ExtPanel（dynsys60 · 2.0 分数阶）。

迁移 `_build_ext_tab` 152 行 + 9 个本页直接创建的控件。
20 个 `_grid_row` 生成的控件仍留在 App（`_grid_row` 被 4 页共用）。

样式出口 pl_colors() / set_pl_colors() 已在骨架里写好，
App 侧 `_collect_style` / `_load_style_into_widgets` 已改走它们
（本次任务的前置步骤）。
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys2.0重构/dynsys60")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_ext.py"
MARK = "    # @@BODY@@"

MOVED = ("_build_ext_tab",)
RENAME = {"_build_ext_tab": "build"}
# 本页**直接创建**的控件（随面板走）
OWN_VARS = ("do_power", "do_basin", "do_boxdim", "do_scan2d",
             "pl_neg_color_cb", "pl_neg_color_var",
             "pl_pos_color_cb", "pl_pos_color_var", "pw_style_cols")
# `_grid_row` 生成的控件（仍在 App 上，须经 self.app. 访问）
# 实测存在 26 个（runtime 核实, 别照抄 complexity 的清单）
GRID_VARS = (
    "basin_dt_var", "basin_nx_var", "basin_ny_var", "basin_plane_var",
    "basin_range_var", "basin_ttrans_var",
    "boxdim_nsizes_var", "boxdim_sat_var", "boxdim_vars_var",
    "pw_var_var", "pw_xrange_var", "pw_yrange_var",
    "scan_dir_cb", "scan_dir_var", "scan_dt_var",
    "scan_metric_cb", "scan_metric_var", "scan_n1_var", "scan_n2_var",
    "scan_p1_var", "scan_p2_var", "scan_plane_var", "scan_record_var",
    "scan_ttrans_var", "scan_v1_var", "scan_v2_var",
)
CALL_PREFIX = "self._build_ext_tab(nb)"
NEW_CALL = "self.ext = ExtPanel(self, nb)"
APP_DEPS = ()
APP_ATTRS = ()
STATIC_METHODS = ()
LAZY = ()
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

    # ---- ① 提取 + 改名 ----
    f = funcs["_build_ext_tab"]
    _s = f.lineno - 1
    while _s - 1 >= 0 and lines[_s - 1].lstrip().startswith("@"):
        _s -= 1
    txt = "\n".join(lines[_s:f.end_lineno])
    txt = re.sub(r"^([ \t]*)def _build_ext_tab\(self, nb\):",
                 r"\g<1>def build(self, nb):", txt, count=1, flags=re.M)
    parts = [["_build_ext_tab", "build", txt]]

    # ---- ② 依赖改写 ----
    n_dep = 0
    for row in parts:
        t = row[2]
        t, k = re.subn(r"\bself\._grid_row\b", "self.app._grid_row", t)
        n_dep += k
        for d in APP_DEPS:
            t, k = re.subn(rf"\bself\.{re.escape(d)}\b", f"self.app.{d}", t)
            n_dep += k
        for a in APP_ATTRS:
            t, k = re.subn(rf"\bself\.{re.escape(a)}\b", f"self.app.{a}", t)
            n_dep += k
        for v in GRID_VARS:
            t, k = re.subn(rf"(?<!app\.)\bself\.{re.escape(v)}\b",
                            f"self.app.{v}", t)
            n_dep += k
        row[2] = t
    print(f"依赖改写 {n_dep} 处")

    # ---- ③ 填骨架 ----
    skel = OUT.read_text(encoding="utf-8")
    if MARK not in skel:
        print("X 骨架缺占位符")
        return 1
    body = "\n\n".join(t.rstrip() for _, _, t in parts)
    OUT.write_text(skel.replace(MARK, body), encoding="utf-8")
    print(f"gui_ext.py: "
          f"{len(OUT.read_text(encoding='utf-8').splitlines())} 行")

    # ---- ④ 调用点 ----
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
    print(f"调用点 L{ci[0] + 1} -> ExtPanel")

    # ---- ⑤ AST 删除方法（连带装饰器 + 紧邻注释）----
    tree2 = ast.parse("\n".join(nl))
    cls2 = next(n for n in tree2.body
                if isinstance(n, ast.ClassDef) and n.name == "App")
    kill = set()
    for g in cls2.body:
        if isinstance(g, ast.FunctionDef) and g.name in MOVED:
            s0 = g.lineno - 1
            while s0 - 1 >= 0 and nl[s0 - 1].lstrip().startswith("@"):
                s0 -= 1
            while s0 - 1 >= 0 and nl[s0 - 1].lstrip().startswith("#"):
                s0 -= 1
            kill.update(range(s0, g.end_lineno))
    print(f"删除区间 {len(kill)} 行")

    # ---- ⑥ 群外引用改写（排除被删行段）----
    own_pat = re.compile(r"\bself\.(" + "|".join(OWN_VARS) + r")\b")
    grid_pat = re.compile(r"\bself\.(" + "|".join(GRID_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        ln, k = own_pat.subn(r"self.ext.\1", ln)
        n_ref += k
        # ⚠️ grid 控件**留在 App 上**（_grid_row 被 4 页共用），
        #    群外引用**不能**改写成 self.ext.* ——
        #    那样 App 侧就找不到它们了（实测 pw_var_var 就是这样炸的）。
        #    本页面板内经 self.app.<name> 访问，App 侧保持 self.<name>。
        ln, k = grid_pat.subn(r"self.\1", ln)
        n_ref += k
        nl[i] = ln
    print(f"群外引用改写 {n_ref} 处")

    out = "\n".join(ln for i, ln in enumerate(nl) if i not in kill)

    # ---- ⑦ import 插入 ----
    olines = out.split("\n")
    imp = [i for i, ln in enumerate(olines) if ln.startswith(IMP_ANCHOR)]
    if len(imp) != 1:
        print(f"X import 锚点失败 ({len(imp)} 处)")
        return 1
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_ext import ExtPanel"
                  "            # 扩展分析页")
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
