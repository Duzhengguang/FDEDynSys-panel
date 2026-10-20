# -*- coding: utf-8 -*-
"""余维分岔页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 9 个方法（358 行）+ 21 个控件。**代码逐行原样搬迁**。

本页含**两块功能**：
  ① 余维分岔（A3 计算最大 Lyapunov 指数 / A4 余维-2 扫描）
  ② 分数阶 FDE 严格延续（A1）—— 2.0/3.0/4.0 专属，1.0 无此功能

两块的控件都由 `_build_codim_tab` 创建，故**同在本面板**。
（`cont_*` 那一组将来可再拆成独立子面板，与 dynsys50 的 `OcontPanel` 对称。）

本页**不用** `_grid_row`（21 个控件全部直接创建）。

## 与 dynsys50 的差异
⚠️ 多了 `cont_*` 六个控件（分数阶延拓）——
`cont_alpha_var` / `cont_ds_var` / `cont_guess_var` / `cont_p_cb` /
`cont_p_var` / `cont_r_var` / `cont_run_btn`
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from dynanasys import codim2 as _cd2
from dynanasys.engine import CancelToken
from dynanasys.gui_panel import Panel


class CodimPanel(Panel):
    # 余维分岔

    tag = "codim"
    prefix = "codim_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    # @@BODY@@
