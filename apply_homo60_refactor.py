# -*- coding: utf-8 -*-
"""把「同宿 / 异宿轨检测」页搬进 HomoPanel（dynsys60 · 2.0 分数阶）。

迁移 3 个方法 130 行 + 5 个控件。本页是 60 里最干净的一页:
  · 不用 _grid_row
  · 外部依赖只有 on_homoclinic_run(本页自己的回调)
  · 唯一的 App 依赖: _require_idle / _set_running / _log / on_parse /
    _get_ic_list

脚本沿用 pyconsole 那版已加固的结构(手册 §3、§16、§17):
  · 改名后对整段 body 统一扫 self.<旧名>
  · APP_DEPS(方法) 与 APP_ATTRS(属性) 分开列
  · @staticmethod 装饰器连带搬迁 + 校验
  · 惰性 import: 行号扫描 + 跳过 docstring + 每个用到的方法都插
  · 类级常量删除不并入上方注释
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys2.0重构/dynsys60")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_homo.py"
MARK = "    # @@BODY@@"

MOVED = ("_build_homoclinic_tab", "on_homoclinic_run", "_run_homoclinic",
         "_set_hc_result")
RENAME = {
    "_build_homoclinic_tab": "build",
    "on_homoclinic_run": "run",
    "_run_homoclinic": "_run",
    "_set_hc_result": "set_result",
}
PAGE_VARS = ("hc_eps_var", "hc_result", "hc_run_btn", "hc_tmax_var",
             "hc_tol_var")
CALL_PREFIX = "self._build_homoclinic_tab(nb)"
NEW_CALL = "self.homo = HomoPanel(self, nb)"
# 本页内引用的 App 方法 -> 走 self.app.
APP_DEPS = ("_require_idle", "_set_running", "_log", "on_parse",
            "_get_ic_list")
# 本页内引用的 App 属性 -> 走 self.app.（msgq 走基类 self.put, 不在此列）
APP_ATTRS = ()
# 原本就是 @staticmethod 的方法（装饰器必须一起搬）
STATIC_METHODS = ()
# 惰性 import 的 run_gui 顶层函数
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

    # ---- ① 逐方法提取（连带装饰器）+ 改名 ----
    parts = []
    for name in MOVED:
        f = funcs[name]
        _s = f.lineno - 1
        while _s - 1 >= 0 and lines[_s - 1].lstrip().startswith("@"):
            _s -= 1
        if name in STATIC_METHODS and not lines[_s].lstrip().startswith(
                "@staticmethod"):
            print(f"  X {name} 应为 staticmethod 但装饰器不在: {lines[_s]!r}")
            return 1
        txt = "\n".join(lines[_s:f.end_lineno])
        new = RENAME.get(name, name)
        if new != name:
            txt = re.sub(rf"^([ \t]*)def {re.escape(name)}\(",
                         rf"\g<1>def {new}(", txt, count=1, flags=re.M)
        parts.append([name, new, txt])
    print(f"提取 {len(parts)} 个方法")

    # ---- ② 改名后对**整段 body** 统一扫 self.<旧名> ----
    for name in MOVED:
        new = RENAME.get(name)
        if not new:
            continue
        for row in parts:
            if row[0] != name:
                row[2] = re.sub(rf"\bself\.{re.escape(name)}\b",
                                f"self.{new}", row[2])

    # ---- ③ App 依赖 -> self.app. ----
    n_dep = 0
    for row in parts:
        for d in APP_DEPS:
            row[2], k = re.subn(rf"\bself\.{re.escape(d)}\b",
                                f"self.app.{d}", row[2])
            n_dep += k
        for a in APP_ATTRS:
            row[2], k = re.subn(rf"\bself\.{re.escape(a)}\b",
                                f"self.app.{a}", row[2])
            n_dep += k
    print(f"App 依赖改写 {n_dep} 处")

    # ---- ④ 填骨架 ----
    skel = OUT.read_text(encoding="utf-8")
    if MARK not in skel:
        print("X 骨架缺占位符")
        return 1
    body = "\n\n".join(t.rstrip() for _, _, t in parts)

    # 惰性 import（行号扫描 + 跳过 docstring + 每个用到的方法都插）
    if LAZY:
        blines = body.split("\n")
        TRIPLE = ('"' * 3, "'" * 3)
        for fn in LAZY:
            users = [nm for nm, _, t in parts
                     if re.search(rf"\b{re.escape(fn)}\(\)", t)]
            for user in users:
                want = RENAME.get(user, user)
                di = next((i for i, ln in enumerate(blines)
                           if ln.lstrip().startswith(f"def {want}(")), None)
                if di is None:
                    print(f"  X 惰性 import 定位失败: {fn} -> {want}")
                    return 1
                j = di + 1
                while j < len(blines) and not blines[j].strip():
                    j += 1
                if j < len(blines):
                    q = next((t for t in TRIPLE
                              if blines[j].lstrip().startswith(t)), None)
                    if q:
                        if blines[j].count(q) >= 2:
                            j += 1
                        else:
                            j += 1
                            while j < len(blines) and q not in blines[j]:
                                j += 1
                            j += 1
                ind = " " * (len(blines[di])
                             - len(blines[di].lstrip()) + 4)
                blines[j:j] = [
                    f"{ind}# {fn} 是 run_gui 的顶层函数, 惰性 import 避免循环依赖",
                    f"{ind}from run_gui import {fn}"]
                print(f"  惰性 import {fn} -> {want}(L{j})")
        body = "\n".join(blines)

    OUT.write_text(skel.replace(MARK, body), encoding="utf-8")
    print(f"gui_homo.py: "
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
    print(f"调用点 L{ci[0] + 1} -> HomoPanel")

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
    attr_pat = re.compile(r"\bself\.(" + "|".join(PAGE_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        ln, k = attr_pat.subn(r"self.homo.\1", ln)
        n_ref += k
        for old, new in RENAME.items():
            if old == new:
                continue
            ln, k = re.subn(rf"\bself\.{re.escape(old)}\b",
                            f"self.homo.{new}", ln)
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
                  "from dynanasys.gui_homo import HomoPanel"
                  "           # 同宿/异宿轨检测页")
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
