# -*- coding: utf-8 -*-
"""CodimPanel 行为锁定测试（dynsys60 · 2.0 分数阶）。

本页是 60 里**方法群最大**的一页：9 个方法 358 行 / 21 个控件 /
**不用 `_grid_row`**。

⚠️ 与 dynsys50 的 codim 页差异：**多了 `cont_*` 六个控件**
（分数阶 FDE 严格延续：A1 功能）—— 2.0/3.0/4.0 都有，1.0 没有。
本测试按 2.0 的实际结构写。

**注意**：`cont_*` 控件由 `_build_codim_tab` 创建，但被 `on_cont_run` /
`_run_cont` 使用（分数阶延拓的专属方法）。
本轮先把 codim 主体搬成面板；`cont_*` 那组与延拓方法
（`_cont_parse_range` / `on_cont_run` / `_run_cont`）作为**子面板**
单独处理，故此处断言它们仍在 App 上（第二轮会变）。
"""
from __future__ import annotations

import ast
import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import run_gui as G  # noqa: E402

MOVED = ("_build_codim_tab", "on_codim_run", "_run_codim",
         "_collect_codim_config" if False else "_codim_parse_range",
         "_codim_parse_guess", "_codim_report_l1", "_codim_run_scan",
         "_codim_scan_figs", "_set_codim_result")
OWN_WIDGETS = ("codim2_guess_var", "codim2_p1_cb", "codim2_p1_var",
                "codim2_p2_cb", "codim2_p2_var", "codim2_r1_var",
                "codim2_r2_var", "codim_guess_var", "codim_p_var",
                "codim_param_cb", "codim_result", "codim_run2_btn",
                "codim_run_btn", "codim_val_var")
# 分数阶延拓的控件（2.0 专属；本轮仍在 App 上）
CONT_WIDGETS = ("cont_alpha_var", "cont_ds_var", "cont_guess_var",
                "cont_p_cb", "cont_p_var", "cont_r_var", "cont_run_btn")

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
    refactored = "from dynanasys.gui_codim" in src
    if refactored:
        left = [m for m in MOVED if m in methods]
        check("App 侧已无本页方法", not left,
              f"残留 {left}" if left else f"{len(MOVED)} 个全移出")
        gp = os.path.join(_ROOT, "dynanasys", "gui_codim.py")
        check("gui_codim.py 存在", os.path.exists(gp))
        gsrc = open(gp, encoding="utf-8").read()
        check("含 CodimPanel 类", "class CodimPanel(Panel)" in gsrc)
        check("声明 tag/prefix",
              'tag = "codim"' in gsrc and 'prefix = "codim_"' in gsrc)
        pcls = next((n for n in ast.parse(gsrc).body
                     if isinstance(n, ast.ClassDef)
                     and n.name == "CodimPanel"), None)
        pm = sorted(f.name for f in pcls.body
                    if isinstance(f, ast.FunctionDef)) if pcls else []
        for m in ("build", "run", "_run", "parse_range", "parse_guess",
                  "report_l1", "run_scan", "scan_figs", "set_result",
                  "on_result"):
            check(f"CodimPanel.{m} 存在", m in pm)
        check("面板内不调 _grid_row(本页不用)",
              "_grid_row(" not in gsrc.replace("self.app._grid_row(", ""))
    else:
        check("基线态: App 有 _build_codim_tab",
              "_build_codim_tab" in methods)

    # ---- 2. 控件 ----
    from tkinter import messagebox
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showerror = lambda *a, **k: None
    messagebox.showwarning = lambda *a, **k: None

    app = G.App()
    app.update()
    panel = getattr(app, "codim", app)

    own_missing = [w for w in OWN_WIDGETS if not hasattr(panel, w)]
    check(f"{len(OWN_WIDGETS)} 个本页控件齐全", not own_missing,
          f"缺 {own_missing}" if own_missing else "")

    # 分数阶延拓控件: 它们由 _build_codim_tab 创建 -> 搬进面板后
    # **在本面板上**(不是 App 上)。
    cont_missing = [w for w in CONT_WIDGETS if not hasattr(panel, w)]
    check(f"{len(CONT_WIDGETS)} 个分数阶延拓控件在面板上", not cont_missing,
          f"缺 {cont_missing}" if cont_missing else "")

    # ---- 3. 默认值（实测校准）----
    check("codim_guess_var 默认空", panel.codim_guess_var.get() == "",
          f"{panel.codim_guess_var.get()!r}")
    check("codim_val_var 默认空", panel.codim_val_var.get() == "",
          f"{panel.codim_val_var.get()!r}")
    check("codim2_r1/r2 默认空",
          panel.codim2_r1_var.get() == "" and panel.codim2_r2_var.get() == "",
          f"r1={panel.codim2_r1_var.get()!r} r2={panel.codim2_r2_var.get()!r}")
    # codim_param_cb 的值由 _refresh_choices 填(默认系统只有 mu 一个参数),
    # 未刷新前为空是正常的 -> 刷新后再断言。
    try:
        app.on_parse(silent=True)
        app.update()
        app._refresh_choices()
        app.update()
    except Exception:
        pass
    check("刷新参数后 codim_param_cb 有值", panel.codim_param_cb.get() != "",
          f"{panel.codim_param_cb.get()!r}")

    # ---- 4. 解析函数（纯函数 + 异常式校验）----
    pr = panel.parse_range if hasattr(panel, "parse_range") \
        else panel._codim_parse_range
    pg = panel.parse_guess if hasattr(panel, "parse_guess") \
        else panel._codim_parse_guess
    r = pr("0,6,25", "测试")
    check("parse_range('0,6,25') -> 25 点", r is not None and len(r) == 25,
          f"{len(r) if r is not None else None} 点")
    for bad, why in (("0,6", "缺第三段"), ("0,6,1", "点数<2"),
                     ("0,6,999", "点数>400"), ("3,3,10", "起止相同"),
                     ("a,b,c", "非数值")):
        try:
            pr(bad, "测试")
            check(f"parse_range {why} -> raise", False, "未抛异常")
        except ValueError:
            check(f"parse_range {why} -> raise ValueError", True)
    # parse_guess 收字符串
    try:
        v = pg("", 2)
        check("parse_guess('') -> 原点", v == [0.0, 0.0], f"{v}")
    except Exception as exc:  # noqa: BLE001
        check("parse_guess('') -> 原点", False, f"{type(exc).__name__}: {exc}")

    # ---- 5. 结果区 ----
    sr = panel.set_result if hasattr(panel, "set_result") \
        else panel._set_codim_result
    sr("余维分岔结果")
    app.update()
    check("结果区可写入", "余维分岔结果" in panel.codim_result.get("1.0", "end"),
          f"{panel.codim_result.get('1.0','end')[:40]!r}")

    # ---- 6. 页签 ----
    nb = getattr(app, "nb", None)
    if nb is None:
        for w_ in app.winfo_children():
            if w_.winfo_class() == "TNotebook":
                nb = w_
                break
    if nb is not None:
        titles = [nb.tab(i, "text") for i in range(nb.index("end"))]
        check("余维分岔页已注册", "余维分岔" in titles, f"{titles}")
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
