# -*- coding: utf-8 -*-
"""扩展分析页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 `_build_ext_tab` 152 行 + 9 个控件。**代码逐行原样搬迁**。

本页含四类分析：功率谱 / 吸引子盆 / 双参数扫描 / 盒计数维。

## 样式出口（方案 A 的一块）
本页的**参数平面正/负两块色区颜色**（`pl_pos_color` / `pl_neg_color`）
语义上属本页，但被 App 的 `_collect_style` 与 `_load_style_into_widgets`
读取 ⇒ 不能让 App 直摸本页控件。收敛为两个方法：

| 方法 | 用途 |
|---|---|
| `pl_colors()` | 返回 `(负色区, 正色区)`；留空 = 内置色标 |
| `set_pl_colors(neg, pos)` | 样式载入时回填 |

**对外接口零变化** —— `App._collect_style()` 的签名与 `PlotStyle`
返回值完全不变，`runner.py` / `plotting.py` 一行不用改。

## 控件归属

| 位置 | 数量 | 说明 |
|---|---|---|
| **本页直接创建** | 9 | `do_power`/`do_basin`/`do_boxdim`/`do_scan2d` 四个任务开关、`pl_*_color_var`/`_cb` 四个色区控件、`pw_style_cols` |
| **仍在 App 上** | 20 | 由 `App._grid_row` 创建（`_grid_row` 被 4 页共用必须留 App）⇒ 本页经 `self.app.<name>` 访问 |

⚠️ `_grid_row` 生成的控件名带 **`_var` / `_cb` 后缀**
（`setattr(self, key + "_var", var)`），不是 key 本身。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from dynanasys import plotting as _pl
from dynanasys.gui_panel import Panel


class ExtPanel(Panel):
    # 扩展分析

    tag = "ext"
    prefix = "ext_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    # ------------------------------------------------------------------
    def run(self):
        """「开始扫描」: 只跑本页勾选的项目, 不掺「基础性分析」页的 6 项。

        实际编排在 App.on_ext_run(收窄 cfg 后走 App._start_worker)。
        """
        self.app.on_ext_run()

    # ------------------------------------------------------------------
    # 样式出口: 本页 2 个色区颜色只由本页提供, App 的 _collect_style
    # 不再直接摸本页控件 —— 跨面板接缝从「读控件」降为「调方法」。
    # ------------------------------------------------------------------
    def pl_colors(self):
        """返回 (负色区, 正色区) 颜色; 留空 = 内置色标"""
        return (self.pl_neg_color_var.get().strip(),
                self.pl_pos_color_var.get().strip())

    def set_pl_colors(self, neg="", pos=""):
        """样式载入时回填色区颜色"""
        self.pl_neg_color_var.set(neg or "")
        self.pl_pos_color_var.set(pos or "")

    def build(self, nb):
        """扩展分析页: 功率谱 / 吸引子盆 / 双参数扫描 / 分形维

        布局(左右两列, 避免功率谱组过高把下方内容挤出可视区):
          左列 = 功率谱(含逐变量样式/范围) + 双参数扫描
          右列 = 分形维 + 吸引子盆
        """
        from dynanasys import plotting as _pl
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="扩展分析")
        hrow = ttk.Frame(f)
        hrow.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(hrow,
                  text="扩展诊断: 功率谱 / 吸引子盆 / 双参数扫描 / 分形维。"
                       "勾选后点右上角「开始扫描」只算本页项目, "
                       "也可在作图菜单单独运行某一项。",
                  foreground="#555").pack(side=tk.LEFT, anchor=tk.W)
        self.ext_run_btn = tk.Button(
            hrow, text="开始扫描", command=self.run,
            bg=self.app.RUN_BG, fg="white",
            font=("Microsoft YaHei", 11, "bold"),
            padx=14, pady=5, relief=tk.RAISED, cursor="hand2",
            disabledforeground="white")
        self.ext_run_btn.pack(side=tk.RIGHT)
        self.ext_stop_btn = tk.Button(
            hrow, text="停止扫描", command=self.app.on_stop,
            bg="#9aa0a6", fg="white",
            font=("Microsoft YaHei", 11, "bold"),
            padx=10, pady=5, relief=tk.RAISED, cursor="hand2",
            state=tk.DISABLED, disabledforeground="white")
        self.ext_stop_btn.pack(side=tk.RIGHT, padx=(0, 8))

        # ---- 左右两列 ----
        col_l = ttk.Frame(f)
        col_l.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))
        col_r = ttk.Frame(f)
        col_r.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # ---------- 功率谱 (左列) ----------
        pw = ttk.LabelFrame(col_l, text="功率谱 / FFT 幅值谱")
        pw.pack(fill=tk.X, pady=(0, 6))
        self.do_power = tk.BooleanVar(value=False)
        ttk.Checkbutton(pw, text="功率谱 (FFT)", variable=self.do_power).grid(
            row=0, column=0, sticky=tk.W)
        self.app._grid_row(pw, 1, "变量(留空=自动; 可填 x,y,z 同图叠加):",
                       "pw_var", None, "", width=22)
        # 谱线样式: 每个变量一套「颜色 / 线型 / 粗细」(留空 = 跟随配色方案与线型方案)
        # 布局: 行 = 颜色 / 线型 / 粗细, 列 = 第 1..3 个变量(列标题随系统变量名更新)
        sty = ttk.LabelFrame(pw, text="谱线样式 (逐变量, 留空=按配色方案)")
        sty.grid(row=2, column=0, columnspan=4, sticky=tk.W, pady=(2, 0))
        self.pw_style_cols = []          # [(StringVar, 第几个变量, 哪个项), ...]
        for j in range(3):
            ttk.Label(sty, text="x" if j == 0 else ("y" if j == 1 else "z"),
                      foreground="#555").grid(row=0, column=1 + j * 3,
                                               padx=(2, 2))
        for i, (lab, key) in enumerate((("颜色:", "color"),
                                        ("线型:", "ls"),
                                        ("粗细:", "lw"))):
            ttk.Label(sty, text=lab).grid(row=i + 1, column=0, sticky=tk.W)
            for j in range(3):
                v = tk.StringVar(value="")
                if key == "lw":
                    w = ttk.Entry(sty, textvariable=v, width=5)
                else:
                    vals = (_pl.COMMON_COLORS if key == "color"
                            else [""] + list(_pl.SINGLE_LINESTYLES))
                    w = ttk.Combobox(sty, textvariable=v, width=8, values=vals)
                w.grid(row=i + 1, column=1 + j * 3, padx=(2, 4))
                self.pw_style_cols.append((v, j, key))
        ttk.Label(sty, foreground="#666",
                  text="按『变量』框的填写顺序对应; 留空的那几项走配色方案/线型方案").grid(
            row=4, column=0, columnspan=10, sticky=tk.W)
        # 坐标范围: 频率 / 幅值 (留空 = 自适应, 与旧版一致)
        self.app._grid_row(pw, 3, "频率范围 fmin,fmax:", "pw_xrange",
                       None, "", width=14)
        self.app._grid_row(pw, 4, "幅值范围 amin,amax:", "pw_yrange",
                       None, "", width=14)
        ttk.Label(pw, foreground="#666",
                  text="自动去均值 + Hann 窗, 主频单位 Hz; 多变量同图叠加时"
                       "按配色方案循环取色并加图例").grid(
            row=5, column=0, columnspan=4, sticky=tk.W)

        bx = ttk.LabelFrame(col_r, text="分形维 (盒计数法)")
        bx.pack(fill=tk.X, pady=(0, 6))
        self.do_boxdim = tk.BooleanVar(value=False)
        ttk.Checkbutton(bx, text="分形维 (盒计数)", variable=self.do_boxdim).grid(
            row=0, column=0, sticky=tk.W)
        self.app._grid_row(bx, 1, "变量(留空=全部):", "boxdim_vars", None, "", width=10)
        self.app._grid_row(bx, 2, "尺度档数:", "boxdim_nsizes", None, "14", width=6)
        self.app._grid_row(bx, 3, "饱和剔除阈值:", "boxdim_sat", None, "0.35", width=6)
        ttk.Label(bx, foreground="#666",
                  text="D=log N(ε)/log(1/ε); 自动剔除饱和尺度").grid(
            row=4, column=0, columnspan=4, sticky=tk.W)

        # ---------- 吸引子盆 (右列) ----------
        bn = ttk.LabelFrame(col_r, text="吸引子盆 (basin of attraction)")
        bn.pack(fill=tk.X, pady=(0, 6))
        self.do_basin = tk.BooleanVar(value=False)
        ttk.Checkbutton(bn, text="吸引子盆", variable=self.do_basin).grid(
            row=0, column=0, sticky=tk.W)
        self.app._grid_row(bn, 1, "平面变量(逗号):", "basin_plane", None, "x,y", width=8)
        self.app._grid_row(bn, 2, "网格 Nx,Ny:", "basin_nx", None, "150", width=6,
                       second_label=",", second_key="basin_ny",
                       second_default="150")
        self.app._grid_row(bn, 3, "范围 xmin,xmax,ymin,ymax:", "basin_range",
                       None, "-3,3,-3,3", width=18)
        self.app._grid_row(bn, 4, "瞬态/采样时长:", "basin_ttrans", None, "20", width=8,
                       second_label="", second_key="basin_tend",
                       second_default="60")
        self.app._grid_row(bn, 5, "步长 dt:", "basin_dt", None, "0.005", width=8)
        ttk.Label(bn, foreground="#666",
                  text="终态归属最近平衡点; 分类开启时未收敛者按末态窗口细分为极限环/混沌").grid(
            row=6, column=0, columnspan=4, sticky=tk.W)
        self.basin_classify_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(bn, text="非平衡点分类(极限环/混沌)",
                        variable=self.basin_classify_var).grid(
            row=7, column=0, columnspan=4, sticky=tk.W, pady=(2, 0))
        self.app._grid_row(bn, 8, "末态窗口步数,步距:", "basin_win", None, "1000", width=6,
                       second_label=",", second_key="basin_wstride",
                       second_default="4")
        self.basin_legend_actual_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(bn, text="图例只列实际出现的平衡点",
                        variable=self.basin_legend_actual_var).grid(
            row=9, column=0, columnspan=4, sticky=tk.W, pady=(2, 0))
        self.app._grid_row(bn, 10, "图例字母(逗号分隔):", "basin_labels", None, "", width=22)

        # ---- 平衡点/类别样式(颜色/符号/大小); 留空 = 系统默认 ----
        # 槽位(方案A 固定): 0-5=平衡点 E0-E5, 6=极限环, 7=混沌, 8=outside;
        # 留空时极限环/混沌回退 palette 槽位色(#ff00ff/#8c8c8c)。
        # 双列布局: E0-E4 左列, E5/极限环/混沌/outside 右列(防面板超高)。
        bf = ttk.LabelFrame(bn, text="平衡点/类别样式（留空=系统默认）")
        bf.grid(row=11, column=0, columnspan=4, sticky="we", pady=(4, 0))
        for _c, _t in ((0, "类别"), (1, "颜色"), (2, "符号"), (3, "大小"),
                       (4, "类别"), (5, "颜色"), (6, "符号"), (7, "大小")):
            ttk.Label(bf, text=_t).grid(row=0, column=_c, sticky=tk.W,
                                        padx=(14, 2) if _c == 4 else 2)
        from dynanasys import plotting as _pl_bf
        _slot_names = ([f"E{k}" for k in range(6)]
                       + ["limit cycle", "chaos", "outside"])
        self.basin_eq_style_vars = []
        for _k, _nm in enumerate(_slot_names):
            _row = 1 + (_k if _k < 5 else _k - 5)
            _c0 = 0 if _k < 5 else 4
            ttk.Label(bf, text=_nm).grid(row=_row, column=_c0, sticky=tk.W, padx=2)
            _cv = tk.StringVar(value="")
            ttk.Combobox(bf, textvariable=_cv, width=7,
                         values=_pl_bf.COMMON_COLORS).grid(row=_row, column=_c0 + 1, sticky=tk.W, pady=1)
            _mv = tk.StringVar(value="")
            ttk.Combobox(bf, textvariable=_mv, width=7,
                         values=list(_pl_bf.SCATTER_MARKERS)).grid(row=_row, column=_c0 + 2, sticky=tk.W, pady=1)
            _sv = tk.StringVar(value="")
            ttk.Entry(bf, textvariable=_sv, width=4).grid(row=_row, column=_c0 + 3, sticky=tk.W, pady=1)
            self.basin_eq_style_vars.append((_cv, _mv, _sv))

        # 标签外(outside): 始终放最后一行
        ttk.Label(bf, text="outside").grid(row=1 + 8, column=0, sticky=tk.W, padx=2)
        _cv = tk.StringVar(value="")
        ttk.Combobox(bf, textvariable=_cv, width=9,
                     values=_pl_bf.COMMON_COLORS).grid(row=1 + 8, column=1, sticky=tk.W, pady=1)
        _mv = tk.StringVar(value="")
        ttk.Combobox(bf, textvariable=_mv, width=9,
                     values=list(_pl_bf.SCATTER_MARKERS)).grid(row=1 + 8, column=2, sticky=tk.W, pady=1)
        _sv = tk.StringVar(value="")
        ttk.Entry(bf, textvariable=_sv, width=5).grid(row=1 + 8, column=3, sticky=tk.W, pady=1)
        self.basin_eq_style_vars.append((_cv, _mv, _sv))

        # ---------- 双参数扫描 (左列, 功率谱下方) ----------
        sc = ttk.LabelFrame(col_l, text="双参数扫描 (参数平面)")
        sc.pack(fill=tk.X, pady=(0, 6))
        self.do_scan2d = tk.BooleanVar(value=False)
        ttk.Checkbutton(sc, text="双参数扫描", variable=self.do_scan2d).grid(
            row=0, column=0, sticky=tk.W)
        self.app._grid_row(sc, 1, "参数1:", "scan_p1", None, "", width=8,
                       second_label="参数2:", second_key="scan_p2")
        self.app._grid_row(sc, 2, "范围1 起,止:", "scan_v1", None, "0,6", width=12,
                       second_label="范围2 起,止:", second_key="scan_v2",
                       second_default="0,6")
        self.app._grid_row(sc, 3, "指标:", "scan_metric",
                       ["le1", "record"], "le1", width=8)
        self.app._grid_row(sc, 4, "网格 N1,N2:", "scan_n1", None, "40", width=6,
                       second_label=",", second_key="scan_n2",
                       second_default="40")
        self.app._grid_row(sc, 5, "瞬态/采样时长:", "scan_ttrans", None, "40", width=8,
                       second_label="", second_key="scan_twin",
                       second_default="80")
        self.app._grid_row(sc, 6, "步长 dt:", "scan_dt", None, "0.01", width=8)
        self.app._grid_row(sc, 7, "记录变量:", "scan_record", None, "", width=8)
        self.app._grid_row(sc, 8, "截面变量/值:", "scan_plane", None, "z", width=6,
                       second_label="", second_key="scan_plane_val",
                       second_default="0")
        self.app._grid_row(sc, 9, "穿越方向:", "scan_dir",
                       ["up", "down", "both"], "up", width=8)
        # v1.5.2: 参数平面负/正两块**色区**的颜色 (不是坐标轴 —— 参数平面
        # 画面主体就是指标热图, 用户要定制的是"混沌区显什么色、周期区显
        # 什么色")。下拉列表复用 plotting.COMMON_COLORS, 与庞加莱/分岔/
        # 功率谱的颜色框同一份数据, 改一处全局同步。
        # 两端都留空 = 用内置色标(RdBu_r 蓝-白-红), 出图与旧版一致。
        from dynanasys import plotting as _pl
        ttk.Label(sc, text="负值区颜色:").grid(row=10, column=0,
                                                sticky=tk.W, pady=2)
        self.pl_neg_color_var = tk.StringVar(value="")
        self.pl_neg_color_cb = ttk.Combobox(
            sc, textvariable=self.pl_neg_color_var, width=8,
            values=_pl.COMMON_COLORS, name="pl_neg_color_cb")
        self.pl_neg_color_cb.grid(row=10, column=1, sticky=tk.W)
        ttk.Label(sc, text="正值区颜色:").grid(row=10, column=2,
                                                sticky=tk.W, pady=2)
        self.pl_pos_color_var = tk.StringVar(value="")
        self.pl_pos_color_cb = ttk.Combobox(
            sc, textvariable=self.pl_pos_color_var, width=8,
            values=_pl.COMMON_COLORS, name="pl_pos_color_cb")
        self.pl_pos_color_cb.grid(row=10, column=3, sticky=tk.W)
        # 指标说明分两行显示
        ttk.Label(sc, foreground="#666",
                  text="le1=最大 Lyapunov 指数平面(红>0 即混沌; "
                       "贴 0 线即周期运动/极限环, 非收敛);").grid(
            row=11, column=0, columnspan=4, sticky=tk.W)
        ttk.Label(sc, foreground="#666",
                  text="record=某变量截面/极值均值(分岔带); "
                       "色区颜色留空=内置色标").grid(
            row=12, column=0, columnspan=4, sticky=tk.W)
