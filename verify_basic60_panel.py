# -*- coding: utf-8 -*-
"""BasicPanel（稳定性分析页）行为锁定测试 —— dynsys60 · 2.0 分数阶。

本页是「稳定性分析」页（Tier A），含：
  * 雅可比矩阵 / 特征多项式 / 特征值（符号线性化，各平衡点处求值）
  * 定点 Lyapunov 指数（basic_lefix_*，与「基础性分析」页 lefix 互不干扰）
  * Kaplan-Yorke 维数（结果写入页内 ky_result）

边界：8 个方法 + 14 个本页控件 + 2 个 `_grid_row` 生成的控件
（basic_lefix_param/vals，_grid_row 被 4 页共用必须留 App）。

## 共享内核（故意留在 App，不搬）
  `_run_le_fixed`     定点 LE 计算核心（基础性分析页也用）
  `_set_ky_result`    写 ky_result（LE 谱 worker 的 _poll 也用）
  `_jacobian_text`    静态方法（「计算」菜单也用）
  `eq_info_mirror`    由 App._set_eq_info 镜像写（系统定义页更新时联动）

## 3 处动态属性接缝（最易漏，必须锁）
  App._set_ky_result:  getattr(self, "ky_result")  -> getattr(self.basic, "ky_result")
  App._set_eq_info:    getattr(self, "eq_info_mirror") -> getattr(self.basic, ...)
  App._poll:          _lefix_target 默认元组指向 self.basic.basic_lefix_*
"""
from __future__ import annotations

import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import run_gui as G  # noqa: E402

MOVED = ("_build_basic_tab", "on_basic_le_fixed", "_set_basic_result",
         "_basic_copy", "on_basic_jacobian", "on_basic_charpoly",
         "on_basic_eigen", "on_basic_ky")
RENAMED = {
    "_build_basic_tab": "build", "on_basic_le_fixed": "le_fixed",
    "_set_basic_result": "set_result", "_basic_copy": "copy",
    "on_basic_jacobian": "jacobian", "on_basic_charpoly": "charpoly",
    "on_basic_eigen": "eigen", "on_basic_ky": "kaplan_yorke",
}
OWN_WIDGETS = (
    "basic_tab", "basic_vsplit", "basic_out_r", "eq_info_mirror",
    "basic_result", "basic_lefix_btn", "jac_btn", "cp_btn", "ev_btn",
    "bcopy_btn", "ky_btn", "ky_result", "basic_lefix_result",
    "_basic_result_text",
)
GRID_WIDGETS = ("basic_lefix_param_var", "basic_lefix_vals_var")
# 留在 App 的共享内核
SHARED_ON_APP = ("_run_le_fixed", "_set_ky_result", "_jacobian_text",
                 "_goto_basic_tab")

_results = []


def check(name, ok, detail=""):
    _results.append((name, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}"
          + (f"  {detail}" if detail and not ok else ""), flush=True)


def main():
    src = open(os.path.join(_ROOT, "run_gui.py"), encoding="utf-8").read()
    tree = compile(src, "run_gui.py", "exec") and None  # noqa
    import ast
    t = ast.parse(src)
    cls = next(n for n in t.body if isinstance(n, ast.ClassDef)
               and n.name == "App")
    methods = sorted(f.name for f in cls.body if isinstance(f, ast.FunctionDef))

    refactored = "from dynanasys.gui_basic" in src
    if refactored:
        left = [m for m in MOVED if m in methods]
        check("App 侧已无本页方法", not left, f"残留 {left}" if left else
              f"{len(MOVED)} 个全移出")
        gp = os.path.join(_ROOT, "dynanasys", "gui_basic.py")
        check("gui_basic.py 存在", os.path.exists(gp))
        gsrc = open(gp, encoding="utf-8").read()
        check("含 BasicPanel 类", "class BasicPanel(Panel)" in gsrc)
        check("声明 tag/prefix",
              'tag = "basic"' in gsrc and 'prefix = "basic_"' in gsrc)
        pcls = next((n for n in ast.parse(gsrc).body
                     if isinstance(n, ast.ClassDef)
                     and n.name == "BasicPanel"), None)
        pm = sorted(f.name for f in pcls.body
                    if isinstance(f, ast.FunctionDef)) if pcls else []
        for m in RENAMED.values():
            check(f"BasicPanel.{m} 存在", m in pm)
        bare = [w for w in GRID_WIDGETS
                if f"self.{w}" in gsrc and f"self.app.{w}" not in gsrc]
        check("网格控件全部经 self.app. 访问", not bare,
              f"裸访问: {bare[:4]}" if bare else "")
        # 共享内核仍在 App
        for s in SHARED_ON_APP:
            check(f"共享内核 {s} 仍留 App", s in methods)
        # 3 处动态属性接缝（App 侧必须改）
        check("_set_ky_result 改指向 self.basic.ky_result",
              'self.basic, "ky_result"' in src
              or 'self.basic, "ky_result"' in gsrc
              or 'getattr(self.basic, "ky_result"' in src)
        check("_set_eq_info 改指向 self.basic.eq_info_mirror",
              'getattr(self.basic, "eq_info_mirror"' in src)
        check("_poll 默认元组指向 self.basic.basic_lefix_*",
              "self.basic.basic_lefix_result" in src)
    else:
        check("基线态: App 有 _build_basic_tab", "_build_basic_tab" in methods)
        for m in MOVED:
            check(f"基线态: App 有 {m}", m in methods)

    # ---- 运行时检查 ----
    from tkinter import messagebox
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showerror = lambda *a, **k: None
    messagebox.showwarning = lambda *a, **k: None

    app = G.App()
    app.update()
    panel = getattr(app, "basic", app)

    own_missing = [w for w in OWN_WIDGETS if not hasattr(panel, w)]
    check(f"{len(OWN_WIDGETS)} 个本页控件/状态齐全", not own_missing,
          f"缺 {own_missing}" if own_missing else "")
    grid_missing = [w for w in GRID_WIDGETS if not hasattr(app, w)]
    check(f"{len(GRID_WIDGETS)} 个 _grid_row 控件在 App 上", not grid_missing,
          f"缺 {grid_missing}" if grid_missing else "")

    # _set_basic_result 写入 basic_result + _basic_result_text
    sr = getattr(panel, "set_result", None) or getattr(panel, "_set_basic_result")
    sr("稳定性分析结果 XYZ")
    app.update()
    check("set_result 写入 basic_result",
          "稳定性分析结果 XYZ" in panel.basic_result.get("1.0", "end"),
          f"{panel.basic_result.get('1.0','end')[:30]!r}")
    check("set_result 留 _basic_result_text 副本",
          getattr(panel, "_basic_result_text", "") == "稳定性分析结果 XYZ")

    # _basic_copy 读 _basic_result_text（用真实剪贴板会改系统，故只验证可读）
    cp = getattr(panel, "copy", None) or getattr(panel, "_basic_copy")
    check("_basic_copy 方法存在且可调用", callable(cp))

    # _set_ky_result 仍写 ky_result（App 共享方法）
    check("App._set_ky_result 存在", hasattr(app, "_set_ky_result"))
    app._set_ky_result("KY 结果 ABC")
    app.update()
    check("_set_ky_result 写入 ky_result",
          "KY 结果 ABC" in app.basic.ky_result.get("1.0", "end")
          if hasattr(app, "basic") else
          "KY 结果 ABC" in app.ky_result.get("1.0", "end"),
          "")

    # _run_le_fixed 仍留 App（共享核心）
    check("App._run_le_fixed 存在", hasattr(app, "_run_le_fixed"))

    # 页签
    nb = getattr(app, "nb", None)
    if nb is None:
        for w_ in app.winfo_children():
            if w_.winfo_class() == "TNotebook":
                nb = w_
                break
    if nb is not None:
        titles = [nb.tab(i, "text") for i in range(nb.index("end"))]
        check("稳定性分析页已注册", "稳定性分析" in titles, f"{titles}")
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
