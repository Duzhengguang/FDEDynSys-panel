# -*- coding: utf-8 -*-
"""把「通用计算」页搬进 PyConsolePanel（dynsys60 · 2.0 分数阶）。

迁移 19 个方法 264 行 + 12 个控件 + 2 个类级常量。

本页是**历史坑最多**的一页，脚本里逐条处理（详见 dynanasys/gui_pyconsole.py
的 docstring 与 REFACTOR_PLAYBOOK.md §3）：
  ① 菜单项 4 处改 lambda 延迟绑定（_build_menubar 先于 _build_layout）
  ② staticmethod 成对保留（_py_tip / _py_default_snippet）
  ③ 类级常量 PY_CODE_FONT / PY_OUT_FONT 随面板走
  ④ _example_dir 函数内惰性 import（避免循环依赖）
  ⑤ 删除方法连带删装饰器与紧邻注释
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys2.0重构/dynsys60")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_pyconsole.py"
MARK = "    # @@BODY@@"

MOVED = (
    "_build_pyconsole_tab", "_py_tip", "_py_on_tab_shown", "_py_dispatch",
    "_py_default_snippet", "_py_ensure_session", "_py_write",
    "py_insert_template", "py_file_new", "py_file_open", "py_file_save",
    "py_file_save_as", "py_run_all", "py_run_selection",
    "_py_apply_btn_state", "py_clear_output", "py_reset_session",
    "_py_on_modified", "py_stop",
)
RENAME = {
    "_build_pyconsole_tab": "build",
    "py_file_new": "file_new", "py_file_open": "file_open",
    "py_file_save": "file_save", "py_file_save_as": "file_save_as",
    "py_run_all": "run_all", "py_run_selection": "run_selection",
    "py_insert_template": "insert_template",
    "py_clear_output": "clear_output", "py_reset_session": "reset_session",
}
# _py_* 系列保持原名（测试与接缝按原名找）
PAGE_VARS = (
    "py_code", "py_out", "py_buttons", "py_btn_lbl", "py_file_lbl",
    "py_run_btn", "py_stop_btn", "pyconsole_tab",
    "_py_session", "_py_file_path", "_py_btn_state", "_py_btn_probing",
)
CALL_PREFIX = "self._build_pyconsole_tab(nb)"
NEW_CALL = "self.pyc = PyConsolePanel(self, nb)"
# 本页内引用的 App 方法/属性 -> 一律走 self.app.
# ⚠️ 这两类都要列:
#   ① 方法   on_stop / _log / _require_idle / _set_running
#   ② 属性   msgq(经基类 self.put) / nb(切页签) / worker
APP_DEPS = ("on_stop", "_log", "_require_idle", "_set_running")
APP_ATTRS = ("nb",)
# 菜单项: 必须 lambda 延迟绑定（_build_menubar 先于 _build_layout）
MENU_DEFER = ("py_file_new", "py_file_open", "py_file_save", "py_file_save_as")
# ⚠️ 原本就是 @staticmethod 的方法(签名无 self) —— 装饰器必须一起搬,
#    剥掉会让它们变成实例方法、多一个 self 位置参数 ->
#    "takes 2 positional arguments but 3 were given"(手册 §3 坑 3)
STATIC_METHODS = ("_py_tip", "_py_default_snippet")
# 惰性 import 的 run_gui 顶层函数
LAZY = ("_example_dir",)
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

    # ---- ① 逐方法提取 + 改名 + App 依赖改写 ----
    parts, n_dep = [], 0
    for name in MOVED:
        f = funcs[name]
        _s = f.lineno - 1
        # ⚠️ ast 的 lineno 指向 def 行, 装饰器在它**上面** —— 连带取
        while _s - 1 >= 0 and lines[_s - 1].lstrip().startswith("@"):
            _s -= 1
        if name in STATIC_METHODS and not lines[_s].lstrip().startswith(
                "@staticmethod"):
            print(f"  X {name} 应为 staticmethod 但装饰器不在: {lines[_s]!r}")
            return 1
        txt = "\n".join(lines[_s:f.end_lineno])
        new = RENAME.get(name, name)
        if new != name:
            # 改名: def 行 + 面板内所有 self.旧名 引用（统一在后面批量做）
            txt = re.sub(rf"^([ \t]*)def {re.escape(name)}\(",
                         rf"\g<1>def {new}(", txt, count=1, flags=re.M)
        parts.append((name, new, txt))
    print(f"提取 {len(parts)} 个方法")

    # 面板内的 App 依赖 -> self.app.
    for i, (name, new, txt) in enumerate(parts):
        t2 = txt
        for d in APP_DEPS:
            t2, k = re.subn(rf"\bself\.{re.escape(d)}\b", f"self.app.{d}", t2)
            n_dep += k
        for a in APP_ATTRS:
            # msgq 走基类 self.put（不改成 self.app.msgq）
            t2, k = re.subn(rf"\bself\.{re.escape(a)}\b", f"self.app.{a}", t2)
            n_dep += k
        # ⚠️ 改名后, 面板内对旧名的 self. 引用也要一起改
        if new != name:
            t2 = re.sub(rf"\bself\.{re.escape(name)}\b", f"self.{new}", t2)
        parts[i] = (name, new, t2)

    # ⚠️⚠️ 关键: 改名后**面板内所有 self.<旧名> 引用也要一起改**。
    #   上一版只在「提取单个方法时」改了该方法体内的 self.旧名,
    #   结果 build() 里的 command=self.py_run_all 没改 ->
    #   AttributeError: 'PyConsolePanel' object has no attribute 'py_run_all'。
    #   这里对**整段 body** 统一扫一遍(手册 §3 坑 6)。
    for name in MOVED:
        new = RENAME.get(name)
        if not new:
            continue
        parts = [(nm, nw,
                  re.sub(rf"\bself\.{re.escape(name)}\b", f"self.{new}", t)
                  if nm != name else t)
                 for nm, nw, t in parts]

    # ---- ② 类级常量从 run_gui 删除（已写进骨架）----
    # ⚠️ **不并入上方注释** —— 那段 `# === 通用计算页签 ===` 是**分节说明**,
    #   与 _build_pyconsole_tab 的 def 之间还隔着 def 行, 并进去会误伤。
    kill_const = {i for i, ln in enumerate(lines)
                  if re.match(r"^\s*PY_(CODE|OUT)_FONT\s*=", ln)}
    if kill_const:
        print(f"删除类级常量 {len(kill_const)} 行")

    # ---- ③ 填骨架 ----
    skel = OUT.read_text(encoding="utf-8")
    if MARK not in skel:
        print("X 骨架缺占位符")
        return 1
    body = "\n\n".join(t.rstrip() for _, _, t in parts)
    # ⚠️ 惰性 import: run_gui 顶层函数, 模块级 import 会成环。
    #   必须插到**用到它的那个方法**里, 且放在 docstring **之后** ——
    #   插在 def 行紧后面会把 docstring 挤到 import 之后, 变成
    #   "expected an indented block"(踩过一次)。
    #   用**行号扫描**而不是大正则(大正则在这文件上会回溯到超时)。
    blines = body.split("\n")
    TRIPLE = ('"' * 3, "'" * 3)
    for fn in LAZY:
        # ⚠️ 可能**多个方法**都用到它(file_open / file_save / file_save_as),
        #   必须每个都插一次 —— 只插第一个会 NameError(踩过一次)。
        users = [nm for nm, _, t in parts
                 if re.search(rf"\b{re.escape(fn)}\(\)", t)]
        if not users:
            print(f"  (惰性 import 跳过: {fn} 未被使用)")
            continue
        for user in users:
            want = RENAME.get(user, user)
            di = next((i for i, ln in enumerate(blines)
                       if ln.lstrip().startswith(f"def {want}(")), None)
            if di is None:
                print(f"  X 惰性 import 定位失败: {fn} -> {want}")
                return 1
            # 跳过 docstring(若 def 的下一非空行是三引号则越过它)
            j = di + 1
            while j < len(blines) and not blines[j].strip():
                j += 1
            if j < len(blines):
                q = next((t for t in TRIPLE
                          if blines[j].lstrip().startswith(t)), None)
                if q:
                    if blines[j].count(q) >= 2:     # 单行 docstring
                        j += 1
                    else:
                        j += 1
                        while j < len(blines) and q not in blines[j]:
                            j += 1
                        j += 1
            ind = " " * (len(blines[di]) - len(blines[di].lstrip()) + 4)
            blines[j:j] = [
                f"{ind}# {fn} 是 run_gui 的顶层函数, 惰性 import 避免循环依赖",
                f"{ind}from run_gui import {fn}"]
            print(f"  惰性 import {fn} -> {want}(docstring 之后, L{j})")
    body = "\n".join(blines)

    OUT.write_text(skel.replace(MARK, body), encoding="utf-8")
    print(f"gui_pyconsole.py: "
          f"{len(OUT.read_text(encoding='utf-8').splitlines())} 行"
          f"（App 依赖改写 {n_dep} 处）")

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
    print(f"调用点 L{ci[0] + 1} -> PyConsolePanel")

    # ---- ⑤ AST 删除方法（连带装饰器 + 紧邻注释）----
    tree2 = ast.parse("\n".join(nl))
    cls2 = next(n for n in tree2.body
                if isinstance(n, ast.ClassDef) and n.name == "App")
    kill = set(kill_const)
    for g in cls2.body:
        if isinstance(g, ast.FunctionDef) and g.name in MOVED:
            s0 = g.lineno - 1
            # ⚠️ ast 的 lineno 指向 def 行, @staticmethod 在它**上面**
            while s0 - 1 >= 0 and nl[s0 - 1].lstrip().startswith("@"):
                s0 -= 1
            # ⚠️ 只并入紧邻的连续注释, 遇其他内容立即停
            while s0 - 1 >= 0 and nl[s0 - 1].lstrip().startswith("#"):
                s0 -= 1
            kill.update(range(s0, g.end_lineno))
    print(f"删除区间 {len(kill)} 行")

    # ---- ⑥ 菜单项改 lambda 延迟绑定 ----
    # ⚠️⚠️ **必须在群外引用改写之前**做! 否则 command=self.py_file_new
    #   已被改成 self.pyc.file_new, 锚点就找不到了(踩过一次)。
    #   菜单项那一行**不一定以 command= 结尾**(可能带 accelerator 等参数),
    #   故只替换 `command=self.<名>` 片段, 保留其余参数与右括号。
    nl_m = "\n".join(nl)
    for m in MENU_DEFER:
        _o = f"command=self.{m}"
        _n = f'command=lambda _m="{m}": self.pyc.{RENAME[m]}()'
        if _o in nl_m:
            nl_m = nl_m.replace(_o, _n, 1)
            print(f"  菜单项延迟绑定: {m}")
        else:
            print(f"  X 菜单项未匹配: {m}")
            return 1
    nl = nl_m.split("\n")

    # ---- ⑥ 群外引用改写（排除被删行段）----
    # 属性 -> self.pyc.X ; 方法 -> self.pyc.<新名>
    attr_pat = re.compile(r"\bself\.(" + "|".join(PAGE_VARS) + r")\b")
    meth_map = {n: RENAME.get(n, n) for n in MOVED}
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        ln, k = attr_pat.subn(r"self.pyc.\1", ln)
        n_ref += k
        for old, new in meth_map.items():
            if old == new:
                continue
            ln, k = re.subn(rf"\bself\.{re.escape(old)}\b",
                            f"self.pyc.{new}", ln)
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
                  "from dynanasys.gui_pyconsole import PyConsolePanel"
                  "      # 通用计算页")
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
