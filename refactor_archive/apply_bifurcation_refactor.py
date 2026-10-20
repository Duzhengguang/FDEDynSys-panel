# -*- coding: utf-8 -*-
"""把「周期性分析」页搬进 BifurcationPanel（最后一个页面）。

特殊之处：**页内含 ocont 子面板**，实例化后仍挂 App（app.ocont），
因为 _poll 与 verify_ocont_panel.py 都经 app.ocont 访问它。
面板代码里 `self.ocont = OcontPanel(self, f)` 改为
`self.app.ocont = OcontPanel(self.app, f)`。
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys1.0重构/dynsys50")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_bifurcation.py"
MARK = "    # @@BODY@@"

MOVED = ("_build_bifurcation_tab", "_set_bif_result", "_bif_running",
         "on_bif_import", "on_bif_copy", "on_bif_stop", "on_bif_scan",
         "on_bif_refine", "_collect_bif_marks")
RENAME = {"_build_bifurcation_tab": "build", "_set_bif_result": "set_result",
          "_bif_running": "running", "_collect_bif_marks": "collect_marks"}
PAGE_VARS = ("_bif_refine_items", "_bif_scan", "_bif_scan_text", "bif_btn",
             "bif_mark", "bif_mark_pd_cb", "bif_mark_pd_only", "bif_mu",
             "bif_only_sharp", "bif_refine_btn", "bif_result",
             "bif_stop_btn", "bifurcation_tab")
CALL_PREFIX = "self._build_bifurcation_tab(nb)"
NEW_CALL = "self.bif = BifurcationPanel(self, nb)"
APP_DEPS = ("_require_idle", "_set_running", "_log", "on_parse",
            "_get_ic_list", "_append_cx_figs", "on_pick_outdir")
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
        new = RENAME.get(name, name)
        pat = r"^([ \t]*)def " + re.escape(name) + r"\((.*?)\):"
        txt = re.sub(pat, lambda m: f"{m.group(1)}def {new}({m.group(2)}):",
                     txt, count=1, flags=re.M)
        # ocont 子面板: 实例挂 App, 参数也是 App
        txt = txt.replace("self.ocont = OcontPanel(self, f)",
                          "self.app.ocont = OcontPanel(self.app, f)")
        txt = re.sub(r"\bself\.msgq\.put\(", "self.put(", txt)
        for g in GLOBAL_ATTRS:
            txt = re.sub(rf"\bself\.{g}\b", f"self.app.{g}", txt)
        for d in APP_DEPS:
            txt = re.sub(rf"\bself\.{re.escape(d)}\b", f"self.app.{d}", txt)
        parts.append(txt.rstrip())
    body = "\n\n".join(parts)
    # 改名后 build() 里的回调不会自动跟着改
    for _o, _n in (("self.on_bif_scan", "self.run_scan"),
                   ("self.on_bif_refine", "self.run_refine"),
                   ("self.on_bif_stop", "self.stop"),
                   ("self.on_bif_import", "self.on_import"),
                   ("self.on_bif_copy", "self.on_copy"),
                   ("self._set_bif_result", "self.set_result"),
                   ("self._collect_bif_marks", "self.collect_marks")):
        body = body.replace(_o, _n)
    # 改名映射: 旧名 -> 面板内新名
    for _o, _n in (("self.on_bif_scan", "self.run_scan"),
                   ("self.on_bif_refine", "self.run_refine"),
                   ("self.on_bif_stop", "self.stop")):
        body = re.sub(rf"([ \t]*)def {re.escape(_o[5:])}\(",
                      lambda m: f"{m.group(1)}def {_n[5:]}(", body)

    skel = OUT.read_text(encoding="utf-8")
    if MARK not in skel:
        print("X 骨架缺占位符")
        return 1
    OUT.write_text(skel.replace(MARK, body), encoding="utf-8")
    print(f"gui_bifurcation.py: "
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
    print(f"调用点 L{ci[0] + 1} -> BifurcationPanel")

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
        nl[i], k = pat.subn(r"self.bif.\1", ln)
        n_ref += k
    print(f"群外引用改写 {n_ref} 处")

    out = "\n".join(ln for i, ln in enumerate(nl) if i not in kill)

    imp = [i for i, ln in enumerate(out.split("\n"))
           if ln.startswith("from dynanasys.gui_system import SystemPanel")]
    if len(imp) != 1:
        print("X import 锚点失败")
        return 1
    olines = out.split("\n")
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
            print(f"X py_compile 失败 {fn.name}:\n"
                  + (r.stderr or "")[-1500:])
            return 1
    print("py_compile OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())