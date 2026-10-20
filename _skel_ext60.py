# -*- coding: utf-8 -*-
"""扩展分析页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 `_build_ext_tab` 152 行 + 9 个控件。**代码逐行原样搬迁**。

本页含四类分析：功率谱 / 吸引子盆 / 双参数扫描 / 盒计数维。

## 样式出口（方案 A 的一块）
本页的**参数平面正/负两块色区颜色**（`pl_pos_color` / `pl_neg_color`）
语义上属本页，但被 App 的 `_collect_style` 与 `_load_style_into_widgets`
读取 ⇒ 不能让 App 直摸本页控件。收敛为两个方法：

| 方法 | 用途 |
|---|---|
| `pl_colors()` | 返回 `(负色区, 正色区)`；留空 = 内置色标 |
| `set_pl_colors(neg, pos)` | 样式载入时回填 |

**对外接口零变化** —— `App._collect_style()` 的签名与 `PlotStyle`
返回值完全不变，`runner.py` / `plotting.py` 一行不用改。

## 控件归属

| 位置 | 数量 | 说明 |
|---|---|---|
| **本页直接创建** | 9 | `do_power`/`do_basin`/`do_boxdim`/`do_scan2d` 四个任务开关、`pl_*_color_var`/`_cb` 四个色区控件、`pw_style_cols` |
| **仍在 App 上** | 20 | 由 `App._grid_row` 创建（`_grid_row` 被 4 页共用必须留 App）⇒ 本页经 `self.app.<name>` 访问 |

⚠️ `_grid_row` 生成的控件名带 **`_var` / `_cb` 后缀**
（`setattr(self, key + "_var", var)`），不是 key 本身。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from dynanasys import plotting as _pl
from dynanasys.gui_panel import Panel


class ExtPanel(Panel):
    # 扩展分析

    tag = "ext"
    prefix = "ext_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    # ------------------------------------------------------------------
    # 样式出口: 本页 2 个色区颜色只由本页提供, App 的 _collect_style
    # 不再直接摸本页控件 —— 跨面板接缝从「读控件」降为「调方法」。
    # ------------------------------------------------------------------
    def pl_colors(self):
        """返回 (负色区, 正色区) 颜色; 留空 = 内置色标"""
        return (self.pl_neg_color_var.get().strip(),
                self.pl_pos_color_var.get().strip())

    def set_pl_colors(self, neg="", pos=""):
        """样式载入时回填色区颜色"""
        self.pl_neg_color_var.set(neg or "")
        self.pl_pos_color_var.set(pos or "")

    # @@BODY@@
