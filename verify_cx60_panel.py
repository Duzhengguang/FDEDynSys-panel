# -*- coding: utf-8 -*-
"""ComplexityPanel 行为锁定测试（dynsys60 · 2.0 分数阶）。

本页是 60 里最复杂的一页：6 个方法 383 行 / 14 个直接创建控件 /
**12 个 `_grid_row` 生成的控件（仍留在 App 上）**。

⚠️ 关键：`_collect_complexity_config` 用 **`getattr(self, key + "_var")`**
**动态取值** —— 正则扫不到，只能靠这 9 个 key 显式列出：
    cx_dt / cx_m / cx_npart / cx_pc_val / cx_r / cx_sym_axis /
    cx_tau / cx_ttrans / cx_twin
它们由 `App._grid_row` 创建（`_grid_row` 被 4 页共用，必须留 App），
故搬迁后仍**在 App 上**，面板经 `self.app.<key>_var` 取。

实测默认（2026-10-20 校准）:
    config 是 **dict，22 键**
    默认开: shannon / pe / cjs / lz = True
    默认关: auto / sampen / apen / htop / scan = False
    m=3  tau=1  npart=2  r=None
"""
from __future__ import annotations

import ast
import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import run_gui as G  # noqa: E402

MOVED = ("_build_complexity_tab", "on_complexity_run", "_run_complexity",
         "_collect_complexity_config", "_set_complexity_result",
         "_cx_category")
# 本页直接创建的控件（随面板走）
OWN_WIDGETS = ("cx_result", "cx_run_btn", "cx_stop_btn", "cx_auto", "cx_shannon",
                "cx_pe", "cx_sampen", "cx_apen", "cx_cjs", "cx_lz", "cx_htop",
                "cx_scan", "cx_scan_metric_cb", "cx_scan_metric_var")
# `_grid_row` 生成的控件（仍在 App 上）
# ⚠️ 真实名字是 **key + "_var" / key + "_cb"**（不是 key 本身）——
#    `_grid_row` 内部 `setattr(self, key + "_var", var)`。
#    实测存在 20 个: 18 个 _var + 2 个 _cb(cx_source_cb / cx_pc_dir_cb)
GRID_WIDGETS = ("cx_d2_mmax_var", "cx_dt_var", "cx_m_var", "cx_npart_var",
                 "cx_pc_dir_cb", "cx_pc_dir_var", "cx_pc_val_var", "cx_pc_var_var",
                 "cx_r_var", "cx_scan_n_var", "cx_scan_param_var",
                 "cx_scan_range_var", "cx_source_cb", "cx_source_var",
                 "cx_sur_n_var", "cx_sym_axis_var", "cx_tau_var",
                 "cx_ttrans_var", "cx_twin_var", "cx_var_var")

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
    refactored = "from dynanasys.gui_complexity" in src
    if refactored:
        left = [m for m in MOVED if m in methods]
        check("App 侧已无本页方法", not left,
              f"残留 {left}" if left else f"{len(MOVED)} 个全移出")
        gp = os.path.join(_ROOT, "dynanasys", "gui_complexity.py")
        check("gui_complexity.py 存在", os.path.exists(gp))
        gsrc = open(gp, encoding="utf-8").read()
        check("含 ComplexityPanel 类", "class ComplexityPanel(Panel)" in gsrc)
        check("声明 tag/prefix",
              'tag = "complexity"' in gsrc and 'prefix = "cx_"' in gsrc)
        pcls = next((n for n in ast.parse(gsrc).body
                     if isinstance(n, ast.ClassDef)
                     and n.name == "ComplexityPanel"), None)
        pm = sorted(f.name for f in pcls.body
                    if isinstance(f, ast.FunctionDef)) if pcls else []
        for m in ("build", "run", "_run", "collect_config", "set_result",
                  "category"):
            check(f"ComplexityPanel.{m} 存在", m in pm)
        # `_grid_row` 生成的控件必须走 self.app.
        _bare = [w for w in GRID_WIDGETS
                 if f"self.{w}" in gsrc and f"self.app.{w}" not in gsrc]
        check("_grid_row 控件全部经 self.app. 访问", not _bare,
              f"裸访问: {_bare[:4]}" if _bare else "")
        # 动态 getattr 的 key 必须指向 app
        check("动态 getattr 指向 app",
              "getattr(self.app," in gsrc or "getattr(self, key" not in gsrc,
              "仍是 getattr(self, key+'_var')")
    else:
        check("基线态: App 有 _build_complexity_tab",
              "_build_complexity_tab" in methods)

    # ---- 2. 控件 ----
    from tkinter import messagebox
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showerror = lambda *a, **k: None
    messagebox.showwarning = lambda *a, **k: None

    app = G.App()
    app.update()
    panel = getattr(app, "cx", app)

    own_missing = [w for w in OWN_WIDGETS if not hasattr(panel, w)]
    check(f"{len(OWN_WIDGETS)} 个本页控件齐全", not own_missing,
          f"缺 {own_missing}" if own_missing else "")

    # _grid_row 生成的控件: 重构后在 App 上, 基线态也在 App 上
    grid_missing = [w for w in GRID_WIDGETS if not hasattr(app, w)]
    check(f"{len(GRID_WIDGETS)} 个 _grid_row 控件在 App 上", not grid_missing,
          f"缺 {grid_missing}" if grid_missing else "")

    # ---- 3. _collect_complexity_config（dict 22 键）----
    cc = panel.collect_config if hasattr(panel, "collect_config") \
        else panel._collect_complexity_config
    cfg = cc()
    check("返回 dict", isinstance(cfg, dict), type(cfg).__name__)
    KEYS = ("source", "var", "pc_var", "pc_val", "pc_dir", "sym_axis", "npart",
            "t_trans", "t_win", "dt", "m", "tau", "auto", "r",
            "shannon", "pe", "sampen", "apen", "cjs", "lz", "htop", "scan")
    miss = [k for k in KEYS if k not in (cfg or {})]
    check("22 个键齐全", not miss, f"缺 {miss}" if miss else
          f"{len(cfg or {})} 个")

    # ---- 4. 默认值（实测校准）----
    ON = ("shannon", "pe", "cjs", "lz")
    OFF = ("auto", "sampen", "apen", "htop", "scan")
    check("默认开的四项为 True", all(bool(cfg.get(k)) for k in ON),
          f"{ {k: cfg.get(k) for k in ON} }")
    check("默认关的五项为 False", not any(bool(cfg.get(k)) for k in OFF),
          f"{ {k: cfg.get(k) for k in OFF} }")
    check("m=3 tau=1 npart=2", cfg.get("m") == 3 and cfg.get("tau") == 1
          and cfg.get("npart") == 2,
          f"m={cfg.get('m')} tau={cfg.get('tau')} npart={cfg.get('npart')}")
    check("r 默认 None（非正数->None）", cfg.get("r") is None,
          f"{cfg.get('r')!r}")

    # ---- 5. 非法输入 -> 弹窗并返回 None ----
    _errs = []
    import tkinter.messagebox as _mb
    _mb.showerror = lambda *a, **k: _errs.append(a[1] if len(a) > 1 else "")
    try:
        app.cx_ttrans_var.set("-1")     # 瞬态时长为负 -> 非法
        cfg2 = cc()
        check("非法输入 -> 返回 None 并弹窗",
              cfg2 is None and bool(_errs), f"cfg={cfg2} errs={_errs}")
    except Exception as exc:  # noqa: BLE001
        check("非法输入 -> 返回 None 并弹窗", False,
              f"{type(exc).__name__}: {exc}")
    finally:
        app.cx_ttrans_var.set("50")

    # ---- 6. 结果区 ----
    r = panel.set_result if hasattr(panel, "set_result") \
        else panel._set_complexity_result
    r("复杂性结果")
    app.update()
    check("结果区可写入", "复杂性结果" in panel.cx_result.get("1.0", "end"),
          f"{panel.cx_result.get('1.0','end')[:40]!r}")

    # ---- 7. 页签 ----
    nb = getattr(app, "nb", None)
    if nb is None:
        for w_ in app.winfo_children():
            if w_.winfo_class() == "TNotebook":
                nb = w_
                break
    if nb is not None:
        titles = [nb.tab(i, "text") for i in range(nb.index("end"))]
        check("复杂性分析页已注册", "复杂性分析" in titles, f"{titles}")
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
