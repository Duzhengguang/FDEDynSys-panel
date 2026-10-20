# -*- coding: utf-8 -*-
"""基础性分析页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 `_build_analysis_tab` 184 行 + 16 个控件。
**代码逐行原样搬迁**。

## 样式出口（方案 A 的第三块）
本页的**散点图样式**（庞加莱 / 分岔图的点型、颜色、大小）语义上属本页，
但被 App 的 `_collect_style` 与 `_load_style_into_widgets` 读取 ⇒
不能让 App 直摸本页控件。收敛为两个方法：

| 方法 | 用途 |
|---|---|
| `scatter_style()` | 返回 9 项散点样式的 dict |
| `set_scatter_style(**9)` | 样式载入时回填 |

**对外接口零变化** —— `App._collect_style()` 的签名与 `PlotStyle`
返回值完全不变，`runner.py` / `plotting.py` 一行不用改。

## 控件归属

| 位置 | 数量 | 说明 |
|---|---|---|
| **本页直接创建** | 16 | `do_time`/`do_phase2d`/`do_phase3d`/`do_poincare`/`do_bifurcation`/`do_lyapunov` 六个任务开关、`bf_color*`/`bf_marker2*`/`bf_size2*`/`pc_color` 五个散点样式、`cb_fast`/`outdir_var`/`save_var`/`share_limits_var`/`phase3d_spec_var` |
| **仍在 App 上** | 35 | 由 `App._grid_row` 创建（`_grid_row` 被 4 页共用必须留 App）⇒ 本页经 `self.app.<name>` 访问 |

⚠️ `_grid_row` 生成的控件名带 **`_var` / `_cb` 后缀**
（`setattr(self, key + "_var", var)`），不是 key 本身。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from dynanasys.gui_panel import Panel


class AnalysisPanel(Panel):
    # 基础性分析

    tag = "analysis"
    prefix = "analysis_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    # ------------------------------------------------------------------
    # 样式出口: 本页 9 项散点图样式只由本页提供, App 的 _collect_style
    # 不再直接摸本页控件 —— 跨面板接缝从「读控件」降为「调方法」。
    #
    # ⚠️ 归属分两组(运行时实测确认):
    #   App 上   —— 由 App._grid_row 创建(_grid_row 被 4 页共用, 留 App):
    #               pc_marker / pc_size / bf_marker / bf_size
    #   本面板上 —— 由本页直接赋值创建:
    #               pc_color / bf_color / bf_marker2 / bf_color2 / bf_size2
    # ------------------------------------------------------------------
    def scatter_style(self):
        """返回散点图(庞加莱/分岔)的点型/颜色/大小, 共 9 项"""
        def num(var, default):
            try:
                return float(var.get())
            except Exception:
                return default

        a = self.app          # _grid_row 生成的控件仍在 App 上
        return {
            "pc_marker": a.pc_marker_var.get().strip() or "点",
            "pc_color": self.pc_color_var.get().strip(),
            "pc_size": num(a.pc_size_var.get, None),
            "bf_marker": a.bf_marker_var.get().strip() or "圆圈",
            "bf_color": self.bf_color_var.get().strip(),
            "bf_size": num(a.bf_size_var.get, None),
            "bf_marker2": self.bf_marker2_var.get().strip(),
            "bf_color2": self.bf_color2_var.get().strip(),
            "bf_size2": num(self.bf_size2_var.get, None),
        }

    def set_scatter_style(self, pc_marker="点", pc_color="", pc_size=None,
                          bf_marker="圆圈", bf_color="", bf_size=None,
                          bf_marker2="", bf_color2="", bf_size2=None):
        """样式载入时回填散点图样式"""
        a = self.app

        def put(var, val):
            if val is None:
                var.set("")
            elif isinstance(val, (int, float)):
                var.set(f"{float(val):g}")
            else:
                var.set(str(val))

        put(a.pc_marker_var, pc_marker)
        put(self.pc_color_var, pc_color)
        put(a.pc_size_var, pc_size)
        put(a.bf_marker_var, bf_marker)
        put(self.bf_color_var, bf_color)
        put(a.bf_size_var, bf_size)
        put(self.bf_marker2_var, bf_marker2)
        put(self.bf_color2_var, bf_color2)
        put(self.bf_size2_var, bf_size2)

    # @@BODY@@
