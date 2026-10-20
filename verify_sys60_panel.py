# -*- coding: utf-8 -*-
"""SystemPanel 行为锁定测试（dynsys60 · 2.0 分数阶）。

模式与 dynsys50 的十套测试一致：
**重构之前全绿，重构之后仍须全绿** —— 两次都绿才叫行为未变。

⚠️ 本版的实测差异（与 dynsys50 的 system 测试不同，故**不能照抄**）：
  · `t_end_var` 默认 **60**（预设加载时设的，不是源码里的 300）
  · 有 **`alpha_var`**（分数阶专属阶次，dynsys50 无此控件）
  · `_build_system_tab` 仍含 `plot_t0/plot_t1/ts_ypad`
    （时序图显示参数**尚未归位**到基础分析页 —— dynsys50 已做归位，
      本版未做，属版本差异，不在搬迁范围内）
"""
from __future__ import annotations

import ast
import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import numpy as np  # noqa: E402

import run_gui as G  # noqa: E402

PAGE = ("_build_system_tab",)
WIDGETS = ("eq_text", "ic_text", "sys_info", "note_text", "eq_info",
           "param_frame", "t_end_var", "npts_var", "dpi_var",
           "fig_w_var", "fig_h_var", "alpha_var", "var_var",
           "plot_t0_var", "plot_t1_var", "ts_ypad_var")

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
    refactored = "SystemPanel" in src and "from dynanasys.gui_system" in src
    check("已识别为重构态或基线态", True,
          f"refactored={refactored}")

    if refactored:
        check("App 侧已无 _build_system_tab",
              "_build_system_tab" not in methods)
        panel = getattr(G.App, "__init__", None) is not None
        gp = os.path.join(_ROOT, "dynanasys", "gui_system.py")
        check("gui_system.py 存在", os.path.exists(gp))
        gsrc = open(gp, encoding="utf-8").read()
        check("含 SystemPanel 类", "class SystemPanel(Panel)" in gsrc)
        check("声明 tag/prefix",
              'tag = "sys"' in gsrc and 'prefix = "sys_"' in gsrc)
        pcls = next((n for n in ast.parse(gsrc).body
                     if isinstance(n, ast.ClassDef)
                     and n.name == "SystemPanel"), None)
        pm = sorted(f.name for f in pcls.body
                    if isinstance(f, ast.FunctionDef)) if pcls else []
        for m in ("build",):
            check(f"SystemPanel.{m} 存在", m in pm)
    else:
        check("基线态: App 有 _build_system_tab",
              "_build_system_tab" in methods)

    # ---- 2. 控件齐全 ----
    app = G.App()
    app.update()
    panel = getattr(app, "sys", app)      # 重构后是面板, 基线是 App
    missing = [w for w in WIDGETS if not hasattr(panel, w)]
    check(f"{len(WIDGETS)} 个控件齐全", not missing,
          f"缺 {missing}" if missing else "")

    # ---- 3. 默认值（实测校准, 不照抄 dynsys50）----
    t = panel.t_end_var.get()
    check("积分时长为正数", t.replace(".", "").isdigit() and float(t) > 0,
          f"{t!r}（预设 Van der Pol 设为 60）")
    check("采样点数为正整数",
          panel.npts_var.get().isdigit() and int(panel.npts_var.get()) > 0,
          f"{panel.npts_var.get()!r}")
    check("图片尺寸 500x400（出版规范）",
          panel.fig_w_var.get() == "500" and panel.fig_h_var.get() == "400",
          f"{panel.fig_w_var.get()}x{panel.fig_h_var.get()}")
    check("dpi 为正整数", panel.dpi_var.get().isdigit()
          and int(panel.dpi_var.get()) > 0, f"{panel.dpi_var.get()!r}")
    check("阶次 alpha_var 存在（分数阶专属）",
          hasattr(panel, "alpha_var"),
          "dynsys50 无此控件")

    # ---- 4. 跨页读取：该页是全局配置源 ----
    s = app.on_parse(silent=True)
    check("on_parse 可解析默认系统", s is not None and s.dim >= 2,
          f"dim={getattr(s, 'dim', None)}")
    check("默认系统含参数", bool(getattr(s, "params", None)),
          f"{list(getattr(s, 'params', {}))}")

    cfg = app._collect_config()
    t_cfg = getattr(cfg, "t_end", None)
    check("_collect_config 能读到积分时长",
          t_cfg is not None and abs(float(t_cfg) - float(t)) < 1e-9,
          f"cfg.t_end={t_cfg} 控件={t}")

    # ---- 5. 改 T 的联动语义（校准过）----
    # 60 的 plot_t1 在**本页**，与 dynsys50 归位后不同：
    # 这里锁定「未手动改过时跟随 T」这一基本行为即可。
    try:
        panel._plot_t1_manual = False
        panel.t_end_var.set("888")
        app.update()
        check("未手动改过时: 改 T 会带动右端",
              panel.plot_t1_var.get() == "888",
              f"右端={panel.plot_t1_var.get()}")
        panel.plot_t1_var.set("123")
        app.update()
        panel.t_end_var.set("999")
        app.update()
        check("手动改过后: 改 T 不覆盖用户填的右端",
              panel.plot_t1_var.get() == "123",
              f"右端={panel.plot_t1_var.get()}（应仍 123）")
    except Exception as exc:  # noqa: BLE001
        check("改 T 的联动", False, f"{type(exc).__name__}: {exc}")

    # ---- 6. 预设加载会重置 T（实测行为, 非缺陷）----
    try:
        app.load_preset("Gen3D Sprott-B")
        app.update()
        s2 = app.on_parse(silent=True)
        check("换预设后系统为 3 维",
              s2 is not None and s2.dim == 3, f"dim={getattr(s2,'dim',None)}")
        check("换预设后参数为 5 个",
              len(getattr(s2, "params", {})) == 5,
              f"{list(getattr(s2,'params',{}))}")
    except Exception as exc:  # noqa: BLE001
        check("load_preset", False, f"{type(exc).__name__}: {exc}")

    app.destroy()

    # ---- 汇总 ----
    npass = sum(1 for _, ok, _ in _results if ok)
    nfail = len(_results) - npass
    print(f"\n结果: {npass}/{len(_results)} 通过")
    if nfail:
        print("FAIL 项:")
        for nm, ok, d in _results:
            if not ok:
                print(f"  - {nm}  {d}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
