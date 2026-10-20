# -*- coding: utf-8 -*-
"""周期性分析页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 8 个方法（243 行）+ 14 个控件。**代码逐行原样搬迁**。

本页含**引擎①②**：
  引擎① 周期区间扫描（bifscan）
  引擎② Newton 打靶 + Floquet 乘子精确定位（bifpoint）

## 倍周期标注（v1.15.0 加的功能）
两个复选框控制分岔图上的分岔点标注：
  `bif_mark`        「分岔图标注分岔点 (引擎②结果)」
  `bif_mark_pd_only`「└ 只标倍周期」
⇒ `collect_marks()` 返回标注数据或 None → `AnalysisConfig.bf_marks`。

## 控件归属
| 位置 | 数量 | 说明 |
|---|---|---|
| **本页直接创建** | 14 | 按钮 / 结果区 / 两个标注复选框 / `_bif_scan` 等状态 |
| **仍在 App 上** | 35 | 由 `App._grid_row` 创建（`_grid_row` 被 4 页共用必须留 App）⇒ 本页经 `self.app.<name>` 访问 |

⚠️ `_grid_row` 生成的控件名带 **`_var` / `_cb` 后缀**
（`setattr(self, key + "_var", var)`），不是 key 本身。
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from dynanasys import bifscan, bifpoint
from dynanasys.engine import CancelToken
from dynanasys.gui_panel import Panel


class BifurcationPanel(Panel):
    # 周期性分析

    tag = "bif"
    prefix = "bif_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    # @@BODY@@
