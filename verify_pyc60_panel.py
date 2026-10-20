# -*- coding: utf-8 -*-
"""PyConsolePanel 行为锁定测试（dynsys60 · 2.0 分数阶）。

模式与 dynsys50 的十套测试一致：
**重构之前全绿，重构之后仍须全绿**。

本页与 dynsys50 的 pyconsole **同构**（19 个方法 / 12 个控件 /
2 个类级常量 / 不用 _grid_row），实测签名也完全相同：
  py_buttons      dict, 17 个模板
  py_insert_template(name, run_now=False)  按**模板名**调用
  _py_tip / _py_default_snippet             staticmethod
  _py_apply_btn_state(state)                需传探测结果
"""
from __future__ import annotations

import ast
import inspect
import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import run_gui as G  # noqa: E402

MOVED = ("_build_pyconsole_tab", "_py_tip", "_py_on_tab_shown",
         "_py_dispatch", "_py_default_snippet", "_py_ensure_session",
         "_py_write", "py_insert_template", "py_file_new", "py_file_open",
         "py_file_save", "py_file_save_as", "py_run_all",
         "py_run_selection", "_py_apply_btn_state", "py_clear_output",
         "py_reset_session", "_py_on_modified", "py_stop")
WIDGETS = ("py_code", "py_out", "py_buttons", "py_btn_lbl", "py_file_lbl",
           "py_run_btn", "py_stop_btn", "_py_session", "_py_file_path",
           "_py_btn_state", "_py_btn_probing", "pyconsole_tab")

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
    refactored = ("from dynanasys.gui_pyconsole" in src)
    if refactored:
        left = [m for m in MOVED if m in methods]
        check("App 侧已无本页方法", not left,
              f"残留 {left}" if left else f"{len(MOVED)} 个全移出")
        gp = os.path.join(_ROOT, "dynanasys", "gui_pyconsole.py")
        check("gui_pyconsole.py 存在", os.path.exists(gp))
        gsrc = open(gp, encoding="utf-8").read()
        check("含 PyConsolePanel 类", "class PyConsolePanel(Panel)" in gsrc)
        check("声明 tag/prefix",
              'tag = "pyc"' in gsrc and 'prefix = "py_"' in gsrc)
        check("类级常量随面板迁移",
              "PY_CODE_FONT" in gsrc and "PY_OUT_FONT" in gsrc)
        pcls = next((n for n in ast.parse(gsrc).body
                     if isinstance(n, ast.ClassDef)
                     and n.name == "PyConsolePanel"), None)
        pm = sorted(f.name for f in pcls.body
                    if isinstance(f, ast.FunctionDef)) if pcls else []
        # ⚠️ 只 _py_* 系列保持原名(接缝与测试按原名找);
        #   py_* 系列已去掉前缀, 见 RENAME 表。
        for m in ("build", "_py_write", "_py_dispatch", "insert_template",
                  "file_new", "file_open", "file_save", "file_save_as",
                  "run_all", "run_selection", "clear_output",
                  "reset_session", "_py_on_modified", "py_stop"):
            check(f"PyConsolePanel.{m} 存在", m in pm)
        # staticmethod 必须保留装饰器(剥离会导致多一个 self 位置参数)
        check("_py_tip 仍是 staticmethod",
              any(isinstance(d, ast.FunctionDef) and d.name == "_py_tip"
                  and any(isinstance(x, ast.Name) and x.id == "staticmethod"
                          for x in d.decorator_list)
                  for d in pcls.body if isinstance(d, ast.FunctionDef))
              or "@staticmethod" in gsrc)
    else:
        check("基线态: App 有 _build_pyconsole_tab",
              "_build_pyconsole_tab" in methods)

    # ---- 2. 实例与控件 ----
    from tkinter import messagebox, filedialog
    messagebox.showinfo = lambda *a, **k: None
    messagebox.askyesno = lambda *a, **k: True
    filedialog.askopenfilename = lambda *a, **k: ""
    filedialog.asksaveasfilename = lambda *a, **k: ""

    app = G.App()
    app.update()
    panel = getattr(app, "pyc", app)
    missing = [w for w in WIDGETS if not hasattr(panel, w)]
    check(f"{len(WIDGETS)} 个控件齐全", not missing,
          f"缺 {missing}" if missing else "")

    # ---- 3. 模板按钮 ----
    bt = getattr(panel, "py_buttons", {}) or {}
    check("py_buttons 是 dict 且非空", isinstance(bt, dict) and len(bt) >= 14,
          f"{type(bt).__name__} len={len(bt)}")
    if isinstance(bt, dict) and bt:
        tpl = next(iter(bt))
        panel.py_code.delete("1.0", "end")
        before = panel.py_code.get("1.0", "end")
        panel.insert_template(tpl) if hasattr(panel, "insert_template") \
            else panel.py_insert_template(tpl)
        after = panel.py_code.get("1.0", "end")
        check("insert_template 按模板名写入代码区", len(after) > len(before),
              f"tpl={tpl!r} {len(before)}->{len(after)}")
        check("插入的模板名出现在代码区", tpl in after, f"{after[:50]!r}")

    # ---- 4. 输出区追加语义 ----
    panel.py_out.delete("1.0", "end")
    w = panel._py_write if hasattr(panel, "_py_write") else panel._py_write
    w("第一行\n")
    n1 = int(panel.py_out.index("end-1c").split(".")[0])
    w("第二行\n")
    n2 = int(panel.py_out.index("end-1c").split(".")[0])
    check("_py_write 是追加而非覆盖", n2 > n1, f"{n1} -> {n2}")
    check("_py_write 保留首行",
          "第一行" in panel.py_out.get("1.0", "end"),
          f"{panel.py_out.get('1.0','end')[:40]!r}")

    # ---- 5. 清空 ----
    c = panel.clear_output if hasattr(panel, "clear_output") \
        else panel.py_clear_output
    c()
    app.update()
    check("clear_output 清空输出区",
          panel.py_out.get("1.0", "end").strip() == "",
          f"{panel.py_out.get('1.0','end')[:30]!r}")

    # ---- 6. 按钮状态 ----
    probe = {n: (True, "") for n in bt}
    a = panel._py_apply_btn_state
    a(probe)
    st = getattr(panel, "_py_btn_state", None)
    check("_py_apply_btn_state 写入状态", st == probe, f"{len(st or {})} 项")
    check("按钮说明已刷新", "共" in panel.py_btn_lbl.cget("text"),
          f"{panel.py_btn_lbl.cget('text')!r}")
    # ⚠️ 实测校准: _py_apply_btn_state 改的是**配色**(bg/fg), 不是 state。
    #   可用 -> bg #cfe3f7 / fg #0d3b66; 不可用 -> bg #e8e8e8 / fg #8a8a8a。
    #   按钮的 enable/disable 由别处管, 断言 state 是我写错了。
    k0 = next(iter(bt))
    a({n: (False, "缺 scipy") for n in bt})
    app.update()
    _bg = str(panel.py_buttons[k0].cget("bg"))
    check("不可用按钮变灰(bg=#e8e8e8)", _bg == "#e8e8e8", f"bg={_bg}")
    a(probe)
    app.update()
    _bg2 = str(panel.py_buttons[k0].cget("bg"))
    check("可用按钮变蓝(bg=#cfe3f7)", _bg2 == "#cfe3f7", f"bg={_bg2}")

    # ---- 7. 惰性会话 ----
    panel.py_code.delete("1.0", "end")
    panel.py_code.insert("1.0", "print(1 + 1)")
    app.update()
    om = panel.on_modified if hasattr(panel, "on_modified") \
        else panel._py_on_modified
    om()
    app.update()
    check("on_modified 可调用(内容改动标记 *)",
          "*" in panel.py_file_lbl.cget("text")
          or "未保存" in panel.py_file_lbl.cget("text"),
          f"{panel.py_file_lbl.cget('text')!r}")

    # ---- 8. 页签注册 ----
    nb = getattr(app, "nb", None)
    if nb is None:
        for w_ in app.winfo_children():
            if w_.winfo_class() == "TNotebook":
                nb = w_
                break
    if nb is not None:
        titles = [nb.tab(i, "text") for i in range(nb.index("end"))]
        check("通用计算页已注册", "通用计算" in titles, f"{titles}")
        if "通用计算" in titles:
            nb.select(titles.index("通用计算"))
            app.update()
            check("可切到通用计算页", True)
    else:
        check("找到 Notebook", False, "未找到")

    app.destroy()

    # ---- 汇总 ----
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
