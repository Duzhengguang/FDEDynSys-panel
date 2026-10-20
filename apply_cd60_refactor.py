# -*- coding: utf-8 -*-
"""把「余维分岔」页搬进 CodimPanel（dynsys60 · 2.0 分数阶）。

迁移 9 个方法 358 行 + 21 个控件（14 个 codim_* + 7 个 cont_* 分数阶延拓）。

本页不用 `_grid_row`，控件全部直接创建 ⇒ 全部随面板走。
分数阶延拓的三个方法（_cont_parse_range / on_cont_run / _run_cont）
也属本页（用本页的 cont_* 控件），一并搬走。
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys2.0重构/dynsys60")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_codim.py"
MARK = "    # @@BODY@@"

MOVED = ("_build_codim_tab", "on_codim_run", "_run_codim",
         "_codim_parse_range", "_codim_parse_guess", "_codim_report_l1",
         "_codim_run_scan", "_codim_scan_figs", "_set_codim_result",
         # ↓ 分数阶 FDE 严格延续(A1) —— 2.0/3.0/4.0 专属, 1.0 无
         "_cont_parse_range", "on_cont_run", "_run_cont")
RENAME = {
    "_build_codim_tab": "build",
    "on_codim_run": "run",
    "_run_codim": "_run",
    "_codim_parse_range": "parse_range",
    "_codim_parse_guess": "parse_guess",
    "_codim_report_l1": "report_l1",
    "_codim_run_scan": "run_scan",
    "_codim_scan_figs": "scan_figs",
    "_set_codim_result": "set_result",
    # 分数阶延拓: 保持原名(与 1.0 的 ocont 命名习惯一致, 便于对照)
    "_cont_parse_range": "_cont_parse_range",
    "on_cont_run": "on_cont_run",
    "_run_cont": "_run_cont",
}
OWN_VARS = ("codim2_guess_var", "codim2_p1_cb", "codim2_p1_var",
             "codim2_p2_cb", "codim2_p2_var", "codim2_r1_var",
             "codim2_r2_var", "codim_guess_var", "codim_p_var",
             "codim_param_cb", "codim_result", "codim_run2_btn",
             "codim_run_btn", "codim_val_var",
             # 分数阶延拓控件(2.0 专属)
             "cont_alpha_var", "cont_ds_var", "cont_guess_var",
             "cont_p_cb", "cont_p_var", "cont_r_var", "cont_run_btn")
CALL_PREFIX = "self._build_codim_tab(nb)"
NEW_CALL = "self.codim = CodimPanel(self, nb)"
APP_DEPS = ("_require_idle", "_set_running", "_log", "on_parse",
            "_get_ic_list", "_refresh_choices", "on_stop")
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
        row[2] = t
    print(f"依赖改写 {n_dep} 处")

    # ---- ④ 填骨架 ----
    skel = OUT.read_text(encoding="utf-8")
    if MARK not in skel:
        print("X 骨架缺占位符")
        return 1
    body = "\n\n".join(t.rstrip() for _, _, t in parts)
    OUT.write_text(skel.replace(MARK, body), encoding="utf-8")
    print(f"gui_codim.py: "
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
    print(f"调用点 L{ci[0] + 1} -> CodimPanel")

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
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        ln, k = own_pat.subn(r"self.codim.\1", ln)
        n_ref += k
        for old, new in RENAME.items():
            if old == new:
                continue
            ln, k = re.subn(rf"\bself\.{re.escape(old)}\b",
                            f"self.codim.{new}", ln)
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
                  "from dynanasys.gui_codim import CodimPanel"
                  "        # 余维分岔页")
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
