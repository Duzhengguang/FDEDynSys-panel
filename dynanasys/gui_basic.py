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

        # ---------- 收敛检验 (随采样时长 T) ----------
        convf = ttk.Frame(lfx)
        convf.grid(row=2, column=0, columnspan=4, sticky=tk.W, pady=(4, 0))
        ttk.Label(convf, text="收敛 T_win:").pack(side=tk.LEFT)
        self.basic_le_conv_wins_var = tk.StringVar(value="100,200,400,800")
        tk.Entry(convf, textvariable=self.basic_le_conv_wins_var, width=18,
                 relief=tk.GROOVE).pack(side=tk.LEFT, padx=(2, 4))
        self.basic_le_conv_btn = tk.Button(convf, text="收敛检验 (随 T)",
                                     bg="#6a1b9a", fg="white",
                                     activebackground="#4a148c",
                                     activeforeground="white",
                                     relief=tk.FLAT, padx=10, cursor="hand2",
                                     command=self.on_calc_le_convergence)
        self.basic_le_conv_btn.pack(side=tk.LEFT)
        ttk.Label(convf, text=" 自动校验 Liouville (ΣL=⟨∇·F⟩)",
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

    # ==================================================================
    # Lyapunov 谱收敛检验 (随采样时长 T) —— 评审人要求的可复现证据
    # ==================================================================
    def on_calc_le_convergence(self):
        """收敛检验: 在多个 T_win 下各算一次 Lyapunov 谱, 看是否收敛 + Liouville 校验"""
        import threading
        from dynanasys import classify_lyapunov, CancelToken
        if self.app.worker is not None and self.app.worker.is_alive():
            messagebox.showwarning("提示", "有分析正在进行, 请先停止或等待完成")
            return
        system = self.app.on_parse()
        if system is None:
            return
        # 分数阶 (0<α<1) 自本版起已支持 Lyapunov 指数谱: 统一入口
        # engine.lyapunov_spectrum 自动转交 fengine (Caputo PECE +
        # 变分方程 D^αΦ = JΦ + 分段重启 QR), 不再拦截分数阶系统。
        # 注意: 分数阶 LE 是有限时间量, 收缩方向渐近 → 0,
        # ΣL = ⟨∇·F⟩ 的 Liouville 强自检不适用 (结果中另行标注)。
        raw = self.basic_le_conv_wins_var.get().replace("，", ",")
        tws = []
        for tok in [s for s in raw.split(",") if s.strip()]:
            try:
                v = float(tok)
                if v <= 0:
                    raise ValueError
                tws.append(v)
            except ValueError:
                messagebox.showerror("设置错误", f"T_win '{tok}' 须为正数字")
                return
        if not tws:
            messagebox.showwarning("提示", "请至少给一个 T_win, 如 100,200,400,800")
            return
        try:
            t_trans = float(self.app.le_trans_var.get())
            dt = float(self.app.le_dt_var.get())
        except ValueError:
            messagebox.showerror("设置错误", "瞬态时长/步长必须为数字")
            return
        ic_list = self.app._get_ic_list()
        ic = ic_list[0] if ic_list else [0.95, 0.95, 0.0]

        self.app.token = CancelToken()
        self.app.token.set_progress_cb(lambda frac, msg: self.app.msgq.put(
            ("progress", frac, msg)))
        self.app._lefix_result_to("收敛检验中 …\n" + ", ".join(f"T={v:g}" for v in tws),
                                  self.basic_lefix_result)
        self.basic_le_conv_btn.configure(state=tk.DISABLED)
        self.app._log(f"[LE 收敛] T_win={tws}, T_trans={t_trans:g}, dt={dt:g}")

        def work():
            from dynanasys import engine, plotting
            try:
                data = engine.lyapunov_convergence(
                    system, tws, ic=ic, t_trans=t_trans, dt=dt,
                    token=self.app.token)
                lines = ["=== Lyapunov 谱收敛性检验 (随采样时长 T) ===",
                         f"T_trans={t_trans:g}, dt={dt:g}, "
                         f"ic=({', '.join(f'{v:g}' for v in ic)})", ""]
                hdr = (f"{'T_win':>8} " +
                       " ".join(f"L{k+1:>10}" for k in range(system.dim)) +
                       f" {'ΣL':>10} {'⟨∇·F⟩':>10} {'|Δ|':>9}  判读")
                lines.append(hdr)
                lines.append("-" * len(hdr))
                le_rows, avg_rows = [], []
                for rec in data:
                    if rec["le"] is None:
                        lines.append(f"{rec['t_win']:>8.0f}  (失败/发散)")
                        continue
                    le = rec["le"]
                    le_rows.append(le)
                    avg_rows.append(rec["avg_div"])
                    row = " ".join(f"{le[k]:>+10.4f}" for k in range(system.dim))
                    ad = rec["avg_div"]
                    ad_s = f"{ad:>+10.4f}" if ad == ad else f"{'nan':>10}"
                    de = rec["liouville_err"]
                    de_s = f"{abs(de):>9.4f}" if de == de else f"{'nan':>9}"
                    kind, _ = classify_lyapunov(le)
                    lines.append(f"{rec['t_win']:>8.0f} {row} "
                                 f"{rec['sum_le']:>+10.4f} {ad_s} {de_s}  {kind}")
                lines.append("")
                ok = [r for r in data if r["le"] is not None]
                if len(ok) >= 2:
                    l1 = [r["le"][0] for r in ok]
                    drift = max(l1) - min(l1)
                    lines.append(
                        f"收敛判读: L1 在所列 T 上漂移 {drift:+.4f}"
                        f"({'已收敛' if drift < 0.01 else '仍漂移, 建议加长 T'}); "
                        f"自治连续流必含一个精确零指数(沿流方向), "
                        f"在排序谱中表现为某个 Lᵢ→0(对 3 维系统常是中间的 L2)。")
                if getattr(system, "is_fractional", False):
                    lines.append("注: 分数阶 (α<1) 收缩方向按 t^(−α) 代数衰减, "
                                 "Σλᵢ = ⟨∇·F⟩ 的 Liouville 强自检不成立; "
                                 "表中 ⟨∇·F⟩ 与 |Δ| 已置为 nan, 请勿据此判错。")
                else:
                    lines.append("Liouville 检验: Σλᵢ 与 ⟨∇·F⟩ 偏差 |Δ| 应 ≪ 1; "
                                 "若偏大, 检查发散/积分步长。")
                figs = []
                if len(le_rows) >= 2:
                    try:
                        figs = plotting.plot_lyapunov_convergence(
                            [r["t_win"] for r in ok],
                            np.vstack(le_rows),
                            avg_divs=np.array(avg_rows))
                    except Exception as exc:
                        lines.append(f"[绘图跳过] {exc}")
                self.app.msgq.put(("leconv", "\n".join(lines), figs))
            except RuntimeError as exc:
                if "中止" in str(exc):
                    self.app.msgq.put(("leconv", "[已中止] 收敛检验", []))
                else:
                    self.app.msgq.put(("leconv", f"[错误] {exc}", []))
            except Exception as exc:
                self.app.msgq.put(("leconv", f"[错误] {exc}", []))

        threading.Thread(target=work, daemon=True).start()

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
