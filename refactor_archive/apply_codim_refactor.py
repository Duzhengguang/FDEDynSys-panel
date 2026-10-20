# -*- coding: utf-8 -*-
"""把「余维分岔」页搬进 CodimPanel（骨架已手写好，本脚本只填充方法体）。

迁移 9 个方法 291 行：
  _build_codim_tab 98 / _codim_scan_figs 63 / on_codim_run 41 /
  _codim_report_l1 35 / _codim_parse_range 18 / _run_codim 14 /
  _codim_parse_guess 9 / _codim_run_scan 8 / _set_codim_result 5

⚠️ 顺序（六面板翻车换来的）：
  1) 先按行号替换调用点（保留行尾注释）
  2) 再改写群外引用（排除被删区间）
  3) 再按 AST 删除（只删 AST 行；并入注释遇非注释即停）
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
OUT = ROOT / "dynanasys" / "gui_codim.py"
MARK = "    # @@BODY@@"

MOVED = ("_build_codim_tab", "_codim_parse_guess", "_codim_parse_range",
         "_set_codim_result", "on_codim_run", "_run_codim",
         "_codim_report_l1", "_codim_run_scan", "_codim_scan_figs")
RENAME = {"_build_codim_tab": "build", "_codim_parse_guess": "parse_guess",
          "_codim_parse_range": "parse_range",
          "_set_codim_result": "set_result", "on_codim_run": "run",
          "_run_codim": "_run"}
PAGE_VARS = ("codim2_guess_var", "codim2_p1_cb", "codim2_p1_var",
             "codim2_p2_cb", "codim2_p2_var", "codim2_r1_var",
             "codim2_r2_var", "codim_guess_var", "codim_p_var",
             "codim_param_cb", "codim_result", "codim_run2_btn",
             "codim_run_btn", "codim_val_var")
CALL_PREFIX = "self._build_codim_tab(nb)"
NEW_CALL = "self.codim = CodimPanel(self, nb)"

APP_METHODS = ("_require_idle", "_set_running", "_log", "on_parse",
               "_refresh_choices", "_get_ic_list")
GLOBAL_ATTRS = ("msgq", "token", "worker")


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

    # ---- ① 组装方法体 ----
    parts = []
    for name in MOVED:
        f = funcs[name]
        txt = "\n".join(lines[f.lineno - 1:f.end_lineno])
        new = RENAME.get(name)
        if new:
            pat = r"^([ \t]*)def " + re.escape(name) + r"\((.*?)\):"
            txt = re.sub(
                pat,
                lambda m: f"{m.group(1)}def {new}({m.group(2)}):",
                txt, count=1, flags=re.M)
        txt = re.sub(r"\bself\.msgq\.put\(", "self.put(", txt)
        for g in GLOBAL_ATTRS:
            txt = re.sub(rf"\bself\.{g}\b", f"self.app.{g}", txt)
        for d in APP_METHODS:
            txt = re.sub(rf"\bself\.{re.escape(d)}\b", f"self.app.{d}", txt)
        parts.append(txt.rstrip())

    skel = OUT.read_text(encoding="utf-8")
    if MARK not in skel:
        print(f"X 骨架缺占位符 {MARK}")
        return 1
    OUT.write_text(skel.replace(MARK, "\n\n".join(parts)), encoding="utf-8")
    print(f"gui_codim.py: "
          f"{len(OUT.read_text(encoding='utf-8').splitlines())} 行")

    # ---- ② 调用点替换 ----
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

    # ---- ③ 删除区间 ----
    tree2 = ast.parse("\n".join(nl))
    cls2 = next(n for n in tree2.body
                if isinstance(n, ast.ClassDef) and n.name == "App")
    kill = set()
    for f in cls2.body:
        if isinstance(f, ast.FunctionDef) and f.name in MOVED:
            kill.update(range(f.lineno - 1, f.end_lineno))
            j = f.lineno - 2
            while j >= 0 and lines[j].lstrip().startswith("#"):
                kill.add(j)
                j -= 1
    for _ in range(2):
        if max(kill) + 1 < len(lines) and not lines[max(kill) + 1].strip():
            kill.add(max(kill) + 1)
    print(f"删除区间 {len(kill)} 行")

    # ---- ④ 群外引用改写 ----
    pat = re.compile(r"\bself\.(" + "|".join(PAGE_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        nl[i], k = pat.subn(r"self.codim.\1", ln)
        n_ref += k
    print(f"群外引用改写 {n_ref} 处")

    out = "\n".join(ln for i, ln in enumerate(nl) if i not in kill)

    imp = [i for i, ln in enumerate(out.split("\n"))
           if ln.startswith("from dynanasys.gui_analysis import AnalysisPanel")]
    if len(imp) != 1:
        print("X import 锚点失败")
        return 1
    olines = out.split("\n")
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_codim import CodimPanel"
                  "          # 余维分岔页")
    out = "\n".join(olines)

    GUI.write_text(out, encoding="utf-8")
    print(f"run_gui.py: {len(lines)} -> {len(out.split(chr(10)))} 行")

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