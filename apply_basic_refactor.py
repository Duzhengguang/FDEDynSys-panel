# -*- coding: utf-8 -*-
"""把「稳定性分析」页搬进 BasicPanel（dynsys60 · 2.0 分数阶）。

迁移 8 个方法 + 14 个本页控件 + 2 个 `_grid_row` 控件。
共享内核 `_run_le_fixed` / `_set_ky_result` / `_jacobian_text` / `_goto_basic_tab`
**故意留 App**（被别处复用），本脚本不搬。

## 接缝（手动修 3 处动态属性）
  App._set_ky_result:        getattr(self,"ky_result")  -> getattr(self.basic,"ky_result")
  App._set_eq_info:          getattr(self,"eq_info_mirror") -> getattr(self.basic,"eq_info_mirror")
  App._poll 默认元组:        (self.basic_lefix_result, self.basic_lefix_btn)
                             -> (self.basic.basic_lefix_result, self.basic.basic_lefix_btn)
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys2.0重构/dynsys60")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_basic.py"
MARK = "    # @@BODY@@"

MOVED = ("_build_basic_tab", "on_basic_le_fixed", "_set_basic_result",
         "_basic_copy", "on_basic_jacobian", "on_basic_charpoly",
         "on_basic_eigen", "on_basic_ky")
RENAME = {
    "_build_basic_tab": "build", "on_basic_le_fixed": "le_fixed",
    "_set_basic_result": "set_result", "_basic_copy": "copy",
    "on_basic_jacobian": "jacobian", "on_basic_charpoly": "charpoly",
    "on_basic_eigen": "eigen", "on_basic_ky": "kaplan_yorke",
}
# 本页直接创建（随面板走）
OWN_VARS = ("basic_tab", "basic_vsplit", "basic_out_r", "eq_info_mirror",
            "basic_result", "basic_lefix_btn", "jac_btn", "cp_btn", "ev_btn",
            "bcopy_btn", "ky_btn", "ky_result", "basic_lefix_result",
            "_basic_result_text")
# `_grid_row` 生成的控件（仍在 App 上）
GRID_VARS = ("basic_lefix_param_var", "basic_lefix_vals_var")
CALL_PREFIX = "self._build_basic_tab(nb)"
NEW_CALL = "self.basic = BasicPanel(self, nb)"
# ⚠️ 必须含 _grid_row（4 页共用，不能搬走，本页经 self.app. 调用）
APP_DEPS = ("_require_idle", "_get_parsed_system", "_equilibria_or_warn",
            "_fmt_poly", "_log", "on_parse", "_get_ic_list", "on_menu_ky",
            "_run_le_fixed", "_jacobian_text", "_grid_row")
APP_ATTRS = ()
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
    print(f"gui_basic.py: "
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
    print(f"调用点 L{ci[0] + 1} -> BasicPanel")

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
    own_pat = re.compile(r"\bself\.(" + "|".join(OWN_VARS) + r")\b")
    grid_pat = re.compile(r"\bself\.(" + "|".join(GRID_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        ln, k = own_pat.subn(r"self.basic.\1", ln)
        n_ref += k
        ln, k = grid_pat.subn(r"self.\1", ln)
        n_ref += k
        for old, new in RENAME.items():
            if old == new:
                continue
            ln, k = re.subn(rf"\bself\.{re.escape(old)}\b",
                            f"self.basic.{new}", ln)
            n_ref += k
        nl[i] = ln
    print(f"群外引用改写 {n_ref} 处")

    out = "\n".join(ln for i, ln in enumerate(nl) if i not in kill)

    # ---- ⑦b 动态属性接缝（getattr 字符串形式 + _poll 默认元组）----
    out = out.replace('getattr(self, "ky_result", None)',
                      'getattr(self.basic, "ky_result", None)')
    out = out.replace('getattr(self, "eq_info_mirror", None)',
                      'getattr(self.basic, "eq_info_mirror", None)')
    out = out.replace('(self.basic_lefix_result, self.basic_lefix_btn)',
                      '(self.basic.basic_lefix_result, self.basic.basic_lefix_btn)')

    # ---- ⑧ import 插入 ----
    olines = out.split("\n")
    imp = [i for i, ln in enumerate(olines) if ln.startswith(IMP_ANCHOR)]
    if len(imp) != 1:
        print(f"X import 锚点失败 ({len(imp)} 处)")
        return 1
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_basic import BasicPanel"
                  "  # 稳定性分析页")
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
