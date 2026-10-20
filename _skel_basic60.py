# -*- coding: utf-8 -*-
"""稳定性分析页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 8 个方法 + 14 个控件 + 2 个网格控件。**代码逐行原样搬迁**。

本页含三组计算（结果都留在页内、不弹窗，与「计算」菜单同源）：
  * 雅可比矩阵 / 特征多项式 / 特征值（符号线性化，各平衡点处求值）
  * 定点 Lyapunov 指数（basic_lefix_*，与「基础性分析」页 lefix 互不干扰）
  * Kaplan-Yorke 维数（结果写入 ky_result）

## 共享内核（故意留在 App，不搬）
  `_run_le_fixed`   定点 LE 计算核心（基础性分析页也用）
  `_set_ky_result`  写 ky_result（LE 谱 worker 的 _poll 也用 → 接缝①）
  `_jacobian_text`  静态方法（「计算」菜单也用）
  `eq_info_mirror`  由 App._set_eq_info 镜像写（系统定义页更新时联动 → 接缝②）

## 控件归属
| 位置 | 数量 | 说明 |
|---|---|---|
| **本页直接创建** | 14 | 按钮 / 结果框 / 镜像框 / `_basic_result_text` 等 |
| **仍在 App 上** | 2 | `basic_lefix_param/vals`（`_grid_row` 创建，4 页共用必须留 App）⇒ 本页经 `self.app.<name>` 访问 |

⚠️ `_grid_row` 生成的控件名带 **`_var` / `_cb` 后缀**（不是 key 本身）。
"""
from __future__ import annotations

import numpy as np
import tkinter as tk
from tkinter import messagebox, ttk

from dynanasys.gui_panel import Panel


class BasicPanel(Panel):
    # 稳定性分析

    tag = "basic"
    prefix = "basic_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    # @@BODY@@
