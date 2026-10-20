# -*- coding: utf-8 -*-
"""BifurcationPanel 行为锁定测试（dynsys60 · 2.0 分数阶）。

本页是**周期性分析**页（Tier A），含**引擎①②**：
  引擎① 周期区间扫描（bifscan）
  引擎② Newton 打靶 + Floquet 乘子精确定位（bifpoint）

边界：8 个方法 243 行 / 14 个直接创建控件 / 12 个 `_grid_row` 生成的控件
（**仍在 App 上** —— `_grid_row` 被 4 页共用必须留 App）。

**重点锁定倍周期标注的两个复选框**（方案 A 的功能，v1.15.0 加的）：
  `bif_mark`       「分岔图标注分岔点 (引擎②结果)」
  `bif_mark_pd_only`「└ 只标倍周期」
它们控制 `_collect_bif_marks()` 的返回值 → `AnalysisConfig.bf_marks`。
"""
from __future__ import annotations

import ast
import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import run_gui as G  # noqa: E402

MOVED = ("_build_bifurcation_tab", "on_bif_scan", "on_bif_refine",
         "on_bif_import", "on_bif_copy", "on_bif_stop",
         "_collect_bif_marks", "_set_bif_result", "_bif_running")
OWN_WIDGETS = ("_bif_refine_items", "_bif_result_text", "_bif_scan",
               "_bif_scan_text", "bif_btn", "bif_mark", "bif_mark_pd_cb",
               "bif_mark_pd_only", "bif_mu", "bif_only_sharp",
               "bif_refine_btn", "bif_result", "bif_stop_btn",
               "bifurcation_tab")
GRID_WIDGETS = (
    "bf_dt_var", "bf_marker_cb", "bf_marker_var", "bf_method_cb",
    "bf_method_var", "bf_mode_cb", "bf_mode_var", "bf_param_cb",
    "bf_param_var", "bf_size_var", "bf_start_var", "bf_steps_var",
    "bf_trans_var", "bf_xrange_var", "bf_yrange_var",
    "le_dt_var", "le_param_cb", "le_param_var", "le_start_var",
    "le_steps_var", "le_trans_var",
    "pc_dir_cb", "pc_dir_var", "pc_dt_var", "pc_marker_cb",
    "pc_marker_var", "pc_mode_cb", "pc_mode_var", "pc_plane_cb",
    "pc_plane_var", "pc_rec_cb", "pc_rec_var", "pc_size_var",
    "pc_trans_var", "pc_val_var",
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
    refactored = "from dynanasys.gui_bifurcation" in src
    if refactored:
        left = [m for m in MOVED if m in methods]
        check("App 侧已无本页方法", not left,
              f"残留 {left}" if left else f"{len(MOVED)} 个全移出")
        gp = os.path.join(_ROOT, "dynanasys", "gui_bifurcation.py")
        check("gui_bifurcation.py 存在", os.path.exists(gp))
        gsrc = open(gp, encoding="utf-8").read()
        check("含 BifurcationPanel 类",
              "class BifurcationPanel(Panel)" in gsrc)
        check("声明 tag/prefix",
              'tag = "bif"' in gsrc and 'prefix = "bif_"' in gsrc)
        pcls = next((n for n in ast.parse(gsrc).body
                     if isinstance(n, ast.ClassDef)
                     and n.name == "BifurcationPanel"), None)
        pm = sorted(f.name for f in pcls.body
                    if isinstance(f, ast.FunctionDef)) if pcls else []
        for m in ("build", "scan", "refine", "import_figs", "copy_figs",
                  "stop", "collect_marks", "set_result", "running"):
            check(f"BifurcationPanel.{m} 存在", m in pm)
        bare = [w for w in GRID_WIDGETS
                if f"self.{w}" in gsrc and f"self.app.{w}" not in gsrc]
        check("_grid_row 控件全部经 self.app. 访问", not bare,
              f"裸访问: {bare[:4]}" if bare else "")
    else:
        check("基线态: App 有 _build_bifurcation_tab",
              "_build_bifurcation_tab" in methods)

    # ---- 2. 控件 ----
    from tkinter import messagebox
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showerror = lambda *a, **k: None
    messagebox.showwarning = lambda *a, **k: None

    app = G.App()
    app.update()
    panel = getattr(app, "bif", app)

    own_missing = [w for w in OWN_WIDGETS if not hasattr(panel, w)]
    check(f"{len(OWN_WIDGETS)} 个本页控件/状态齐全", not own_missing,
          f"缺 {own_missing}" if own_missing else "")
    grid_missing = [w for w in GRID_WIDGETS if not hasattr(app, w)]
    check(f"{len(GRID_WIDGETS)} 个 _grid_row 控件在 App 上", not grid_missing,
          f"缺 {grid_missing}" if grid_missing else "")

    # ---- 3. 倍周期标注两个复选框的默认值（实测）----
    check("bif_mark 默认 False", panel.bif_mark.get() is False,
          f"{panel.bif_mark.get()!r}")
    check("bif_mark_pd_only 默认 False", panel.bif_mark_pd_only.get() is False,
          f"{panel.bif_mark_pd_only.get()!r}")
    check("bif_only_sharp 默认 True", panel.bif_only_sharp.get() is True,
          f"{panel.bif_only_sharp.get()!r}")
    check("bif_mu 默认 False", panel.bif_mu.get() is False,
          f"{panel.bif_mu.get()!r}")

    # ---- 4. collect_marks 的开关联动（核心契约）----
    cm = panel.collect_marks if hasattr(panel, "collect_marks") \
        else panel._collect_bif_marks
    # 未勾选 -> None（不标注）
    panel.bif_mark.set(False)
    app.update()
    check("未勾选时 collect_marks 返回 None", cm() is None, f"{cm()!r}")
    # 勾选但没跑引擎② -> 仍 None（无标注数据）
    panel.bif_mark.set(True)
    app.update()
    r = cm()
    check("勾选但无引擎②结果时仍返回 None", r is None, f"{r!r}")
    # 只标倍周期的开关联动
    panel.bif_mark_pd_only.set(True)
    app.update()
    check("只标倍周期开关可独立设置",
          panel.bif_mark_pd_only.get() is True)
    panel.bif_mark.set(False)
    app.update()
    check("取消标注后回到 None", cm() is None, f"{cm()!r}")
    panel.bif_mark_pd_only.set(False)
    app.update()

    # ---- 5. _collect_config 能把 bf_marks 传出去 ----
    cfg = app._collect_config()
    check("_collect_config 有 bf_marks 字段", hasattr(cfg, "bf_marks"),
          f"bf_marks={getattr(cfg, 'bf_marks', '<无>')!r}")
    check("未标注时 bf_marks 为 None",
          getattr(cfg, "bf_marks", None) is None,
          f"{getattr(cfg, 'bf_marks', '<无>')!r}")

    # ---- 6. 结果区 ----
    sr = panel.set_result if hasattr(panel, "set_result") \
        else panel._set_bif_result
    sr("周期性分析结果")
    app.update()
    check("结果区可写入", "周期性分析结果" in panel.bif_result.get("1.0", "end"),
          f"{panel.bif_result.get('1.0','end')[:40]!r}")

    # ---- 7. running() 状态开关 ----
    rn = panel.running if hasattr(panel, "running") else panel._bif_running
    try:
        rn(True)
        app.update()
        check("running(True) 停用扫描按钮",
              str(panel.bif_btn.cget("state")) == "disabled",
              f"{panel.bif_btn.cget('state')}")
        rn(False)
        app.update()
        check("running(False) 恢复扫描按钮",
              str(panel.bif_btn.cget("state")) == "normal",
              f"{panel.bif_btn.cget('state')}")
    except Exception as exc:  # noqa: BLE001
        check("running() 状态开关", False, f"{type(exc).__name__}: {exc}")

    # ---- 8. 页签 ----
    nb = getattr(app, "nb", None)
    if nb is None:
        for w_ in app.winfo_children():
            if w_.winfo_class() == "TNotebook":
                nb = w_
                break
    if nb is not None:
        titles = [nb.tab(i, "text") for i in range(nb.index("end"))]
        check("周期性分析页已注册", "周期性分析" in titles, f"{titles}")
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
