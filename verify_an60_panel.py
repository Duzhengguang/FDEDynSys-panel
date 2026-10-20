# -*- coding: utf-8 -*-
"""AnalysisPanel 行为锁定测试（dynsys60 · 2.0 分数阶）。

本页是 60 里控件数最多的一页：16 个直接创建 + 35 个 `_grid_row` 生成。

**重点锁定样式出口**（方案 A 第三块）：`scatter_style()` /
`set_scatter_style()` —— 9 项散点图样式。App 的 `_collect_style` 与
`_load_style_into_widgets` 必须经它们，**对外接口零变化**。

⚠️ 归属分两组（运行时实测）：
  App 上   pc_marker / pc_size / bf_marker / bf_size
           （由 App._grid_row 创建，_grid_row 被 4 页共用必须留 App）
  本面板上 pc_color / bf_color / bf_marker2 / bf_color2 / bf_size2
"""
from __future__ import annotations

import ast
import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import run_gui as G  # noqa: E402

MOVED = ("_build_analysis_tab",)
OWN_WIDGETS = ("bf_color2_var", "bf_color_var", "bf_marker2_var",
               "bf_size2_var", "cb_fast", "do_bifurcation", "do_lyapunov",
               "do_phase2d", "do_phase3d", "do_poincare", "do_time",
               "outdir_var", "pc_color_var", "phase3d_spec_var", "save_var",
               "share_limits_var")
GRID_WIDGETS = (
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
# 六个任务开关: 实测默认 —— 时序图与相图是基础功能, 默认开
DEFAULT_ON = ("do_time", "do_phase2d", "do_phase3d")
DEFAULT_OFF = ("do_poincare", "do_bifurcation", "do_lyapunov")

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
    refactored = "from dynanasys.gui_analysis" in src
    if refactored:
        check("App 侧已无 _build_analysis_tab",
              "_build_analysis_tab" not in methods)
        gp = os.path.join(_ROOT, "dynanasys", "gui_analysis.py")
        check("gui_analysis.py 存在", os.path.exists(gp))
        gsrc = open(gp, encoding="utf-8").read()
        check("含 AnalysisPanel 类", "class AnalysisPanel(Panel)" in gsrc)
        check("声明 tag/prefix",
              'tag = "analysis"' in gsrc and 'prefix = "analysis_"' in gsrc)
        pcls = next((n for n in ast.parse(gsrc).body
                     if isinstance(n, ast.ClassDef)
                     and n.name == "AnalysisPanel"), None)
        pm = sorted(f.name for f in pcls.body
                    if isinstance(f, ast.FunctionDef)) if pcls else []
        for m in ("build", "scatter_style", "set_scatter_style"):
            check(f"AnalysisPanel.{m} 存在", m in pm)
        bare = [w for w in GRID_WIDGETS
                if f"self.{w}" in gsrc and f"self.app.{w}" not in gsrc]
        check("_grid_row 控件全部经 self.app. 访问", not bare,
              f"裸访问: {bare[:4]}" if bare else "")
        check("App 侧不再直摸 pc_color_var", "self.pc_color_var" not in src)
        check("App 侧走 scatter_style() 出口",
              "self.analysis.scatter_style()" in src)
        # 导入路径(本页样式回填)在 gui_style.py 的 StylePanel.load_into_widgets,
        # 不再留在 run_gui.py —— 故查 gui_style.py 而非 src。
        gp_style = os.path.join(_ROOT, "dynanasys", "gui_style.py")
        gssrc = open(gp_style, encoding="utf-8").read() \
            if os.path.exists(gp_style) else ""
        check("样式导入经 set_scatter_style() 出口",
              "set_scatter_style(" in gssrc
              and "self.app.analysis" in gssrc)
        # ⚠️ num() 收的是**变量对象**, 不是 .get 方法
        check("num() 收变量对象(不是 .get 方法)",
              "num(a.pc_size_var, None)" in gsrc
              and "num(a.pc_size_var.get," not in gsrc)
    else:
        check("基线态: App 有 _build_analysis_tab",
              "_build_analysis_tab" in methods)

    # ---- 2. 控件 ----
    from tkinter import messagebox
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showerror = lambda *a, **k: None

    app = G.App()
    app.update()
    panel = getattr(app, "analysis", app)

    own_missing = [w for w in OWN_WIDGETS if not hasattr(panel, w)]
    check(f"{len(OWN_WIDGETS)} 个本页控件齐全", not own_missing,
          f"缺 {own_missing}" if own_missing else "")
    grid_missing = [w for w in GRID_WIDGETS if not hasattr(app, w)]
    check(f"{len(GRID_WIDGETS)} 个 _grid_row 控件在 App 上", not grid_missing,
          f"缺 {grid_missing}" if grid_missing else "")

    # ---- 3. 任务开关默认值（实测校准）----
    for v in DEFAULT_ON:
        check(f"{v} 默认 True", getattr(panel, v).get() is True,
              f"{getattr(panel, v).get()!r}")
    for v in DEFAULT_OFF:
        check(f"{v} 默认 False", getattr(panel, v).get() is False,
              f"{getattr(panel, v).get()!r}")

    # ---- 4. 样式出口往返（本页核心契约）----
    sc = panel.scatter_style if hasattr(panel, "scatter_style") \
        else (lambda: {})
    ss = panel.set_scatter_style if hasattr(panel, "set_scatter_style") \
        else (lambda **k: None)
    NEW = dict(pc_marker="方块", pc_color="红", pc_size=3.5,
               bf_marker="三角", bf_color="蓝", bf_size=2.0,
               bf_marker2="叉", bf_color2="绿", bf_size2=1.0)
    ss(**NEW)
    app.update()
    got = sc()
    check("scatter_style 9 项齐全", len(got) == 9, f"{len(got)} 项")
    bad = {k: (got.get(k), v) for k, v in NEW.items() if got.get(k) != v}
    check("回填后 9 项全部一致", not bad, f"不一致: {bad}")
    st = app._collect_style()
    check("_collect_style 能读到回填值",
          getattr(st, "pc_marker", "") == "方块"
          and getattr(st, "pc_color", "") == "红"
          and getattr(st, "pc_size", None) == 3.5
          and getattr(st, "bf_size", None) == 2.0
          and getattr(st, "bf_size2", None) == 1.0,
          f"pc_marker={getattr(st,'pc_marker',None)!r} "
          f"pc_size={getattr(st,'pc_size',None)!r} "
          f"bf_size={getattr(st,'bf_size',None)!r}")

    # 复原
    ss(pc_marker="点", pc_color="", pc_size=None, bf_marker="圆圈",
       bf_color="", bf_size=None, bf_marker2="", bf_color2="", bf_size2=None)
    app.update()
    st2 = app._collect_style()
    check("复原后 _collect_style 读到默认值",
          getattr(st2, "pc_marker", "") == "点"
          and getattr(st2, "pc_size", None) is None,
          f"pc_marker={getattr(st2,'pc_marker',None)!r} "
          f"pc_size={getattr(st2,'pc_size',None)!r}")

    # ---- 5. 跨面板读取：_collect_config 能读到任务开关 ----
    cfg = app._collect_config()
    vals = {v: getattr(cfg, v, None) for v in
            ("do_time", "do_phase2d", "do_phase3d", "do_poincare",
             "do_bifurcation", "do_lyapunov")}
    check("_collect_config 能读到 6 个任务开关",
          all(v is not None for v in vals.values()), f"{vals}")
    panel.do_poincare.set(True)
    cfg2 = app._collect_config()
    check("勾选 do_poincare 后读到 True",
          getattr(cfg2, "do_poincare") is True,
          f"do_poincare={getattr(cfg2, 'do_poincare')}")
    panel.do_poincare.set(False)
    cfg3 = app._collect_config()
    check("取消后回到 False", getattr(cfg3, "do_poincare") is False,
          f"do_poincare={getattr(cfg3, 'do_poincare')}")

    # ---- 6. DEFAULT_OUTDIR 归属 ----
    if refactored:
        check("DEFAULT_OUTDIR 在面板上（类属性）",
              hasattr(panel, "DEFAULT_OUTDIR")
              and bool(getattr(panel, "DEFAULT_OUTDIR")))
        check("App 侧引用走 self.analysis.DEFAULT_OUTDIR",
              "self.analysis.DEFAULT_OUTDIR" in src
              and "or DEFAULT_OUTDIR" not in src)

    # ---- 7. 页签 ----
    nb = getattr(app, "nb", None)
    if nb is None:
        for w_ in app.winfo_children():
            if w_.winfo_class() == "TNotebook":
                nb = w_
                break
    if nb is not None:
        titles = [nb.tab(i, "text") for i in range(nb.index("end"))]
        check("基础性分析页已注册", "基础性分析" in titles, f"{titles}")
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
