# -*- coding: utf-8 -*-
"""特殊设置页面板 —— 逐初值点的独立显示窗 + 初值来源 + 标记形状

为什么需要这一页
----------------
多初值叠绘时若所有轨迹共用一个全局时间窗, 稳态段会被同一条周期轨反复
描画几十遍 —— 虚线/点划的空白被后续遍次填满, 线型失效, 看上去"几条曲线
是同样的线型"。本页给每条轨迹一个**独立**的显示窗, 各画各的, 线型得以
保留, 曲线之间的形态差异也显现出来。

每行最左的「启用」复选框是**总开关**: 不勾选 = 这一条完全保持先前的默认
行为(沿用「时序图显示」的全局时间窗、不设标记), 勾选后才按本行的设置处理。
这样新增功能对既有流程零影响。

适用范围: 对**所有系统类型**通用(整数阶 / 分数阶 / 随机 SDE / 时滞 DDE)
—— 它只作用于"积分前后的轨迹", 与方程类型无关。

与原版(单文件 run_gui.py)的对应关系
-----------------------------------
本面板是重构版把原版 run_gui.py 里的同名方法块**按面板化架构拆出**的结果:
控件与状态全部带 ``sp_`` 前缀(见 gui_panel.Panel 的命名规范), 与全局的
接缝只有三处: ``app._get_ic_list()`` 读初值、``collect_specs()`` 出窗口
设置、``apply_markers()`` 写逐初值点样式。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from dynanasys.gui_panel import Panel

# 初值来源: 「手动填入」= 用「系统定义」页填的初值(默认, 等同旧行为)
IC_SOURCES = ["手动填入", "随机生成", "预设·正方形四角", "预设·圆周四点",
              "预设·八点组合"]
# 停止方式: 「无」= 不设特殊停止规则, 改用「只画时间区间」的起止;
#           「固定时间终点」与「无」等价(终点固定在时间区间给的值)
STOP_MODES = ["无", "固定时间终点", "按周期数", "收敛即停", "相邻穿越间隔"]
# 预设初值组(2 维; 高维时其余分量补 0)
IC_PRESETS = {
    "预设·正方形四角": [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)],
    "预设·圆周四点": [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)],
    "预设·八点组合": [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0),
                      (1.0, 1.0), (-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0)],
}


class SpecialPanel(Panel):
    """「特殊设置」页"""

    tag = "special"
    prefix = "sp_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self._rows = []
        self._parent_frame = None
        self.build(parent)

    # ------------------------------------------------------------------
    # 构建
    # ------------------------------------------------------------------
    def build(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="特殊设置")
        self._tab = f

        # ---- 逐初值点设置 ----
        sf = ttk.LabelFrame(f, text="逐初值点设置")
        sf.pack(fill=tk.X, pady=(0, 6))
        for c, h in enumerate(("启用", "初值点", "初值来源", "只画时间区间",
                               "停止方式", "周期数", "标记形状")):
            ttk.Label(sf, text=h, foreground="#555",
                      font=("Microsoft YaHei", 9, "bold")).grid(
                row=0, column=c, sticky=tk.W, padx=3)
        self._rows = []
        self._parent_frame = sf
        self._rebuild_rows(self._ic_count())

        # ---- 统一设置 ----
        gf = ttk.LabelFrame(f, text="统一设置")
        gf.pack(fill=tk.X, pady=(0, 6))

        r1 = ttk.Frame(gf)
        r1.pack(fill=tk.X, pady=2)
        ttk.Label(r1, text="标记大小:").pack(side=tk.LEFT)
        self.sp_marksize_var = tk.StringVar(value="")
        ttk.Entry(r1, textvariable=self.sp_marksize_var, width=7).pack(
            side=tk.LEFT, padx=4)
        ttk.Label(r1, text="标记间隔:").pack(side=tk.LEFT, padx=(12, 0))
        self.sp_markevery_var = tk.StringVar(value="")
        ttk.Combobox(r1, textvariable=self.sp_markevery_var, width=7,
                     state="readonly",
                     values=["", "5", "10", "25", "50", "100", "200"]).pack(
            side=tk.LEFT, padx=4)
        ttk.Label(r1, foreground="#888",
                  text="(留空 = 跟随全局; 间隔 = 每隔 N 个采样点画一个标记)").pack(
            side=tk.LEFT)

        r2 = ttk.Frame(gf)
        r2.pack(fill=tk.X, pady=2)
        ttk.Label(r2, text="随机初值范围:").pack(side=tk.LEFT)
        self.sp_rand_range_var = tk.StringVar(value="-1, 1")
        ttk.Entry(r2, textvariable=self.sp_rand_range_var, width=11).pack(
            side=tk.LEFT, padx=4)
        ttk.Label(r2, text="随机种子:").pack(side=tk.LEFT, padx=(12, 0))
        self.sp_seed_var = tk.StringVar(value="")
        ttk.Entry(r2, textvariable=self.sp_seed_var, width=7).pack(side=tk.LEFT,
                                                                   padx=4)
        ttk.Label(r2, foreground="#888", text="(留空 = 每次不同)").pack(side=tk.LEFT)
        ttk.Label(r2, text="穿越电平:").pack(side=tk.LEFT, padx=(12, 0))
        self.sp_level_var = tk.StringVar(value="")
        ttk.Entry(r2, textvariable=self.sp_level_var, width=7).pack(side=tk.LEFT,
                                                                    padx=4)
        ttk.Label(r2, foreground="#888", text="(留空 = 用轨迹均值)").pack(side=tk.LEFT)

        r3 = ttk.Frame(gf)
        r3.pack(fill=tk.X, pady=2)
        ttk.Label(r3, text="收敛判据:").pack(side=tk.LEFT)
        self.sp_eps_var = tk.StringVar(value="0.01")
        ttk.Entry(r3, textvariable=self.sp_eps_var, width=7).pack(side=tk.LEFT,
                                                                  padx=4)
        ttk.Label(r3, foreground="#888",
                  text="(相对容差, 越小判为收敛越晚)").pack(side=tk.LEFT)
        ttk.Label(r3, text="统一周期数:").pack(side=tk.LEFT, padx=(12, 0))
        self.sp_cycles_var = tk.StringVar(value="")
        ttk.Entry(r3, textvariable=self.sp_cycles_var, width=7).pack(side=tk.LEFT,
                                                                     padx=4)
        ttk.Button(r3, text="应用到全部初值点", width=16,
                   command=self.apply_cycles_all).pack(side=tk.LEFT, padx=4)
        ttk.Button(r3, text="恢复默认", width=10,
                   command=self.reset).pack(side=tk.LEFT, padx=4)

        # ---- 分数阶 PECE 预测器口径 (v2.40.0 新增) ----
        r4 = ttk.Frame(gf)
        r4.pack(fill=tk.X, pady=2)
        ttk.Label(r4, text="分数阶预测器:").pack(side=tk.LEFT)
        self.sp_predictor_var = tk.StringVar(value="梯形（默认）")
        ttk.Combobox(r4, textvariable=self.sp_predictor_var, width=18,
                     state="readonly",
                     values=["梯形（默认）", "论文矩形（Diethelm）"]).pack(
            side=tk.LEFT, padx=4)
        ttk.Label(r4, foreground="#888",
                  text="(矩形用于严格复现论文数值; 分岔/LE 不受影响)").pack(
            side=tk.LEFT)

        # ---- 坐标轴标志线 / 标志点 (v1.22.0 新增) ----
        # 布局参照用户给的线框示意: 每组一行「启用 + 标签 + 值 + 线型 + 颜色 + 粗细」,
        # 其下再一行「文字」; 标志点单行。默认复选框未选中(关闭), 留空=默认。
        from dynanasys import plotting as _pl
        af = ttk.LabelFrame(f, text="坐标轴标志线 / 标志点（竖线 x= / 横线 y= / 点）")
        af.pack(fill=tk.X, pady=(6, 6))

        def _ann_line_row(parent, enable_var, lines_var, ls_var,
                          color_var, lw_var, line_label):
            row = ttk.Frame(parent)
            row.pack(fill=tk.X, pady=2)
            ttk.Checkbutton(row, variable=enable_var).pack(side=tk.LEFT)
            ttk.Label(row, text=line_label).pack(side=tk.LEFT, padx=(2, 6))
            ttk.Entry(row, textvariable=lines_var, width=22).pack(side=tk.LEFT)
            ttk.Label(row, text="线型").pack(side=tk.LEFT, padx=(8, 2))
            ttk.Combobox(row, textvariable=ls_var, width=8, state="readonly",
                         values=list(_pl.AXIS_LINESTYLES.keys())).pack(side=tk.LEFT)
            ttk.Label(row, text="颜色").pack(side=tk.LEFT, padx=(6, 2))
            ttk.Combobox(row, textvariable=color_var, width=10,
                         state="readonly",
                         values=_pl.COMMON_COLORS).pack(side=tk.LEFT)
            ttk.Label(row, text="粗细").pack(side=tk.LEFT, padx=(6, 2))
            ttk.Entry(row, textvariable=lw_var, width=5).pack(side=tk.LEFT)
            return row

        def _ann_text_row(parent, text_var, label):
            row = ttk.Frame(parent)
            row.pack(fill=tk.X, pady=1)
            ttk.Label(row, text=label).pack(side=tk.LEFT, padx=(20, 6))
            ttk.Entry(row, textvariable=text_var, width=46).pack(side=tk.LEFT)
            ttk.Label(row, foreground="#888",
                      text="(用逗号分割; 留空=按坐标值自动标注)").pack(side=tk.LEFT)
            return row

        # 横轴标志线 (竖线 x=const)
        self.sp_ann_x_enable = tk.BooleanVar(value=False)
        self.sp_ann_x_lines = tk.StringVar(value="")
        self.sp_ann_x_ls = tk.StringVar(value="实线")
        self.sp_ann_x_color = tk.StringVar(value="red")
        self.sp_ann_x_lw = tk.StringVar(value="0.8")
        self.sp_ann_x_texts = tk.StringVar(value="")
        _ann_line_row(af, self.sp_ann_x_enable, self.sp_ann_x_lines,
                      self.sp_ann_x_ls, self.sp_ann_x_color, self.sp_ann_x_lw,
                      "横轴标志线 (竖线 x=)")
        _ann_text_row(af, self.sp_ann_x_texts, "横轴标志文字")

        # 纵轴标志线 (横线 y=const)
        self.sp_ann_y_enable = tk.BooleanVar(value=False)
        self.sp_ann_y_lines = tk.StringVar(value="")
        self.sp_ann_y_ls = tk.StringVar(value="实线")
        self.sp_ann_y_color = tk.StringVar(value="red")
        self.sp_ann_y_lw = tk.StringVar(value="0.8")
        self.sp_ann_y_texts = tk.StringVar(value="")
        _ann_line_row(af, self.sp_ann_y_enable, self.sp_ann_y_lines,
                      self.sp_ann_y_ls, self.sp_ann_y_color, self.sp_ann_y_lw,
                      "纵轴标志线 (横线 y=)")
        _ann_text_row(af, self.sp_ann_y_texts, "纵轴标志文字")

        # 标志点 (x, y)
        prow = ttk.Frame(af)
        prow.pack(fill=tk.X, pady=2)
        self.sp_ann_p_enable = tk.BooleanVar(value=False)
        self.sp_ann_p_points = tk.StringVar(value="")
        self.sp_ann_p_marker = tk.StringVar(value="圆圈")
        self.sp_ann_p_color = tk.StringVar(value="red")
        self.sp_ann_p_ms = tk.StringVar(value="5.0")
        ttk.Checkbutton(prow, variable=self.sp_ann_p_enable).pack(side=tk.LEFT)
        ttk.Label(prow, text="标志点 (x,y)").pack(side=tk.LEFT, padx=(2, 6))
        ttk.Entry(prow, textvariable=self.sp_ann_p_points, width=30).pack(side=tk.LEFT)
        ttk.Label(prow, text="点型").pack(side=tk.LEFT, padx=(8, 2))
        ttk.Combobox(prow, textvariable=self.sp_ann_p_marker, width=10,
                     state="readonly",
                     values=list(_pl.SCATTER_MARKERS.keys())).pack(side=tk.LEFT)
        ttk.Label(prow, text="颜色").pack(side=tk.LEFT, padx=(6, 2))
        ttk.Combobox(prow, textvariable=self.sp_ann_p_color, width=10,
                     state="readonly",
                     values=_pl.COMMON_COLORS).pack(side=tk.LEFT)
        ttk.Label(prow, text="大小").pack(side=tk.LEFT, padx=(6, 2))
        ttk.Entry(prow, textvariable=self.sp_ann_p_ms, width=5).pack(side=tk.LEFT)
        ttk.Label(prow, foreground="#888",
                  text="(用分号分割, 如 2.05,1.2; 2.39,0.8)").pack(side=tk.LEFT)

        ttk.Label(af, foreground="#888", justify=tk.LEFT,
                  text="默认复选框未选中(关闭); 横线作用于 y 轴、竖线作用于 x 轴; "
                       "文字留空时按坐标值自动标注, 填了则用手写文字(自动/手动兼顾)。"
                       "该标注层作用于所有 2D 图(时序/相平面/庞加莱/分岔/LE/功率谱等), "
                       "与分岔图引擎② 自动标注互不干扰。").pack(anchor=tk.W)

        ttk.Label(f, foreground="#888", justify=tk.LEFT,
                  text="每行最左的「启用」复选框是该行的总开关: 不勾选 = 这一条完全保持"
                       "原先的默认行为(沿用「时序图显示」的全局时间窗、不设标记), "
                       "勾选后才按本行的设置处理。\n"
                       "「停止方式」**优先于**「只画时间区间」: 选「无 / 固定时间终点」时"
                       "用时间区间的起止(终点留空 = 到积分终点); 选「按周期数 / 收敛即停 / "
                       "相邻穿越间隔」时终点由停止方式决定, 时间区间的终点框会置灰"
                       "(起点仍有效, 用于跳过前段瞬态)。\n"
                       "「周期数」只在后三种停止方式下起作用; 周期取该初值点**自身**的"
                       "周期(周期随振幅变化, 不可用统一值)。\n"
                       "「标记形状」作用于时序图 / 相平面图 / 三维相图; 灰度印刷时靠它区分"
                       "曲线; 选「无」= 该条显式不画标记。\n"
                       "「初值来源」可把手工初值换成随机或预设的一组; "
                       "行数随「系统定义」的初值组数自动增减。").pack(anchor=tk.W)

    # ------------------------------------------------------------------
    # 工具
    # ------------------------------------------------------------------
    @staticmethod
    def _num(s):
        """空串 / 非法数字 -> None"""
        s = (s or "").strip()
        if not s:
            return None
        try:
            return float(s)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _parse_ann_floats(s):
        """逗号/空格/分号分隔的数字 -> float 列表; 非法项跳过"""
        out = []
        if not s:
            return out
        for tok in str(s).replace(";", " ").replace(",", " ").split():
            try:
                out.append(float(tok))
            except ValueError:
                continue
        return out

    @staticmethod
    def _parse_ann_texts(s):
        """逗号分隔的文字 -> 去空白字符串列表; 空串返回 []"""
        if not s:
            return []
        return [t.strip() for t in str(s).split(",") if t.strip()]

    @staticmethod
    def _parse_ann_points(s):
        """分号/换行分隔的 (x,y) 对 -> [(x, y), ...]; 非法跳过"""
        out = []
        if not s:
            return out
        for pair in str(s).replace("\n", ";").split(";"):
            pair = pair.strip()
            if not pair:
                continue
            parts = pair.replace(",", " ").split()
            if len(parts) < 2:
                continue
            try:
                out.append((float(parts[0]), float(parts[1])))
            except ValueError:
                continue
        return out

    def _ic_count(self):
        """当前初值组数(取不到时按 1 处理)"""
        try:
            n = len(self.app._get_ic_list())
        except Exception:
            n = 0
        return max(1, int(n))

    def _rebuild_rows(self, n):
        """按初值组数重建行(保留已有取值)"""
        from dynanasys import plotting as _pl
        old = []
        for row in getattr(self, "_rows", []):
            old.append({k: v.get() for k, v in row.items() if k != "frame"})
        for row in getattr(self, "_rows", []):
            try:
                row["frame"].destroy()
            except Exception:
                pass
        self._rows = []
        parent = self._parent_frame
        if parent is None:
            return
        mk_choices = list(_pl.LINE_MARKERS.keys())
        for i in range(max(1, int(n))):
            fr = ttk.Frame(parent)
            fr.grid(row=i + 1, column=0, columnspan=7, sticky=tk.W)
            vals = old[i] if i < len(old) else {
                "use": False, "src": "手动填入", "t0": "", "t1": "",
                "stop": "无", "n": "", "marker": "无"}
            # 「启用」复选框: 该行的总开关(不勾选 = 保持原先默认行为)
            v_use = tk.BooleanVar(value=bool(vals.get("use", False)))
            v_src = tk.StringVar(value=vals.get("src", "手动填入"))
            v_t0 = tk.StringVar(value=vals.get("t0", ""))
            v_t1 = tk.StringVar(value=vals.get("t1", ""))
            v_st = tk.StringVar(value=vals.get("stop", "无"))
            v_n = tk.StringVar(value=vals.get("n", ""))
            v_mk = tk.StringVar(value=vals.get("marker", "无"))
            ttk.Checkbutton(fr, variable=v_use).grid(row=0, column=0,
                                                      sticky=tk.W, padx=2)
            ttk.Label(fr, text=f"初值点 {i+1}").grid(row=0, column=1,
                                                       sticky=tk.W, padx=2)
            ttk.Combobox(fr, textvariable=v_src, width=12, state="readonly",
                         values=IC_SOURCES).grid(row=0, column=2,
                                                 sticky=tk.W, padx=2)
            tf = ttk.Frame(fr)
            tf.grid(row=0, column=3, sticky=tk.W, padx=2)
            ttk.Entry(tf, textvariable=v_t0, width=7).pack(side=tk.LEFT)
            ttk.Label(tf, text="到").pack(side=tk.LEFT, padx=2)
            e_t1 = ttk.Entry(tf, textvariable=v_t1, width=7)
            e_t1.pack(side=tk.LEFT)
            ttk.Combobox(fr, textvariable=v_st, width=12, state="readonly",
                         values=STOP_MODES).grid(row=0, column=4,
                                                 sticky=tk.W, padx=2)
            ttk.Entry(fr, textvariable=v_n, width=5).grid(row=0, column=5,
                                                           sticky=tk.W, padx=2)
            ttk.Combobox(fr, textvariable=v_mk, width=8, state="readonly",
                         values=mk_choices).grid(row=0, column=6,
                                                 sticky=tk.W, padx=2)
            # 停止方式**优先**于「只画时间区间」: 选了具体停止规则时,
            # 时间区间的终点框置灰(起点仍有效 —— 用于跳过前段瞬态);
            # 选「无 / 固定时间终点」时终点框恢复可用。
            def _sync_stop(*_a, _v=v_st, _e=e_t1):
                try:
                    mode = _v.get().strip()
                    _e.configure(state="normal"
                                 if mode in ("无", "固定时间终点") else "disabled")
                except Exception:
                    pass
            v_st.trace_add("write", _sync_stop)
            _sync_stop()
            self._rows.append({"frame": fr, "use": v_use, "src": v_src,
                               "t0": v_t0, "t1": v_t1, "stop": v_st,
                               "n": v_n, "marker": v_mk})

    # ------------------------------------------------------------------
    # 出口 1: 逐初值点的显示窗设置
    # ------------------------------------------------------------------
    def collect_specs(self):
        """逐初值点的设置 dict 列表(与 runner.AnalysisConfig.plot_specs 对应)"""
        n = self._ic_count()
        if len(getattr(self, "_rows", [])) != n:
            self._rebuild_rows(n)
        eps = self._num(self.sp_eps_var.get())
        level = self._num(self.sp_level_var.get())
        specs = []
        for row in self._rows[:n]:
            specs.append({
                "use": bool(row["use"].get()),
                "t0": self._num(row["t0"].get()),
                "t1": self._num(row["t1"].get()),
                "stop": row["stop"].get().strip(),
                "n": self._num(row["n"].get()),
                "eps": eps if eps else 0.01,
                "level": level,
            })
        return specs

    # ------------------------------------------------------------------
    # 出口 2: 按「初值来源」改写初值列表
    # ------------------------------------------------------------------
    def effective_ic_list(self, base):
        """按「初值来源」列改写初值列表

        只对**已勾选启用**且「初值来源」不是「手动填入」的行生效;
        其余行原样保留, 所以默认状态下与旧版完全一致。
        """
        import numpy as np
        base = [list(v) for v in base]
        n = self._ic_count()
        if len(getattr(self, "_rows", [])) != n:
            self._rebuild_rows(n)
        rows = self._rows[:n]
        if not any(r["use"].get() and r["src"].get().strip() != "手动填入"
                   for r in rows):
            return base
        lo, hi = self._random_range()
        seed = self._num(self.sp_seed_var.get())
        out = []
        for i, ic in enumerate(base):
            row = rows[i] if i < len(rows) else None
            if row is None or not row["use"].get():
                out.append(ic)
                continue
            src = row["src"].get().strip()
            dim = len(ic)
            if src == "随机生成":
                rng = (np.random.default_rng(int(seed) + i) if seed
                       else np.random.default_rng())
                out.append([float(rng.uniform(lo, hi)) for _ in range(dim)])
            elif src in IC_PRESETS:
                pre = IC_PRESETS[src]
                vals = list(pre[i % len(pre)])
                vals = (vals + [0.0] * dim)[:dim]
                out.append([float(v) for v in vals])
            else:
                out.append(ic)
        return out

    def _random_range(self):
        """随机初值范围 -> (lo, hi); 解析失败用 (-1, 1)"""
        s = self.sp_rand_range_var.get()
        parts = [p.strip() for p in str(s).replace("，", ",").split(",")
                 if p.strip()]
        try:
            if len(parts) >= 2:
                lo, hi = float(parts[0]), float(parts[1])
                if lo > hi:
                    lo, hi = hi, lo
                return lo, hi
        except ValueError:
            pass
        return -1.0, 1.0

    # ------------------------------------------------------------------
    # 出口 3: 逐初值点的标记形状
    # ------------------------------------------------------------------
    def apply_markers(self, st):
        """把标记设置写进逐初值点的样式

        只对**已勾选启用**的行生效; 未勾选的行保持默认(不设标记 -> 跟随全局
        「曲线标记点」开关), 这样"不勾选 = 原先的默认状态"成立。
        标记形状选「无」时用 matplotlib 的显式哨兵 "None"(真正的"不画标记";
        Python 的 None 会退回全局默认)。
        """
        from dynanasys import plotting as _pl
        me = self._num(self.sp_markevery_var.get())
        msz = self._num(self.sp_marksize_var.get())
        for i, row in enumerate(getattr(self, "_rows", [])):
            if i >= len(st.series_styles):
                break
            s = st.series_styles[i]
            if not row["use"].get():
                s.marker = None
                s.markersize = None
                s.markevery = None
                continue
            s.marker = _pl.LINE_MARKERS.get(row["marker"].get().strip())
            s.markersize = msz if msz else None
            s.markevery = int(me) if (me and s.marker) else None

    # ------------------------------------------------------------------
    # 出口 4: 坐标轴标志线 / 标志点 (v1.22.0)
    # ------------------------------------------------------------------
    def apply_annotations(self, st):
        """坐标轴标志线 / 标志点 (v1.22.0) -> PlotStyle.ann_*

        默认全部关闭; 勾选对应「启用」复选框才生效。横线作用于 y 轴、竖线作用于
        x 轴, 点的 (x,y) 在图上画散点。文字留空按坐标值自动标注, 填了则用手写
        文字(自动/手动兼顾)。与分岔图引擎② 的 marks 互不干扰。
        """
        from dynanasys import plotting as _pl

        st.ann_x_enable = bool(self.sp_ann_x_enable.get())
        st.ann_x_lines = self._parse_ann_floats(self.sp_ann_x_lines.get())
        st.ann_x_texts = self._parse_ann_texts(self.sp_ann_x_texts.get())
        st.ann_x_ls = _pl.AXIS_LINESTYLES.get(
            self.sp_ann_x_ls.get(), self.sp_ann_x_ls.get() or "-")
        st.ann_x_color = self.sp_ann_x_color.get().strip() or "#c0392b"
        st.ann_x_lw = self._num(self.sp_ann_x_lw.get()) or 0.8

        st.ann_y_enable = bool(self.sp_ann_y_enable.get())
        st.ann_y_lines = self._parse_ann_floats(self.sp_ann_y_lines.get())
        st.ann_y_texts = self._parse_ann_texts(self.sp_ann_y_texts.get())
        st.ann_y_ls = _pl.AXIS_LINESTYLES.get(
            self.sp_ann_y_ls.get(), self.sp_ann_y_ls.get() or "-")
        st.ann_y_color = self.sp_ann_y_color.get().strip() or "#c0392b"
        st.ann_y_lw = self._num(self.sp_ann_y_lw.get()) or 0.8

        st.ann_p_enable = bool(self.sp_ann_p_enable.get())
        st.ann_p_points = self._parse_ann_points(self.sp_ann_p_points.get())
        st.ann_p_marker = _pl.SCATTER_MARKERS.get(
            self.sp_ann_p_marker.get(), ("o", True))[0]
        st.ann_p_color = self.sp_ann_p_color.get().strip() or "#c0392b"
        st.ann_p_ms = self._num(self.sp_ann_p_ms.get()) or 5.0

    # ------------------------------------------------------------------
    # 小工具
    # ------------------------------------------------------------------
    def apply_cycles_all(self):
        """把「统一周期数」写到所有初值点行(并勾选启用)"""
        val = self.sp_cycles_var.get().strip()
        for row in getattr(self, "_rows", []):
            row["n"].set(val)
            row["use"].set(True)
            if val:
                row["t1"].set("")

    def reset(self):
        """恢复默认: 全部取消启用、清空设置"""
        for row in getattr(self, "_rows", []):
            row["use"].set(False)
            row["src"].set("手动填入")
            row["t0"].set("")
            row["t1"].set("")
            row["stop"].set("无")
            row["n"].set("")
            row["marker"].set("无")
        self.sp_cycles_var.set("")
        self.sp_markevery_var.set("")
        self.sp_marksize_var.set("")
        self.sp_seed_var.set("")
        self.sp_level_var.set("")
        self.sp_predictor_var.set("梯形（默认）")
        self.sp_eps_var.set("0.01")
        self.sp_rand_range_var.set("-1, 1")
        # 坐标轴标志线/标志点 (v1.22.0): 复选框复位为未选中, 其余清空为默认
        for name, default in (
                ("sp_ann_x_enable", False), ("sp_ann_x_lines", ""),
                ("sp_ann_x_ls", "实线"), ("sp_ann_x_color", "red"),
                ("sp_ann_x_lw", "0.8"), ("sp_ann_x_texts", ""),
                ("sp_ann_y_enable", False), ("sp_ann_y_lines", ""),
                ("sp_ann_y_ls", "实线"), ("sp_ann_y_color", "red"),
                ("sp_ann_y_lw", "0.8"), ("sp_ann_y_texts", ""),
                ("sp_ann_p_enable", False), ("sp_ann_p_points", ""),
                ("sp_ann_p_marker", "圆圈"), ("sp_ann_p_color", "red"),
                ("sp_ann_p_ms", "5.0")):
            var = getattr(self, name, None)
            if var is not None:
                var.set(default)
