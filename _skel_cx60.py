# -*- coding: utf-8 -*-
"""复杂性分析页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 6 个方法（383 行）+ 14 个控件。**代码逐行原样搬迁**。

本页是 60 里**控件归属最复杂**的一页：

1. **20 个控件由 `App._grid_row` 创建**（`_grid_row` 被 4 页共用必须留 App）
   —— 所以它们搬迁后**仍在 App 上**，本页经 `self.app.<name>` 访问：
   ```
   cx_d2_mmax_var  cx_dt_var      cx_m_var       cx_npart_var
   cx_pc_dir_cb    cx_pc_dir_var  cx_pc_val_var  cx_pc_var_var
   cx_r_var        cx_scan_n_var  cx_scan_param_var
   cx_scan_range_var  cx_source_cb  cx_source_var
   cx_sur_n_var    cx_sym_axis_var  cx_tau_var    cx_ttrans_var
   cx_twin_var     cx_var_var
   ```
   ⚠️ 真实名字带 **`_var` / `_cb` 后缀**（`_grid_row` 内部
   `setattr(self, key + "_var", var)`），不是 key 本身。

2. **动态取值** —— `_collect_complexity_config` 用
   `getattr(self, key + "_var").get()` 取 9 个 key：
   `cx_dt / cx_m / cx_npart / cx_pc_val / cx_r / cx_sym_axis /
   cx_tau / cx_ttrans / cx_twin`
   ⇒ 正则扫不到，必须在搬迁脚本里**显式改写为 `getattr(self.app, ...)`**。

3. **14 个本页直接创建的控件**随面板走（`cx_result` / `cx_run_btn` /
   `cx_stop_btn` / `cx_auto` / `cx_shannon` / `cx_pe` / `cx_sampen` /
   `cx_apen` / `cx_cjs` / `cx_lz` / `cx_htop` / `cx_scan` /
   `cx_scan_metric_cb` / `cx_scan_metric_var`）。

4. **`_append_cx_figs` 故意留在 App** —— 它是全局动作
   （把图件并入「分析结果」列表），被 `_poll` 调用，不属本页。
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from dynanasys import complexity as _cx
from dynanasys import engine
from dynanasys.engine import CancelToken
from dynanasys.gui_panel import Panel


class ComplexityPanel(Panel):
    # 复杂性分析

    tag = "complexity"
    prefix = "cx_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    # @@BODY@@
