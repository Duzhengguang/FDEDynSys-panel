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

    def build(self, nb):
        """复杂性分析页: 信息论复杂度族 + 拓扑熵专线

        数据源: 变量 x(t) 轨迹(去瞬态) 或 庞加莱返回映射; 后者额外给出
        拓扑熵 h_top = ln ρ(T)(符号动力学 → 转移矩阵 → 邻接谱半径)。
        可选参数扫描: 沿某参数扫指标, 画 指标-参数 曲线。
        结果: 指标表(页内) + 共享结果区的 C-H 平面 / 指标-参数曲线。
        """
        from dynanasys import plotting as _pl
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="复杂性分析")
        ttk.Label(f,
                  text="信息论复杂度: Shannon / 排列熵 PE / 样本熵 SampEn / "
                        "近似熵 ApEn / 统计复杂度 C_JS / LZ 复杂度; "
                        "庞加莱源额外给出拓扑熵 h_top。",
                  foreground="#555").pack(anchor=tk.W)
        ttk.Label(f,
                  text="可随『运行分析』一起算, 也可在本页单独运行。",
                  foreground="#555").pack(anchor=tk.W, pady=(0, 6))

        # ---------- 两栏布局 ----------
        # 左栏: 数据源 / 积分采样设置 / 指标勾选
        # 右栏: 嵌入参数 / 参数扫描 / 混沌量化补强(B8)
        # (原先所有窗体竖排在左栏, 控件一多页面就拉得很长, 而右侧一直空着)
        body = ttk.Frame(f)
        body.pack(fill=tk.X)
        body.columnconfigure(0, weight=2)
        body.columnconfigure(1, weight=3)
        leftcol = ttk.Frame(body)
        leftcol.grid(row=0, column=0, sticky="nsew")
        rightcol = ttk.Frame(body)
        rightcol.grid(row=0, column=1, sticky="nsew")

        # ---------- 数据源 ----------
        src = ttk.LabelFrame(leftcol, text="数据源")
        src.pack(fill=tk.X, pady=(0, 6))
        self.app._grid_row(src, 0, "数据源:", "cx_source",
                       ["变量 x(t)", "庞加莱返回映射"], "变量 x(t)", width=16)
        self.app._grid_row(src, 1, "变量(数据源=变量):", "cx_var",
                       None, "", width=10)
        ttk.Label(src, foreground="#666",
                  text="变量名或下标(0..n-1); 留空=首个变量").grid(
            row=1, column=2, columnspan=2, sticky=tk.W)
        # 庞加莱设置
        pset = ttk.LabelFrame(src, text="庞加莱设置 (数据源=庞加莱时生效)")
        pset.grid(row=2, column=0, columnspan=4, sticky=tk.W, pady=(2, 0))
        self.app._grid_row(pset, 0, "截面变量:", "cx_pc_var", None, "z", width=6,
                       second_label="截面值:", second_key="cx_pc_val",
                       second_default="0")
        self.app._grid_row(pset, 1, "穿越方向:", "cx_pc_dir",
                       ["up", "down", "both"], "up", width=8,
                       second_label="分区数 n_part:",
                       second_key="cx_npart", second_default="2")
        self.app._grid_row(pset, 2, "符号轴 axis:", "cx_sym_axis", None, "0", width=6)

        # ---------- 积分设置 ----------
        integ = ttk.LabelFrame(leftcol, text="积分 / 采样设置")
        integ.pack(fill=tk.X, pady=(0, 6))
        self.app._grid_row(integ, 0, "瞬态时长:", "cx_ttrans", None, "50",
                       width=8, second_label="采样时长:",
                       second_key="cx_twin", second_default="300")
        self.app._grid_row(integ, 1, "步长 dt:", "cx_dt", None, "0.005", width=8)

        # ---------- 嵌入参数 ----------
        emb = ttk.LabelFrame(rightcol, text="嵌入参数 (仅信息论族)")
        emb.pack(fill=tk.X, pady=(0, 6))
        self.cx_auto = tk.BooleanVar(value=False)
        ttk.Checkbutton(emb, text="自动选取 m/τ (互信息+假近邻)",
                        variable=self.cx_auto).grid(
            row=0, column=0, sticky=tk.W)
        self.app._grid_row(emb, 1, "嵌入维 m:", "cx_m", None, "3", width=6,
                       second_label="时延 τ:", second_key="cx_tau",
                       second_default="1")
        self.app._grid_row(emb, 2, "SampEn/ApEn 容差 r (空=0.2σ):",
                       "cx_r", None, "", width=10)

        # ---------- 指标 ----------
        met = ttk.LabelFrame(leftcol, text="指标 (勾选要计算的项)")
        met.pack(fill=tk.X, pady=(0, 6))
        self.cx_shannon = tk.BooleanVar(value=True)
        self.cx_pe = tk.BooleanVar(value=True)
        self.cx_sampen = tk.BooleanVar(value=False)
        self.cx_apen = tk.BooleanVar(value=False)
        self.cx_cjs = tk.BooleanVar(value=True)
        self.cx_lz = tk.BooleanVar(value=True)
        self.cx_htop = tk.BooleanVar(value=False)
        for j, (lab, var) in enumerate(
                (("Shannon 熵", self.cx_shannon),
                 ("排列熵 PE", self.cx_pe),
                 ("样本熵 SampEn", self.cx_sampen),
                 ("近似熵 ApEn", self.cx_apen),
                 ("统计复杂度 C_JS", self.cx_cjs),
                 ("LZ 复杂度", self.cx_lz),
                 ("拓扑熵 h_top (庞加莱)", self.cx_htop))):
            ttk.Checkbutton(met, text=lab, variable=var).grid(
                row=j // 4, column=j % 4, sticky=tk.W, padx=(0, 12))

        # ---------- 参数扫描 ----------
        scf = ttk.LabelFrame(rightcol, text="参数扫描 (可选, 画 指标-参数 曲线)")
        scf.pack(fill=tk.X, pady=(0, 6))
        self.cx_scan = tk.BooleanVar(value=False)
        ttk.Checkbutton(scf, text="启用参数扫描",
                        variable=self.cx_scan).grid(
            row=0, column=0, sticky=tk.W)
        self.app._grid_row(scf, 1, "扫描参数:", "cx_scan_param", None, "", width=8)
        ttk.Label(scf, text="指标:").grid(row=1, column=2, sticky=tk.W,
                                          padx=(10, 0))
        self.cx_scan_metric_var = tk.StringVar(value="pe")
        self.cx_scan_metric_cb = ttk.Combobox(
            scf, textvariable=self.cx_scan_metric_var,
            values=["pe", "shannon", "sampen", "apen", "cjs", "lz"],
            width=8, state="readonly")
        self.cx_scan_metric_cb.grid(row=1, column=3, sticky=tk.W)
        self.app._grid_row(scf, 2, "范围 起,止:", "cx_scan_range", None, "0,6",
                       width=12, second_label="网格数:",
                       second_key="cx_scan_n", second_default="40")

        # ---------- 混沌量化补强 (B8) ----------
        b8 = ttk.LabelFrame(rightcol,
                            text="混沌量化补强 (B8): 关联维 D₂ / 0-1 混沌检验 / 替代数据")
        b8.pack(fill=tk.X, pady=(0, 6))
        self.app._grid_row(b8, 0, "关联维 m_max:", "cx_d2_mmax", None, "12", width=6,
                       second_label="替代数据 n_sur:",
                       second_key="cx_sur_n", second_default="19")
        b8bar = ttk.Frame(b8)
        b8bar.grid(row=1, column=0, columnspan=4, sticky=tk.W, pady=(2, 0))
        ttk.Button(b8bar, text="关联维 D₂ (B8)", width=14,
                   command=lambda: self.app.on_cx_extra_run("d2")).pack(
            side=tk.LEFT, padx=(0, 6))
        ttk.Button(b8bar, text="0-1 混沌检验 (B8)", width=14,
                   command=lambda: self.app.on_cx_extra_run("test01")).pack(
            side=tk.LEFT, padx=(0, 6))
        ttk.Button(b8bar, text="替代数据检验 (B8)", width=14,
                   command=lambda: self.app.on_cx_extra_run("surrogate")).pack(
            side=tk.LEFT)

        # ---------- 按钮 ----------
        bar = ttk.Frame(f)
        bar.pack(fill=tk.X, pady=(4, 2))
        self.cx_run_btn = ttk.Button(bar, text="运行复杂性分析", width=16,
                                     command=self.run)
        self.cx_run_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.cx_stop_btn = ttk.Button(bar, text="中止", width=8,
                                      command=self.app.on_stop,
                                      state=tk.DISABLED)
        self.cx_stop_btn.pack(side=tk.LEFT)

        # ---------- 结果文本 ----------
        from tkinter.scrolledtext import ScrolledText
        self.cx_result = ScrolledText(f, height=14, font=("Consolas", 10))
        self.cx_result.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        self.cx_result.configure(state=tk.DISABLED)

    def run(self):
        """复杂性分析: 解析系统后启后台线程(复用 self.worker/self.token)"""
        if not self.app._require_idle():
            return
        system = self.app.on_parse()
        if system is None:
            return
        cfg = self.collect_config()
        if cfg is None:
            return
        self.app.token = CancelToken()
        self.token.set_progress_cb(
            lambda frac, msg: self.put(("progress", frac, msg)))
        self.app._set_running(True)
        self.cx_run_btn.configure(state=tk.DISABLED)
        self.cx_stop_btn.configure(state=tk.NORMAL)
        self.app.prog["value"] = 0
        self.app.prog_lbl.configure(text="复杂性分析计算中 …")
        self.app._log("=" * 60)
        self.app._log("[复杂性分析] 开始计算 …")
        self.app.worker = threading.Thread(
            target=self._run, args=(system, cfg), daemon=True)
        self.app.worker.start()

    def _run(self, system, cfg):
        """后台线程: 单点指标 或 参数扫描, 结果经 msgq 回传 UI"""
        import math
        dim = system.dim
        ic_list = self.app._get_ic_list()
        ic = ic_list[0]
        t_trans = cfg["t_trans"]
        t_win = cfg["t_win"]
        dt = cfg["dt"]
        t_end = t_trans + t_win
        src = cfg["source"]
        vname = cfg["var"]
        if vname in system.variables:
            vidx = system.variables.index(vname)
        elif vname.isdigit() and 0 <= int(vname) < dim:
            vidx = int(vname)
        else:
            vidx = 0

        def series_factory(override=None):
            if override is None:
                sys2 = system
            else:
                # system.exprs 中是 sympy 表达式对象, 不能用 ODESystem(...) 重建
                # 系统(会触发 str(e).strip() -> AttributeError)。直接就地覆写参数
                # 即可, 积分器每次都重读 system.params。
                system.params[cfg["scan_param"]] = float(override)
                sys2 = system
            if src == "var":
                t, traj = engine.simulate(sys2, ic, t_end, dt=dt)
                mask = t >= t_trans
                return np.asarray(traj[vidx][mask], float)
            vals, _info = engine.poincare_section(
                sys2, ic, t_trans, t_win, dt,
                plane_var=cfg["pc_var"], plane_val=cfg["pc_val"],
                direction=cfg["pc_dir"], record_var=None)
            return np.asarray(vals, float)

        try:
            metrics = [k for k, on in
                       (("shannon", cfg["shannon"]), ("pe", cfg["pe"]),
                        ("sampen", cfg["sampen"]), ("apen", cfg["apen"]),
                        ("cjs", cfg["cjs"]), ("lz", cfg["lz"])) if on]
            if not metrics:
                metrics = ["pe"]
            m = None if cfg["auto"] else cfg["m"]
            tau = 1 if cfg["auto"] else cfg["tau"]
            r = cfg["r"]

            # ---- 参数扫描分支 ----
            if cfg["scan"]:
                lo, hi = cfg["scan_range"]
                n = cfg["scan_n"]
                pvals = np.linspace(lo, hi, n)
                pv, vals, ns = _cx.scan_complexity(
                    series_factory, pvals, metric=cfg["scan_metric"],
                    m=cfg["m"], tau=cfg["tau"], r=r)
                fig = _cx.plot_metric_scan(
                    pv, vals, cfg["scan_metric"], pname=cfg["scan_param"])
                finite = vals[np.isfinite(vals)]
                lines = [f"参数扫描: {cfg['scan_param']} ∈ [{lo:g}, {hi:g}], "
                         f"网格 N={n}",
                         f"指标: {cfg['scan_metric']}   m={cfg['m']} τ="
                         f"{cfg['tau']}"]
                if finite.size:
                    lines.append(
                        f"范围: [{finite.min():.4g}, {finite.max():.4g}]  "
                        f"均值 {finite.mean():.4g}")
                    d = np.diff(finite)
                    lines.append(f"相邻变化 max|Δ| = {np.nanmax(np.abs(d)):.4g}")
                lines.append("-" * 52)
                lines.append("（在右侧结果区查看 指标-参数 曲线）")
                self.put(("complexscan", [("指标-参数曲线", fig)],
                               "\n".join(lines)))
                return

            # ---- 单点分析分支 ----
            x = series_factory()
            if x.size < 10:
                self.put(("complexity", [],
                               "[错误] 序列过短(去瞬态后点数 < 10), "
                               "请增大采样时长或减小瞬态"))
                return
            self.put(("progress", 0.3, "计算信息论指标 …"))
            res = _cx.complexity_profile(
                x, m, tau, r, metrics=metrics, auto=cfg["auto"])
            # 拓扑熵专线
            if cfg["htop"] and src == "poincare":
                self.put(("progress", 0.7, "计算拓扑熵 …"))
                _vals, info = engine.poincare_section(
                    system, ic, t_trans, t_win, dt,
                    plane_var=cfg["pc_var"], plane_val=cfg["pc_val"],
                    direction=cfg["pc_dir"], record_var=None)
                pts = np.asarray(info.get("pts"), float)
                if pts.size and pts.ndim == 2:
                    sym = _cx.symbolize_poincare(
                        pts, axis=cfg["sym_axis"], n_part=cfg["npart"])
                    T = _cx.transition_matrix(sym, cfg["npart"])
                    htop = _cx.topological_entropy(T)
                    res["h_top"] = float(htop)
                    res["n_part"] = int(cfg["npart"])
                    res["n_sym"] = int(len(np.unique(sym)))
            report = _cx.format_complexity_report(
                res, cfg={
                    "source": (("变量 " + cfg["var"]) if src == "var"
                               else "庞加莱返回映射"),
                    "auto": cfg["auto"]})
            figs = []
            if "pe" in res and "cjs_C" in res:
                pe = res["pe"]
                pe_v = 0.0 if (isinstance(pe, float) and math.isnan(pe)) else pe
                rec = [{"pe_norm": float(pe_v), "C": float(res["cjs_C"]),
                        "label": "current", "category": self.category(res)}]
                figs.append(("C-H 复杂度-熵平面", _cx.plot_ch_plane(rec)))
            self.put(("complexity", figs, report))
        except RuntimeError as exc:
            if "中止" in str(exc):
                self.put(("complexity", [], "[已中止] 复杂性分析"))
            else:
                self.put(("complexity", [], f"[错误] {exc}"))
        except Exception as exc:
            import traceback
            self.put(("complexity", [],
                           "[错误] " + traceback.format_exc(limit=3)))

    def collect_config(self):
        """收集复杂性分析页的设置 -> dict; 非法输入返回 None(已弹窗)"""
        def num(key, default):
            try:
                return float(getattr(self.app, key + "_var").get())
            except Exception:
                return default

        try:
            t_trans = num("cx_ttrans", 50.0)
            t_win = num("cx_twin", 300.0)
            dt = num("cx_dt", 0.005)
            if t_trans < 0 or t_win <= 0 or dt <= 0:
                raise ValueError("瞬态/采样时长与步长必须为正数")
            m = int(round(num("cx_m", 3)))
            tau = int(round(num("cx_tau", 1)))
            if m < 2:
                m = 2
            if tau < 1:
                tau = 1
            npart = int(round(num("cx_npart", 2)))
            if npart < 2:
                npart = 2
            r = num("cx_r", 0.0)
            r = r if r > 0 else None
        except ValueError as exc:
            messagebox.showerror("设置错误", str(exc))
            return None

        source = self.app.cx_source_var.get()
        var = self.app.cx_var_var.get().strip()
        if source.startswith("变量") and not var:
            var = self.app.var_list[0] if self.app.var_list else "0"
        cfg = {
            "source": "var" if source.startswith("变量") else "poincare",
            "var": var,
            "pc_var": self.app.cx_pc_var_var.get().strip() or None,
            "pc_val": num("cx_pc_val", 0.0),
            "pc_dir": self.app.cx_pc_dir_var.get(),
            "sym_axis": int(round(num("cx_sym_axis", 0))),
            "npart": npart,
            "t_trans": t_trans, "t_win": t_win, "dt": dt,
            "m": m, "tau": tau, "auto": self.cx_auto.get(), "r": r,
            "shannon": self.cx_shannon.get(), "pe": self.cx_pe.get(),
            "sampen": self.cx_sampen.get(), "apen": self.cx_apen.get(),
            "cjs": self.cx_cjs.get(), "lz": self.cx_lz.get(),
            "htop": self.cx_htop.get(),
            "scan": self.cx_scan.get(),
        }
        if cfg["scan"]:
            pname = self.app.cx_scan_param_var.get().strip()
            if not pname:
                messagebox.showerror("设置错误", "请填写扫描参数名")
                return None
            if self.app.system is None or pname not in self.app.system.param_names:
                avail = list(self.app.system.param_names) if self.app.system else []
                messagebox.showerror(
                    "设置错误",
                    f"扫描参数 {pname!r} 不在系统参数 {avail} 中")
                return None
            try:
                lo, hi = (float(x) for x in
                          self.app.cx_scan_range_var.get().split(","))
                n = int(round(float(self.app.cx_scan_n_var.get())))
            except Exception:
                messagebox.showerror("设置错误", "扫描范围/网格数格式错误")
                return None
            if lo >= hi or n < 2:
                messagebox.showerror("设置错误",
                                     "扫描范围需 起<止, 网格数≥2")
                return None
            cfg["scan_param"] = pname
            cfg["scan_range"] = (lo, hi)
            cfg["scan_n"] = n
            cfg["scan_metric"] = self.cx_scan_metric_var.get()
        # 拓扑熵需要庞加莱源
        if cfg["htop"] and cfg["source"] != "poincare":
            messagebox.showwarning("提示",
                "拓扑熵 h_top 需要『庞加莱返回映射』数据源, 已忽略该项")
            cfg["htop"] = False
        return cfg

    def set_result(self, txt):
        self.cx_result.configure(state=tk.NORMAL)
        self.cx_result.delete("1.0", tk.END)
        self.cx_result.insert("1.0", txt)
        self.cx_result.configure(state=tk.DISABLED)

    def category(self, res):
        """按 PE / LZ 粗判 C-H 平面着色类别"""
        import math
        pe = res.get("pe")
        lz = res.get("lz")
        if pe is None or (isinstance(pe, float) and math.isnan(pe)):
            return "chaos"
        if pe > 0.85 and (lz is None or lz > 1.2):
            return "random"
        if pe < 0.35:
            return "period"
        return "chaos"
