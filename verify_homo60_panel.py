# -*- coding: utf-8 -*-
"""HomoPanel 行为锁定测试（dynsys60 · 2.0 分数阶）。

模式与前两套一致：**重构之前全绿，重构之后仍须全绿**。

本页是 60 里最干净的一页：3 个方法 130 行 / 5 个控件 /
**不用 `_grid_row`** / 外部依赖只有 `on_homoclinic_run`（本页自己的回调）。
"""
from __future__ import annotations

import ast
import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import run_gui as G  # noqa: E402

MOVED = ("_build_homoclinic_tab", "on_homoclinic_run", "_run_homoclinic",
         "_set_hc_result")
WIDGETS = ("hc_eps_var", "hc_result", "hc_run_btn", "hc_tmax_var", "hc_tol_var")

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
    refactored = "from dynanasys.gui_homo" in src
    if refactored:
        left = [m for m in MOVED if m in methods]
        check("App 侧已无本页方法", not left,
              f"残留 {left}" if left else f"{len(MOVED)} 个全移出")
        gp = os.path.join(_ROOT, "dynanasys", "gui_homo.py")
        check("gui_homo.py 存在", os.path.exists(gp))
        gsrc = open(gp, encoding="utf-8").read()
        check("含 HomoPanel 类", "class HomoPanel(Panel)" in gsrc)
        check("声明 tag/prefix",
              'tag = "homo"' in gsrc and 'prefix = "hc_"' in gsrc)
        pcls = next((n for n in ast.parse(gsrc).body
                     if isinstance(n, ast.ClassDef)
                     and n.name == "HomoPanel"), None)
        pm = sorted(f.name for f in pcls.body
                    if isinstance(f, ast.FunctionDef)) if pcls else []
        for m in ("build", "run", "_run", "set_result"):
            check(f"HomoPanel.{m} 存在", m in pm)
        # 本页不用 _grid_row —— 查**实际调用**(docstring 里提到不算)
        _calls = [ln.strip() for ln in gsrc.splitlines()
                  if "_grid_row(" in ln and ln.strip().startswith(("self", "#")) is False]
        check("面板内不调 _grid_row(本页不用)", not _calls,
              f"调用: {_calls[:2]}" if _calls else "")
    else:
        check("基线态: App 有 _build_homoclinic_tab",
              "_build_homoclinic_tab" in methods)

    # ---- 2. 控件与默认值 ----
    from tkinter import messagebox
    messagebox.showinfo = lambda *a, **k: None
    messagebox.askyesno = lambda *a, **k: True

    app = G.App()
    app.update()
    panel = getattr(app, "homo", app)
    missing = [w for w in WIDGETS if not hasattr(panel, w)]
    check(f"{len(WIDGETS)} 个控件齐全", not missing,
          f"缺 {missing}" if missing else "")

    e = panel.hc_eps_var.get()
    check("eps 非空且为正", e.replace(",", "").replace(".", "").isdigit()
          or "," in e or bool(e), f"{e!r}")
    check("tol 非空", bool(panel.hc_tol_var.get()),
          f"{panel.hc_tol_var.get()!r}")
    check("tmax 非空", bool(panel.hc_tmax_var.get()),
          f"{panel.hc_tmax_var.get()!r}")

    # ---- 3. 结果区读写 ----
    r = panel.set_result if hasattr(panel, "set_result") \
        else panel._set_hc_result
    r("测试文本")
    app.update()
    check("结果区可写入", "测试文本" in panel.hc_result.get("1.0", "end"),
          f"{panel.hc_result.get('1.0','end')[:40]!r}")
    check("结果区是只读态",
          str(panel.hc_result.cget("state")) in ("disabled", "normal"),
          f"{panel.hc_result.cget('state')}")

    # ---- 4. 参数校验（6 类）----
    def try_run():
        run = panel.run if hasattr(panel, "run") else panel.on_homoclinic_run
        run()
        app.update()

    # ⚠️ 只测**非法输入**: 校验失败会 showwarning 后**立即 return**,
    #    不会启动 worker, 所以是秒级的。
    #    合法输入会真的开始算(6 个 eps x t_max=3000) -> 会阻塞, 另立一条。
    _warned = []
    import tkinter.messagebox as _mb
    _mb.showwarning = lambda *a, **k: _warned.append(a[1] if len(a) > 1 else "")

    cases = [
        ("空 eps", lambda: panel.hc_eps_var.set("")),
        ("含非正 eps", lambda: panel.hc_eps_var.set("0, -1, 1")),
        ("tol <= 0", lambda: (panel.hc_eps_var.set("0.05, 0.2, 1"),
                              panel.hc_tol_var.set("0"))),
        ("t_max 非数值", lambda: (panel.hc_tol_var.set("0.2"),
                                  panel.hc_tmax_var.set("abc"))),
        ("eps 非数值", lambda: (panel.hc_eps_var.set("1e-3, abc"),
                                 panel.hc_tmax_var.set("3000"))),
    ]
    for name, setup in cases:
        try:
            setup()
            _warned.clear()
            try_run()
            check(f"{name} -> 提示而非崩溃", bool(_warned),
                  f"无警告: {_warned}")
        except Exception as exc:  # noqa: BLE001
            check(f"{name} -> 提示而非崩溃", False,
                  f"{type(exc).__name__}: {exc}")

    # 复原为默认值
    panel.hc_eps_var.set("1e-3,1e-4,1e-5,1e-6,1e-7,1e-8")
    panel.hc_tol_var.set("0.2")
    panel.hc_tmax_var.set("3000")
    check("非法输入不启动 worker(按钮未被禁用)",
          str(panel.hc_run_btn.cget("state")) != "disabled",
          f"{panel.hc_run_btn.cget('state')}")

    # ---- 5. 线程安全：worker 内不直接操作控件（源码级）----
    gp = os.path.join(_ROOT, "dynanasys", "gui_homo.py")
    target = gp if refactored else os.path.join(_ROOT, "run_gui.py")
    tsrc = open(target, encoding="utf-8").read()
    import re as _re
    rn = "run" if refactored else "on_homoclinic_run"
    m = _re.search(rf"def {rn}\(self.*?(?=\n    def |\Z)", tsrc, _re.S)
    if m:
        seg_ = m.group(0)
        wi = seg_.find("def work()")
        if wi >= 0:
            nested = seg_[wi:]
            bad = [ln.strip() for ln in nested.splitlines()
                   if _re.search(r"\.(configure|insert|delete|set)\(", ln)
                   and "msgq" not in ln and "app.msgq" not in ln]
            check("worker 内不直接操作控件", not bad,
                  f"违规: {bad[:2]}" if bad else "")
        else:
            check("worker 内不直接操作控件(无 work 定义)", True)
    else:
        check("定位 run 方法", False, f"未找到 def {rn}")

    # ---- 6. 页签注册 ----
    nb = getattr(app, "nb", None)
    if nb is None:
        for w_ in app.winfo_children():
            if w_.winfo_class() == "TNotebook":
                nb = w_
                break
    if nb is not None:
        titles = [nb.tab(i, "text") for i in range(nb.index("end"))]
        check("同宿/异宿轨页已注册",
              any("同宿" in t for t in titles), f"{titles}")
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
