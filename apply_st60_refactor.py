# -*- coding: utf-8 -*-
"""把「绘图设置」页搬进 StylePanel（dynsys60 · 2.0 分数阶）。

迁移 6 个方法 + 18 个控件；`_collect_style` 拆成本页 `collect()`，
App 侧退化为**合并层**（约 30 行）—— **方案 A 闭环的最后一环**。

## 拆分设计
原 `_collect_style`（68 行）读三处：
  ① 本页 8 个字段 + 坐标轴 + 曲线   → `StylePanel.collect()`
  ② 基础分析页 9 项散点样式          → `AnalysisPanel.scatter_style()`
  ③ 扩展分析页 2 个色区              → `ExtPanel.pl_colors()`
拆分后 App 侧只做合并，**对外签名与 PlotStyle 返回值完全不变**。

## 哪些方法搬走
  _build_style_tab / on_style_load / on_style_save / on_style_reset /
  on_style_preview / _load_style_into_widgets
`_collect_style` **不搬** —— 它留在 App 作合并层（不是漏网，是设计）。

## 哪些方法群外被调
  on_style_load / on_style_save / on_style_reset  → 菜单项（延迟绑定）
  on_style_preview                               → 面板内 + 外部一处
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys2.0重构/dynsys60")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_style.py"
MARK = "    # @@BODY@@"

# 搬到面板的方法（_collect_style 故意不在其中）
MOVED = ("_build_style_tab", "on_style_load", "on_style_save",
         "on_style_reset", "on_style_preview", "_load_style_into_widgets",
         # ↓ 这两个虽是 App 方法, 但**只被本页用** —— 一并搬走
         "_rebuild_series_rows", "_on_palette_changed")
RENAME = {
    "_build_style_tab": "build",
    "_rebuild_series_rows": "_rebuild_series_rows",
    "_on_palette_changed": "_on_palette_changed",
    "on_style_load": "load",
    "on_style_save": "save",
    "on_style_reset": "reset",
    "on_style_preview": "preview",
    "_load_style_into_widgets": "load_into_widgets",
}
# 本页直接创建的控件 / 状态
OWN_VARS = ("_axis_rows", "_series_parent", "_series_rows", "_style_left",
             "_style_nb", "_style_paned", "_style_preview", "_style_tab",
             "style_bg", "style_font", "style_grid", "style_legend_pos",
             "style_linestyles", "style_markers", "style_palette",
             "style_palette_note", "style_preview_label", "style_status")
# 数值类样式变量（由 _grid_row 之类创建? 实测在 App 上）
APP_STYLE_VARS = ("style_font_size_var", "style_line_width_var",
                   "style_axes_lw_var")
CALL_PREFIX = "self._build_style_tab(nb)"
NEW_CALL = "self.style = StylePanel(self, nb)"
APP_DEPS = ("_log",)
APP_ATTRS = ()
STATIC_METHODS = ()
LAZY = ("_style_sample_figs",)   # run_gui 顶层函数, 惰性 import 避免循环依赖
MODULE_CONSTS = ()
IMP_ANCHOR = "from dynanasys.engine import CancelToken"
# ⚠️ 「恢复默认/导入配置/导出配置/预览效果」四个按钮**在 _build_style_tab
#    内部**(本页自建工具栏), 会**跟着面板一起搬走** —— 不在 App 侧,
#    所以**不需要** lambda 延迟绑定(与 pyconsole 的菜单项不同)。
MENU_DEFER = ()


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

    # ---- ⓪ 前置: App._collect_style 改为合并层 ----
    # 原 68 行的聚合器拆成: 本页 collect() + 两个已有出口。
    # ⚠️ 用 **AST 行号** 定位并整段替换, 不用文本切分 ——
    #    docstring 里的引号会干扰文本切割(切坏了 docstring)。
    _tree0 = ast.parse(src)
    _cls0 = next(n for n in _tree0.body
                 if isinstance(n, ast.ClassDef) and n.name == "App")
    _f0 = next(x for x in _cls0.body
               if isinstance(x, ast.FunctionDef)
               and x.name == "_collect_style")
    _l0 = src.split("\n")
    _new_cs = [
        '    def _collect_style(self):',
        '        """把界面上的绘图设置收集成一个 PlotStyle 对象',
        '',
        '        三块面板出口合并（方案A）:',
        '          StylePanel.collect()             本页全局基准+坐标轴+曲线',
        '          AnalysisPanel.scatter_style()   基础分析页散点图样式',
        '          ExtPanel.pl_colors()             扩展分析页参数平面色区',
        '        对外返回值与旧版完全一致。',
        '        """',
        '        st = self.style.collect()',
        '',
        '        # 散点图(庞加莱/分岔)的点型/颜色/大小; 大小空/非法 -> None(内置默认)',
        '        _sc = self.analysis.scatter_style()',
        '        st.pc_marker = _sc["pc_marker"]',
        '        st.pc_color = _sc["pc_color"]        # 空=跟随配色方案',
        '        st.pc_size = _sc["pc_size"]',
        '        st.bf_marker = _sc["bf_marker"]',
        '        st.bf_color = _sc["bf_color"]',
        '        st.bf_size = _sc["bf_size"]',
        '        # 分岔图·初值点2 (v2.6.3): 留空 = 沿用初值点1/内置默认',
        '        st.bf_marker2 = _sc["bf_marker2"]',
        '        st.bf_color2 = _sc["bf_color2"]',
        '        st.bf_size2 = _sc["bf_size2"]',
        '        # 参数平面负/正两块色区的颜色 (v1.5.2): 留空 = 内置色标',
        '        st.pl_neg_color, st.pl_pos_color = self.ext.pl_colors()',
        '        return st',
    ]
    _l0[_f0.lineno - 1:_f0.end_lineno] = _new_cs
    src = "\n".join(_l0)
    lines = src.split("\n")
    print("前置: _collect_style 已改为合并层")

    # ---- ① 提取 + 改名 ----
    tree = ast.parse(src)
    cls = next(n for n in tree.body
               if isinstance(n, ast.ClassDef) and n.name == "App")
    funcs = {f.name: f for f in cls.body if isinstance(f, ast.FunctionDef)}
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
        for d in APP_DEPS:
            t, k = re.subn(rf"\bself\.{re.escape(d)}\b", f"self.app.{d}", t)
            n_dep += k
        for a in APP_ATTRS:
            t, k = re.subn(rf"\bself\.{re.escape(a)}\b", f"self.app.{a}", t)
            n_dep += k
        for v in APP_STYLE_VARS:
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
    # ---- ④b 惰性 import: run_gui 顶层函数, 模块级 import 会成环 ----
    #   放**docstring 之后**、**每个用到它的方法都插**。
    if LAZY:
        blines = body.split("\n")
        TRIPLE = ('"' * 3, "'" * 3)
        for fn in LAZY:
            users = [nm for nm, _, t in parts
                     if re.search(rf"\b{re.escape(fn)}\(", t)]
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
    print(f"gui_style.py: "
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
    print(f"调用点 L{ci[0] + 1} -> StylePanel")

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
    app_pat = re.compile(r"\bself\.(" + "|".join(APP_STYLE_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        ln, k = own_pat.subn(r"self.style.\1", ln)
        n_ref += k
        # style_* 数值变量留在 App 上, 群外保持 self.<name>
        ln, k = app_pat.subn(r"self.\1", ln)
        n_ref += k
        for old, new in RENAME.items():
            if old == new:
                continue
            ln, k = re.subn(rf"\bself\.{re.escape(old)}\b",
                            f"self.style.{new}", ln)
            n_ref += k
        nl[i] = ln
    print(f"群外引用改写 {n_ref} 处")

    out = "\n".join(ln for i, ln in enumerate(nl) if i not in kill)

    # ---- ⑨ import 插入 ----
    olines = out.split("\n")
    imp = [i for i, ln in enumerate(olines) if ln.startswith(IMP_ANCHOR)]
    if len(imp) != 1:
        print(f"X import 锚点失败 ({len(imp)} 处)")
        return 1
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_style import StylePanel"
                  "          # 绘图设置页")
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
