# -*- coding: utf-8 -*-
"""把「周期性分析」页搬进 BifurcationPanel（dynsys60 · 2.0 分数阶）。

迁移 8 个方法 243 行 + 14 个本页直接创建的控件。
35 个 `_grid_row` 生成的控件仍留在 App（`_grid_row` 被 4 页共用）。

## 接缝（3 处，**都是方法调用** —— 属性改写清单覆盖不到）
  `_collect_config` 的 bf_marks=self._collect_bif_marks()
  `_poll` 的 bifscan 分支: self._set_bif_result() / self._bif_running()
  `_poll` 的 bifrefine 分支: self._set_bif_result() / self._bif_running()
     + self._bif_refine_items（属性）
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys2.0重构/dynsys60")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_bifurcation.py"
MARK = "    # @@BODY@@"

MOVED = ("_build_bifurcation_tab", "on_bif_scan", "on_bif_refine",
         "on_bif_import", "on_bif_copy", "on_bif_stop",
         "_collect_bif_marks", "_set_bif_result", "_bif_running")
RENAME = {
    "_build_bifurcation_tab": "build",
    "on_bif_scan": "scan",
    "on_bif_refine": "refine",
    "on_bif_import": "import_figs",
    "on_bif_copy": "copy_figs",
    "on_bif_stop": "stop",
    "_collect_bif_marks": "collect_marks",
    "_set_bif_result": "set_result",
    "_bif_running": "running",
}
# 本页直接创建（随面板走）
OWN_VARS = ("_bif_refine_items", "_bif_result_text", "_bif_scan",
             "_bif_scan_text", "bif_btn", "bif_mark", "bif_mark_pd_cb",
             "bif_mark_pd_only", "bif_mu", "bif_only_sharp",
             "bif_refine_btn", "bif_result", "bif_stop_btn",
             "bifurcation_tab")
# `_grid_row` 生成的控件（仍在 App 上；实测 35 个）
GRID_VARS = (
    "bf_dt_var", "bf_marker_cb", "bf_marker_var", "bf_method_cb",
    "bf_method_var", "bf_mode_cb", "bf_mode_var", "bf_param_cb",
    "bf_param_var", "bf_size_var", "bf_start_var", "bf_steps_var",
    "bf_trans_var", "bf_xrange_var", "bf_yrange_var",
    "le_dt_var", "le_param_cb", "le_param_var", "le_start_var",
    "le_steps_var", "le_trans_var",
    "pc_dir_cb", "pc_dir_var", "pc_dt_var", "pc_marker_cb",
    "pc_marker_var", "pc_mode_cb", "pc_mode_var", "pc_plane_cb",
    "pc_plane_var", "pc_rec_cb", "pc_rec_var", "pc_size_var",
    "pc_trans_var", "pc_val_var",
)
CALL_PREFIX = "self._build_bifurcation_tab(nb)"
NEW_CALL = "self.bif = BifurcationPanel(self, nb)"
APP_DEPS = ("_require_idle", "_set_running", "_log", "on_parse",
            "_get_ic_list", "_refresh_choices", "on_stop")
APP_ATTRS = ("prog", "prog_lbl")
STATIC_METHODS = ()
LAZY = ()
MODULE_CONSTS = ()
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
    parts = []
    for name in MOVED:
        f = funcs[name]
        _s = f.lineno - 1
        while _s - 1 >= 0 and lines[_s - 1].lstrip().startswith("@"):
            _s -= 1
        txt = "\n".join(lines[_s:f.end_lineno])
        new = RENAME.get(name, name)
        if new != name:
            txt = re.sub(rf"^([ \t]*)def {re.escape(name)}\(",
                         rf"\g<1>def {new}(", txt, count=1, flags=re.M)
        parts.append([name, new, txt])
    print(f"提取 {len(parts)} 个方法")

    # ---- ② 改名后整段 body 统一扫 self.<旧名> ----
    for name in MOVED:
        new = RENAME.get(name)
        if not new:
            continue
        for row in parts:
            if row[0] != name:
                row[2] = re.sub(rf"\bself\.{re.escape(name)}\b",
                                f"self.{new}", row[2])

    # ---- ③ 依赖改写 ----
    n_dep = 0
    for row in parts:
        t = row[2]
        t, k = re.subn(r"\bself\.msgq\.put\(", "self.put(", t)
        n_dep += k
        t, k = re.subn(r"(?<!app\.)\bself\.worker(\s*=)", r"self.app.worker\1", t)
        n_dep += k
        t, k = re.subn(r"(?<!app\.)\bself\.worker\.start\(\)",
                       "self.app.worker.start()", t)
        n_dep += k
        t, k = re.subn(r"\bself\.token(\s*=)", r"self.app.token\1", t)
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

    # ---- ④ 填骨架 ----
    skel = OUT.read_text(encoding="utf-8")
    if MARK not in skel:
        print("X 骨架缺占位符")
        return 1
    body = "\n\n".join(t.rstrip() for _, _, t in parts)
    OUT.write_text(skel.replace(MARK, body), encoding="utf-8")
    print(f"gui_bifurcation.py: "
          f"{len(OUT.read_text(encoding='utf-8').splitlines())} 行")

    # ---- ⑤ 调用点 ----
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
    print(f"调用点 L{ci[0] + 1} -> BifurcationPanel")

    # ---- ⑥ AST 删除方法 ----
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

    # ---- ⑦ 群外引用改写（排除被删行段）----
    # ⚠️ 网格控件**留在 App 上**, 群外**不能**改写成 self.bif.* ——
    #    那样 App 侧就找不到它们了。
    own_pat = re.compile(r"\bself\.(" + "|".join(OWN_VARS) + r")\b")
    grid_pat = re.compile(r"\bself\.(" + "|".join(GRID_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        ln, k = own_pat.subn(r"self.bif.\1", ln)
        n_ref += k
        ln, k = grid_pat.subn(r"self.\1", ln)
        n_ref += k
        for old, new in RENAME.items():
            if old == new:
                continue
            ln, k = re.subn(rf"\bself\.{re.escape(old)}\b",
                            f"self.bif.{new}", ln)
            n_ref += k
        nl[i] = ln
    print(f"群外引用改写 {n_ref} 处")

    out = "\n".join(ln for i, ln in enumerate(nl) if i not in kill)

    # ---- ⑧ import 插入 ----
    olines = out.split("\n")
    imp = [i for i, ln in enumerate(olines) if ln.startswith(IMP_ANCHOR)]
    if len(imp) != 1:
        print(f"X import 锚点失败 ({len(imp)} 处)")
        return 1
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_bifurcation import BifurcationPanel"
                  "  # 周期性分析页")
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
