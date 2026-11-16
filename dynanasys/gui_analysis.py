# -*- coding: utf-8 -*-
"""基础性分析页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 `_build_analysis_tab` 184 行 + 16 个控件。
**代码逐行原样搬迁**。

## 样式出口（方案 A 的第三块）
本页的**散点图样式**（庞加莱 / 分岔图的点型、颜色、大小）语义上属本页，
但被 App 的 `_collect_style` 与 `_load_style_into_widgets` 读取 ⇒
不能让 App 直摸本页控件。收敛为两个方法：

| 方法 | 用途 |
|---|---|
| `scatter_style()` | 返回 9 项散点样式的 dict |
| `set_scatter_style(**9)` | 样式载入时回填 |

**对外接口零变化** —— `App._collect_style()` 的签名与 `PlotStyle`
返回值完全不变，`runner.py` / `plotting.py` 一行不用改。

## 控件归属

| 位置 | 数量 | 说明 |
|---|---|---|
| **本页直接创建** | 16 | `do_time`/`do_phase2d`/`do_phase3d`/`do_poincare`/`do_bifurcation`/`do_lyapunov` 六个任务开关、`bf_color*`/`bf_marker2*`/`bf_size2*`/`pc_color` 五个散点样式、`cb_fast`/`outdir_var`/`save_var`/`share_limits_var`/`phase3d_spec_var` |
| **仍在 App 上** | 35 | 由 `App._grid_row` 创建（`_grid_row` 被 4 页共用必须留 App）⇒ 本页经 `self.app.<name>` 访问 |

⚠️ `_grid_row` 生成的控件名带 **`_var` / `_cb` 后缀**
（`setattr(self, key + "_var", var)`），不是 key 本身。
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from dynanasys.gui_panel import Panel


DEFAULT_OUTDIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output")


class AnalysisPanel(Panel):
    # 基础性分析

    tag = "analysis"
    prefix = "analysis_"

    # 默认输出目录(原为 run_gui 的模块级常量)
    DEFAULT_OUTDIR = DEFAULT_OUTDIR

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.build(parent)

    # ------------------------------------------------------------------
    # 样式出口: 本页 9 项散点图样式只由本页提供, App 的 _collect_style
    # 不再直接摸本页控件 —— 跨面板接缝从「读控件」降为「调方法」。
    #
    # ⚠️ 归属分两组(运行时实测确认):
    #   App 上   —— 由 App._grid_row 创建(_grid_row 被 4 页共用, 留 App):
    #               pc_marker / pc_size / bf_marker / bf_size
    #   本面板上 —— 由本页直接赋值创建:
    #               pc_color / bf_color / bf_marker2 / bf_color2 / bf_size2
    # ------------------------------------------------------------------
    def run(self):
        """「开始分析」: 只跑本页勾选的项目, 不掺「扩展分析」页的 4 项。

        实际编排在 App.on_analysis_run(收窄 cfg 后走 App._start_worker,
        与旧的全局「运行分析」共用同一条后台线程/进度/日志/图件管道)。
        这里只做「属于本页的」薄转发, 保持面板可独立测试。
        """
        self.app.on_analysis_run()

    def scatter_style(self):
        """返回散点图(庞加莱/分岔)的点型/颜色/大小, 共 9 项"""
        def num(var, default):
            # var 是 StringVar **对象**(不是 .get 方法) —— 传 .get 会让
            # float(<bound method>) 抛异常, 结果恒为 None
            try:
                return float(var.get())
            except Exception:
                return default

        a = self.app          # _grid_row 生成的控件仍在 App 上
        return {
            "pc_marker": a.pc_marker_var.get().strip() or "点",
            "pc_color": self.pc_color_var.get().strip(),
            "pc_size": num(a.pc_size_var, None),
            "pc_marker2": self.pc_marker2_var.get().strip(),
            "pc_color2": self.pc_color2_var.get().strip(),
            "pc_size2": num(self.pc_size2_var, None),
            "bf_marker": a.bf_marker_var.get().strip() or "圆圈",
            "bf_color": self.bf_color_var.get().strip(),
            "bf_size": num(a.bf_size_var, None),
            "bf_marker2": self.bf_marker2_var.get().strip(),
            "bf_color2": self.bf_color2_var.get().strip(),
            "bf_size2": num(self.bf_size2_var, None),
        }

    def set_scatter_style(self, pc_marker="点", pc_color="", pc_size=None,
                          pc_marker2="", pc_color2="", pc_size2=None,
                          bf_marker="圆圈", bf_color="", bf_size=None,
                          bf_marker2="", bf_color2="", bf_size2=None):
        """样式载入时回填散点图样式"""
        a = self.app

        def put(var, val):
            if val is None:
                var.set("")
            elif isinstance(val, (int, float)):
                var.set(f"{float(val):g}")
            else:
                var.set(str(val))

        put(a.pc_marker_var, pc_marker)
        put(self.pc_color_var, pc_color)
        put(a.pc_size_var, pc_size)
        put(a.bf_marker_var, bf_marker)
        put(self.bf_color_var, bf_color)
        put(a.bf_size_var, bf_size)
        put(self.bf_marker2_var, bf_marker2)
        put(self.bf_color2_var, bf_color2)
        put(self.bf_size2_var, bf_size2)
        put(self.pc_marker2_var, pc_marker2)
        put(self.pc_color2_var, pc_color2)
        put(self.pc_size2_var, pc_size2)

    def build(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="基础性分析")

        # ---------- 分析项目: 左列快速项 / 右列慢速项 ----------
        # 外层 brow: 左=分析项目框(内含「时序图显示」), 右=本页 运行/停止 按钮
        brow = ttk.Frame(f)
        brow.pack(fill=tk.X)
        box = ttk.LabelFrame(brow, text="分析项目")
        box.pack(side=tk.LEFT)

        # 本页 运行/停止: 停止在左、开始在右, 位于「分析项目」框右侧
        btncol = ttk.Frame(brow)
        btncol.pack(side=tk.LEFT, anchor=tk.N, padx=(10, 0))
        self.ana_stop_btn = tk.Button(
            btncol, text="停止分析", command=self.app.on_stop,
            bg="#9aa0a6", fg="white",
            font=("Microsoft YaHei", 11, "bold"),
            padx=10, pady=5, relief=tk.RAISED, cursor="hand2",
            state=tk.DISABLED, disabledforeground="white")
        self.ana_stop_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.ana_run_btn = tk.Button(
            btncol, text="开始分析", command=self.run,
            bg=self.app.RUN_BG, fg="white",
            font=("Microsoft YaHei", 11, "bold"),
            padx=14, pady=5, relief=tk.RAISED, cursor="hand2",
            disabledforeground="white")
        self.ana_run_btn.pack(side=tk.LEFT)
        self.do_time = tk.BooleanVar(value=True)
        self.do_phase2d = tk.BooleanVar(value=True)
        self.do_phase3d = tk.BooleanVar(value=True)
        self.do_poincare = tk.BooleanVar(value=False)
        self.do_bifurcation = tk.BooleanVar(value=False)
        self.do_lyapunov = tk.BooleanVar(value=False)
        fast = [("时序图 x(t)/y(t)/z(t)", self.do_time),
                ("相平面图 xy/xz/yz", self.do_phase2d),
                ("三维相图", self.do_phase3d)]
        slow = [("庞加莱截面 (快速)", self.do_poincare),
                ("分岔图 (参数扫描, 较慢)", self.do_bifurcation),
                ("Lyapunov 指数谱 (参数扫描, 最慢)", self.do_lyapunov)]
        self.cb_fast = []
        for r in range(3):
            cb = ttk.Checkbutton(box, text=fast[r][0], variable=fast[r][1])
            cb.grid(row=r + 1, column=0, sticky=tk.W, padx=(0, 14))
            self.cb_fast.append(cb)
            ttk.Checkbutton(box, text=slow[r][0],
                            variable=slow[r][1]).grid(row=r + 1, column=1,
                                                      sticky=tk.W)
        # ---------- 时序图显示参数 (内嵌「分析项目」框内右侧, 对齐 dyns50) ----------
        # 只画时间区间 / 上下留白 —— 二者都是时序图专属显示参数,
        # 而时序图开关就在本框, 放一起才符合直觉(v2.19.0 从「系统定义」页迁入)。
        # 结束时间默认跟随「系统定义」页的积分时长 T; 用户一旦手动改过
        # 右端, 就不再被 T 的后续改动覆盖。
        self.plot_t0_var = tk.StringVar(value="")
        self.plot_t1_var = tk.StringVar(value=self.app.sys.t_end_var.get())
        self._plot_t1_manual = False
        self._t1_syncing = False          # 程序化回填标记, 防止被当成用户编辑
        self.ts_ypad_var = tk.StringVar(value="0")
        tsb = ttk.LabelFrame(box, text="时序图显示", padding=4)
        tsb.grid(row=0, column=2, rowspan=4, sticky=tk.NW, padx=(18, 0))
        _r = ttk.Frame(tsb)
        _r.pack(fill=tk.X)
        ttk.Label(_r, text="只画时间区间:").pack(side=tk.LEFT)
        ttk.Entry(_r, textvariable=self.plot_t0_var, width=6).pack(
            side=tk.LEFT, padx=(4, 2))
        ttk.Label(_r, text="~").pack(side=tk.LEFT)
        ttk.Entry(_r, textvariable=self.plot_t1_var, width=6).pack(
            side=tk.LEFT, padx=(2, 0))
        _r2 = ttk.Frame(tsb)
        _r2.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(_r2, text="上下留白:").pack(side=tk.LEFT)
        ttk.Entry(_r2, textvariable=self.ts_ypad_var, width=6).pack(
            side=tk.LEFT, padx=(4, 0))
        ttk.Label(_r2, text="(×振幅, 0=现行; 负=裁切)",
                  foreground="#888").pack(side=tk.LEFT, padx=(6, 0))
        ttk.Label(tsb, text="右端默认跟随「系统定义」页的积分时长",
                  foreground="#888", wraplength=170,
                  justify=tk.LEFT).pack(anchor=tk.W, pady=(4, 0))

        def _t1_edited(*_a):
            if not self._t1_syncing:
                self._plot_t1_manual = True

        def _t_changed(*_a):
            if not self._plot_t1_manual:
                self._t1_syncing = True
                try:
                    self.plot_t1_var.set(self.app.sys.t_end_var.get().strip())
                finally:
                    self._t1_syncing = False

        self.plot_t1_var.trace_add("write", _t1_edited)
        self.app.sys.t_end_var.trace_add("write", _t_changed)

        # ---------- 自动保存图片 (移入分析项目, 默认关闭) ----------
        self.save_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text="运行后自动保存图片（PNG + SVG，存到下方「输出」目录）",
                        variable=self.save_var).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=(0, 4))

        # ---------- 三维相图投影选择 (留空 = 全部三三组合) ----------
        spec_row = ttk.Frame(f)
        spec_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(spec_row,
                  text="三维投影 (留空=全部):").pack(side=tk.LEFT)
        self.phase3d_spec_var = tk.StringVar(value="")
        ttk.Entry(spec_row, textvariable=self.phase3d_spec_var,
                  width=26).pack(side=tk.LEFT, padx=(6, 8))
        ttk.Label(spec_row, foreground="#666",
                  text="例: x,y,z; x,y,w  (4 维可任选组合)").pack(side=tk.LEFT)

        # ---------- 相图/三维相图 坐标轴范围策略 ----------
        # 默认"各自自适应": 每个投影图按自己的数据范围定标, 曲线饱满、
        # 细节清晰。共享同一尺度会使细长投影(退化吸引子)被压成一条线。
        ax_row = ttk.Frame(f)
        ax_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(ax_row, text="投影图坐标轴:").pack(side=tk.LEFT)
        self.share_limits_var = tk.StringVar(value="各自自适应")
        cb = ttk.Combobox(ax_row, textvariable=self.share_limits_var, width=12,
                          state="readonly",
                          values=["各自自适应", "same", "per_var"],
                          )
        cb.pack(side=tk.LEFT, padx=(6, 8))
        # 提示独占一行(换行显示), 不与下拉框挤在同一行
        ttk.Label(f, foreground="#666",
                  text="各自自适应=每图按自身数据充满(默认); "
                       "same=所有投影同一尺度(便于对比); "
                       "per_var=按变量定标").pack(anchor=tk.W, pady=(2, 0))

        # ---------- 主体两栏: 左=庞加莱·Lyapunov·输出 / 右=分岔·LE定点 ----------
        body = ttk.Frame(f)
        body.pack(fill=tk.BOTH, expand=True, pady=(8, 0))
        leftcol = ttk.Frame(body)
        leftcol.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, anchor=tk.N)
        rightcol = ttk.Frame(body)
        rightcol.pack(side=tk.LEFT, fill=tk.Y, anchor=tk.N, padx=(12, 0))

        # ---------- 庞加莱 (左栏, 原位) ----------
        pf = ttk.LabelFrame(leftcol, text="庞加莱截面")
        pf.pack(fill=tk.X)
        self.app._grid_row(pf, 0, "截面变量:", "pc_plane",
                       ["z", "y", "x", "0", "1", "2"], "z", width=8)
        self.app._grid_row(pf, 1, "截面值:", "pc_val", None, "0.0", width=8)
        self.app._grid_row(pf, 2, "穿越方向:", "pc_dir",
                       ["up", "down", "both"], "up", width=8)
        self.app._grid_row(pf, 3, "记录变量:", "pc_rec",
                       ["x", "y", "z", "0", "1", "2"], "x", width=8)
        self.app._grid_row(pf, 4, "瞬态/采样时长:", "pc_trans", None, "100", width=8,
                       second_label="", second_key="pc_win", second_default="300")
        self.app._grid_row(pf, 5, "步长 dt:", "pc_dt", None, "0.005", width=8)
        self.app._grid_row(pf, 6, "显示方式:", "pc_mode",
                       ["返回映射", "x-y散点"], "返回映射", width=10)
        # 散点样式: 点型/颜色/大小 (默认与内置值一致, 出图不变)
        from dynanasys import plotting as _pl
        self.app._grid_row(pf, 7, "点型:", "pc_marker",
                       list(_pl.SCATTER_MARKERS), "点", width=10)
        ttk.Label(pf, text="颜色:").grid(row=8, column=0, sticky=tk.W, pady=2)
        self.pc_color_var = tk.StringVar(value="黑")   # 留空 = 跟随配色方案
        ttk.Combobox(pf, textvariable=self.pc_color_var, width=8,
                     values=_pl.COMMON_COLORS).grid(row=8, column=1,
                                                    sticky=tk.W)
        self.app._grid_row(pf, 9, "大小:", "pc_size", None, "", width=8)
        # 初值点2 的散点样式 (v1.6.x 新增): 只作用于多初值时的第 2 组曲线,
        # 且仅手动填写(非空)时生效; 三项都留空 = 沿用初值点1/内置默认
        ttk.Label(pf, text="点型2:").grid(row=7, column=2, sticky=tk.W,
                                          padx=(10, 0), pady=2)
        self.pc_marker2_var = tk.StringVar(value="")   # 留空 = 同初值点1
        ttk.Combobox(pf, textvariable=self.pc_marker2_var, width=10,
                     values=list(_pl.SCATTER_MARKERS)).grid(
            row=7, column=3, sticky=tk.W)
        ttk.Label(pf, text="颜色2:").grid(row=8, column=2, sticky=tk.W,
                                          padx=(10, 0), pady=2)
        self.pc_color2_var = tk.StringVar(value="")    # 留空 = 跟随配色方案
        ttk.Combobox(pf, textvariable=self.pc_color2_var, width=10,
                     values=_pl.COMMON_COLORS).grid(row=8, column=3,
                                                    sticky=tk.W)
        ttk.Label(pf, text="大小2:").grid(row=9, column=2, sticky=tk.W,
                                          padx=(10, 0), pady=2)
        self.pc_size2_var = tk.StringVar(value="")     # 留空 = 内置默认
        ttk.Entry(pf, textvariable=self.pc_size2_var, width=8).grid(
            row=9, column=3, sticky=tk.W)
        ttk.Label(pf, text="(颜色留空=跟随配色方案, 大小留空=内置默认)",
                  foreground="#666").grid(row=10, column=0, columnspan=2,
                                          sticky=tk.W, pady=(2, 0))
        # 多初值: 默认不勾选 ⇒ 只用第一组初值(与旧版逐点一致);
        # 勾选后「建模」页初值框里每行一组, 各自算一遍庞加莱并叠加成一张图
        # (各组按配色方案循环取色 + 图例, 与分岔图同一套逻辑)。
        self.pc_multi_ic = tk.BooleanVar(value=False)
        ttk.Checkbutton(pf, text="多初值", variable=self.pc_multi_ic).grid(
            row=11, column=0, sticky=tk.W, pady=(2, 0))
        ttk.Label(pf, foreground="#666", wraplength=300,
                  text="勾选后各组初值分别绘制, 配色循环+图例").grid(
            row=11, column=1, sticky=tk.W, pady=(2, 0))

        # ---------- 分岔 (右栏) ----------
        bf = ttk.LabelFrame(rightcol, text="分岔图")
        bf.pack(fill=tk.X)
        self.app._grid_row(bf, 0, "扫描参数:", "bf_param", [], "", width=10)
        self.app._grid_row(bf, 1, "范围:", "bf_start", None, "0", width=8,
                       second_label="到", second_key="bf_end", second_default="6")
        self.app._grid_row(bf, 2, "步数:", "bf_steps", None, "200", width=8)
        self.app._grid_row(bf, 3, "采样方法:", "bf_method",
                       ["poincare", "max"], "poincare", width=10)
        self.app._grid_row(bf, 4, "初值模式:", "bf_mode",
                       ["fixed", "continuation"], "fixed", width=14)
        self.app._grid_row(bf, 5, "瞬态/采样时长:", "bf_trans", None, "100", width=8,
                       second_label="", second_key="bf_win", second_default="200")
        self.app._grid_row(bf, 6, "步长 dt:", "bf_dt", None, "0.01", width=8,
                       second_label="步数上限", second_key="bf_max_steps",
                       second_default="12000", second_width=10)
        # 散点样式: 点型/颜色/大小 (默认与内置值一致, 出图不变)
        self.app._grid_row(bf, 7, "点型:", "bf_marker",
                       list(_pl.SCATTER_MARKERS), "圆圈", width=10)
        ttk.Label(bf, text="颜色:").grid(row=8, column=0, sticky=tk.W, pady=2)
        self.bf_color_var = tk.StringVar(value="黑")   # 留空 = 跟随配色方案
        ttk.Combobox(bf, textvariable=self.bf_color_var, width=8,
                     values=_pl.COMMON_COLORS).grid(row=8, column=1,
                                                    sticky=tk.W)
        self.app._grid_row(bf, 9, "大小:", "bf_size", None, "", width=8)
        # 初值点2 的散点样式 (v2.6.3 新增): 只作用于多初值时的第 2 组曲线,
        # 且仅手动填写(非空)时生效; 三项都留空 = 沿用初值点1/内置默认
        ttk.Label(bf, text="点型2:").grid(row=7, column=2, sticky=tk.W,
                                          padx=(10, 0), pady=2)
        self.bf_marker2_var = tk.StringVar(value="")   # 留空 = 同初值点1
        ttk.Combobox(bf, textvariable=self.bf_marker2_var, width=10,
                     values=list(_pl.SCATTER_MARKERS)).grid(
            row=7, column=3, sticky=tk.W)
        ttk.Label(bf, text="颜色2:").grid(row=8, column=2, sticky=tk.W,
                                          padx=(10, 0), pady=2)
        self.bf_color2_var = tk.StringVar(value="")    # 留空 = 跟随配色方案
        ttk.Combobox(bf, textvariable=self.bf_color2_var, width=10,
                     values=_pl.COMMON_COLORS).grid(row=8, column=3,
                                                    sticky=tk.W)
        ttk.Label(bf, text="大小2:").grid(row=9, column=2, sticky=tk.W,
                                          padx=(10, 0), pady=2)
        self.bf_size2_var = tk.StringVar(value="")     # 留空 = 内置默认
        ttk.Entry(bf, textvariable=self.bf_size2_var, width=8).grid(
            row=9, column=3, sticky=tk.W)
        # 显示范围(与功率谱的频率/幅值范围同一套做法):
        # 只裁坐标轴, 扫描与采样照旧跑满全区间 —— 一次计算可反复出不同段位的图
        self.app._grid_row(bf, 10, "参数轴显示范围:", "bf_xrange", None, "", width=14)
        self.app._grid_row(bf, 11, "记录量显示范围:", "bf_yrange", None, "", width=14)
        # 提示标签限定换行宽度: 否则长文本以 columnspan=4 横跨网格,
        # 会把中间/右侧列撑开, 版面松散不紧凑
        ttk.Label(bf, foreground="#666", wraplength=400,
                  text="多初值:「初值」框写多行时, 每行各扫一遍全区间并叠加成一张图; "
                       "曲线重合=同一吸引子, 分裂=存在多个吸引子; "
                       "点型2/颜色2/大小2 只作用于第 2 行初值(留空=沿用第 1 组)").grid(
            row=12, column=0, columnspan=4, sticky=tk.W)
        ttk.Label(bf, foreground="#666", wraplength=400,
                  text="显示范围形如 起,止(如 2,3); 留空=自适应。它只裁坐标轴, "
                       "扫描与采样仍跑满全区间, 不影响任何数据点").grid(
            row=13, column=0, columnspan=4, sticky=tk.W)

        # ---------- Lyapunov (左栏, 庞加莱下方) ----------
        lf = ttk.LabelFrame(leftcol, text="Lyapunov 指数谱")
        lf.pack(fill=tk.X, pady=(8, 0))
        self.app._grid_row(lf, 0, "扫描参数:", "le_param", [], "", width=10)
        self.app._grid_row(lf, 1, "范围:", "le_start", None, "0.5", width=8,
                       second_label="到", second_key="le_end", second_default="4")
        self.app._grid_row(lf, 2, "步数:", "le_steps", None, "60", width=8)
        self.app._grid_row(lf, 3, "瞬态:", "le_trans", None, "50", width=8,
                       second_label="采样时长", second_key="le_win",
                       second_default="300")
        self.app._grid_row(lf, 4, "步长 dt:", "le_dt", None, "0.005", width=8)
        # v2.39.0 分数阶 LE 口径开关: 勾选后变分方程在瞬态末端以 Φ=I 重起步
        # (负部保留收缩率信息、不随瞬态漂移); 默认不勾选 = 现口径, 结果不变。
        self.app.le_phi_delayed = tk.BooleanVar(value=False)
        ttk.Checkbutton(lf, text="瞬态不推变分",
                        variable=self.app.le_phi_delayed).grid(
            row=4, column=2, columnspan=2, sticky=tk.W, padx=(10, 0))
        ttk.Label(lf, text="提示: 步数×采样时长/dt 决定耗时; 先用小步数试跑。"
                           "「瞬态不推变分」仅对分数阶 LE 谱生效。",
                  foreground="#666").grid(row=5, column=0, columnspan=5,
                                          sticky=tk.W, pady=(2, 0))

        # ---------- 输出 (移入右栏, 接在「分岔图」下方, 即原 Lyapunov 块位置) ----------
        of = ttk.LabelFrame(rightcol, text="输出")
        of.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(of, text="目录:").grid(row=0, column=0, sticky=tk.W)
        self.outdir_var = tk.StringVar(value=DEFAULT_OUTDIR)
        ttk.Entry(of, textvariable=self.outdir_var, width=30).grid(
            row=0, column=1, columnspan=3, sticky=tk.W)
        ttk.Button(of, text="选择…", command=self.app.on_pick_outdir).grid(
            row=0, column=4, sticky=tk.W)
        ttk.Label(of, text="(导出图片的 长度/宽度/DPI 在「系统定义」页底部设置)",
                  foreground="#666").grid(row=1, column=0, columnspan=5,
                                          sticky=tk.W, pady=4)
