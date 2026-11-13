# -*- coding: utf-8 -*-
"""守恒系统（混沌海 + KAM 岛屿 / 守恒性校验）页面板 —— 八版同步模板。

从 dynsys10 的「守恒系统」页签搬迁为 Panel 类，遵守 gui_panel.py 契约：
  * 控件一律带 `cs_` 前缀（2026-10-19 on_cont_run 重名致面板被静默覆盖的教训）；
  * 全局状态一律经 self.app.xxx 访问；
  * 后台线程只经 self.put((tag, figs, txt)) 回主线程，on_result 里才碰控件。
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from dynanasys import engine
from dynanasys.gui_panel import Panel


class ConservativePanel(Panel):
    """守恒系统页：守恒性校验 + 截面 λ₁ 场 + 庞加莱散点 + 返回映射。"""

    tag = "conservative"
    prefix = "cs_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    def build(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="守恒系统")

        ttk.Label(
            f,
            text="守恒系统分析: ① 守恒性校验 (⟨∇·F⟩≈0, Liouville Σλᵢ≈0) "
                 "+ 首次积分 H 解析探测; ② 混沌海 + KAM 岛屿 —— 截面 λ₁ 网格场, "
                 "λ₁>0 → 海, λ₁≈0 → 岛屿; ③ 庞加莱截面散点 (可选停留时间染色) "
                 "+ 返回映射。",
            foreground="#555", justify=tk.LEFT, wraplength=620
        ).pack(anchor=tk.W, pady=(0, 8))

        # 预设行：示例参数 regime（纯混沌海 / 海+KAM岛屿）—— 即「双参数预设」
        pre = ttk.LabelFrame(f, text="示例预设（混沌海 regime 切换）")
        pre.pack(fill=tk.X, pady=(0, 6))
        prow = ttk.Frame(pre)
        prow.pack(anchor=tk.W, padx=6, pady=4)
        ttk.Label(prow, text="预设:").pack(side=tk.LEFT)
        self.cs_preset_var = tk.StringVar(value="自定义（当前系统）")
        self.cs_preset_cb = ttk.Combobox(
            prow, textvariable=self.cs_preset_var, width=24,
            values=["自定义（当前系统）", "纯混沌海 a=0.5",
                    "近对角双分支细带 a≈0.4",
                    "海+KAM岛屿(细扫确认) a≈0.002"],
            state="readonly")
        self.cs_preset_cb.pack(side=tk.LEFT, padx=(2, 8))
        self.cs_preset_cb.bind(
            "<<ComboboxSelected>>", lambda e: self.apply_preset())
        ttk.Label(prow, text="a 覆盖(留空=用系统):").pack(side=tk.LEFT)
        self.cs_a_override_var = tk.StringVar(value="")
        ttk.Entry(prow, textvariable=self.cs_a_override_var,
                  width=7).pack(side=tk.LEFT, padx=(2, 4))
        ttk.Label(prow, text="（选预设会自动填 a 与推荐范围/网格）",
                  foreground="#888").pack(side=tk.LEFT)

        card = ttk.LabelFrame(f, text="守恒系统 · 混沌海分析")
        card.pack(fill=tk.X, pady=(0, 6))

        row1 = ttk.Frame(card)
        row1.pack(anchor=tk.W, padx=6, pady=4)
        ttk.Label(row1, text="截面变量:").pack(side=tk.LEFT)
        self.cs_plane_var = tk.StringVar(value="z")
        ttk.Entry(row1, textvariable=self.cs_plane_var, width=6).pack(
            side=tk.LEFT, padx=(2, 10))
        ttk.Label(row1, text="截面位置:").pack(side=tk.LEFT)
        self.cs_plane_val_var = tk.StringVar(value="0.0")
        ttk.Entry(row1, textvariable=self.cs_plane_val_var, width=8).pack(
            side=tk.LEFT, padx=(2, 10))
        ttk.Label(row1, text="方向:").pack(side=tk.LEFT)
        self.cs_dir_var = tk.StringVar(value="up")
        ttk.Combobox(row1, textvariable=self.cs_dir_var,
                     values=["up", "down", "both"], width=6,
                     state="readonly").pack(side=tk.LEFT, padx=(2, 10))

        row2 = ttk.Frame(card)
        row2.pack(anchor=tk.W, padx=6, pady=2)
        ttk.Label(row2, text="截面范围 u_min,u_max,v_min,v_max:").pack(side=tk.LEFT)
        self.cs_bounds_var = tk.StringVar(value="-1.4,1.4,-1.4,1.4")
        ttk.Entry(row2, textvariable=self.cs_bounds_var, width=26).pack(
            side=tk.LEFT, padx=(2, 10))
        ttk.Label(row2, text="网格 nx,ny:").pack(side=tk.LEFT)
        self.cs_grid_var = tk.StringVar(value="14,14")
        ttk.Entry(row2, textvariable=self.cs_grid_var, width=8).pack(
            side=tk.LEFT, padx=(2, 10))

        row3 = ttk.Frame(card)
        row3.pack(anchor=tk.W, padx=6, pady=2)
        ttk.Label(row3, text="瞬态 t_trans:").pack(side=tk.LEFT)
        self.cs_ttrans_var = tk.StringVar(value="100")
        ttk.Entry(row3, textvariable=self.cs_ttrans_var, width=7).pack(
            side=tk.LEFT, padx=(2, 8))
        ttk.Label(row3, text="采样 t_win:").pack(side=tk.LEFT)
        self.cs_twin_var = tk.StringVar(value="250")
        ttk.Entry(row3, textvariable=self.cs_twin_var, width=7).pack(
            side=tk.LEFT, padx=(2, 8))
        ttk.Label(row3, text="步长 dt:").pack(side=tk.LEFT)
        self.cs_dt_var = tk.StringVar(value="0.005")
        ttk.Entry(row3, textvariable=self.cs_dt_var, width=7).pack(
            side=tk.LEFT, padx=(2, 8))

        row4 = ttk.Frame(card)
        row4.pack(anchor=tk.W, padx=6, pady=(4, 6))
        self.cs_run_btn = ttk.Button(row4, text="开始分析", width=11,
                                     command=self.run)
        self.cs_run_btn.pack(side=tk.LEFT, padx=(0, 10))
        ttk.Label(row4, text="λ₁ 场需 Benettin 扫描, 建议开启 Numba 加速; "
                            "无 Numba 时会很慢。",
                  foreground="#888").pack(side=tk.LEFT)

        row5 = ttk.Frame(card)
        row5.pack(anchor=tk.W, padx=6, pady=(0, 6))
        self.cs_probe_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row5, text="首次积分 H 解析探测 (sympy 精确秩)",
                        variable=self.cs_probe_var).pack(
            side=tk.LEFT, padx=(0, 16))
        self.cs_sticky_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row5, text="停留时间染色 (作用于第 2 张散点图)",
                        variable=self.cs_sticky_var).pack(side=tk.LEFT)

        wrap = ttk.Frame(f)
        wrap.pack(fill=tk.BOTH, expand=True)
        sb = ttk.Scrollbar(wrap, orient=tk.VERTICAL)
        self.cs_result = tk.Text(wrap, height=16, wrap=tk.NONE,
                                 font=("Consolas", 10), yscrollcommand=sb.set)
        sb.configure(command=self.cs_result.yview)
        self.cs_result.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.cs_result.configure(state=tk.DISABLED)

    # ------------------------------------------------------------------
    # 预设切换
    # 依据 scan_sea_island_fine.csv 的 a 细扫：λ₁≈0 的规则岛只出现在
    # a<=0.02；a≈0.4 的返回映射是近对角双分支细带，不是闭合 KAM 环。
    def apply_preset(self):
        sel = self.cs_preset_var.get()
        if sel.startswith("纯混沌海"):
            self.cs_a_override_var.set("0.5")
            self.cs_bounds_var.set("-1.4,1.4,-1.4,1.4")
            self.cs_grid_var.set("16,16")
        elif sel.startswith("近对角双分支"):
            self.cs_a_override_var.set("0.4")
            self.cs_bounds_var.set("-1.5,1.5,-1.5,1.5")
            self.cs_grid_var.set("16,16")
        elif sel.startswith("海+KAM岛屿"):
            self.cs_a_override_var.set("0.002")
            self.cs_bounds_var.set("-1.5,1.5,-1.5,1.5")
            self.cs_grid_var.set("12,12")
        else:
            self.cs_a_override_var.set("")
        self.log("[守恒系统] 已套用预设: %s (a 覆盖=%s)"
                 % (sel, self.cs_a_override_var.get() or "系统"))

    # ------------------------------------------------------------------
    # 结果回写 / 运行
    # ------------------------------------------------------------------
    def set_result(self, txt):
        self.cs_result.configure(state=tk.NORMAL)
        self.cs_result.delete("1.0", tk.END)
        self.cs_result.insert("1.0", txt)
        self.cs_result.configure(state=tk.DISABLED)

    def on_result(self, text, figs=None):
        """主线程：收到 worker 结果后更新界面。"""
        self.cs_run_btn.configure(state=tk.NORMAL)
        self.set_result(text)

    def run(self):
        """守恒系统分析：解析系统后启后台线程。"""
        if not self.app._require_idle():
            return
        system = self.app.on_parse()
        if system is None:
            return
        try:
            plane = self.cs_plane_var.get().strip() or None
            plane_val = float(self.cs_plane_val_var.get().strip() or "0.0")
            direction = (self.cs_dir_var.get() or "up").lower()
            bounds = [float(s) for s in
                      self.cs_bounds_var.get().split(",") if s.strip()]
            if len(bounds) != 4:
                raise ValueError("范围需 4 个数: u_min,u_max,v_min,v_max")
            nx, ny = (int(s) for s in
                      self.cs_grid_var.get().split(",") if s.strip())
            if nx < 2 or ny < 2:
                raise ValueError("网格分辨率至少为 2")
            t_trans = float(self.cs_ttrans_var.get().strip() or "100")
            t_win = float(self.cs_twin_var.get().strip() or "250")
            dt = float(self.cs_dt_var.get().strip() or "0.005")
            a_ov = (self.cs_a_override_var.get() or "").strip()
        except ValueError as exc:
            messagebox.showwarning("守恒系统", str(exc))
            return
        a_override = None
        if a_ov and "a" in getattr(system, "param_names", []):
            try:
                a_override = float(a_ov)
            except ValueError:
                messagebox.showwarning("守恒系统", "a 覆盖需为数值")
                return
        cfg = dict(plane_var=plane, plane_val=plane_val, direction=direction,
                   bounds=bounds, nx=nx, ny=ny, t_trans=t_trans,
                   t_win=t_win, dt=dt, a_override=a_override,
                   probe_integral=bool(self.cs_probe_var.get()),
                   sticky=bool(self.cs_sticky_var.get()))
        self.app._set_running(True)
        self.cs_run_btn.configure(state=tk.DISABLED)
        self.log("=" * 60)
        self.log("[守恒系统] 开始分析 …")
        self.app.worker = threading.Thread(target=self._run,
                                           args=(system, cfg), daemon=True)
        self.app.worker.start()

    def _run(self, system, cfg):
        """后台线程：守恒系统分析（诊断 + λ₁ 场 + 庞加莱散点 + 返回映射）。"""
        try:
            import numpy as np
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            from dynanasys import conservative as _cons

            have_numba = False
            try:
                import numba  # noqa: F401
                have_numba = True
            except Exception:
                pass

            ics = []
            try:
                ics = [np.asarray(ic, float)
                       for ic in self.app._get_ic_list()[:6]]
            except Exception:
                pass
            if not ics:
                ics = [np.zeros(system.dim)]

            # 参数覆盖: 临时改写 system.params['a']，结束前还原
            a_ov = cfg.get("a_override")
            saved_a = None
            lines = []
            if a_ov is not None and "a" in getattr(system, "param_names", []):
                saved_a = system.params.get("a")
                system.params["a"] = a_ov
                lines.append(f"ⓘ a 覆盖: a = {a_ov} (原 {saved_a})")

            lines.append("=== 守恒性诊断 (Liouville / 体积保持) ===")
            for k, ic in enumerate(ics[:3]):
                try:
                    diag = _cons.conservative_diagnostics(
                        system, tuple(ic), t_trans=cfg["t_trans"],
                        t_win=cfg["t_win"], dt=cfg["dt"])
                    lines.append(_cons.format_conservative_report(
                        diag, label=f"IC{k} {tuple(np.round(ic, 2))}"))
                except Exception as e:
                    lines.append(f"[IC{k}] 诊断失败: {e}")
            lines.append("")

            # 首次积分 H 解析探测（纯符号计算，约 1~2s；含 a=0 正对照）
            if cfg.get("probe_integral", True):
                try:
                    from dynanasys import first_integrals as _fi
                    self.put(("progress", 0.02, "首次积分解析探测 …"))
                    _pr = _fi.polynomial_first_integral_probe(
                        system, max_degree=6, exact=True, control=True)
                    _nr = _fi.canonical_near_integral(
                        system, n_samples=20000)
                    lines.append(_fi.format_integral_report(
                        _pr, _nr, a_value=system.params.get("a")))
                    lines.append("")
                except Exception as e:
                    lines.append(f"[首次积分探测] 跳过: {e}")
                    lines.append("")

            if not have_numba:
                cfg = dict(cfg)
                cfg["nx"] = min(cfg["nx"], 10)
                cfg["ny"] = min(cfg["ny"], 10)
                lines.append("⚠ 未检测到 Numba: λ₁ 场已自动缩小至 "
                             f"{cfg['nx']}x{cfg['ny']} 以保证可完成。")
            lines.append("=== 截面 λ₁ 场 (%s, 网格 %dx%d) ==="
                         % (cfg["plane_var"] or "最后维", cfg["nx"], cfg["ny"]))
            self.put(("progress", 0.05, "计算 λ₁ 场 …"))
            field = _cons.section_lambda1_field(
                system, plane_var=cfg["plane_var"],
                plane_val=cfg["plane_val"], direction=cfg["direction"],
                bounds=cfg["bounds"], nx=cfg["nx"], ny=cfg["ny"],
                t_trans=cfg["t_trans"], t_win=cfg["t_win"], dt=cfg["dt"],
                progress_cb=lambda fr, tx: self.put(
                    ("progress", 0.05 + 0.8 * fr, tx)))
            L1 = field["L1"]
            valid = field["valid"]
            lv = L1[valid]
            if lv.size:
                # 有限时间 Benettin 下限约 1/t_win，1e-3 会把 KAM 岛全判
                # 成海；与细扫脚本统一为主判据 0.02 + 四档敏感性。
                _th = (0.002, 0.01, 0.02, 0.05)
                lines.append(f"  有效网格点: {valid.sum()}/{valid.size}")
                lines.append(f"  λ₁ 范围: [{lv.min():+.4f}, {lv.max():+.4f}]")
                lines.append("  岛屿占比(阈值 0.002/0.01/0.02/0.05): "
                             + "/".join(f"{np.mean(lv <= t) * 100:.1f}%"
                                        for t in _th))
                lines.append(f"  混沌海占比(主判据 λ₁>0.02): "
                             f"{(1 - np.mean(lv <= 0.02)) * 100:.1f}%")
                lines.append("  解读: 岛占比>0 且海占比>0 → 海+岛共存; "
                             "全为海 → 连通混沌海")
            else:
                lines.append("  无有效网格点(轨迹大多发散/逃逸)")

            lines.append("")
            lines.append(f"=== 庞加莱截面散点 + 返回映射 ({field['plane']}) ===")
            scatter = {}
            for ic in ics[:5]:
                try:
                    _, info = engine.poincare_section(
                        system, tuple(ic), t_trans=100.0, t_win=300.0,
                        dt=cfg["dt"], plane_var=cfg["plane_var"] or None,
                        plane_val=cfg["plane_val"],
                        direction=cfg["direction"], record_var=None)
                    pts = info.get("pts", np.zeros((0, system.dim)))
                    if pts.shape[0]:
                        xy = pts[:, :2]
                        keep = np.all(np.abs(xy) < 4.0, axis=1)
                        xy = xy[keep]
                        if xy.shape[0]:
                            scatter[tuple(np.round(ic, 2))] = xy
                except Exception:
                    pass
            lines.append(f"  成功取截面的初值数: {len(scatter)}")
            self.put(("progress", 0.92, "计算返回映射网格 …"))
            return_pts = _cons.return_map_grid(
                system, plane_var=cfg["plane_var"] or None,
                plane_val=cfg["plane_val"], direction=cfg["direction"],
                bounds=cfg["bounds"], ng=10, t_trans=100.0, t_win=300.0,
                dt=cfg["dt"], track_var="x", escape=2.0, cap=9000)
            if return_pts.shape[0]:
                lines.append(f"  返回映射点 (x_n, x_n+1): {return_pts.shape[0]} 个")
                lines.append("  判据: 点沿闭合不变曲线(KAM岛, 如双叶环)排布 -> "
                             "岛屿; 弥散成云 -> 混沌海")
            else:
                lines.append("  返回映射: 无有效点")

            # 停留时间染色（可开关）：粗网格累计驻留时间场。
            # 用较粗的积分口径保证交互速度；报告里写明口径便于复算。
            residence = None
            if cfg.get("sticky", False):
                try:
                    self.put(("progress", 0.94, "计算停留时间场 …"))
                    residence = _cons.residence_field(
                        system, bounds=cfg["bounds"],
                        plane_var=cfg["plane_var"] or None,
                        plane_val=cfg["plane_val"],
                        direction=cfg["direction"], ng=8, bins=32,
                        t_trans=min(float(cfg["t_trans"]), 60.0),
                        t_win=min(float(cfg["t_win"]), 240.0),
                        dt=max(float(cfg["dt"]), 0.008), escape=4.0,
                        progress_cb=lambda fr, tx: self.put(
                            ("progress", 0.94 + 0.04 * fr, tx)))
                    lines.append("")
                    lines.append("  染色采样口径: ng=8, bins=32, "
                                 "t_win<=240, dt>=0.008")
                    lines.append(_cons.format_residence_report(residence))
                except Exception as e:
                    lines.append(f"[停留时间场] 跳过: {e}")
                    residence = None

            if saved_a is not None:
                try:
                    system.params["a"] = saved_a
                except Exception:
                    pass

            # 散点自适应范围：染色开启时数据源为驻留场的网格轨道
            _P = None
            if residence is not None and residence["pts"].shape[0]:
                _uv = residence["uv"]
                _P = residence["pts"][:, _uv]
                lines.append("  染色数据源: %d 条网格轨道, %d 个截面交点"
                             % (len(residence["groups"]),
                                residence["pts"].shape[0]))
            elif scatter:
                _P = np.vstack(list(scatter.values()))
            if _P is not None and _P.shape[0]:
                lines.append(
                    "  散点自适应范围: x∈[%.3g, %.3g], y∈[%.3g, %.3g]"
                    % (_P[:, 0].min(), _P[:, 0].max(),
                       _P[:, 1].min(), _P[:, 1].max()))

            txt = "\n".join(lines)
            # 三张独立结果图: 结果区图件列表按 1./2./3. 编号, 可分别预览/保存
            figs = []
            for _name, _maker in (
                ("Section lambda1 field",
                 lambda: self._cons_fig_lambda1(field)),
                ("Poincare section scatter",
                 lambda: self._cons_fig_scatter(scatter, field["plane"],
                                                residence)),
                ("Poincare return map",
                 lambda: self._cons_fig_return_map(return_pts)),
            ):
                try:
                    _f = _maker()
                    if _f is not None:
                        figs.append((_name, _f))
                except Exception:
                    pass
            self.put(("conservative", figs, txt))
        except Exception:
            import traceback
            self.put(("conservative", [],
                      "[错误] " + traceback.format_exc(limit=6)))

    # ------------------------------------------------------------------
    # 守恒系统 · 三张独立结果图（结果区图件列表按 1./2./3. 编号）
    # ------------------------------------------------------------------
    @staticmethod
    def _cons_new_fig():
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt.subplots(1, 1, figsize=(6.0, 4.5), dpi=110)

    def _cons_fig_lambda1(self, field):
        """1. Section lambda1 field —— λ₁ 场热力图（红=海, 蓝=岛, 含 colorbar）"""
        try:
            import numpy as np
            import matplotlib
            fig, ax = self._cons_new_fig()
            L1m = np.ma.masked_invalid(field["L1"])
            vmax = float(np.nanmax(np.abs(L1m))) or 1.0
            im = ax.pcolormesh(field["X"], field["Y"], L1m,
                               cmap=matplotlib.colormaps["jet"],
                               vmin=-vmax, vmax=vmax, shading="auto")
            fig.colorbar(im, ax=ax, label=r"$\lambda_1$")
            if field["valid"].any():
                try:
                    ax.contour(field["X"], field["Y"], L1m, levels=[0.0],
                               colors="white", linewidths=1.2,
                               linestyles="--")
                except Exception:
                    pass
            ax.set_xlabel(field["uv_names"][0])
            ax.set_ylabel(field["uv_names"][1])
            ax.set_title("Section lambda1 field (red=sea, blue=island)")
            fig.tight_layout()
            return fig
        except Exception:
            return None

    def _cons_fig_scatter(self, scatter, plane="z=0", residence=None):
        """2. Poincare section scatter —— 散点图, 两轴按实际数据自动缩放。

        不再套用 λ₁ 场的 bounds, 也不再用 aspect=equal/datalim 反向撑大
        坐标范围; 各轴取数据 min/max 并留 5% 边距, 有界结构自动填满画布。

        residence=None  -> 画系统初值的截面点（默认, 零回归）
        residence 给定  -> 画驻留场网格轨道的全部截面交点, 按
                           log(1+累计驻留时间) 上色并附 colorbar。
                           越界点标为「无数据」不参与染色。
        """
        try:
            import numpy as np
            import matplotlib
            fig, ax = self._cons_new_fig()
            chunks = []
            if residence is not None and residence["pts"].shape[0]:
                from dynanasys import conservative as _cs
                uv = residence["uv"]
                P = residence["pts"]
                u, v = P[:, uv[0]], P[:, uv[1]]
                r = _cs.residence_at(residence, u, v)
                if r is not None:
                    ok = np.isfinite(r) & (r > 0)
                    if ok.any():
                        vals = np.log1p(r[ok])
                        sc = ax.scatter(u[ok], v[ok], s=5, c=vals,
                                        cmap=matplotlib.colormaps["inferno"],
                                        alpha=0.8)
                        fig.colorbar(sc, ax=ax,
                                     label="log(1 + residence time)")
                        chunks.append(np.column_stack([u[ok], v[ok]]))
                        ax.set_title("Poincare section scatter - residence "
                                     "(%s)" % plane)
            if not chunks:
                for ic, pts in scatter.items():
                    ax.scatter(pts[:, 0], pts[:, 1], s=3, alpha=0.5)
                    chunks.append(pts[:, :2])
                ax.set_title("Poincare section scatter (%s)" % plane)
            ax.set_xlabel("x")
            ax.set_ylabel("y")
            if chunks:
                P = np.vstack(chunks)
                for setter, lo, hi in (
                    (ax.set_xlim, float(P[:, 0].min()), float(P[:, 0].max())),
                    (ax.set_ylim, float(P[:, 1].min()), float(P[:, 1].max())),
                ):
                    span = max(hi - lo, 1e-9)
                    setter(lo - 0.05 * span, hi + 0.05 * span)
            fig.tight_layout()
            return fig
        except Exception:
            return None

    def _cons_fig_return_map(self, return_pts):
        """3. Poincare return map —— x_n vs x_{n+1}（沿用 ±1.6 标准视图）"""
        try:
            fig, ax = self._cons_new_fig()
            if return_pts.shape[0]:
                ax.scatter(return_pts[:, 0], return_pts[:, 1], s=2,
                           alpha=0.4, color="#6a0dad")
            m = 1.6
            ax.plot([-m, m], [-m, m], "k--", lw=0.6)
            ax.set_xlabel("x_n")
            ax.set_ylabel("x_{n+1}")
            ax.set_title("Poincare return map (x_n vs x_{n+1})")
            ax.set_xlim(-m, m)
            ax.set_ylim(-m, m)
            ax.set_aspect("equal")
            fig.tight_layout()
            return fig
        except Exception:
            return None
