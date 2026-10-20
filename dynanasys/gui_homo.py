# -*- coding: utf-8 -*-
"""同宿 / 异宿轨检测页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 3 个方法（130 行）+ 5 个控件。**代码逐行原样搬迁**。

本页是 60 里**最干净**的一页：
  · 不用 `_grid_row`（5 个控件全部直接创建）
  · 外部依赖只有 `on_homoclinic_run`（本页自己的回调）
  · 但**要跨线程**：worker 里算完经 msgq 回主线程更新结果区
    ⇒ 结果区与按钮由面板自己更新，`_poll` 只转发。

样式出口：无（本页不产图，只出文本报告）。
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from dynanasys.engine import CancelToken
from dynanasys.gui_panel import Panel


class HomoPanel(Panel):
    # 同宿 / 异宿轨检测

    tag = "homo"
    prefix = "hc_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    def build(self, nb):
        """同宿 / 异宿轨检测页签 (Tier B)。

        B7（已实现）：沿不稳定流形外推 + 最小距离比判据, 检测同宿/异宿轨。
        B8（已实现）：见「复杂性分析」页。
        B5/B6（DDE/PDE）：由 dynsys13 (4.0) 提供, 此处仅作状态标注。
        """
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="同宿 / 异宿轨检测")

        ttk.Label(
            f,
            text="B7 同宿 / 异宿轨检测：先求系统全部不动点并分类, 对每个**鞍点**"
                 "沿不稳定流形方向外推多级 eps, 观察轨道是否流回鞍点附近。"
                 "判据 q = 轨道到鞍点的最小距离 / eps；存在 eps 使 q 显著小于 1 "
                 "即判为同宿轨（两端同一鞍点）或异宿轨（两端不同鞍点）。",
            foreground="#555", justify=tk.LEFT, wraplength=620
        ).pack(anchor=tk.W, pady=(0, 8))

        card = ttk.LabelFrame(f, text="B7 · 同宿 / 异宿轨检测（全版本 · 已实现）")
        card.pack(fill=tk.X, pady=(0, 6))
        self.hc_tmax_var = tk.StringVar(value="3000")
        self.hc_eps_var = tk.StringVar(value="1e-3,1e-4,1e-5,1e-6,1e-7,1e-8")
        self.hc_tol_var = tk.StringVar(value="0.2")
        row = ttk.Frame(card)
        row.pack(anchor=tk.W, padx=6, pady=6)
        ttk.Label(row, text="积分时长 T_max:").pack(side=tk.LEFT)
        ttk.Entry(row, textvariable=self.hc_tmax_var, width=9).pack(
            side=tk.LEFT, padx=(2, 12))
        ttk.Label(row, text="外推 eps 序列:").pack(side=tk.LEFT)
        ttk.Entry(row, textvariable=self.hc_eps_var, width=26).pack(
            side=tk.LEFT, padx=(2, 12))
        ttk.Label(row, text="判据阈值 q<:").pack(side=tk.LEFT)
        ttk.Entry(row, textvariable=self.hc_tol_var, width=7).pack(
            side=tk.LEFT, padx=(2, 12))
        self.hc_run_btn = ttk.Button(row, text="开始检测", width=11,
                                     command=self.run)
        self.hc_run_btn.pack(side=tk.LEFT, padx=(4, 0))
        ttk.Label(card, text="提示：eps 序列用逗号分隔, 从大到小；"
                            "T_max 越大越能看清贴近鞍点的过程。",
                  foreground="#888").pack(anchor=tk.W, padx=6, pady=(0, 6))

        wrap = ttk.Frame(f)
        wrap.pack(fill=tk.BOTH, expand=True)
        sb = ttk.Scrollbar(wrap, orient=tk.VERTICAL)
        self.hc_result = tk.Text(wrap, height=18, wrap=tk.NONE,
                                 font=("Consolas", 10), yscrollcommand=sb.set)
        sb.configure(command=self.hc_result.yview)
        self.hc_result.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.hc_result.configure(state=tk.DISABLED)

        road = ttk.LabelFrame(f, text="其余项状态")
        road.pack(fill=tk.X, pady=(8, 0))
        for label, desc, host, status, color in [
              ("B8 · 混沌量化补强",
               "0–1 混沌检验、关联维、替代数据检验"
               "（信息论族与拓扑熵见『复杂性分析』页）。",
               "全版本", "已实现 · 见『复杂性分析』页", "#1b5e20"),
              ("B5 · DDE 时滞模块",
               "离散时滞 ODE 求解与时滞分岔延续（分段常数变分 CBC），"
               "对标 DDE-BIFTOOL；分数阶记忆 ≠ 离散时滞。",
               "dynsys13（4.0）", "已由 dynsys13 (4.0) 提供", "#1565c0"),
              ("B6 · PDE-lite（线法）",
               "1D PDE 经空间离散（有限差分 / 谱）降级为大型 ODE，"
               "复用积分 / 分岔 / LE 内核，不重写 PDE 求解器。",
               "dynsys13（4.0）", "已由 dynsys13 (4.0) 提供", "#1565c0")]:
            r = ttk.Frame(road)
            r.pack(fill=tk.X, padx=6, pady=2)
            ttk.Label(r, text=f"{label}  —  {desc}", foreground="#333",
                      justify=tk.LEFT, wraplength=520).pack(anchor=tk.W)
            rr = ttk.Frame(r)
            rr.pack(anchor=tk.W)
            ttk.Label(rr, text="宿主: ", foreground="#666").pack(side=tk.LEFT)
            ttk.Label(rr, text=host, foreground="#1565c0").pack(side=tk.LEFT)
            ttk.Label(rr, text="    状态: ", foreground="#666").pack(side=tk.LEFT)
            ttk.Label(rr, text=status, foreground=color).pack(side=tk.LEFT)

    def run(self):
        """B7 同宿/异宿轨检测：解析系统后启后台线程"""
        if not self.app._require_idle():
            return
        system = self.app.on_parse()
        if system is None:
            return
        try:
            t_max = float(self.hc_tmax_var.get().strip() or "3000")
            tol = float(self.hc_tol_var.get().strip() or "0.2")
            eps_list = [float(s) for s in
                        self.hc_eps_var.get().replace(";", ",").split(",")
                        if s.strip()]
            if not eps_list:
                raise ValueError("eps 序列不能为空")
            if any(e <= 0 for e in eps_list):
                raise ValueError("eps 必须为正数")
            if tol <= 0:
                raise ValueError("判据阈值必须为正")
        except ValueError as exc:
            messagebox.showwarning("同宿 / 异宿轨检测", str(exc))
            return
        cfg = {"t_max": t_max, "tol": tol, "eps": eps_list,
               "n": system.dim}
        self.app._set_running(True)
        self.hc_run_btn.configure(state=tk.DISABLED)
        self.app._log("=" * 60)
        self.app._log("[同宿/异宿轨检测] 开始探测 …")
        self.app.worker = threading.Thread(target=self._run,
                                       args=(system, cfg), daemon=True)
        self.app.worker.start()

    def _run(self, system, cfg):
        """后台线程：B7 检测"""
        try:
            from dynanasys import homoclinic as _hc
            from dynanasys import floquet
            f, jac = floquet.system_fjac(system)
            # 不动点初值: 用初值与原点作种子
            seeds = [np.zeros(system.dim)]
            try:
                for ic in self.app._get_ic_list()[:3]:
                    seeds.append(np.asarray(ic, float))
            except Exception:
                pass
            recs, saddles, eqs = _hc.detect_connections(
                f, jac, seeds, eps_list=cfg["eps"], t_max=cfg["t_max"],
                tol_ratio=cfg["tol"])
            txt = _hc.format_report(recs, saddles, eqs, tol_ratio=cfg["tol"])
            self.put(("homoclinic", [], txt))
        except Exception as exc:
            import traceback
            self.put(("homoclinic", [],
                           "[错误] " + traceback.format_exc(limit=4)))

    def set_result(self, txt):
        self.hc_result.configure(state=tk.NORMAL)
        self.hc_result.delete("1.0", tk.END)
        self.hc_result.insert("1.0", txt)
        self.hc_result.configure(state=tk.DISABLED)
