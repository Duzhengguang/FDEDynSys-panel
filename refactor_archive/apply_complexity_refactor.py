# -*- coding: utf-8 -*-
"""把「复杂性分析」页搬进 ComplexityPanel（本批最大：8 个方法约 490 行）。

留在 App 的：`_append_cx_figs`（被 _poll 调用，是全局动作）、
`_grid_row`（4 页共用）。
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys1.0重构/dynsys50")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_complexity.py"
MARK = "    # @@BODY@@"

MOVED = ("_build_complexity_tab", "_collect_complexity_config",
         "on_complexity_run", "_run_complexity", "on_cx_extra_run",
         "_run_cx_extra", "_set_complexity_result", "_cx_category")
RENAME = {"_build_complexity_tab": "build",
          "_collect_complexity_config": "collect_config",
          "on_complexity_run": "run", "on_cx_extra_run": "run_extra",
          "_set_complexity_result": "set_result",
          "_cx_category": "category"}
PAGE_VARS = ("cx_apen", "cx_auto", "cx_cjs", "cx_htop", "cx_lz", "cx_pe",
             "cx_result", "cx_run_btn", "cx_sampen", "cx_scan",
             "cx_scan_metric_cb", "cx_scan_metric_var", "cx_shannon",
             "cx_stop_btn")
CALL_PREFIX = "self._build_complexity_tab(nb)"
NEW_CALL = "self.cx = ComplexityPanel(self, nb)"

# _grid_row 被 4 页共用, 留 App
APP_SHARED = ("_grid_row", "_append_cx_figs", "_require_idle",
              "_set_running", "_log", "on_parse")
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
        new = RENAME.get(name, name)   # worker 等不改名
        pat = r"^([ \t]*)def " + re.escape(name) + r"\((.*?)\):"
        txt = re.sub(pat, lambda m: f"{m.group(1)}def {new}({m.group(2)}):",
                     txt, count=1, flags=re.M)
        txt = re.sub(r"\bself\.msgq\.put\(", "self.put(", txt)
        for g in GLOBAL_ATTRS:
            txt = re.sub(rf"\bself\.{g}\b", f"self.app.{g}", txt)
        for d in APP_SHARED:
            txt = re.sub(rf"\bself\.{re.escape(d)}\b", f"self.app.{d}", txt)
        parts.append(txt.rstrip())
    body = "\n\n".join(parts)
    # ⚠️ 改名后 _poll / 其他地方的**调用点**不会自动跟着改
    for _o, _n in (("self._set_complexity_result", "self.set_result"),
                   ("self._cx_category", "self.category")):
        body = body.replace(_o, _n)

    skel = OUT.read_text(encoding="utf-8")
    if MARK not in skel:
        print("X 骨架缺占位符")
        return 1
    OUT.write_text(skel.replace(MARK, body), encoding="utf-8")
    print(f"gui_complexity.py: "
          f"{len(OUT.read_text(encoding='utf-8').splitlines())} 行")

    # ---- ② 调用点 + 删除 + 引用改写 ----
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

    pat = re.compile(r"\bself\.(" + "|".join(PAGE_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        nl[i], k = pat.subn(r"self.cx.\1", ln)
        n_ref += k
    print(f"群外引用改写 {n_ref} 处")

    out = "\n".join(ln for i, ln in enumerate(nl) if i not in kill)

    imp = [i for i, ln in enumerate(out.split("\n"))
           if ln.startswith("from dynanasys.gui_style import StylePanel")]
    if len(imp) != 1:
        print("X import 锚点失败")
        return 1
    olines = out.split("\n")
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_complexity import ComplexityPanel"
                  "   # 复杂性分析页")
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