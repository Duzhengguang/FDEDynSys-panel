# -*- coding: utf-8 -*-
"""第一 Lyapunov 系数页面板 —— 重构版 (dynsys50 / 60 / 70 / 80 共用)

判 Hopf 分岔的**超临界 / 亚临界**:

    l1 < 0  → 超临界 (supercritical), 稳定极限环从零振幅连续长出
    l1 > 0  → 亚临界 (subcritical),   不稳定极限环先存在, 越过临界点后跳跃

两种取 Hopf 点的方式:

    A. 自动定位 —— 给扫描参数名 + 区间 + 平衡点初值, 内部 locate_hopf 定位
                   (bifpoint)。初值留空则用初始条件积分末端。
    B. 手动给点 —— 直接给 Hopf 点参数值 + 平衡点 x0。
    C. 特征值谱扫描 —— 逐参数追踪全部(或手动指定的)平衡点,
       画 Re(λ)/Im(λ) 谱并标注 SN/Hopf 失稳事件。
    D. 乘子追踪 —— 逐参数打靶求周期轨道, 算 Poincaré 映射的
       Floquet 乘子, 画 Re(λ)/|λ| 谱并标注 flip / cycle-SN /
       torus 分岔 (判据 |λ|=1, 落在整数阶骨架 α=1 上)。

求导方式优先 sympy 解析 (system.exprs 二阶/三阶微分), 失败回退有限差分。
计算落在**整数阶骨架 (α=1)** 上, 与各版「Lyapunov 谱仅在 α=1 有定义」的
既有约定一致。

命名规范
--------
控件一律带 ``lyc_`` 前缀(见 gui_panel 的撞名教训)。经 ``app._grid_row``
创建的输入变量落在 **App 上**(``app.lyc_pname_var`` 等), 面板内经
``self.app.<name>`` 访问; 本页直接创建的控件(模式/求导下拉/按钮/结果框)
随面板走。
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from dynanasys import engine
from dynanasys.engine import CancelToken
from dynanasys.gui_panel import Panel

METHODS = ["sympy 解析 (优先)", "有限差分 (回退)"]


class LyapcoeffPanel(Panel):
    # 第一 Lyapunov 系数

    tag = "lyapcoeff"
    prefix = "lyc_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    # ------------------------------------------------------------------
    def build(self, nb):
        """第一 Lyapunov 系数页: l1 判超临界 / 亚临界"""
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="稳定性与分岔")
        ttk.Label(f,
                  text="稳定性与分岔: ① Hopf 第一 Lyapunov 系数 l1 判定超临界"
                       "(l1<0, 稳定极限环)或亚临界(l1>0); ② 特征值谱扫描——平衡点"
                       "特征值随参数, 判据 Re(λ)=0; ③ 乘子追踪——周期轨道 Floquet "
                       "乘子随参数, 判据 |λ|=1, 自动标注倍周期(flip)/鞍结/环面。"
                       "乘子追踪落在整数阶骨架(α=1)上计算; ④ 盆地测度扫描——"
                       "参数轴逐点撒随机初值统计各吸引子盆地占比 S_B(p), "
                       "盆地突变即危机候选。",
                  foreground="#555", wraplength=720,
                  justify=tk.LEFT).pack(anchor=tk.W)

        # ---------- 模式选择 ----------
        self.lyc_mode = tk.StringVar(value="auto")
        modemap = ttk.Frame(f)
        modemap.pack(anchor=tk.W, pady=(4, 6))
        ttk.Radiobutton(modemap, text="自动定位 Hopf", variable=self.lyc_mode,
                        value="auto",
                        command=self._update_mode).pack(side=tk.LEFT,
                                                         padx=(0, 12))
        ttk.Radiobutton(modemap, text="手动给点", variable=self.lyc_mode,
                        value="manual",
                        command=self._update_mode).pack(side=tk.LEFT)
        ttk.Radiobutton(modemap, text="特征值谱扫描", variable=self.lyc_mode,
                        value="spectrum",
                        command=self._update_mode).pack(side=tk.LEFT,
                                                         padx=(12, 0))
        ttk.Radiobutton(modemap, text="乘子追踪 (Floquet)",
                        variable=self.lyc_mode, value="floquet",
                        command=self._update_mode).pack(
                            side=tk.LEFT, padx=(12, 0))
        ttk.Radiobutton(modemap, text="盆地测度扫描 (S_B)",
                        variable=self.lyc_mode, value="basinstab",
                        command=self._update_mode).pack(side=tk.LEFT,
                                                        padx=(12, 0))

        # ---------- 公共: 参数名 + 求导方式 ----------
        common = ttk.LabelFrame(f, text="公共设置")
        common.pack(fill=tk.X, pady=(0, 6))
        self.app._grid_row(common, 0, "扫描参数名:", "lyc_pname", None, "a",
                           width=10)
        ttk.Label(common, text="导数求法:").grid(row=0, column=2, sticky=tk.W,
                                             padx=(10, 0))
        self.lyc_method_var = tk.StringVar(value=METHODS[0])
        cb = ttk.Combobox(common, textvariable=self.lyc_method_var,
                          values=METHODS, width=18, state="readonly")
        cb.grid(row=0, column=3, sticky=tk.W)
        self.lyc_method_cb = cb

        # ---------- 自动定位子区 ----------
        self.lyc_auto_f = ttk.LabelFrame(f, text="自动定位 Hopf (模式A)")
        self.lyc_auto_f.pack(fill=tk.X, pady=(0, 6))
        self.app._grid_row(self.lyc_auto_f, 0, "区间 起,止:", "lyc_pa_pb",
                           None, "2,3", width=14,
                           second_label="平衡点初值 x0(逗号分隔):",
                           second_key="lyc_xguess", second_default="0,0,0")
        ttk.Label(self.lyc_auto_f,
                  text="如 0.1,0.2,0.3 共 dim 个; 留空则用初始条件积分末端作初值",
                  foreground="#666").grid(row=1, column=0, columnspan=4,
                                          sticky=tk.W)
        ttk.Label(self.lyc_auto_f,
                  text="谱点数:").grid(row=2, column=0, sticky=tk.W)
        self.lyc_l1spec_n_var = tk.StringVar(value="41")
        ttk.Entry(self.lyc_auto_f, textvariable=self.lyc_l1spec_n_var,
                  width=8).grid(row=2, column=1, sticky=tk.W)
        self.lyc_l1spec_btn = ttk.Button(
            self.lyc_auto_f, text="计算 l1 谱", width=12,
            command=self.on_l1spec_run)
        self.lyc_l1spec_btn.grid(row=2, column=2, columnspan=2,
                                 sticky=tk.W, padx=(10, 0))
        ttk.Label(self.lyc_auto_f,
                  text="l1 谱: 沿平衡点分支延拓 l1(p), 过零+Re λ 变号处标 Hopf; "
                       "共用上方区间/初值/求导设置",
                  foreground="#666").grid(row=3, column=0, columnspan=4,
                                          sticky=tk.W)

        # ---------- 手动给点子区 ----------
        self.lyc_manual_f = ttk.LabelFrame(f, text="手动给点 (模式B)")
        self.lyc_manual_f.pack(fill=tk.X, pady=(0, 6))
        self.app._grid_row(self.lyc_manual_f, 0, "Hopf 点参数值:", "lyc_pval",
                           None, "2.5", width=12,
                           second_label="平衡点 x0(逗号分隔):",
                           second_key="lyc_x0", second_default="0,0,0")
        ttk.Label(self.lyc_manual_f,
                  text="x0 共 dim 个, 如 0.1,0.2,0.3",
                  foreground="#666").grid(row=1, column=0, columnspan=4,
                                          sticky=tk.W)

        # ---------- 特征值谱扫描子区 ----------
        self.lyc_spec_f = ttk.LabelFrame(f, text="平衡点特征值谱扫描 (模式C)")
        self.lyc_spec_f.pack(fill=tk.X, pady=(0, 6))
        self.app._grid_row(self.lyc_spec_f, 0, "区间 起,止:", "lyc_spec_pa_pb",
                           None, "2,3", width=14,
                           second_label="步数:",
                           second_key="lyc_spec_n", second_default="200")
        ttk.Label(self.lyc_spec_f,
                  text="平衡点初值 x0:").grid(row=1, column=0, sticky=tk.W)
        self.lyc_spec_xg_var = tk.StringVar(value="")
        ttk.Entry(self.lyc_spec_f, textvariable=self.lyc_spec_xg_var,
                  width=26).grid(row=1, column=1, columnspan=3, sticky=tk.W)
        ttk.Label(self.lyc_spec_f,
                  text="如 0,0,0; 2.1,0.3,1 —— 每组分号隔开, 从该初值沿参数 "
                       "Newton 追踪一支, 要几支给几支; 留空=自动求全部",
                  foreground="#666").grid(row=2, column=0, columnspan=4,
                                         sticky=tk.W)

        # ---- λ 曲线样式 (默认=按分支配色 + λ1/2/3 实/虚/点线) ----
        style_f = ttk.LabelFrame(self.lyc_spec_f, text="λ 曲线样式 (默认走默认值)")
        style_f.grid(row=3, column=0, columnspan=4, sticky=tk.W, padx=4,
                     pady=(2, 0))
        self.lyc_spec_colors = []
        self.lyc_spec_lss = []
        _color_opts = ["默认", "红", "蓝", "绿", "黑", "品红", "青",
                       "橙", "灰"]
        _ls_opts = ["默认", "实线", "虚线", "点线", "点划线"]
        self._lyc_spec_cmap = {"红": "red", "蓝": "blue", "绿": "green",
                               "黑": "black", "品红": "magenta",
                               "青": "cyan", "橙": "orange", "灰": "gray"}
        self._lyc_spec_lsmap = {"实线": "-", "虚线": "--", "点线": ":",
                                "点划线": "-."}
        for i, nm in enumerate((r"λ₁", r"λ₂", r"λ₃")):
            ttk.Label(style_f, text=nm + ":").grid(row=i, column=0,
                                                   sticky=tk.W,
                                                   padx=(2, 2))
            cv = tk.StringVar(value="默认")
            self.lyc_spec_colors.append(cv)
            ttk.Combobox(style_f, textvariable=cv, values=_color_opts,
                         width=7, state="readonly").grid(row=i, column=1)
            ttk.Label(style_f, text="线型:").grid(row=i, column=2,
                                                 sticky=tk.W, padx=(8, 2))
            lv = tk.StringVar(value="默认")
            self.lyc_spec_lss.append(lv)
            ttk.Combobox(style_f, textvariable=lv, values=_ls_opts,
                         width=7, state="readonly").grid(row=i, column=3)

        # ---------- 乘子追踪子区 ----------
        self.lyc_floq_f = ttk.LabelFrame(f, text="周期轨道乘子追踪 (模式D)")
        self.lyc_floq_f.pack(fill=tk.X, pady=(0, 6))
        self.app._grid_row(self.lyc_floq_f, 0, "区间 起,止:", "lyc_floq_pa_pb",
                           None, "14", width=14,
                           second_label="步数:",
                           second_key="lyc_floq_n", second_default="30")
        ttk.Label(self.lyc_floq_f,
                  text="截面轴:").grid(row=1, column=0, sticky=tk.W)
        self.lyc_floq_pv_var = tk.StringVar(value="")
        ttk.Entry(self.lyc_floq_f, textvariable=self.lyc_floq_pv_var,
                  width=8).grid(row=1, column=1, sticky=tk.W)
        ttk.Label(self.lyc_floq_f,
                  text="截面值:").grid(row=1, column=2, sticky=tk.W,
                                       padx=(10, 0))
        self.lyc_floq_lvl_var = tk.StringVar(value="0")
        ttk.Entry(self.lyc_floq_f, textvariable=self.lyc_floq_lvl_var,
                  width=8).grid(row=1, column=3, sticky=tk.W)
        ttk.Label(self.lyc_floq_f,
                  text="方向:").grid(row=1, column=4, sticky=tk.W,
                                     padx=(10, 0))
        self.lyc_floq_dir_var = tk.StringVar(value="上行 (up)")
        ttk.Combobox(self.lyc_floq_f, textvariable=self.lyc_floq_dir_var,
                     values=["上行 (up)", "下行 (down)", "双向 (both)"],
                     width=10, state="readonly").grid(row=1, column=5,
                                                      sticky=tk.W)
        ttk.Label(self.lyc_floq_f,
                  text="轨道初值 x0:").grid(row=2, column=0, sticky=tk.W)
        self.lyc_floq_x0_var = tk.StringVar(value="")
        ttk.Entry(self.lyc_floq_f, textvariable=self.lyc_floq_x0_var,
                  width=26).grid(row=2, column=1, columnspan=3, sticky=tk.W)
        ttk.Label(self.lyc_floq_f,
                  text="步长 dt:").grid(row=2, column=4, sticky=tk.W,
                                        padx=(10, 0))
        self.lyc_floq_dt_var = tk.StringVar(value="0.01")
        ttk.Entry(self.lyc_floq_f, textvariable=self.lyc_floq_dt_var,
                  width=8).grid(row=2, column=5, sticky=tk.W)
        ttk.Label(self.lyc_floq_f,
                  text="初值留空=自动(先积分收敛取截面落点); 多组初值用分号隔开; "
                       "截面轴留空=最后一维。周期上限 t_max 见下一行。",
                  foreground="#666").grid(row=3, column=0, columnspan=6,
                                          sticky=tk.W)
        ttk.Label(self.lyc_floq_f,
                  text="周期上限 t_max:").grid(row=4, column=0, sticky=tk.W)
        self.lyc_floq_tmax_var = tk.StringVar(value="100")
        ttk.Entry(self.lyc_floq_f, textvariable=self.lyc_floq_tmax_var,
                  width=8).grid(row=4, column=1, sticky=tk.W)
        ttk.Label(self.lyc_floq_f,
                  text="单次返回时间超过 t_max 判该点失败; 截面值要落在轨道 "
                       "z 范围内(如 Rossler 用 z=2 而不是 0)",
                  foreground="#666").grid(row=4, column=2, columnspan=4,
                                          sticky=tk.W)

        self.lyc_floq_cascade_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(self.lyc_floq_f,
                        variable=self.lyc_floq_cascade_var,
                        text="自动追踪倍周期级联 (period-1→2→4→8…)").grid(
            row=5, column=0, columnspan=3, sticky=tk.W)

        # ---------- 盆地测度扫描子区 (模式E) ----------
        self.lyc_bs_f = ttk.LabelFrame(f, text="盆地测度扫描 S_B(p) (模式E)")
        self.lyc_bs_f.pack(fill=tk.X, pady=(0, 6))
        self.app._grid_row(self.lyc_bs_f, 0, "区间 起,止:", "lyc_bs_pa_pb",
                           None, "2,3.6", width=14,
                           second_label="参数点数:",
                           second_key="lyc_bs_n", second_default="17")
        self.app._grid_row(self.lyc_bs_f, 1, "每点样本数:", "lyc_bs_ns",
                           None, "300", width=8,
                           second_label="随机种子:",
                           second_key="lyc_bs_seed", second_default="0")
        self.app._grid_row(self.lyc_bs_f, 2, "采样范围 下,上:", "lyc_bs_box",
                           None, "-2,2", width=10,
                           second_label="各维范围(可选):",
                           second_key="lyc_bs_dims", second_default="")
        self.app._grid_row(self.lyc_bs_f, 3, "平面变量(逗号):", "lyc_bs_plane",
                           None, "", width=8,
                           second_label="步长 dt:",
                           second_key="lyc_bs_dt", second_default="0.01")
        self.app._grid_row(self.lyc_bs_f, 4, "瞬态/采样时长:", "lyc_bs_ttrans",
                           None, "20", width=8,
                           second_label="",
                           second_key="lyc_bs_tend", second_default="120")
        self.app._grid_row(self.lyc_bs_f, 5, "末态窗口步数,步距:", "lyc_bs_win",
                           None, "1000", width=6,
                           second_label=",",
                           second_key="lyc_bs_wstride", second_default="20")
        self.lyc_bs_classify_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.lyc_bs_f, text="非平衡点分类(周期/混沌)",
                        variable=self.lyc_bs_classify_var).grid(
            row=6, column=0, columnspan=4, sticky=tk.W, pady=(2, 0))
        ttk.Label(self.lyc_bs_f,
                  text="每个参数点撒同一批随机初值(各维独立均匀), 统计终态归属: "
                       "平衡点 E0..(沿参数接续编号)/周期轨 LC1..(按窗口均值分离)/"
                       "混沌/发散。各维范围留空=统一用采样范围; "
                       "某维上下界相等=固定该维。",
                  foreground="#666", wraplength=680,
                  justify=tk.LEFT).grid(row=7, column=0, columnspan=6,
                                        sticky=tk.W)

        # ---------- 按钮 ----------
        bar = ttk.Frame(f)
        bar.pack(fill=tk.X, pady=(4, 2))
        self.lyc_run_btn = ttk.Button(bar, text="计算 l1", width=14,
                                      command=self.run)
        self.lyc_bar = bar                 # 模式切换时重挂子区用
        self.lyc_run_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.lyc_stop_btn = ttk.Button(bar, text="中止", width=8,
                                       command=self.app.on_stop,
                                       state=tk.DISABLED)
        self.lyc_stop_btn.pack(side=tk.LEFT)

        # ---------- 结果文本 ----------
        from tkinter.scrolledtext import ScrolledText
        self.lyc_result = ScrolledText(f, height=14, font=("Consolas", 10))
        self.lyc_result.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        self.lyc_result.configure(state=tk.DISABLED)

        self._update_mode()

    # ------------------------------------------------------------------
    def _update_mode(self):
        """按 radiobutton 切换三模式的可见性; 重挂时插在按钮栏之前"""
        mode = self.lyc_mode.get()
        frames = {"auto": self.lyc_auto_f, "manual": self.lyc_manual_f,
                  "spectrum": self.lyc_spec_f, "floquet": self.lyc_floq_f,
                  "basinstab": self.lyc_bs_f}
        for key, fr in frames.items():
            if key == mode:
                fr.pack(fill=tk.X, pady=(0, 6), before=self.lyc_bar)
            else:
                fr.pack_forget()
        self.lyc_run_btn.configure(
            text={"spectrum": "计算特征值谱",
                  "floquet": "计算乘子谱",
                  "basinstab": "计算盆地测度"}.get(mode, "计算 l1"))

    # ------------------------------------------------------------------
    def collect_config(self, system=None):
        """收集本页设置 -> dict; 非法输入返回 None(已弹窗)"""
        a = self.app
        mode = self.lyc_mode.get()
        pname = a.lyc_pname_var.get().strip()
        if not pname:
            messagebox.showerror("设置错误", "请填写扫描参数名")
            return None
        method = "sympy" if self.lyc_method_var.get().startswith("sympy") \
            else "finite-diff"
        cfg = {"mode": mode, "pname": pname, "method": method}

        def parse_vec(s):
            return [float(t) for t in s.replace(";", ",").split(",") if t.strip()]

        if mode == "auto":
            try:
                pa, pb = (float(x) for x in a.lyc_pa_pb_var.get().split(","))
            except Exception:
                messagebox.showerror("设置错误", "区间格式错误 (应为 起,止)")
                return None
            if pa == pb:
                messagebox.showerror("设置错误", "区间起止不能相等")
                return None
            cfg["pa"], cfg["pb"] = (pa, pb) if pa < pb else (pb, pa)
            g = a.lyc_xguess_var.get().strip()
            if g:
                try:
                    cfg["x_guess"] = parse_vec(g)
                except Exception:
                    messagebox.showerror(
                        "设置错误", "平衡点初值格式错误 (逗号分隔数字)")
                    return None
            else:
                cfg["x_guess"] = None          # 用积分末端
        elif mode == "spectrum":
            try:
                pa, pb = (float(x) for x in a.lyc_spec_pa_pb_var.get().split(","))
            except Exception:
                messagebox.showerror("设置错误", "区间格式错误 (应为 起,止)")
                return None
            if pa == pb:
                messagebox.showerror("设置错误", "区间起止不能相等")
                return None
            cfg["pa"], cfg["pb"] = (pa, pb) if pa < pb else (pb, pa)
            try:
                n = int(a.lyc_spec_n_var.get().strip())
            except Exception:
                messagebox.showerror("设置错误", "步数格式错误 (应为整数)")
                return None
            if n < 2:
                messagebox.showerror("设置错误", "步数至少为 2")
                return None
            cfg["n"] = n
            g = self.lyc_spec_xg_var.get().strip()
            if g:
                groups = []
                for part in g.replace("；", ";").split(";"):
                    if not part.strip():
                        continue
                    try:
                        groups.append(
                            [float(t) for t in
                             part.replace("，", ",").split(",")
                             if t.strip()])
                    except Exception:
                        messagebox.showerror(
                            "设置错误",
                            "平衡点初值格式错误 (组内逗号分隔, 组间分号)")
                        return None
                cfg["x_guesses"] = groups
            else:
                cfg["x_guesses"] = None
            cfg["series_styles"] = [
                {"color": self._lyc_spec_cmap.get(
                    self.lyc_spec_colors[i].get()),
                 "ls": self._lyc_spec_lsmap.get(
                     self.lyc_spec_lss[i].get())}
                for i in range(3)]
        elif mode == "floquet":
            try:
                pa, pb = (float(x) for x in
                          a.lyc_floq_pa_pb_var.get().split(","))
            except Exception:
                messagebox.showerror("设置错误", "区间格式错误 (应为 起,止)")
                return None
            if pa == pb:
                messagebox.showerror("设置错误", "区间起止不能相等")
                return None
            cfg["pa"], cfg["pb"] = (pa, pb) if pa < pb else (pb, pa)
            try:
                n = int(a.lyc_floq_n_var.get().strip())
            except Exception:
                messagebox.showerror("设置错误", "步数格式错误 (应为整数)")
                return None
            if n < 1:
                messagebox.showerror("设置错误", "步数至少为 1")
                return None
            cfg["n"] = n
            pv = self.lyc_floq_pv_var.get().strip()
            cfg["plane_var"] = pv if pv else None
            try:
                cfg["plane_val"] = float(self.lyc_floq_lvl_var.get().strip())
            except Exception:
                messagebox.showerror("设置错误", "截面值格式错误 (应为数字)")
                return None
            dmap = {"上行 (up)": "up", "下行 (down)": "down",
                    "双向 (both)": "both"}
            cfg["direction"] = dmap.get(self.lyc_floq_dir_var.get(), "up")
            g = self.lyc_floq_x0_var.get().strip()
            if g:
                groups = []
                for part in g.replace("；", ";").split(";"):
                    if not part.strip():
                        continue
                    try:
                        groups.append(
                            [float(t) for t in
                             part.replace("，", ",").split(",")
                             if t.strip()])
                    except Exception:
                        messagebox.showerror(
                            "设置错误",
                            "轨道初值格式错误 (组内逗号分隔, 组间分号)")
                        return None
                cfg["x0"] = groups[0] if len(groups) == 1 else groups
            else:
                cfg["x0"] = None
            try:
                cfg["dt"] = float(self.lyc_floq_dt_var.get().strip())
                cfg["t_max"] = float(self.lyc_floq_tmax_var.get().strip())
            except Exception:
                messagebox.showerror("设置错误", "步长/周期上限格式错误")
                return None
            if cfg["dt"] <= 0 or cfg["t_max"] <= 0:
                messagebox.showerror("设置错误", "步长/周期上限必须为正")
                return None
            cfg["cascade"] = bool(self.lyc_floq_cascade_var.get())
        elif mode == "basinstab":
            try:
                pa, pb = (float(x) for x in
                          a.lyc_bs_pa_pb_var.get().split(","))
            except Exception:
                messagebox.showerror("设置错误", "区间格式错误 (应为 起,止)")
                return None
            if pa == pb:
                messagebox.showerror("设置错误", "区间起止不能相等")
                return None
            cfg["pa"], cfg["pb"] = (pa, pb) if pa < pb else (pb, pa)
            try:
                cfg["n"] = int(a.lyc_bs_n_var.get().strip())
                cfg["n_samples"] = int(a.lyc_bs_ns_var.get().strip())
                cfg["seed"] = int(a.lyc_bs_seed_var.get().strip())
            except Exception:
                messagebox.showerror("设置错误",
                                     "参数点数/样本数/种子格式错误 (应为整数)")
                return None
            if cfg["n"] < 2 or cfg["n_samples"] < 2:
                messagebox.showerror("设置错误", "参数点数与样本数至少为 2")
                return None
            dim = system.dim if system is not None else 3
            try:
                lo, hi = (float(x) for x in a.lyc_bs_box_var.get().split(","))
            except Exception:
                messagebox.showerror("设置错误", "采样范围格式错误 (应为 下,上)")
                return None
            if hi < lo:
                lo, hi = hi, lo
            box = [(lo, hi)] * dim
            g = a.lyc_bs_dims_var.get().strip()
            if g:
                try:
                    v = [float(t) for t in g.replace("，", ",").split(",")
                         if t.strip()]
                except Exception:
                    messagebox.showerror("设置错误",
                                         "各维范围格式错误 (2×dim 个数字, 逗号分隔)")
                    return None
                if len(v) != 2 * dim:
                    messagebox.showerror(
                        "设置错误", f"各维范围需 2×dim={2 * dim} 个数字")
                    return None
                box = [(min(v[2 * i], v[2 * i + 1]),
                        max(v[2 * i], v[2 * i + 1])) for i in range(dim)]
            cfg["box"] = box
            pv = a.lyc_bs_plane_var.get().strip()
            if pv:
                names = [t.strip() for t in pv.replace("，", ",").split(",")
                         if t.strip()]
                if system is None or any(n not in system.variables
                                         for n in names) or len(names) < 2:
                    messagebox.showerror("设置错误",
                                         "平面变量应为两个存在的变量名")
                    return None
                cfg["plane_vars"] = tuple(system.variables.index(n)
                                          for n in names[:2])
            else:
                cfg["plane_vars"] = (0, 1)
            try:
                cfg["dt"] = float(a.lyc_bs_dt_var.get().strip())
                cfg["t_trans"] = float(a.lyc_bs_ttrans_var.get().strip())
                cfg["t_end"] = float(a.lyc_bs_tend_var.get().strip())
            except Exception:
                messagebox.showerror("设置错误", "步长/时长格式错误")
                return None
            if cfg["dt"] <= 0 or cfg["t_end"] <= 0:
                messagebox.showerror("设置错误", "步长/时长必须为正")
                return None
            try:
                cfg["window_len"] = int(a.lyc_bs_win_var.get().strip())
                cfg["window_stride"] = int(a.lyc_bs_wstride_var.get().strip())
            except Exception:
                messagebox.showerror("设置错误", "末态窗口格式错误 (应为整数)")
                return None
            cfg["classify"] = bool(self.lyc_bs_classify_var.get())
        else:
            try:
                cfg["pval"] = float(a.lyc_pval_var.get().strip())
            except Exception:
                messagebox.showerror("设置错误", "Hopf 点参数值格式错误")
                return None
            g = a.lyc_x0_var.get().strip()
            if not g:
                messagebox.showerror("设置错误", "请填写平衡点 x0 (逗号分隔)")
                return None
            try:
                cfg["x0"] = parse_vec(g)
            except Exception:
                messagebox.showerror("设置错误", "x0 格式错误 (逗号分隔数字)")
                return None
        return cfg

    # ------------------------------------------------------------------
    def run(self):
        """计算 l1: 解析系统后启后台线程(复用 app.worker / app.token)"""
        a = self.app
        if not a._require_idle():
            return
        system = a.on_parse()
        if system is None:
            return
        cfg = self.collect_config(system)
        if cfg is None:
            return
        a.token = CancelToken()
        a.token.set_progress_cb(
            lambda frac, msg: self.put(("progress", frac, msg)))
        a._set_running(True)
        self.lyc_run_btn.configure(state=tk.DISABLED)
        self.lyc_stop_btn.configure(state=tk.NORMAL)
        a.prog["value"] = 0
        a.prog_lbl.configure(text="计算第一 Lyapunov 系数 …")
        a._log("=" * 60)
        a._log("[第一 Lyapunov 系数] 开始计算 …")
        a.worker = threading.Thread(target=self._run, args=(system, cfg),
                                    daemon=True)
        a.worker.start()

    # ------------------------------------------------------------------
    def on_l1spec_run(self):
        """第一 Lyapunov 系数谱: 解析系统后启后台线程(复用 app.worker/app.token)"""
        a = self.app
        if not a._require_idle():
            return
        system = a.on_parse()
        if system is None:
            return
        pname = a.lyc_pname_var.get().strip()
        if not pname:
            messagebox.showerror("设置错误", "请填写扫描参数名")
            return
        if pname not in system.param_names:
            messagebox.showerror(
                "设置错误",
                f"{pname!r} 不在系统参数 {system.param_names} 中")
            return
        try:
            pa, pb = (float(x) for x in a.lyc_pa_pb_var.get().split(","))
        except Exception:
            messagebox.showerror("设置错误", "区间格式错误 (应为 起,止)")
            return
        if pa == pb:
            messagebox.showerror("设置错误", "区间起止不能相等")
            return
        pa, pb = (pa, pb) if pa < pb else (pb, pa)
        try:
            n = int(self.lyc_l1spec_n_var.get().strip())
        except Exception:
            messagebox.showerror("设置错误", "谱点数格式错误 (应为整数)")
            return
        if n < 2:
            messagebox.showerror("设置错误", "谱点数至少为 2")
            return
        g = a.lyc_xguess_var.get().strip()
        xg = None
        if g:
            try:
                xg = [float(t) for t in g.replace("，", ",").split(",")]
            except Exception:
                messagebox.showerror("设置错误",
                                     "平衡点初值格式错误 (逗号分隔数字)")
                return
            if len(xg) != system.dim:
                messagebox.showerror("设置错误",
                                     f"初值需 {system.dim} 个分量")
                return
        method = ("sympy" if self.lyc_method_var.get().startswith("sympy")
                  else "auto")
        cfg = {"pname": pname, "pa": pa, "pb": pb, "n": n, "x0": xg,
               "method": method}
        a.token = CancelToken()
        a.token.set_progress_cb(
            lambda frac, msg: self.put(("progress", frac, msg)))
        a._set_running(True)
        self.lyc_run_btn.configure(state=tk.DISABLED)
        self.lyc_l1spec_btn.configure(state=tk.DISABLED)
        self.lyc_stop_btn.configure(state=tk.NORMAL)
        a.prog["value"] = 0
        a.prog_lbl.configure(text="计算 l1 谱 …")
        a._log("=" * 60)
        a._log("[l1 谱] 开始计算 …")
        a.worker = threading.Thread(target=self._run_l1spec,
                                    args=(system, cfg), daemon=True)
        a.worker.start()

    # ------------------------------------------------------------------
    def _run_l1spec(self, system, cfg):
        """后台线程: 第一 Lyapunov 系数谱, 结果只经 msgq 回主线程"""
        from dynanasys import normalform as _nf
        from dynanasys import plotting as _plotting
        try:
            x0 = cfg.get("x0")
            if x0 is None:
                # 用初始条件积分末端作为平衡点初值猜测(与模式 A 一致)
                ic_list = self.app._get_ic_list()
                ic = ic_list[0]
                t, traj = engine.simulate(system, ic, 2000.0, dt=0.005)
                x0 = np.asarray(traj[:, -1], dtype=float)
            spec = _nf.l1_spectrum(
                system, cfg["pname"], cfg["pa"], cfg["pb"],
                n_points=cfg["n"], x0=np.asarray(x0, dtype=float),
                method=cfg["method"], token=self.app.token)
            figs = _plotting.plot_l1_spectrum(spec, param_name=cfg["pname"])
            txt = _nf.format_l1_spectrum_report(spec, pname=cfg["pname"])
            self.put(("lyapcoeff", figs, txt))
        except RuntimeError:
            raise                       # 用户中止: 原样往上抛
        except Exception as exc:
            self.put(("lyapcoeff", [], f"[错误] {exc}"))

    # ------------------------------------------------------------------
    def _run(self, system, cfg):
        """后台线程: 自动定位或手动给点; 结果只经 msgq 回主线程"""
        from dynanasys import normalform as _nf
        try:
            pname = cfg["pname"]
            method = "sympy" if cfg["method"] == "sympy" else "auto"
            if cfg["mode"] == "spectrum":
                from dynanasys import plotting as _plotting
                spec = engine.equilibrium_eigen_spectrum(
                    system, pname, cfg["pa"], cfg["pb"], cfg["n"],
                    token=self.app.token, x_guesses=cfg.get("x_guesses"))
                figs = _plotting.plot_eigen_spectrum(
                    spec, param_name=pname,
                    series_styles=cfg.get("series_styles"))
                txt = engine.format_eigen_spectrum_report(spec, pname)
                self.put(("lyapcoeff", figs, txt))
                return
            if cfg["mode"] == "basinstab":
                from dynanasys import extra as _extra
                from dynanasys import plotting as _plotting
                spec = _extra.basin_stability_scan(
                    system, pname, cfg["pa"], cfg["pb"], cfg["n"],
                    box=cfg["box"], plane_vars=cfg.get("plane_vars", (0, 1)),
                    n_samples=cfg["n_samples"], dt=cfg["dt"],
                    t_trans=cfg["t_trans"], t_end=cfg["t_end"],
                    window_len=cfg["window_len"],
                    window_stride=cfg["window_stride"],
                    classify_non_eq=cfg["classify"], seed=cfg["seed"],
                    token=self.app.token)
                figs = _plotting.plot_basin_stability(spec, param_name=pname)
                txt = _extra.format_basin_stability_report(spec, pname)
                self.put(("lyapcoeff", figs, txt))
                return
            if cfg["mode"] == "floquet":
                from dynanasys import plotting as _plotting
                spec = engine.floquet_spectrum(
                    system, pname, cfg["pa"], cfg["pb"], cfg["n"],
                    plane_var=cfg.get("plane_var"),
                    plane_val=cfg.get("plane_val", 0.0),
                    direction=cfg.get("direction", "up"),
                    x0=cfg.get("x0"), dt=cfg.get("dt", 0.01),
                    t_max=cfg.get("t_max", 100.0),
                    track_cascade=cfg.get("cascade", False), token=self.app.token)
                figs = _plotting.plot_floquet_spectrum(spec,
                                                       param_name=pname)
                txt = engine.format_floquet_report(spec, pname)
                self.put(("lyapcoeff", figs, txt))
                return
            if cfg["mode"] == "auto":
                xg = cfg.get("x_guess")
                if xg is None:
                    # 用初始条件积分末端作为初值猜测
                    ic_list = self.app._get_ic_list()
                    ic = ic_list[0]
                    _t, traj = engine.simulate(system, ic, 2000.0, dt=0.005)
                    xg = np.asarray(traj[:, -1], dtype=float)
                res = _nf.hopf_analysis(
                    system, pname, cfg["pa"], cfg["pb"],
                    np.asarray(xg, dtype=float), method=method)
            else:
                x0 = np.asarray(cfg["x0"], dtype=float)
                res = _nf.hopf_l1_at(system, x0, pname, cfg["pval"],
                                     method=method)
            txt = _nf.format_hopf_report(res, system=system, pname=pname)
            self.put(("lyapcoeff", [], txt))
        except RuntimeError:
            raise                       # 用户中止: 原样往上抛
        except Exception as exc:
            self.put(("lyapcoeff", [], f"[错误] {exc}"))

    # ------------------------------------------------------------------
    def set_result(self, txt):
        self.lyc_result.configure(state=tk.NORMAL)
        self.lyc_result.delete("1.0", tk.END)
        self.lyc_result.insert("1.0", txt)
        self.lyc_result.configure(state=tk.DISABLED)

    def on_result(self, text, status=None, extra=None):
        """供 _poll 的统一入口(与 ComplexityPanel 的 set_result 等价)"""
        self.set_result(text)
