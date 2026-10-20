# -*- coding: utf-8 -*-
"""把「复杂性分析」页搬进 ComplexityPanel（dynsys60 · 2.0 分数阶）。

迁移 6 个方法 383 行 + 14 个本页控件。

本页是 60 里**控件归属最复杂**的一页，脚本要处理四类依赖：

1. **20 个 `_grid_row` 生成的控件仍留在 App**（`_grid_row` 被 4 页共用）
   → 面板经 `self.app.<name>` 访问。
   ⚠️ 真实名字带 `_var` / `_cb` 后缀，不是 key 本身。

2. **动态取值** —— `_collect_complexity_config` 用
   `getattr(self, key + "_var").get()` 取 9 个 key。
   正则扫不到 → 必须显式把 `getattr(self,` 改成 `getattr(self.app,`。

3. **基类接口误用**（坑 14）——
   `self.token = CancelToken()` → `self.token` 在基类是**只读 property**，
   赋值要走 `self.app.token`；
   `self.msgq.put(...)` → 基类通道是 `self.put(...)`。

4. **`_grid_row` 调用**要改走 `self.app._grid_row`（该方法留 App）。
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys2.0重构/dynsys60")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_complexity.py"
MARK = "    # @@BODY@@"

MOVED = ("_build_complexity_tab", "on_complexity_run", "_run_complexity",
         "_collect_complexity_config", "_set_complexity_result",
         "_cx_category")
RENAME = {
    "_build_complexity_tab": "build",
    "on_complexity_run": "run",
    "_run_complexity": "_run",
    "_collect_complexity_config": "collect_config",
    "_set_complexity_result": "set_result",
    "_cx_category": "category",
}
# 本页**直接创建**的控件（随面板走）
OWN_VARS = ("cx_result", "cx_run_btn", "cx_stop_btn", "cx_auto", "cx_shannon",
             "cx_pe", "cx_sampen", "cx_apen", "cx_cjs", "cx_lz", "cx_htop",
             "cx_scan", "cx_scan_metric_cb", "cx_scan_metric_var")
# `_grid_row` 生成的控件（仍在 App 上，须经 self.app. 访问）
GRID_VARS = ("cx_d2_mmax_var", "cx_dt_var", "cx_m_var", "cx_npart_var",
             "cx_pc_dir_cb", "cx_pc_dir_var", "cx_pc_val_var", "cx_pc_var_var",
             "cx_r_var", "cx_scan_n_var", "cx_scan_param_var",
             "cx_scan_range_var", "cx_source_cb", "cx_source_var",
             "cx_sur_n_var", "cx_sym_axis_var", "cx_tau_var",
             "cx_ttrans_var", "cx_twin_var", "cx_var_var")
# 本页内引用的 App 方法 -> self.app.
APP_DEPS = ("_require_idle", "_set_running", "_log", "on_parse",
            "_get_ic_list", "on_stop", "on_cx_extra_run")
# App 属性 -> self.app.（msgq 走基类 self.put, 不在此列）
APP_ATTRS = ("var_list", "prog", "prog_lbl", "system")
CALL_PREFIX = "self._build_complexity_tab(nb)"
NEW_CALL = "self.cx = ComplexityPanel(self, nb)"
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

    # ---- ① 提取（连带装饰器）+ 改名 ----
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

    # ---- ③ 依赖改写（顺序要紧）----
    n_dep = 0
    for row in parts:
        t = row[2]
        # ③a 基类接口（坑 14）: msgq -> put ; token 赋值 -> app.token
        t, k = re.subn(r"\bself\.msgq\.put\(", "self.put(", t)
        n_dep += k
        t, k = re.subn(r"\bself\.token(\s*=)", r"self.app.token\1", t)
        n_dep += k
        # ③b `_grid_row` -> self.app._grid_row
        t, k = re.subn(r"\bself\._grid_row\b", "self.app._grid_row", t)
        n_dep += k
        # ③b2 self.worker = / .start() -> self.app.worker（基类 worker 是只读 property）
        t, k = re.subn(r"(?<!app\.)\bself\.worker(\s*=)", r"self.app.worker\1", t)
        n_dep += k
        t, k = re.subn(r"(?<!app\.)\bself\.worker\.start\(\)",
                       "self.app.worker.start()", t)
        n_dep += k
        # ③c 动态 getattr(self, key+'_var') -> getattr(self.app, ...)
        t, k = re.subn(r'getattr\(self,\s*(key\s*\+\s*"_var")',
                        r'getattr(self.app, \1', t)
        n_dep += k
        # ③d App 方法 / 属性
        for d in APP_DEPS:
            t, k = re.subn(rf"\bself\.{re.escape(d)}\b", f"self.app.{d}", t)
            n_dep += k
        for a in APP_ATTRS:
            t, k = re.subn(rf"\bself\.{re.escape(a)}\b", f"self.app.{a}", t)
            n_dep += k
        # ③e `_grid_row` 生成的控件 -> self.app.<name>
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
    print(f"gui_complexity.py: "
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
    print(f"调用点 L{ci[0] + 1} -> ComplexityPanel")

    # ---- ⑥ AST 删除方法（连带装饰器 + 紧邻注释）----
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
    own_pat = re.compile(r"\bself\.(" + "|".join(OWN_VARS) + r")\b")
    grid_pat = re.compile(r"\bself\.(" + "|".join(GRID_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        ln, k = own_pat.subn(r"self.cx.\1", ln)
        n_ref += k
        ln, k = grid_pat.subn(r"self.cx.\1", ln)
        n_ref += k
        for old, new in RENAME.items():
            if old == new:
                continue
            ln, k = re.subn(rf"\bself\.{re.escape(old)}\b",
                            f"self.cx.{new}", ln)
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
                  "from dynanasys.gui_complexity import ComplexityPanel"
                  "      # 复杂性分析页")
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
