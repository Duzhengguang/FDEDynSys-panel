# -*- coding: utf-8 -*-
"""绘图设置页面板 —— dynsys60（2.0 分数阶）

从 `run_gui.py` 搬出 7 个方法（约 400 行）+ 18 个控件。**代码逐行原样搬迁**。

本页是**全局绘图基准**：背景 / 字体 / 线型 / 图例 / 配色 / 坐标轴 / 逐初值点曲线。

## 样式出口（方案 A 的第三块 —— 闭环）
原 `App._collect_style` 是个**跨页聚合器**：读本页 8 个字段
+ 基础分析页 9 项散点样式 + 扩展分析页 2 个色区。
现拆成三块面板出口 + App 侧约 30 行的合并层：

| 出口 | 归属 |
|---|---|
| `StylePanel.collect()` | 本页 8 个字段 + 逐图类型坐标轴 + 逐初值点曲线 |
| `AnalysisPanel.scatter_style()` | 基础分析页 9 项散点图样式 |
| `ExtPanel.pl_colors()` | 扩展分析页 2 个参数平面色区 |

**对外接口零变化** —— `App._collect_style()` 的签名与 `PlotStyle`
返回值完全不变，`runner.py` / `plotting.py` 一行不用改。

## 状态归属
`_axis_rows`（逐图类型坐标轴行）与 `_series_rows`（逐初值点曲线行）
是**本页状态** ⇒ 随面板走。`_style_paned` / `_style_left` / `_style_tab`
等布局容器亦然。
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from dynanasys import plotting as _pl
from dynanasys.gui_panel import Panel


class StylePanel(Panel):
    # 绘图设置

    tag = "style"
    prefix = "style_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self._axis_rows = {}
        self._series_rows = []
        self._series_parent = None
        self.build(parent)

    # ------------------------------------------------------------------
    # 样式出口: 本页的全局基准 + 坐标轴 + 曲线
    # ------------------------------------------------------------------
    def collect(self):
        """收集本页的绘图设置 -> PlotStyle（不含散点/色区，那两块走别的面板）"""
        st = _pl.PlotStyle(
            palette=self.style_palette.get(),
            font=self.style_font.get(),
            line_styles=self.style_linestyles.get(),
            legend_pos=self.style_legend_pos.get(),
            legend_frame=self.style_legend_frame.get(),
            background=self.style_bg.get(),
            show_grid=bool(self.style_grid.get()),
            markers=bool(self.style_markers.get()),
        )
        # 数值项: 解析失败则沿用内置默认, 不打断用户
        def num(var_get, default):
            try:
                return float(var_get())
            except Exception:
                return default
        st.font_size = num(self.style_font_size_var.get, st.font_size)
        st.line_width = num(self.style_line_width_var.get, st.line_width)
        st.axes_linewidth = num(self.style_axes_lw_var.get, st.axes_linewidth)

        # 逐图类型的坐标轴
        for key, row in self._axis_rows.items():
            a = _pl.AxisStyle()
            # 框型: 界面存的是中文显示名, 需反查内部值
            fr_label = row["boxed"].get()
            a.frame = next((k for k, v in _pl.AXIS_FRAMES.items()
                            if v == fr_label), "boxed")
            a.boxed = (a.frame == "boxed")       # 保留旧属性兼容
            a.arrow = bool(row["arrow"].get())
            ls = row["linestyle"].get()
            a.linestyle = _pl.AXIS_LINESTYLES.get(ls, ls or "-")
            lw = row["linewidth"].get().strip()
            a.linewidth = float(lw) if lw else None
            c = row["color"].get().strip()
            a.color = c if c else "black"
            # 只有偏离内置默认才算"用户设置", 否则回落内置, 保证默认一致
            st.axis_styles[key] = a
        # 逐初值点的曲线
        for i, row in enumerate(self._series_rows):
            s = _pl.SeriesStyle()
            c = row["color"].get().strip()
            s.color = c if c else None
            ls = row["linestyle"].get().strip()
            s.linestyle = _pl.SINGLE_LINESTYLES.get(ls) if ls else None
            lw = row["linewidth"].get().strip()
            s.linewidth = float(lw) if lw else None
            s.legend_label = row["legend_label"].get().strip()  # 空=默认
            if i < len(st.series_styles):
                st.series_styles[i] = s
        return st

    def build(self, nb):
        """绘图设置页: 全局基准 + 坐标轴(逐图类型) + 曲线(逐初值点)

        布局对照需求表:
          坐标轴设置 —— 每类图一行, 可设 样式/粗细/颜色;
          图形设置   —— 每个初值点一行, 可设 颜色/线型/粗细。
        初值点行数随「系统定义」里的初值组数动态增减。
        """
        from dynanasys import plotting as _pl

        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="绘图设置")
        self._style_nb = nb
        self._style_tab = f

        top = ttk.Frame(f)
        top.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(top, foreground="#555",
                  text="默认状态完全沿用内置设置(红/蓝/绿、实线/点画线/虚线、"
                       "四边框、Times 12pt), 与 v1.1 出图一致; "
                       "只有改动过的项才会覆盖内置值。").pack(
            anchor=tk.W)

        # ---------- 操作按钮 ----------
        bar = ttk.Frame(f)
        bar.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(bar, text="恢复默认", width=11,
                   command=self.reset).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(bar, text="导入配置…", width=11,
                   command=self.load).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="导出配置…", width=11,
                   command=self.save).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="预览效果", width=11,
                   command=self.preview).pack(side=tk.LEFT, padx=4)
        self.style_status = tk.StringVar(value="当前: 内置默认设置")
        ttk.Label(bar, textvariable=self.style_status,
                  foreground="#666").pack(side=tk.LEFT, padx=(12, 0))

        # ---------- 画布: 左侧设置, 右侧预览(可拖动分隔条) ----------
        # 用 ttk.PanedWindow 而非固定宽度: 之前设置区固定 210px 且不参与
        # expand, 剩余宽度全被预览区吃掉, 造成"设置框很窄、预览区过大"的失衡。
        # 现在: 两侧都有合理初始宽度 + 分隔条可拖, 用户能自己调配比。
        body = ttk.PanedWindow(f, orient=tk.HORIZONTAL)
        body.pack(fill=tk.BOTH, expand=True)

        # ---- 左: 设置区 ----
        left = ttk.Frame(body, padding=(4, 4))
        canvas = tk.Canvas(left, width=300, highlightthickness=0,
                           background="#f0f0f0")
        sbar = ttk.Scrollbar(left, orient=tk.VERTICAL, command=canvas.yview)
        inner = ttk.Frame(canvas, padding=(4, 4))
        iid = canvas.create_window((0, 0), window=inner, anchor=tk.NW)
        inner.bind("<Configure>",
                   lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfigure(iid, width=e.width))
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sbar.pack(side=tk.RIGHT, fill=tk.Y)
        inner.bind("<MouseWheel>",
                   lambda e: canvas.yview_scroll(-1 * (e.delta // 120), "units"))

        # ---- 右: 预览区 ----
        pv = ttk.LabelFrame(body, text="预览")
        pv.pack_propagate(False)
        preview_hint = ttk.Label(pv, text="点「预览效果」查看当前设置下的样子",
                                 foreground="#888")

        # 两侧初始宽度: 设置区约占 45%, 预览区 55%
        # (权重会自动按 body 实际宽度分配)
        try:
            body.add(left, weight=45)
            body.add(pv, weight=55)
        except Exception:
            body.add(left)
            body.add(pv)
        self._style_paned = body
        self._style_left = left
        self._style_preview = pv

        # ===== 1. 全局基准 =====
        g = ttk.LabelFrame(inner, text="全局基准")
        g.pack(fill=tk.X, pady=(0, 8))

        r = 0
        ttk.Label(g, text="配色方案:").grid(row=r, column=0, sticky=tk.W)
        self.style_palette = tk.StringVar(value="经典红蓝绿")
        cb = ttk.Combobox(g, textvariable=self.style_palette, width=14,
                          state="readonly",
                          values=list(_pl.PALETTES.keys()))
        cb.grid(row=r, column=1, sticky=tk.W, padx=4)
        self.style_palette_note = tk.StringVar(
            value=_pl.PALETTES["经典红蓝绿"]["note"])
        ttk.Label(g, textvariable=self.style_palette_note,
                  foreground="#888").grid(row=r, column=2, sticky=tk.W)
        cb.bind("<<ComboboxSelected>>", self._on_palette_changed)

        r += 1
        ttk.Label(g, text="字体:").grid(row=r, column=0, sticky=tk.W)
        self.style_font = tk.StringVar(value="Times/宋体")
        ttk.Combobox(g, textvariable=self.style_font, width=14, state="readonly",
                     values=list(_pl.FONTS.keys())).grid(
            row=r, column=1, sticky=tk.W, padx=4)

        r += 1
        ttk.Label(g, text="线型方案:").grid(row=r, column=0, sticky=tk.W)
        self.style_linestyles = tk.StringVar(value="实线/点画线/虚线")
        ttk.Combobox(g, textvariable=self.style_linestyles, width=14,
                     state="readonly",
                     values=list(_pl.LINE_STYLES.keys())).grid(
            row=r, column=1, sticky=tk.W, padx=4)

        r += 1
        ttk.Label(g, text="图例位置:").grid(row=r, column=0, sticky=tk.W)
        self.style_legend_pos = tk.StringVar(value="框内顶部")
        ttk.Combobox(g, textvariable=self.style_legend_pos, width=14,
                     state="readonly",
                     values=list(_pl.LEGEND_POS.keys())).grid(
            row=r, column=1, sticky=tk.W, padx=4)

        r += 1
        ttk.Label(g, text="图例边框:").grid(row=r, column=0, sticky=tk.W)
        self.style_legend_frame = tk.StringVar(value="无")
        ttk.Combobox(g, textvariable=self.style_legend_frame, width=14,
                     state="readonly",
                     values=list(_pl.LEGEND_FRAMES.keys())).grid(
            row=r, column=1, sticky=tk.W, padx=4)

        r += 1
        ttk.Label(g, text="背景色:").grid(row=r, column=0, sticky=tk.W)
        self.style_bg = tk.StringVar(value="white")
        ttk.Combobox(g, textvariable=self.style_bg, width=14,
                     values=["white", "#f5f5f5", "#202020", "#000000",
                             "浅灰", "米黄"]).grid(
            row=r, column=1, sticky=tk.W, padx=4)

        # 数值项用 Spinbox, 三只并排 —— 用独立子帧 + pack 紧凑排列。
        # 之前直接挂在 g 的网格上, 会被「配色方案」旁边的长说明列撑开,
        # 导致「轴线宽」漂到很远的右侧; pack 排列则始终紧跟「曲线线宽」。
        r += 1
        numrow = ttk.Frame(g)
        numrow.grid(row=r, column=0, columnspan=6, sticky=tk.W)
        for key, label, default, lo, hi, inc in [
                ("style_font_size", "字号:", 12, 4, 30, 1),
                ("style_line_width", "曲线线宽:", 1.0, 0.2, 8.0, 0.1),
                ("style_axes_lw", "轴线宽:", 1.4, 0.2, 8.0, 0.1)]:
            ttk.Label(numrow, text=label).pack(side=tk.LEFT)
            var = tk.StringVar(value=str(default))
            setattr(self, key + "_var", var)
            ttk.Spinbox(numrow, textvariable=var, width=5, from_=lo, to=hi,
                        increment=inc).pack(side=tk.LEFT, padx=(0, 10))

        r += 1
        self.style_grid = tk.BooleanVar(value=False)
        ttk.Checkbutton(g, text="显示网格", variable=self.style_grid).grid(
            row=r, column=0, sticky=tk.W)
        self.style_markers = tk.BooleanVar(value=False)
        ttk.Checkbutton(g, text="曲线带标记点",
                        variable=self.style_markers).grid(
            row=r, column=2, sticky=tk.W)

        # ===== 2. 坐标轴设置(逐图类型) =====
        axl = ttk.LabelFrame(inner, text="坐标轴设置 (逐图类型)")
        axl.pack(fill=tk.X, pady=(0, 8))
        # 表头(6 列: 图类型/样式/线型/粗细/颜色/箭头)
        hdr = ("图类型", "样式", "线型", "粗细", "颜色", "箭头")
        for c, h in enumerate(hdr):
            ttk.Label(axl, text=h, foreground="#555",
                      font=("Microsoft YaHei", 9, "bold")).grid(
                row=0, column=c, sticky=tk.W, padx=3)
        self._axis_rows = {}
        for i, (_key, label) in enumerate(_pl.FIG_KINDS, start=1):
            ttk.Label(axl, text=label).grid(row=i, column=0, sticky=tk.W,
                                            padx=3)
            # 框型: 四边框 / 左下框 / 十字形(过原点) / 无边框
            v_box = tk.StringVar(value="四边框")
            v_ls = tk.StringVar(value="实线")
            v_lw = tk.StringVar(value="")      # 空 = 跟随全局
            v_c = tk.StringVar(value="")       # 空 = 黑
            v_ar = tk.BooleanVar(value=False)  # 十字形时轴端加箭头
            cb_box = ttk.Combobox(axl, textvariable=v_box, width=13,
                                  state="readonly",
                                  values=list(_pl.AXIS_FRAMES.values()))
            cb_box.grid(row=i, column=1, sticky=tk.W)
            cb_ls = ttk.Combobox(axl, textvariable=v_ls, width=7,
                                 state="readonly",
                                 values=list(_pl.AXIS_LINESTYLES.keys()))
            cb_ls.grid(row=i, column=2, sticky=tk.W)
            e_lw = ttk.Entry(axl, textvariable=v_lw, width=5)
            e_lw.grid(row=i, column=3, sticky=tk.W, padx=2)
            e_c = ttk.Entry(axl, textvariable=v_c, width=8)
            e_c.grid(row=i, column=4, sticky=tk.W, padx=2)
            # 箭头列: 只对「十字形」有意义, 故用窄复选框
            cb_ar = ttk.Checkbutton(axl, text="箭头", variable=v_ar,
                                    width=4)
            cb_ar.grid(row=i, column=5, sticky=tk.W)
            self._axis_rows[_key] = {"boxed": v_box, "linestyle": v_ls,
                                     "linewidth": v_lw, "color": v_c,
                                     "arrow": v_ar}

        # ===== 3. 图形设置(逐初值点) =====
        sl = ttk.LabelFrame(inner, text="图形设置 (逐初值点)")
        sl.pack(fill=tk.X, pady=(0, 6))
        for c, h in enumerate(("初值点", "颜色", "线型", "粗细", "字母")):
            ttk.Label(sl, text=h, foreground="#555",
                      font=("Microsoft YaHei", 9, "bold")).grid(
                row=0, column=c, sticky=tk.W, padx=3)
        self._series_rows = []
        self._series_parent = sl
        self._rebuild_series_rows(3, parent=sl)

        # 提示
        ttk.Label(inner, foreground="#888",
                  text="颜色下拉可选常用色, 也可手动输入: #rrggbb / #rgb / "
                       "255,0,0 / red / OrangeRed / 红 / 黑 均可; "
                       "留空 = 跟随配色方案。"
                       "\n轴「粗细」与「颜色」留空 = 跟随全局基准。"
                       "初值点行数会随「系统定义」的初值组数自动增减。",
                  justify=tk.LEFT).pack(anchor=tk.W)

        # ---------- 右侧预览区内部(容器 pv 已在上面建好) ----------
        self.style_preview_label = ttk.Label(pv, anchor=tk.CENTER,
                                             background="#ffffff")
        self.style_preview_label.pack(fill=tk.BOTH, expand=True, padx=6,
                                      pady=6)
        preview_hint.pack(pady=(0, 6))

    def load(self):
        """从 JSON 导入样式"""
        from dynanasys import plotting as _pl
        try:
            path = filedialog.askopenfilename(
                filetypes=[("绘图设置", "*.json")])
            if not path:
                return
            st = _pl.load_style(path)
            self.load_into_widgets(st)
            self.style_status.set(f"已载入: {path}")
            self.preview()
        except Exception as exc:
            messagebox.showerror("载入失败", str(exc))

    def save(self):
        """导出当前样式为 JSON"""
        from dynanasys import plotting as _pl
        try:
            st = self.app._collect_style()
            errs = st.validate()
            if errs:
                messagebox.showerror("设置错误", "\n".join(errs))
                return
            path = filedialog.asksaveasfilename(
                defaultextension=".json",
                filetypes=[("绘图设置", "*.json")],
                initialfile="plot_style.json")
            if not path:
                return
            _pl.save_style(path)
            self.style_status.set(f"已导出: {path}")
        except Exception as exc:
            messagebox.showerror("导出失败", str(exc))

    def reset(self):
        """恢复内置默认设置"""
        from dynanasys import plotting as _pl
        _pl.reset_style()
        self.load_into_widgets(_pl.DEFAULT_STYLE)
        self.style_status.set("当前: 已恢复内置默认设置")
        self.preview()

    def preview(self):
        """按当前设置画一张示例图, 贴在右侧预览区"""
        # _style_sample_figs 是 run_gui 的顶层函数, 惰性 import 避免循环依赖
        from run_gui import _style_sample_figs
        from dynanasys import plotting as _pl
        try:
            st = self.app._collect_style()
        except Exception as exc:
            messagebox.showerror("设置错误", f"绘图设置有误: {exc}")
            return
        errs = st.validate()
        if errs:
            messagebox.showerror("设置错误", "绘图设置有误:\n" + "\n".join(errs))
            return
        try:
            import io
            from dynanasys import plotting as _pl2
            figs = _style_sample_figs(st)
            buf = io.BytesIO()
            _name, fig = figs[0]
            _pl2._ensure_canvas(fig)
            # 十字形: 存盘前隐去原点 "0" 标签(预览不走 finish, 需自行调用)。
            # 只处理标记为十字形的轴, 不改普通图的默认出图。
            from dynanasys.plotting import _hide_zero_tick_label as _hz
            for _a in fig.axes:
                if getattr(_a, "_cross_axis", False):
                    _hz(_a)
            fig.savefig(buf, format="png", dpi=100,
                        facecolor=st.background or "white")
            buf.seek(0)
            from PIL import Image, ImageTk
            img = Image.open(buf).copy()
            photo = ImageTk.PhotoImage(img)
            self.style_preview_label.configure(image=photo, text="")
            self.style_preview_label.image = photo   # 防回收
            self.style_status.set(f"当前: {st.describe()}")
        except Exception as exc:
            self.style_status.set("预览失败(不影响正常出图)")
            self.app._log(f"[绘图设置] 预览失败: {exc}")

    def load_into_widgets(self, st):
        """把一个 PlotStyle 对象回填到界面控件"""
        from dynanasys import plotting as _pl
        self.style_palette.set(st.palette)
        self.style_font.set(st.font)
        self.style_linestyles.set(st.line_styles)
        self.style_legend_pos.set(st.legend_pos)
        self.style_legend_frame.set(getattr(st, "legend_frame", "无"))
        self.style_bg.set(st.background)
        self.style_grid.set(bool(st.show_grid))
        self.style_markers.set(bool(st.markers))
        self.style_font_size_var.set(str(st.font_size))
        self.style_line_width_var.set(str(st.line_width))
        self.style_axes_lw_var.set(str(st.axes_linewidth))
        # 散点图(庞加莱/分岔)的点型/颜色/大小
        self.app.analysis.set_scatter_style(
            pc_marker=getattr(st, "pc_marker", "点"),
            pc_color=getattr(st, "pc_color", "黑") or "",
            pc_size=getattr(st, "pc_size", None),
            bf_marker=getattr(st, "bf_marker", "圆圈"),
            bf_color=getattr(st, "bf_color", "黑") or "",
            bf_size=getattr(st, "bf_size", None),
            bf_marker2=getattr(st, "bf_marker2", "") or "",
            bf_color2=getattr(st, "bf_color2", "") or "",
            bf_size2=getattr(st, "bf_size2", None))
        # 参数平面负/正两块色区的颜色 (v1.5.2)
        self.app.ext.set_pl_colors(getattr(st, "pl_neg_color", "") or "",
                              getattr(st, "pl_pos_color", "") or "")
        # 坐标轴
        rev_ls = {v: k for k, v in _pl.AXIS_LINESTYLES.items()}
        for key, row in self._axis_rows.items():
            a = st.axis_for(key)
            row["boxed"].set(_pl.AXIS_FRAMES.get(
                getattr(a, "frame", "boxed"), "四边框"))
            row["arrow"].set(bool(getattr(a, "arrow", False)))
            row["linestyle"].set(rev_ls.get(a.linestyle, "实线"))
            row["linewidth"].set("" if a.linewidth is None
                                 else str(a.linewidth))
            row["color"].set("" if str(a.color) == "black" else str(a.color))
        # 初值点
        rev_sls = {v: k for k, v in _pl.SINGLE_LINESTYLES.items()}
        for i, row in enumerate(self._series_rows):
            s = st.series_for(i)
            row["color"].set("" if not s.color else str(s.color))
            row["linestyle"].set(rev_sls.get(s.linestyle, ""))
            row["linewidth"].set("" if s.linewidth is None else str(s.linewidth))
            row["legend_label"].set(getattr(s, "legend_label", "") or "")

    def _rebuild_series_rows(self, n, parent=None):
        """按初值组数重建「图形设置」的行(保留已有取值)

        parent 缺省时从已有行推断; 首次调用(还没有行)必须显式给出父容器。
        """
        old = []
        for row in getattr(self, "_series_rows", []):
            old.append({k: v.get() for k, v in row.items() if k != "frame"})
        for row in getattr(self, "_series_rows", []):
            try:
                row["frame"].destroy()
            except Exception:
                pass
        self._series_rows = []
        if parent is None:
            if old:
                # 已销毁, 无法再取 master —— 用缓存的容器
                parent = getattr(self, "_series_parent", None)
        if parent is None:
            return
        from dynanasys import plotting as _pl
        ls_choices = list(_pl.SINGLE_LINESTYLES.keys()) + [""]
        for i in range(max(1, int(n))):
            fr = ttk.Frame(parent)
            fr.grid(row=i + 1, column=0, columnspan=5, sticky=tk.W)
            vals = old[i] if i < len(old) else {"color": "", "linestyle": "",
                                                 "linewidth": "",
                                                 "legend_label": ""}
            v_c = tk.StringVar(value=vals["color"])
            v_ls = tk.StringVar(value=vals["linestyle"])
            v_lw = tk.StringVar(value=vals["linewidth"])
            v_ll = tk.StringVar(value=vals.get("legend_label", ""))
            ttk.Label(fr, text=f"初值点 {i+1}").pack(side=tk.LEFT, padx=(0, 6))
            # 颜色: 可编辑下拉框 —— 常用色点选, 也接受手动输入
            # (#rrggbb / #rgb / "r,g,b" / 英文色名 / 中文色名, 见 plotting._hex2rgb)
            cb_c = ttk.Combobox(fr, textvariable=v_c, width=9,
                                values=_pl.COMMON_COLORS)
            cb_c.pack(side=tk.LEFT, padx=2)
            cb = ttk.Combobox(fr, textvariable=v_ls, width=6,
                              state="readonly", values=ls_choices)
            cb.pack(side=tk.LEFT, padx=2)
            ttk.Entry(fr, textvariable=v_lw, width=5).pack(side=tk.LEFT,
                                                           padx=2)
            # 初值点字母: 留空 = 系统默认(初值坐标串 / 庞加莱 P(Q)(...));
            # 非空 = 覆盖图例文字(如 A/B/C)。随初值组数自动增减。
            ttk.Entry(fr, textvariable=v_ll, width=6).pack(side=tk.LEFT,
                                                           padx=2)
            self._series_rows.append({"frame": fr, "color": v_c,
                                      "linestyle": v_ls, "linewidth": v_lw,
                                      "legend_label": v_ll})

    def _on_palette_changed(self, _evt=None):
        """切换配色方案时更新旁边那行说明"""
        try:
            from dynanasys import plotting as _pl
            note = _pl.PALETTES.get(self.style_palette.get(), {}).get("note", "")
            self.style_palette_note.set(note)
        except Exception:
            pass
