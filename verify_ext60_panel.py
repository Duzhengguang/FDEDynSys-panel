# -*- coding: utf-8 -*-
"""ExtPanel 行为锁定测试（dynsys60 · 2.0 分数阶）。

本页含四类扩展分析：功率谱 / 吸引子盆 / 双参数扫描 / 盒计数维。

**重点锁定样式出口**（方案 A 的一块）：`pl_colors()` / `set_pl_colors()`
—— App 的 `_collect_style` 与 `_load_style_into_widgets` 必须经它们，
不再直摸本页控件。**对外接口零变化**（PlotStyle 返回值不变）。

控件归属（runtime 实测）：
  本页直接创建 9 个: do_power/do_basin/do_boxdim/do_scan2d 四个任务开关
                       + pl_*_color_var/_cb 四个色区控件 + pw_style_cols
  仍在 App 上 26 个: 由 App._grid_row 创建（_grid_row 被 4 页共用）
"""
from __future__ import annotations

import ast
import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import run_gui as G  # noqa: E402

MOVED = ("_build_ext_tab",)
OWN_WIDGETS = ("do_power", "do_basin", "do_boxdim", "do_scan2d",
               "pl_neg_color_cb", "pl_neg_color_var",
               "pl_pos_color_cb", "pl_pos_color_var", "pw_style_cols")
GRID_WIDGETS = (
    "basin_dt_var", "basin_nx_var", "basin_ny_var", "basin_plane_var",
    "basin_range_var", "basin_ttrans_var",
    "boxdim_nsizes_var", "boxdim_sat_var", "boxdim_vars_var",
    "pw_var_var", "pw_xrange_var", "pw_yrange_var",
    "scan_dir_cb", "scan_dir_var", "scan_dt_var",
    "scan_metric_cb", "scan_metric_var", "scan_n1_var", "scan_n2_var",
    "scan_p1_var", "scan_p2_var", "scan_plane_var", "scan_record_var",
    "scan_ttrans_var", "scan_v1_var", "scan_v2_var",
)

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
    refactored = "from dynanasys.gui_ext" in src
    if refactored:
        check("App 侧已无 _build_ext_tab", "_build_ext_tab" not in methods)
        gp = os.path.join(_ROOT, "dynanasys", "gui_ext.py")
        check("gui_ext.py 存在", os.path.exists(gp))
        gsrc = open(gp, encoding="utf-8").read()
        check("含 ExtPanel 类", "class ExtPanel(Panel)" in gsrc)
        check("声明 tag/prefix",
              'tag = "ext"' in gsrc and 'prefix = "ext_"' in gsrc)
        pcls = next((n for n in ast.parse(gsrc).body
                     if isinstance(n, ast.ClassDef)
                     and n.name == "ExtPanel"), None)
        pm = sorted(f.name for f in pcls.body
                    if isinstance(f, ast.FunctionDef)) if pcls else []
        for m in ("build", "pl_colors", "set_pl_colors"):
            check(f"ExtPanel.{m} 存在", m in pm)
        # _grid_row 生成的控件须经 self.app.
        bare = [w for w in GRID_WIDGETS
                if f"self.{w}" in gsrc and f"self.app.{w}" not in gsrc]
        check("_grid_row 控件全部经 self.app. 访问", not bare,
              f"裸访问: {bare[:4]}" if bare else "")
        # App 侧不得再直摸本页控件
        check("App 侧不再直摸 pl_*_color_var",
              "self.pl_pos_color_var" not in src
              and "self.pl_neg_color_var" not in src)
        # App 侧须走样式出口
        check("App 侧走 pl_colors() 出口",
              "self.ext.pl_colors()" in src)
        # 导入路径(本页样式回填)在 gui_style.py 的 StylePanel.load_into_widgets,
        # 不再留在 run_gui.py —— 故查 gui_style.py 而非 src。
        gp_style = os.path.join(_ROOT, "dynanasys", "gui_style.py")
        gssrc = open(gp_style, encoding="utf-8").read() \
            if os.path.exists(gp_style) else ""
        check("样式导入经 set_pl_colors() 出口",
              "set_pl_colors(" in gssrc
              and "self.app.ext" in gssrc)
    else:
        check("基线态: App 有 _build_ext_tab", "_build_ext_tab" in methods)

    # ---- 2. 控件 ----
    from tkinter import messagebox
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showerror = lambda *a, **k: None

    app = G.App()
    app.update()
    panel = getattr(app, "ext", app)

    own_missing = [w for w in OWN_WIDGETS if not hasattr(panel, w)]
    check(f"{len(OWN_WIDGETS)} 个本页控件齐全", not own_missing,
          f"缺 {own_missing}" if own_missing else "")

    grid_missing = [w for w in GRID_WIDGETS if not hasattr(app, w)]
    check(f"{len(GRID_WIDGETS)} 个 _grid_row 控件在 App 上", not grid_missing,
          f"缺 {grid_missing}" if grid_missing else "")

    # ---- 3. 任务开关默认值 ----
    for v in ("do_power", "do_basin", "do_boxdim", "do_scan2d"):
        check(f"{v} 默认 False", getattr(panel, v).get() is False,
              f"{getattr(panel, v).get()!r}")

    # ---- 4. 样式出口往返（本页核心契约）----
    pc = panel.pl_colors if hasattr(panel, "pl_colors") \
        else (lambda: (app.pl_neg_color_var.get().strip(),
                       app.pl_pos_color_var.get().strip()))
    sp = panel.set_pl_colors if hasattr(panel, "set_pl_colors") \
        else (lambda n="", p="": (app.pl_neg_color_var.set(n or ""),
                                  app.pl_pos_color_var.set(p or "")))
    check("初始为空", pc() == ("", ""), f"{pc()}")

    sp("#112233", "#445566")
    app.update()
    check("回填后 pl_colors 返回正确值", pc() == ("#112233", "#445566"), f"{pc()}")
    st = app._collect_style()
    check("_collect_style 能读到回填值",
          getattr(st, "pl_neg_color", "") == "#112233"
          and getattr(st, "pl_pos_color", "") == "#445566",
          f"neg={getattr(st,'pl_neg_color',None)!r} "
          f"pos={getattr(st,'pl_pos_color',None)!r}")

    sp("", "")
    app.update()
    check("清空后 pl_colors 返回空", pc() == ("", ""), f"{pc()}")
    st2 = app._collect_style()
    check("_collect_style 读到空值",
          getattr(st2, "pl_neg_color", "") == ""
          and getattr(st2, "pl_pos_color", "") == "",
          f"neg={getattr(st2,'pl_neg_color',None)!r}")

    # ---- 5. 跨面板读取：_collect_config 能读到 4 个开关 ----
    cfg = app._collect_config()
    vals = {k: getattr(cfg, k, None) for k in
            ("do_power", "do_basin", "do_boxdim", "do_scan2d")}
    check("_collect_config 能读到 4 个任务开关",
          all(v is not None for v in vals.values()), f"{vals}")
    check("默认均为 False", not any(vals.values()), f"{vals}")
    panel.do_power.set(True)
    cfg2 = app._collect_config()
    check("勾选 do_power 后读到 True",
          getattr(cfg2, "do_power") is True,
          f"do_power={getattr(cfg2, 'do_power')}")
    panel.do_power.set(False)
    cfg3 = app._collect_config()
    check("取消后回到 False", getattr(cfg3, "do_power") is False,
          f"do_power={getattr(cfg3, 'do_power')}")

    # ---- 6. 页签 ----
    nb = getattr(app, "nb", None)
    if nb is None:
        for w_ in app.winfo_children():
            if w_.winfo_class() == "TNotebook":
                nb = w_
                break
    if nb is not None:
        titles = [nb.tab(i, "text") for i in range(nb.index("end"))]
        check("扩展分析页已注册", "扩展分析" in titles, f"{titles}")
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
