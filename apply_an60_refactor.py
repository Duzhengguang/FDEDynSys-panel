# -*- coding: utf-8 -*-
"""把「基础性分析」页搬进 AnalysisPanel（dynsys60 · 2.0 分数阶）。

迁移 `_build_analysis_tab` 184 行 + 16 个本页直接创建的控件。
35 个 `_grid_row` 生成的控件仍留在 App（`_grid_row` 被 4 页共用）。

样式出口 scatter_style() / set_scatter_style() 已在骨架里写好，
App 侧 `_collect_style` / `_load_style_into_widgets` 已改走它们
（本次任务的前置步骤）。

⚠️ 两条易错规则（本次踩过）：
  ① `_grid_row` 生成的控件**群外不能改写** —— 它们留在 App 上，
     群外保持 `self.<name>`；只在本页面板内改成 `self.app.<name>`。
  ② `_grid_row` 生成的控件名带 `_var`/`_cb` 后缀，不是 key 本身。
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys2.0重构/dynsys60")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_analysis.py"
MARK = "    # @@BODY@@"

MOVED = ("_build_analysis_tab",)
RENAME = {"_build_analysis_tab": "build"}
# 本页**直接创建**的控件（随面板走）
OWN_VARS = ("bf_color2_var", "bf_color_var", "bf_marker2_var", "bf_size2_var",
             "cb_fast", "do_bifurcation", "do_lyapunov", "do_phase2d",
             "do_phase3d", "do_poincare", "do_time", "outdir_var",
             "pc_color_var", "phase3d_spec_var", "save_var",
             "share_limits_var")
# `_grid_row` 生成的控件（仍在 App 上；实测 35 个）
GRID_VARS = (
    "bf_dt_var", "bf_marker_cb", "bf_marker_var", "bf_method_cb",
    "bf_method_var", "bf_mode_cb", "bf_mode_var", "bf_param_cb",
    "bf_param_var", "bf_size_var", "bf_start_var", "bf_steps_var",
    "bf_trans_var", "bf_xrange_var", "bf_yrange_var", "le_dt_var",
    "le_param_cb", "le_param_var", "le_start_var", "le_steps_var",
    "le_trans_var", "pc_dir_cb", "pc_dir_var", "pc_dt_var",
    "pc_marker_cb", "pc_marker_var", "pc_mode_cb", "pc_mode_var",
    "pc_plane_cb", "pc_plane_var", "pc_rec_cb", "pc_rec_var",
    "pc_size_var", "pc_trans_var", "pc_val_var",
)
CALL_PREFIX = "self._build_analysis_tab(nb)"
NEW_CALL = "self.analysis = AnalysisPanel(self, nb)"
APP_DEPS = ("on_pick_outdir",)
APP_ATTRS = ()
STATIC_METHODS = ()
LAZY = ()
IMP_ANCHOR = "from dynanasys.engine import CancelToken"
# 模块级常量(随本页一起搬走)
MODULE_CONSTS = ("DEFAULT_OUTDIR",)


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

    # ---- ⓪ 前置: App 侧改走样式出口(方案A) ----
    # 这一步**必须**在搬迁之前做, 否则 _collect_style 读的是已搬走的控件。
    # 放进脚本是为了让「回滚 -> 重跑脚本」一次到位, 不用手工补。
    _pre = [
        ("""        # 散点图(庞加莱/分岔)的点型/颜色/大小; 大小空/非法 -> None(内置默认)
        st.pc_marker = self.pc_marker_var.get().strip() or "点"
        st.pc_color = self.pc_color_var.get().strip()   # 空=跟随配色方案
        st.pc_size = num(self.pc_size_var.get, None)
        st.bf_marker = self.bf_marker_var.get().strip() or "圆圈"
        st.bf_color = self.bf_color_var.get().strip()
        st.bf_size = num(self.bf_size_var.get, None)
        # 分岔图·初值点2 (v2.6.3): 留空 = 沿用初值点1/内置默认
        st.bf_marker2 = self.bf_marker2_var.get().strip()
        st.bf_color2 = self.bf_color2_var.get().strip()
        st.bf_size2 = num(self.bf_size2_var.get, None)""",
         """        # 散点图(庞加莱/分岔)的点型/颜色/大小; 大小空/非法 -> None(内置默认)
        # 由基础性分析页自己提供 —— App 不再直接摸那边的控件
        _sc = self.analysis.scatter_style()
        st.pc_marker = _sc["pc_marker"]
        st.pc_color = _sc["pc_color"]        # 空=跟随配色方案
        st.pc_size = _sc["pc_size"]
        st.bf_marker = _sc["bf_marker"]
        st.bf_color = _sc["bf_color"]
        st.bf_size = _sc["bf_size"]
        # 分岔图·初值点2 (v2.6.3): 留空 = 沿用初值点1/内置默认
        st.bf_marker2 = _sc["bf_marker2"]
        st.bf_color2 = _sc["bf_color2"]
        st.bf_size2 = _sc["bf_size2"]"""),
        ("""        # 散点图(庞加莱/分岔)的点型/颜色/大小
        self.pc_marker_var.set(getattr(st, "pc_marker", "点"))
        self.pc_color_var.set(getattr(st, "pc_color", "黑") or "")
        _pc_sz = getattr(st, "pc_size", None)
        self.pc_size_var.set("" if _pc_sz is None else f"{_pc_sz:g}")
        self.bf_marker_var.set(getattr(st, "bf_marker", "圆圈"))
        self.bf_color_var.set(getattr(st, "bf_color", "黑") or "")
        _bf_sz = getattr(st, "bf_size", None)
        self.bf_size_var.set("" if _bf_sz is None else f"{_bf_sz:g}")
        # 分岔图·初值点2 (v2.6.3)
        self.bf_marker2_var.set(getattr(st, "bf_marker2", "") or "")
        self.bf_color2_var.set(getattr(st, "bf_color2", "") or "")
        _bf2_sz = getattr(st, "bf_size2", None)
        self.bf_size2_var.set("" if _bf2_sz is None else f"{_bf2_sz:g}")""",
         """        # 散点图(庞加莱/分岔)的点型/颜色/大小
        self.analysis.set_scatter_style(
            pc_marker=getattr(st, "pc_marker", "点"),
            pc_color=getattr(st, "pc_color", "黑") or "",
            pc_size=getattr(st, "pc_size", None),
            bf_marker=getattr(st, "bf_marker", "圆圈"),
            bf_color=getattr(st, "bf_color", "黑") or "",
            bf_size=getattr(st, "bf_size", None),
            bf_marker2=getattr(st, "bf_marker2", "") or "",
            bf_color2=getattr(st, "bf_color2", "") or "",
            bf_size2=getattr(st, "bf_size2", None))"""),
    ]
    for _o, _n in _pre:
        if _n in src:
            print("  前置已应用(跳过)")
            continue
        if _o not in src:
            print(f"X 前置锚点未找到:\n{_o[:70]}")
            return 1
        src = src.replace(_o, _n, 1)
        lines = src.split("\n")
    print("前置: App 侧已改走 scatter_style / set_scatter_style")

    # ---- ① 提取 + 改名 ----
    f = funcs["_build_analysis_tab"]
    _s = f.lineno - 1
    while _s - 1 >= 0 and lines[_s - 1].lstrip().startswith("@"):
        _s -= 1
    txt = "\n".join(lines[_s:f.end_lineno])
    txt = re.sub(r"^([ \t]*)def _build_analysis_tab\(self, nb\):",
                 r"\g<1>def build(self, nb):", txt, count=1, flags=re.M)
    parts = [["_build_analysis_tab", "build", txt]]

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

    # ---- ②b 模块级常量: 从 run_gui 删除, 写进面板骨架 ----
    # ⚠️ 用 AST 提取: 常量可能是**跨多行**的赋值
    #    (DEFAULT_OUTDIR = os.path.join(\n    ..., "output"))
    #    按行匹配只会取到第一行 -> 语法错误。
    const_texts = []
    _tree = ast.parse(src)
    for _node in _tree.body:
        if not isinstance(_node, ast.Assign):
            continue
        for _t in _node.targets:
            if isinstance(_t, ast.Name) and _t.id in MODULE_CONSTS:
                const_texts.append("\n".join(
                    src.split("\n")[_node.lineno - 1:_node.end_lineno]))
    _found = {c for c in MODULE_CONSTS
              if any(c in t.split("=")[0] for t in const_texts)}
    if _found != set(MODULE_CONSTS):
        print(f"X 未找到模块级常量: {set(MODULE_CONSTS) - _found}")
        return 1
    # 从 run_gui 删除这些常量的行段
    _kill = set()
    for _node in _tree.body:
        if isinstance(_node, ast.Assign):
            for _t in _node.targets:
                if isinstance(_t, ast.Name) and _t.id in MODULE_CONSTS:
                    _kill.update(range(_node.lineno - 1, _node.end_lineno))
    lines = [ln for i, ln in enumerate(lines) if i not in _kill]
    src = "\n".join(lines)
    if const_texts:
        print(f"搬走模块级常量: {', '.join(MODULE_CONSTS)}")

    # ---- ③ 填骨架 ----
    skel = OUT.read_text(encoding="utf-8")
    if MARK not in skel:
        print("X 骨架缺占位符")
        return 1
    body = "\n\n".join(t.rstrip() for _, _, t in parts)
    if const_texts:
        # 常量插在 class 定义之前
        _ci = skel.index("class AnalysisPanel(Panel):")
        skel = (skel[:_ci] + "\n".join(const_texts) + "\n\n\n"
                + skel[_ci:])
    OUT.write_text(skel.replace(MARK, body), encoding="utf-8")
    print(f"gui_analysis.py: "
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
    print(f"调用点 L{ci[0] + 1} -> AnalysisPanel")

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
        # 本页直接创建的控件 -> 指向面板
        ln, k = own_pat.subn(r"self.analysis.\1", ln)
        n_ref += k
        # ⚠️ grid 控件**留在 App 上**, 群外**不能**改写成 self.analysis.* ——
        #    那样 App 侧就找不到它们了(实测 pw_var_var 就是这样炸的)。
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
                  "from dynanasys.gui_analysis import AnalysisPanel"
                  "      # 基础性分析页")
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
