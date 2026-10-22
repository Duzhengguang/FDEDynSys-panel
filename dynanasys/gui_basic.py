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

    def build(self, nb):
        """稳定性分析页 (v2.4.2 新增)

        布局(可拖拽分栏 + 上下严格对齐):
          整页 = 纵向 PanedWindow (上下可拖)
            上行 = 两列网格 (列宽 uniform 强制等分)
                   左: 分析结果(镜像) + 平衡点处线性化三按钮
                   右: Lyapunov 输入 + Kaplan-Yorke 按钮
            下行 = 同一套两列网格
                   左: 线性化共用结果框
                   右: 上 = LE 定点谱结果框(grid row0 weight=1, 吃满富余)
                       下 = Kaplan-Yorke 结果框(row1 无 weight, 贴底)
          上下竖向分界由同一套 uniform 列宽决定 -> 永远对齐。

        设计要点:
          * 四个计算类功能共用左下的**常驻结果区**, 不再弹 Toplevel;
            「计算」菜单里的同名项保持原样(仍弹窗), 两条路互不影响。
          * 本页的 LE 控件使用独立变量名 (basic_lefix_*), 与「基础性分析」
            页的 lefix_* 互不干扰、各自可独立计算(满足"原位保留")。
          * 所有结果框 width/height 设成 1 只把需求尺寸压到最小, 实际
            显示靠 grid/expand 撑满, 窗口不必为了页签变得很大。
        """
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="稳定性分析")
        self.basic_tab = f

        # ===== 整页纵向可拖拽分栏 =====
        vsplit = ttk.PanedWindow(f, orient=tk.VERTICAL)
        vsplit.pack(fill=tk.BOTH, expand=True)
        top = ttk.Frame(vsplit)
        bottom = ttk.Frame(vsplit)
        vsplit.add(top, weight=0)          # 初始只占自身需求高度
        vsplit.add(bottom, weight=1)       # 输出区吃掉全部富余高度
        self.basic_vsplit = vsplit
        for _host in (top, bottom):
            _host.columnconfigure(0, weight=1, uniform="basiccol")
            _host.columnconfigure(1, weight=1, uniform="basiccol")
            _host.rowconfigure(0, weight=1)

        leftcol = ttk.Frame(top, padding=(0, 0, 6, 0))
        leftcol.grid(row=0, column=0, sticky="nsew")
        rightcol = ttk.Frame(top, padding=(6, 0, 0, 0))
        rightcol.grid(row=0, column=1, sticky="nsew")

        from tkinter.scrolledtext import ScrolledText

        # ---------- 分析结果 (镜像「系统定义」页) ----------
        ef = ttk.LabelFrame(leftcol, text="分析结果 (与「系统定义」页同步, F9 后自动计算)")
        ef.pack(fill=tk.X)
        self.eq_info_mirror = tk.Text(ef, height=4, width=46,
                                      font=("Consolas", 10),
                                      relief=tk.FLAT, bg="#f6f6f6",
                                      fg="#8a1f1f")
        self.eq_info_mirror.pack(anchor=tk.W)
        self.eq_info_mirror.configure(state=tk.DISABLED)

        # ---------- 平衡点处线性化 ----------
        lf = ttk.LabelFrame(
            leftcol,
            text="平衡点处线性化 (符号雅可比; 特征多项式与特征值在各平衡点处求值)")
        lf.pack(fill=tk.X, pady=(8, 0))

        btns = ttk.Frame(lf)
        btns.pack(fill=tk.X)
        self.jac_btn = tk.Button(btns, text="雅可比矩阵", relief=tk.FLAT,
                                padx=8, cursor="hand2",
                                command=self.jacobian)
        self.jac_btn.pack(side=tk.LEFT)
        self.cp_btn = tk.Button(btns, text="特征多项式", relief=tk.FLAT,
                               padx=8, cursor="hand2",
                               command=self.charpoly)
        self.cp_btn.pack(side=tk.LEFT, padx=(6, 0))
        self.ev_btn = tk.Button(btns, text="特征值", relief=tk.FLAT,
                                padx=8, cursor="hand2",
                                command=self.eigen)
        self.ev_btn.pack(side=tk.LEFT, padx=(6, 0))
        self.bcopy_btn = tk.Button(btns, text="复制结果", relief=tk.FLAT,
                                   padx=8, cursor="hand2",
                                   command=self.copy)
        self.bcopy_btn.pack(side=tk.RIGHT)

        # ---------- Lyapunov 指数计算 (本页独立控件, 不复用分析页) ----------
        lfx = ttk.LabelFrame(rightcol, text="Lyapunov 指数计算")
        lfx.pack(fill=tk.X)
        self.app._grid_row(lfx, 0, "指定参数:", "basic_lefix_param", [], "",
                       width=10,
                       second_label="参数的数值:", second_key="basic_lefix_vals",
                       second_default="1,2,3,4", second_width=16)
        act = ttk.Frame(lfx)
        act.grid(row=1, column=0, columnspan=4, sticky=tk.W, pady=(4, 0))
        self.basic_lefix_btn = tk.Button(act, text="计算 LE 指数",
                                   bg="#2e7d32", fg="white",
                                   activebackground="#1b5e20",
                                   activeforeground="white",
                                   relief=tk.FLAT, padx=10, cursor="hand2",
                                   command=self.le_fixed)
        self.basic_lefix_btn.pack(side=tk.LEFT)
        ttk.Label(act, text=" 瞬态/采样时长/步长 沿用「基础性分析」页谱设置",
                  foreground="#666").pack(side=tk.LEFT)

        # ---------- Kaplan-Yorke 维数 ----------
        kf = ttk.LabelFrame(rightcol, text="Kaplan-Yorke 维数")
        kf.pack(fill=tk.X, pady=(8, 0))
        kact = ttk.Frame(kf)
        kact.pack(fill=tk.X)
        self.ky_btn = tk.Button(kact, text="计算 D_KY", bg="#1565c0",
                                fg="white", activebackground="#0d47a1",
                                activeforeground="white",
                                relief=tk.FLAT, padx=10, cursor="hand2",
                                command=self.kaplan_yorke)
        self.ky_btn.pack(side=tk.LEFT)
        ttk.Label(kact, text=" 用当前参数与初值的单点谱",
                  foreground="#666").pack(side=tk.LEFT)

        # ===== 下半: 输出区 (与上半共用同一套两列网格, 竖向分界严格对齐) =====
        out_lf = ttk.LabelFrame(
            bottom, text="结果 (雅可比矩阵 / 特征多项式 / 特征值)")
        out_lf.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.basic_result = ScrolledText(out_lf, font=("Consolas", 10),
                                          relief=tk.GROOVE,
                                          bg="#f8f8f8", fg="#1a1a1a",
                                          width=1, height=1, wrap=tk.NONE)
        self.basic_result.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.basic_result.configure(state=tk.DISABLED)
        self._basic_result_text = ""

        out_r = ttk.Frame(bottom)
        out_r.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self.basic_out_r = out_r

        ky_pane = ttk.LabelFrame(out_r, text="结果 · Kaplan-Yorke 维数")
        ky_pane.pack(side=tk.BOTTOM, fill=tk.X)
        self.ky_result = ScrolledText(ky_pane, font=("Consolas", 10),
                                      relief=tk.GROOVE, bg="#f4f8ff",
                                      fg="#0d3c78", width=1, height=3,
                                      wrap=tk.NONE)
        self.ky_result.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.ky_result.configure(state=tk.DISABLED)

        le_pane = ttk.LabelFrame(out_r, text="结果 · Lyapunov 指数谱 (定点)")
        le_pane.pack(side=tk.TOP, fill=tk.BOTH, expand=True, pady=(0, 6))
        self.basic_lefix_result = ScrolledText(le_pane, font=("Consolas", 10),
                                         relief=tk.GROOVE,
                                         bg="#fdf6f6", fg="#8a1f1f",
                                         width=1, height=1, wrap=tk.NONE)
        self.basic_lefix_result.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.basic_lefix_result.configure(state=tk.DISABLED)

    def le_fixed(self):
        """稳定性分析页 LE 定点计算入口 (结果写回该页 basic_lefix_result)"""
        self.app._run_le_fixed(self.app.basic_lefix_param_var, self.app.basic_lefix_vals_var,
                           self.basic_lefix_result, self.basic_lefix_btn)

    def set_result(self, text):
        """把文本写入稳定性分析页的共用结果区(并留副本供「复制结果」)"""
        self._basic_result_text = text
        self.basic_result.configure(state=tk.NORMAL)
        self.basic_result.delete("1.0", tk.END)
        self.basic_result.insert("1.0", text)
        self.basic_result.configure(state=tk.DISABLED)

    def copy(self):
        """复制稳定性分析页当前结果区内容到剪贴板"""
        txt = getattr(self, "_basic_result_text", "")
        if not txt.strip():
            messagebox.showinfo("复制", "结果区为空, 请先点上面的按钮计算")
            return
        self.app.clipboard_clear()
        self.app.clipboard_append(txt)
        self.app._log("[稳定性分析] 结果已复制到剪贴板")

    def jacobian(self):
        """稳定性分析页: 雅可比矩阵 (结果写入页内结果区, 不弹窗)"""
        if not self.app._require_idle():
            return
        try:
            system = self.app._get_parsed_system()
            self.set_result(self.app._jacobian_text(system))
            self.app._log("[稳定性分析] 雅可比矩阵: 已生成 (符号形式)")
        except ValueError as exc:
            messagebox.showwarning("提示", str(exc))

    def charpoly(self):
        """稳定性分析页: 各平衡点处特征多项式"""
        if not self.app._require_idle():
            return
        try:
            system = self.app._get_parsed_system()
        except ValueError as exc:
            messagebox.showwarning("提示", str(exc))
            return
        eqs = self.app._equilibria_or_warn(system)
        if not eqs:
            return
        lines = ["各平衡点处 J 的特征多项式p(λ) = det(λI − J):", ""]
        for n, e in enumerate(eqs):
            pt = ", ".join(f"{v:g}" for v in e["point"])
            lines.append(f"平衡点 P{n+1}({pt})  类型: {e['type']}")
            try:
                J = system.jacobian(0.0, np.asarray(e["point"])[None, :])[0]
                coeffs = np.real_if_close(np.poly(J), tol=1000).real
                lines.append(f"  p(λ) = {self.app._fmt_poly(coeffs)}")
            except Exception as exc:
                lines.append(f"  计算失败: {exc}")
            lines.append("")
        self.set_result("\n".join(lines))
        self.app._log(f"[稳定性分析] 特征多项式: {len(eqs)} 个平衡点")

    def eigen(self):
        """稳定性分析页: 各平衡点处特征值"""
        if not self.app._require_idle():
            return
        try:
            system = self.app._get_parsed_system()
        except ValueError as exc:
            messagebox.showwarning("提示", str(exc))
            return
        eqs = self.app._equilibria_or_warn(system)
        if not eqs:
            return
        lines = ["各平衡点处 J 的特征根 (特征值):", ""]
        for n, e in enumerate(eqs):
            pt = ", ".join(f"{v:g}" for v in e["point"])
            lines.append(f"平衡点 P{n+1}({pt})  类型: {e['type']}")
            for z in np.atleast_1d(e["eigs"]):
                z = complex(z)
                if abs(z.imag) < 1e-12:
                    lines.append(f"    λ = {z.real:+.6f}")
                else:
                    lines.append(f"    λ = {z.real:+.6f} ± "
                                 f"{abs(z.imag):.6f}i")
            lines.append("")
        self.set_result("\n".join(lines))
        self.app._log(f"[稳定性分析] 特征值: {len(eqs)} 个平衡点")

    def kaplan_yorke(self):
        """稳定性分析页: Kaplan-Yorke 维数 (结果写入页内, 不弹窗)"""
        self.app.on_menu_ky(inline=True)
