# -*- coding: utf-8 -*-
"""绘图设置页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 7 个方法（约 400 行）+ 18 个控件。**代码逐行原样搬迁**。

本页是**全局绘图基准**：背景 / 字体 / 线型 / 图例 / 配色 / 坐标轴 / 逐初值点曲线。

## 样式出口（方案 A 的第三块 —— 闭环）
原 `App._collect_style` 是个**跨页聚合器**：读本页 8 个字段
+ 基础分析页 9 项散点样式 + 扩展分析页 2 个色区。
现拆成三块面板出口 + App 侧约 30 行的合并层：

| 出口 | 归属 |
|---|---|
| `StylePanel.collect()` | 本页 8 个字段 + 逐图类型坐标轴 + 逐初值点曲线 |
| `AnalysisPanel.scatter_style()` | 基础分析页 9 项散点图样式 |
| `ExtPanel.pl_colors()` | 扩展分析页 2 个参数平面色区 |

**对外接口零变化** —— `App._collect_style()` 的签名与 `PlotStyle`
返回值完全不变，`runner.py` / `plotting.py` 一行不用改。

## 状态归属
`_axis_rows`（逐图类型坐标轴行）与 `_series_rows`（逐初值点曲线行）
是**本页状态** ⇒ 随面板走。`_style_paned` / `_style_left` / `_style_tab`
等布局容器亦然。
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from dynanasys import plotting as _pl
from dynanasys.gui_panel import Panel


class StylePanel(Panel):
    # 绘图设置

    tag = "style"
    prefix = "style_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self._axis_rows = {}
        self._series_rows = []
        self._series_parent = None
        self.build(parent)

    # ------------------------------------------------------------------
    # 样式出口: 本页的全局基准 + 坐标轴 + 曲线
    # ------------------------------------------------------------------
    def collect(self):
        """收集本页的绘图设置 -> PlotStyle（不含散点/色区，那两块走别的面板）"""
        st = _pl.PlotStyle(
            palette=self.style_palette.get(),
            font=self.style_font.get(),
            line_styles=self.style_linestyles.get(),
            legend_pos=self.style_legend_pos.get(),
            background=self.style_bg.get(),
            show_grid=bool(self.style_grid.get()),
            markers=bool(self.style_markers.get()),
        )
        # 数值项: 解析失败则沿用内置默认, 不打断用户
        def num(var_get, default):
            try:
                return float(var_get())
            except Exception:
                return default
        st.font_size = num(self.style_font_size_var.get, st.font_size)
        st.line_width = num(self.style_line_width_var.get, st.line_width)
        st.axes_linewidth = num(self.style_axes_lw_var.get, st.axes_linewidth)

        # 逐图类型的坐标轴
        for key, row in self._axis_rows.items():
            a = _pl.AxisStyle()
            # 框型: 界面存的是中文显示名, 需反查内部值
            fr_label = row["boxed"].get()
            a.frame = next((k for k, v in _pl.AXIS_FRAMES.items()
                            if v == fr_label), "boxed")
            a.boxed = (a.frame == "boxed")       # 保留旧属性兼容
            a.arrow = bool(row["arrow"].get())
            ls = row["linestyle"].get()
            a.linestyle = _pl.AXIS_LINESTYLES.get(ls, ls or "-")
            lw = row["linewidth"].get().strip()
            a.linewidth = float(lw) if lw else None
            c = row["color"].get().strip()
            a.color = c if c else "black"
            # 只有偏离内置默认才算"用户设置", 否则回落内置, 保证默认一致
            st.axis_styles[key] = a
        # 逐初值点的曲线
        for i, row in enumerate(self._series_rows):
            s = _pl.SeriesStyle()
            c = row["color"].get().strip()
            s.color = c if c else None
            ls = row["linestyle"].get().strip()
            s.linestyle = _pl.SINGLE_LINESTYLES.get(ls) if ls else None
            lw = row["linewidth"].get().strip()
            s.linewidth = float(lw) if lw else None
            if i < len(st.series_styles):
                st.series_styles[i] = s
        return st

    # @@BODY@@
