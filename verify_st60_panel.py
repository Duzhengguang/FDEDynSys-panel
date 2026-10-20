# -*- coding: utf-8 -*-
"""StylePanel 行为锁定测试（dynsys60 · 2.0 分数阶）。

本页是**方案 A 闭环的最后一环**：绘图设置页的全局基准 + 坐标轴 + 曲线。

**重点锁定三块样式出口**：
```
StylePanel.collect()             本页 8 字段 + 坐标轴 + 曲线
AnalysisPanel.scatter_style()   基础分析页 9 项散点样式
ExtPanel.pl_colors()            扩展分析页 2 个色区
        ↓
App._collect_style()             约 30 行合并层
```
**对外接口零变化** —— PlotStyle 返回值与旧版完全一致。

⚠️ 本页有一个**修复过的既存缺陷**：`style_font_size_var` /
`style_line_width_var` / `style_axes_lw_var` 三个数值变量，
在原代码里由 `setattr(self, key + "_var", var)` 建在 **App** 上；
搬到面板后随面板走。原代码里它们只被 `_collect_style` /
`_load_style_into_widgets` 读写，**界面上有 Spinbox 控件**
（字号 / 曲线线宽 / 轴线宽），所以是真能改的 —— 本测试锁定这三项
**真的生效**（不是被 try/except 吞掉的 None）。
"""
from __future__ import annotations

import ast
import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import run_gui as G  # noqa: E402

MOVED = ("_build_style_tab", "on_style_load", "on_style_save",
         "on_style_reset", "on_style_preview", "_load_style_into_widgets",
         "_rebuild_series_rows", "_on_palette_changed")
OWN_WIDGETS = ("_axis_rows", "_series_parent", "_series_rows", "_style_left",
               "_style_nb", "_style_paned", "_style_preview", "_style_tab",
               "style_bg", "style_font", "style_grid", "style_legend_pos",
               "style_linestyles", "style_markers", "style_palette",
               "style_palette_note", "style_preview_label", "style_status",
               "style_font_size_var", "style_line_width_var",
               "style_axes_lw_var")

_results = []


def check(name, ok, detail=""):
    _results.append((name, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}"
          + (f"  {detail}" if detail and not ok else ""), flush=True)


def main():
    src = open(os.path.join(_ROOT, "run_gui.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    cls = next(n for n in tree.body
               if isinstance(n, ast.ClassDef) and n.name == "App")
    methods = sorted(f.name for f in cls.body if isinstance(f, ast.FunctionDef))

    # ---- 1. 静态结构 ----
    refactored = "from dynanasys.gui_style" in src
    if refactored:
        left = [m for m in MOVED if m in methods]
        check("App 侧已无本页方法", not left,
              f"残留 {left}" if left else f"{len(MOVED)} 个全移出")
        check("App 侧保留 _collect_style（合并层，不是漏网）",
              "_collect_style" in methods)
        gp = os.path.join(_ROOT, "dynanasys", "gui_style.py")
        check("gui_style.py 存在", os.path.exists(gp))
        gsrc = open(gp, encoding="utf-8").read()
        check("含 StylePanel 类", "class StylePanel(Panel)" in gsrc)
        check("声明 tag/prefix",
              'tag = "style"' in gsrc and 'prefix = "style_"' in gsrc)
        pcls = next((n for n in ast.parse(gsrc).body
                     if isinstance(n, ast.ClassDef)
                     and n.name == "StylePanel"), None)
        pm = sorted(f.name for f in pcls.body
                    if isinstance(f, ast.FunctionDef)) if pcls else []
        for m in ("build", "collect", "load", "save", "reset", "preview",
                  "load_into_widgets"):
            check(f"StylePanel.{m} 存在", m in pm)
        # 兄弟面板引用必须经 self.app.
        check("兄弟面板引用经 self.app.",
              "self.analysis.set_scatter_style" not in gsrc
              and "self.app.analysis.set_scatter_style" in gsrc
              and "self.app.ext.set_pl_colors" in gsrc)
        # 合并层应调三块出口
        check("合并层调 style.collect()", "self.style.collect()" in src)
        check("合并层调 analysis.scatter_style()",
              "self.analysis.scatter_style()" in src)
        check("合并层调 ext.pl_colors()", "self.ext.pl_colors()" in src)
    else:
        check("基线态: App 有 _build_style_tab",
              "_build_style_tab" in methods)

    # ---- 2. 控件 ----
    from tkinter import messagebox
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showerror = lambda *a, **k: None
    messagebox.showwarning = lambda *a, **k: None

    app = G.App()
    app.update()
    panel = getattr(app, "style", app)

    missing = [w for w in OWN_WIDGETS if not hasattr(panel, w)]
    check(f"{len(OWN_WIDGETS)} 个本页控件/状态齐全", not missing,
          f"缺 {missing}" if missing else "")

    # ---- 3. collect() 产出 ----
    col = panel.collect if hasattr(panel, "collect") else None
    st = app._collect_style()
    check("_collect_style 返回 PlotStyle",
          hasattr(st, "palette") and hasattr(st, "axis_styles"))
    check("坐标轴样式非空", len(st.axis_styles) > 0, f"{len(st.axis_styles)}")
    check("曲线样式非空", len(st.series_styles) > 0, f"{len(st.series_styles)}")

    # ---- 4. ⚠️ 三个数值项**真的生效**（原代码被 try/except 吞成默认）----
    check("font_size 读得到真实值", isinstance(st.font_size, float)
          and st.font_size > 0, f"{st.font_size!r}")
    check("line_width 读得到真实值", isinstance(st.line_width, float)
          and st.line_width > 0, f"{st.line_width!r}")
    check("axes_linewidth 读得到真实值", isinstance(st.axes_linewidth, float)
          and st.axes_linewidth > 0, f"{st.axes_linewidth!r}")

    # 改值 -> collect 应反映
    try:
        panel.style_font_size_var.set("18")
        panel.style_line_width_var.set("2.5")
        app.update()
        st2 = app._collect_style()
        check("改字号后 collect 反映", st2.font_size == 18.0,
              f"{st2.font_size!r}")
        check("改线宽后 collect 反映", st2.line_width == 2.5,
              f"{st2.line_width!r}")
    except Exception as exc:  # noqa: BLE001
        check("改数值项后 collect 反映", False, f"{type(exc).__name__}: {exc}")

    # ---- 5. 样式出口三态往返 ----
    ss = panel.load_into_widgets if hasattr(panel, "load_into_widgets") \
        else None
    if ss is not None:
        st3 = app._collect_style()
        ss(st3)
        app.update()
        st4 = app._collect_style()
        check("load_into_widgets 往返一致",
              st4.font_size == st3.font_size
              and st4.line_width == st3.line_width
              and st4.palette == st3.palette,
              f"font {st3.font_size}->{st4.font_size}")
        # 复原
        panel.style_font_size_var.set("12")
        panel.style_line_width_var.set("1")
        panel.style_axes_lw_var.set("1.4")
        app.update()

    # ---- 6. reset 恢复默认 ----
    rs = panel.reset if hasattr(panel, "reset") else None
    if rs is not None:
        try:
            rs()
            app.update()
            st5 = app._collect_style()
            check("reset 后回到内置默认",
                  st5.font_size == 12.0 and st5.line_width == 1.0,
                  f"font={st5.font_size!r} lw={st5.line_width!r}")
        except Exception as exc:  # noqa: BLE001
            check("reset 后回到内置默认", False, f"{type(exc).__name__}: {exc}")

    # ---- 7. 改本页控件后 collect 实时反映 ----
    try:
        panel.style_palette.set("浅灰")
        app.update()
        st6 = app._collect_style()
        check("改配色方案后 collect 反映", st6.palette == "浅灰",
              f"{st6.palette!r}")
        panel.style_grid.set(True)
        app.update()
        st7 = app._collect_style()
        check("改显示网格后 collect 反映", st7.show_grid is True,
              f"{st7.show_grid!r}")
    except Exception as exc:  # noqa: BLE001
        check("改本页控件后 collect 反映", False, f"{type(exc).__name__}: {exc}")

    # ---- 8. 页签 ----
    nb = getattr(app, "nb", None)
    if nb is None:
        for w_ in app.winfo_children():
            if w_.winfo_class() == "TNotebook":
                nb = w_
                break
    if nb is not None:
        titles = [nb.tab(i, "text") for i in range(nb.index("end"))]
        check("绘图设置页已注册", "绘图设置" in titles, f"{titles}")
    else:
        check("找到 Notebook", False, "未找到")

    app.destroy()

    npass = sum(1 for _, ok, _ in _results if ok)
    nfail = len(_results) - npass
    print(f"\n结果: {npass}/{len(_results)} 通过")
    if nfail:
        for nm, ok, d in _results:
            if not ok:
                print(f"  - {nm}  {d}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
