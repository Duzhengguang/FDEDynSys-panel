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

    def build(self, nb):
        """周期性分析页

        回答用户最关心的两个问题:
          1. 扫描参数在哪些区间上是 稳定不动点 / 周期1 / 周期2 / ... / 混沌?
          2. 参数约等于多少时发生分岔?

        布局(与「稳定性分析」页同一套路: 纵向 PanedWindow + 两列网格)
          上行 = 左「扫描与截面」(控件取名/顺序对齐「基础性分析」页的
                 分岔图组 + 庞加莱组) / 右「判定参数」+「精确定位·引擎②」
                 **并排**两列 + 操作按钮
          下行 = 结果框(周期区间表 + 分岔点)

        算法见 dynanasys/bifscan.py (引擎①, 几何法):
          庞加莱截面交点 -> 单连接聚类 -> 簇数即周期数。
        精确定位见 dynanasys/bifpoint.py (引擎②):
          不动点→周期轨 走平衡点特征值延拓 (Hopf);
          周期 n→周期 m 走 Newton 打靶 + Floquet 乘子 + 沿参数延拓。
        """
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="周期性分析")
        self.bifurcation_tab = f

        ttk.Label(
            f,
            text="扫描一个参数, 给出「哪些区间是稳定不动点 / 周期1 / 周期2 / … / 混沌」"
                 "并标出分岔点位置。算法: 庞加莱截面交点聚类 —— 周期 n 轨"
                 "恰好与截面交于 n 个不同的点。",
            foreground="#555", justify=tk.LEFT,
            wraplength=520).pack(anchor=tk.W, pady=(0, 6))

        vsplit = ttk.PanedWindow(f, orient=tk.VERTICAL)
        vsplit.pack(fill=tk.BOTH, expand=True)
        top = ttk.Frame(vsplit)
        bottom = ttk.Frame(vsplit)
        vsplit.add(top, weight=0)
        vsplit.add(bottom, weight=1)
        top.columnconfigure(0, weight=1, uniform="bifcol")
        top.columnconfigure(1, weight=1, uniform="bifcol")
        bottom.columnconfigure(0, weight=1)
        # row0 weight=1: 结果 LabelFrame 吃满下行**全部**富余高度,
        # 否则它只按自身需求高度(标题+1 行文本)显示, 下面留一片空白
        # (与「稳定性分析」页修过的同一个坑: 只给 column 权重,
        #  没给 row 权重 -> sticky="nsew" 也无从伸展)。
        bottom.rowconfigure(0, weight=1)
        top.rowconfigure(0, weight=1)

        leftcol = ttk.Frame(top, padding=(0, 0, 6, 0))
        leftcol.grid(row=0, column=0, sticky="nsew")
        rightcol = ttk.Frame(top, padding=(6, 0, 0, 0))
        rightcol.grid(row=0, column=1, sticky="nsew")

        # ---------- 扫描与截面 (控件顺序对齐「基础性分析」页) ----------
        sf = ttk.LabelFrame(leftcol, text="扫描与截面")
        sf.pack(fill=tk.X)
        self.app._grid_row(sf, 0, "扫描参数:", "bif_param", [], "", width=10)
        self.app._grid_row(sf, 1, "范围:", "bif_start", None, "0", width=8,
                       second_label="到", second_key="bif_end",
                       second_default="6")
        self.app._grid_row(sf, 2, "步数:", "bif_steps", None, "50", width=8)
        self.app._grid_row(sf, 3, "截面变量:", "bif_plane",
                       ["z", "y", "x", "0", "1", "2"], "z", width=8,
                       second_label="截面值:", second_key="bif_val",
                       second_default="0.0")
        self.app._grid_row(sf, 4, "穿越方向:", "bif_dir",
                       ["up", "down", "both"], "up", width=8)
        self.app._grid_row(sf, 5, "记录变量:", "bif_rec",
                       ["x", "y", "z", "0", "1", "2"], "x", width=8)
        self.app._grid_row(sf, 6, "瞬态/采样时长:", "bif_trans", None, "500",
                       width=8, second_label="", second_key="bif_win",
                       second_default="1500")
        self.app._grid_row(sf, 7, "步长 dt:", "bif_dt", None, "0.005", width=8)
        ttk.Label(sf, foreground="#666",
                  text="步数=区间被分成的段数(实际点数=步数+1); "
                       "瞬态要足够长, 否则未收敛的振荡会被误判为周期轨").grid(
            row=8, column=0, columnspan=4, sticky=tk.W, pady=(2, 0))

        # 方案 A: 以平衡点为截面(修复收敛段空白)。默认不选中=原 z=0 方案;
        # 选中后复用「截面变量/记录变量」设置, 把截面卡在平衡点坐标上。
        self.eq_section_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            sf, text="以平衡点为截面（收敛段）",
            variable=self.eq_section_var).grid(
            row=9, column=0, columnspan=4, sticky=tk.W, pady=(2, 0))

        # 能力边界提示(不改任何判定逻辑): 本页引擎依赖经典 Floquet 理论,
        # 对分数阶系统一律拒绝; α 分岔走「基础性分析」页的分岔扫描。
        ttk.Label(sf, foreground="#666", wraplength=340, justify=tk.LEFT,
                  text="仅整数阶：本页用庞加莱映射 + Floquet 乘子，分数阶"
                       "系统（α<1）没有经典单值性矩阵，会被拒绝。"
                       "要以 α 作分岔参数，请到「基础性分析 → 分岔图」"
                       "把「扫描参数」选成 α"
                  ).grid(row=10, column=0, columnspan=4, sticky=tk.W,
                         pady=(2, 0))

        # ---------- 右栏上排: 「判定参数」与「精确定位」**并排**两列 ----------
        # 两者竖着堆时右栏比左栏高出约 120px —— 那部分高度是纯浪费,
        # 而结果框的高度 = 整页高度 − 上行控件区高度, 于是结果框白白矮 120px。
        # 并排后上行从 ~400px 降到 ~280px, 富余全部回到结果框。
        r2 = ttk.Frame(rightcol)
        r2.pack(fill=tk.X)
        r2.columnconfigure(0, weight=1, uniform="bifr")
        r2.columnconfigure(1, weight=1, uniform="bifr")

        # ---------- 判定参数 ----------
        jf = ttk.LabelFrame(r2, text="判定参数")
        jf.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self.app._grid_row(jf, 0, "聚类容差(相对):", "bif_tol", None, "1e-3",
                       width=10)
        self.app._grid_row(jf, 1, "混沌阈值(簇数≥):", "bif_pmax", None, "40",
                       width=10)
        self.app._grid_row(jf, 2, "丢弃前段比例:", "bif_discard", None, "0.4",
                       width=10)
        self.app._grid_row(jf, 3, "窄段精修轮数:", "bif_passes", None, "2",
                       width=10)
        ttk.Label(jf, foreground="#666", wraplength=280, justify=tk.LEFT,
                  text="容差 = 该值 × 参考尺度; 精修 = 单点段用成倍\n"
                       "时长重算(填 0 关闭)").grid(
            row=4, column=0, columnspan=4, sticky=tk.W, pady=(2, 0))

        # ---------- 精确定位 (引擎②) ----------
        ef2 = ttk.LabelFrame(r2, text="精确定位 · 引擎②")
        ef2.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        self.bif_only_sharp = tk.BooleanVar(value=True)
        ttk.Checkbutton(ef2, text="只处理可信段 (★)",
                        variable=self.bif_only_sharp).pack(anchor=tk.W)
        # 扫描时顺带把每个区间的稳定性指标算出来, 直接排在区间表里
        # 周期轨 → 非平凡 Floquet 乘子之模 |μ|; 稳定不动点 → 平衡点 max Re λ
        self.bif_mu = tk.BooleanVar(value=False)
        ttk.Checkbutton(ef2, text="区间表附算稳定性指标 |μ| / Re λ",
                        variable=self.bif_mu).pack(anchor=tk.W)
        # 分岔图标注 (v1.15.0): 把引擎② 精确定位的分岔点画到分岔图上。
        # 默认**不勾选** —— 未勾选时行为与旧版完全一致(零风险)。
        # 数据源是 Newton 打靶 + Floquet 乘子, 不是网格扫描的交点聚类,
        # 所以标注位置是精确值, 可直接写进论文。
        self.bif_mark = tk.BooleanVar(value=False)
        ttk.Checkbutton(ef2, text="分岔图标注分岔点 (引擎②结果)",
                        variable=self.bif_mark).pack(anchor=tk.W)
        self.bif_mark_pd_only = tk.BooleanVar(value=False)
        self.bif_mark_pd_cb = ttk.Checkbutton(
            ef2, text="    └ 只标倍周期", variable=self.bif_mark_pd_only)
        self.bif_mark_pd_cb.pack(anchor=tk.W)
        self.bif_refine_btn = tk.Button(
            ef2, text="精确定位分岔点", bg="#1565c0", fg="white",
            activebackground="#0d47a1", activeforeground="white",
            relief=tk.FLAT, padx=10, cursor="hand2", state=tk.DISABLED,
            command=self.refine)
        self.bif_refine_btn.pack(anchor=tk.W, pady=(4, 0))
        ttk.Label(ef2, foreground="#666", wraplength=280, justify=tk.LEFT,
                  text="先扫描再点它: Newton 打靶 + Floquet 乘子 →\n"
                       "精确值与分岔类型").pack(anchor=tk.W, pady=(2, 0))

        # ---------- 操作按钮 ----------
        act = ttk.Frame(rightcol)
        act.pack(fill=tk.X, pady=(8, 0))
        self.bif_btn = tk.Button(act, text="开始扫描", bg="#2e7d32",
                                 fg="white", activebackground="#1b5e20",
                                 activeforeground="white", relief=tk.FLAT,
                                 padx=12, cursor="hand2",
                                 command=self.scan)
        self.bif_btn.pack(side=tk.LEFT)
        self.bif_stop_btn = tk.Button(act, text="停止", relief=tk.FLAT,
                                      padx=10, cursor="hand2",
                                      state=tk.DISABLED,
                                      command=self.stop)
        self.bif_stop_btn.pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(act, text="从「基础性分析」导入",
                   command=self.import_figs).pack(side=tk.LEFT, padx=(12, 0))
        ttk.Button(act, text="复制结果",
                   command=self.copy_figs).pack(side=tk.RIGHT)
        ttk.Label(rightcol, foreground="#666",
                  text="初值取「系统定义」页「初值」框的第一行").pack(
            anchor=tk.W, pady=(4, 0))

        # ---------- 结果 ----------
        rf = ttk.LabelFrame(bottom, text="结果 · 周期区间表与分岔点")
        rf.grid(row=0, column=0, sticky="nsew")
        from tkinter.scrolledtext import ScrolledText
        self.bif_result = ScrolledText(rf, font=("Consolas", 10),
                                       relief=tk.GROOVE, bg="#f8f8f8",
                                       fg="#1a1a1a", width=1, height=1,
                                       wrap=tk.NONE)
        self.bif_result.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.bif_result.configure(state=tk.DISABLED)
        self._bif_result_text = ""
        self._bif_scan = None         # 最近一次引擎①的扫描结果(供引擎②用)
        self._bif_scan_text = ""      # 引擎①报告文本(引擎②结果追加在后面)
        self._bif_refine_items = None  # v1.15.0 引擎② 结果(供分岔图标注)

        self.app._build_ocont_frame(f)

    def scan(self):
        """扫描参数区间, 输出周期区间表与分岔点"""
        if self.worker is not None and self.worker.is_alive():
            messagebox.showwarning("提示", "有分析正在进行, 请先停止或等待完成")
            return
        system = self.app.on_parse()
        if system is None:
            return
        # 阶数守卫: 分数阶系统没有经典单值性矩阵, 直接拒绝而不是给错数
        if getattr(system, "is_fractional", False):
            self.set_result("[不支持] " + bifscan.ORDER_ERR.format(
                alpha=getattr(system, "alpha", 1.0),
                orders=", ".join(f"{o:g}" for o in system.orders)))
            messagebox.showwarning(
                "阶数不支持",
                "周期性分析（庞加莱映射 + Floquet 乘子）只适用于整数阶系统。\n"
                f"当前阶数 {bifscan.order_note(system)}。\n\n"
                "Caputo 分数阶系统有记忆效应、解算子无半群性质，\n"
                "不存在经典单值性矩阵，强行套用会得到错误的分岔点。\n"
                "请在「系统定义」页把阶数设为 1 后再扫描；\n"
                "若要以 α 为分岔参数，请用分数阶引擎的 α 分岔扫描。")
            return
        pname = self.app.bif_param_var.get().strip()
        if not pname:
            messagebox.showwarning("提示", "该系统没有参数, 无法做分岔扫描")
            return
        if pname not in system.param_names:
            messagebox.showerror(
                "参数错误", f"参数 {pname} 不在系统参数 {system.param_names} 中")
            return
        try:
            p0 = float(self.app.bif_start_var.get())
            p1 = float(self.app.bif_end_var.get())
            steps = int(float(self.app.bif_steps_var.get()))
            plane = self.app.bif_plane_var.get().strip() or "z"
            pval = float(self.app.bif_val_var.get())
            direction = self.app.bif_dir_var.get().strip() or "up"
            rec = self.app.bif_rec_var.get().strip() or "x"
            t_trans = float(self.app.bif_trans_var.get())
            t_win = float(self.app.bif_win_var.get())
            dt = float(self.app.bif_dt_var.get())
            tol_rel = float(self.app.bif_tol_var.get())
            pmax = int(float(self.app.bif_pmax_var.get()))
            discard = float(self.app.bif_discard_var.get())
            passes = int(float(self.app.bif_passes_var.get()))
            want_mu = bool(self.bif_mu.get())
        except ValueError as exc:
            messagebox.showerror("设置错误", f"输入无法解析为数字: {exc}")
            return
        if steps < 1:
            messagebox.showerror("设置错误", "步数必须 ≥ 1")
            return
        if dt <= 0 or t_trans < 0 or t_win <= 0:
            messagebox.showerror("设置错误", "步长与时长必须为正数")
            return
        if not (0.0 <= discard < 0.9):
            messagebox.showerror("设置错误", "丢弃前段比例应在 [0, 0.9) 内")
            return

        ic_list = self.app._get_ic_list()
        ic = ic_list[0] if ic_list else [0.95, 0.95, 0.0]

        self.app.token = CancelToken()
        self.token.set_progress_cb(lambda frac, msg: self.put(
            ("progress", frac, msg)))
        self.running(True)
        self.set_result(
            f"正在扫描 {pname} ∈ [{p0:g}, {p1:g}]（{steps + 1} 个点）…\n"
            f"截面 {plane} = {pval:g}, 方向 {direction}, "
            f"瞬态 {t_trans:g} / 采样 {t_win:g}, dt = {dt:g}")
        self.app._log(f"[周期性分析] 扫描 {pname} ∈ [{p0:g}, {p1:g}]  步数 {steps}, "
                  f"截面 {plane}={pval:g}({direction}), 记录 {rec}, "
                  f"T_trans={t_trans:g}, T_win={t_win:g}, dt={dt:g}")

        def work():
            try:
                scan = bifscan.scan_periods(
                    system, pname, p0, p1, steps,
                    plane_var=plane, plane_val=pval, direction=direction,
                    record_var=rec, ic=ic,
                    base=(t_trans, t_win, dt),
                    refine_passes=passes,
                    tol_rel=tol_rel, pmax_cut=pmax, discard=discard,
                    with_floquet=want_mu, token=self.token)
                text = bifscan.format_scan_report(scan)
                # 留给引擎②: 扫描结果对象 + 报告文本(精修结果追加在后面)
                self._bif_scan = scan
                self._bif_scan_text = text
                self.put(("bifscan", text, "ok"))
            except RuntimeError as exc:
                if "中止" in str(exc):
                    self.put(("bifscan", "[已中止] 分岔扫描", "abort"))
                else:
                    self.put(("bifscan", f"[错误] {exc}", "err"))
            except Exception as exc:
                import traceback
                tb = traceback.format_exc(limit=3)
                self.put(("bifscan", f"[错误] {exc}\n\n{tb}", "err"))

        threading.Thread(target=work, daemon=True).start()

    def refine(self):
        """引擎②: 对扫描出的每个分岔点做精确定位"""
        if self.worker is not None and self.worker.is_alive():
            messagebox.showwarning("提示", "有分析正在进行, 请先停止或等待完成")
            return
        scan = getattr(self, "_bif_scan", None)
        if scan is None:
            messagebox.showinfo("提示", "请先点「开始扫描」得到周期区间表")
            return
        system = self.app.on_parse()
        if system is None:
            return
        # 阶数守卫（与 on_bif_scan 同一原则: 宁可拒绝, 不给错数）
        if getattr(system, "is_fractional", False):
            self.set_result("[不支持] " + bifscan.ORDER_ERR.format(
                alpha=getattr(system, "alpha", 1.0),
                orders=", ".join(f"{o:g}" for o in system.orders)))
            messagebox.showwarning(
                "阶数不支持",
                "精确定位依赖 Floquet 乘子 / 不动点特征值，只适用于整数阶系统。\n"
                f"当前阶数 {bifscan.order_note(system)}。\n"
                "请在「系统定义」页把阶数设为 1 后再定位。")
            return
        try:
            t_trans = float(self.app.bif_trans_var.get())
            t_win = float(self.app.bif_win_var.get())
            dt = float(self.app.bif_dt_var.get())
        except ValueError:
            messagebox.showerror("设置错误", "瞬态/采样时长/步长必须为数字")
            return
        ic_list = self.app._get_ic_list()
        ic = ic_list[0] if ic_list else [0.95, 0.95, 0.0]
        only_sharp = bool(self.bif_only_sharp.get())

        self.app.token = CancelToken()
        self.token.set_progress_cb(lambda frac, msg: self.put(
            ("progress", frac, msg)))
        self.bif_refine_btn.configure(state=tk.DISABLED)
        self.set_result(self._bif_scan_text +
                             "\n\n正在精确定位分岔点 …\n"
                             "(Newton 打靶沿参数延拓, 追踪 |μ| 或 Re λ 的过零点)")
        self.app._log(f"[周期性分析] 引擎② 精确定位: {len(scan['bif_points'])} 个候选"
                  f"{'（仅可信段）' if only_sharp else ''}")

        def work():
            try:
                items = bifpoint.analyze_transitions(
                    scan, system, ic, t_trans=t_trans, t_win=t_win, dt=dt,
                    only_sharp=only_sharp, token=self.token)
                text = bifpoint.format_bifurcation_report(items,
                                                          scan["pname"])
                self.put(("bifrefine", text, "ok", items))
            except RuntimeError as exc:
                if "中止" in str(exc):
                    self.put(("bifrefine", "\n[已中止] 精确定位", "abort", None))
                else:
                    self.put(("bifrefine", f"\n[错误] {exc}", "err", None))
            except Exception as exc:
                import traceback
                tb = traceback.format_exc(limit=3)
                self.put(("bifrefine", f"\n[错误] {exc}\n\n{tb}", "err", None))

        threading.Thread(target=work, daemon=True).start()

    def import_figs(self):
        """把「基础性分析」页的分岔图组 + 庞加莱组设置搬过来"""
        pairs = [
            ("bif_param_var", "bf_param_var"),
            ("bif_start_var", "bf_start_var"),
            ("bif_end_var", "bf_end_var"),
            ("bif_steps_var", "bf_steps_var"),
            ("bif_plane_var", "pc_plane_var"),
            ("bif_val_var", "pc_val_var"),
            ("bif_dir_var", "pc_dir_var"),
            ("bif_rec_var", "pc_rec_var"),
            ("bif_trans_var", "pc_trans_var"),
            ("bif_win_var", "pc_win_var"),
            ("bif_dt_var", "pc_dt_var"),
        ]
        n = 0
        for dst, src in pairs:
            sv = getattr(self.app, src, None)
            dv = getattr(self.app, dst, None)
            if sv is not None and dv is not None:
                dv.set(sv.get())
                n += 1
        # 扫描用的瞬态/采样时长默认比"出图用"的长得多(要等轨道收敛),
        # 若导入的是出图默认值(100/300), 自动放大到扫描推荐值。
        try:
            if float(self.app.bif_trans_var.get()) < 200:
                self.app.bif_trans_var.set("500")
            if float(self.app.bif_win_var.get()) < 800:
                self.app.bif_win_var.set("1500")
        except ValueError:
            pass
        self.app._log(f"[周期性分析] 已从「基础性分析」页导入 {n} 项设置")

    def copy_figs(self):
        txt = getattr(self, "_bif_result_text", "")
        if not txt.strip():
            messagebox.showinfo("复制", "结果区为空, 请先点「开始扫描」")
            return
        self.app.clipboard_clear()
        self.app.clipboard_append(txt)
        self.app._log("[周期性分析] 结果已复制到剪贴板")

    def stop(self):
        if self.token is not None:
            self.token.cancelled = True
            self.app._log("[周期性分析] 正在中止扫描 …")

    def collect_marks(self):
        """收集分岔点标注数据 (v1.15.0)

        数据来源是**引擎②** 的 Newton 打靶 + Floquet 乘子精确定位结果,
        不是网格扫描的交点聚类 —— 后者在瞬态不足时会把噪声当成分支,
        标出来的"倍周期"位置是错的。

        未勾选「分岔图标注分岔点」-> 返回 None, 出图行为与旧版完全一致。
        勾了但还没跑引擎② -> 同样返回 None(不空标注)。
        """
        try:
            if not bool(self.bif_mark.get()):
                return None
        except Exception:           # noqa: BLE001  控件还没建
            return None
        items = getattr(self, "_bif_refine_items", None)
        if not items:
            return None
        try:
            from dynanasys.bifmark import collect_marks
            return collect_marks(items,
                                 only_doubling=bool(
                                     self.bif_mark_pd_only.get()))
        except Exception as exc:    # noqa: BLE001
            self.app._log(f"[分岔标注] 收集失败: {exc}")
            return None

    def set_result(self, text):
        self._bif_result_text = text
        self.bif_result.configure(state=tk.NORMAL)
        self.bif_result.delete("1.0", tk.END)
        self.bif_result.insert("1.0", text)
        self.bif_result.configure(state=tk.DISABLED)

    def running(self, on):
        """扫描中: 禁用「开始扫描」、启用「停止」"""
        self.bif_btn.configure(state=(tk.DISABLED if on else tk.NORMAL))
        self.bif_stop_btn.configure(state=(tk.NORMAL if on else tk.DISABLED))
