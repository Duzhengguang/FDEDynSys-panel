# -*- coding: utf-8 -*-
"""把「基础性分析」页搬进 AnalysisPanel（方案 A 第 2 步，重试）。

⚠️ 上次失败的两个原因，这次都规避：
  1. 删除区间并入注释时跨过空行，吞掉上一个方法的 def
     -> 只删 AST 给出的精确区间；并入注释一旦遇到非注释立刻停。
  2. 搬运脚本原地置 None，下一轮 re.match 收到 None 而崩
     -> 全程用「行号集合」标记，不用 None 占位。

迁移范围：_build_analysis_tab 233 行（184 原始 + 49 时序图显示块）
+ 16 个控件 + 6 个任务 BooleanVar + scatter_style() 样式出口。

对外零变化：AnalysisConfig 字段名仍是 t0/t1/ypad，runner/plotting 不动。
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys1.0重构/dynsys50")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_analysis.py"

FUNC = "_build_analysis_tab"
CALL_PREFIX = "self._build_analysis_tab(nb)"
NEW_CALL = "self.analysis = AnalysisPanel(self, nb)"

PAGE_VARS = ("bf_color2_var", "bf_color_var", "bf_marker2_var", "bf_size2_var",
             "cb_fast", "do_bifurcation", "do_lyapunov", "do_phase2d",
             "do_phase3d", "do_poincare", "do_time", "outdir_var",
             "pc_color_var", "phase3d_spec_var", "save_var",
             "share_limits_var")
# ⚠️ 这 7 个由 App._grid_row 创建(_grid_row 被 4 页共用, 留 App),
#    所以它们**仍在 App 上** —— 不可改写成 self.analysis.*。
#    语义上属本页, 故由 AnalysisPanel.scatter_style() 经 self.app. 读。
APP_OWNED = ("pc_marker_var", "pc_size_var", "bf_marker_var", "bf_size_var",
             "style_font_size_var", "style_line_width_var",
             "style_axes_lw_var")
T1_VARS = ("plot_t0_var", "plot_t1_var", "ts_ypad_var")
ALL_VARS = PAGE_VARS + T1_VARS   # APP_OWNED 的 7 个不改写
# t_end_var 仍是 App 的(积分时长是全局参数, 不只时序图用)
BOOL_VARS = ("do_time", "do_phase2d", "do_phase3d",
             "do_poincare", "do_bifurcation", "do_lyapunov")

# ⚠️ 留在 App 的依赖（被多个页面共用, 不能搬走）
APP_SHARED = ("_grid_row", "on_pick_outdir", "_refresh_choices")

DOC = '''"""基础性分析页面板（主分析页）

从 `run_gui.py` 搬出 `_build_analysis_tab`（233 行）+ 16 个控件
+ 6 个任务 BooleanVar + 时序图显示块。**代码逐行原样搬迁**。

样式出口（方案 A）
------------------
本页持有 12 个**散点图样式**控件（庞加莱 / 分岔图的点型·颜色·大小，
以及字号/线宽）。原先 `App._collect_style` 直摸这些控件，跨页签依赖
无法收敛。现改为两个方法：

  :meth:`scatter_style`       -> dict，12 项
  :meth:`set_scatter_style`  批量回填

控件归属不变（界面零变化），接缝从"读控件"降为"调方法"。

⚠️ 任务开关默认值（校准过，别改）：
  do_time / do_phase2d / do_phase3ch            默认 True（时序图与相图）
  do_poincare / do_bifurcation / do_lyapunov  默认 False
这 6 个 BooleanVar 原先建在 App.__init__，现跟着本页走。
"""'''

HEADER = '''# -*- coding: utf-8 -*-
{DOC}
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from dynanasys.gui_panel import Panel

# 默认输出目录(原为 run_gui 模块级常量, 随本页一起搬来)
DEFAULT_OUTDIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output")


class AnalysisPanel(Panel):
    """基础性分析页（时序图/相图/庞加莱/分岔/Lyapunov 的任务选择）。"""

    tag = "analysis"
    prefix = "ana_"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        # ⚠️ 原先这 6 个建在 App.__init__，默认值别改
        self.do_time = tk.BooleanVar(master=app, value=True)
        self.do_phase2d = tk.BooleanVar(master=app, value=True)
        self.do_phase3d = tk.BooleanVar(master=app, value=True)
        self.do_poincare = tk.BooleanVar(master=app, value=False)
        self.do_bifurcation = tk.BooleanVar(master=app, value=False)
        self.do_lyapunov = tk.BooleanVar(master=app, value=False)
        self.build(parent)

{BODY}
'''

EXPORTS = '''

    # ------------------------------------------------------------------
    # 样式出口（方案 A）—— 本页 12 个散点图样式控件的唯一对外接口
    # ------------------------------------------------------------------
    def scatter_style(self):
        """返回本页的散点图样式 (dict, 12 项)。

        数值项解析失败返回 None（=沿用内置默认），与 `_collect_style`
        里的 `num()` 语义严格一致。
        """

        def num(var_get, default):
            try:
                return float(var_get())
            except Exception:  # noqa: BLE001
                return default

        # 这 12 个控件由 App._grid_row 创建(_grid_row 被 4 个页面共用,
        # 留在 App), 但语义上属本页, 故经 self.app. 取。
        a = self.app
        return {
            "font_size": num(a.style_font_size_var.get, None),
            "line_width": num(a.style_line_width_var.get, None),
            "axes_linewidth": num(a.style_axes_lw_var.get, None),
            "pc_marker": a.pc_marker_var.get().strip() or "点",
            "pc_color": a.pc_color_var.get().strip(),
            "pc_size": num(a.pc_size_var.get, None),
            "bf_marker": a.bf_marker_var.get().strip() or "圆圈",
            "bf_color": a.bf_color_var.get().strip(),
            "bf_size": num(a.bf_size_var.get, None),
            "bf_marker2": a.bf_marker2_var.get().strip(),
            "bf_color2": a.bf_color2_var.get().strip(),
            "bf_size2": num(a.bf_size2_var.get, None),
        }

    def set_scatter_style(self, pc_marker=None, pc_color=None,
                          pc_size=None, bf_marker=None, bf_color=None,
                          bf_size=None, bf_marker2=None, bf_color2=None,
                          bf_size2=None, font_size=None, line_width=None,
                          axes_lw=None):
        """批量回填（样式载入 / 会话恢复）；None = 不动该项。"""

        def put(var, val):
            if val is not None:
                var.set("" if val == "" else str(val))

        a = self.app
        put(a.pc_marker_var, pc_marker)
        put(a.pc_color_var, pc_color)
        put(a.bf_marker_var, bf_marker)
        put(a.bf_color_var, bf_color)
        put(a.bf_marker2_var, bf_marker2)
        put(a.bf_color2_var, bf_color2)
        for var, val in ((a.pc_size_var, pc_size),
                         (a.bf_size_var, bf_size),
                         (a.bf_size2_var, bf_size2),
                         (a.style_font_size_var, font_size),
                         (a.style_line_width_var, line_width),
                         (a.style_axes_lw_var, axes_lw)):
            if val is not None:
                var.set("" if val == "" else f"{float(val):g}")
'''


def main() -> int:
    src = GUI.read_text(encoding="utf-8")
    if "AnalysisPanel" in src:
        print("已处于重构态, 跳过")
        return 0
    lines = src.split("\n")

    tree = ast.parse(src)
    cls = next(n for n in tree.body
               if isinstance(n, ast.ClassDef) and n.name == "App")
    fn = next((f for f in cls.body
               if isinstance(f, ast.FunctionDef) and f.name == FUNC), None)
    if fn is None:
        print(f"X 未找到 {FUNC}")
        return 1

    # ---- ① 精确删除区间（只删 AST 行；并入注释遇非注释即停）----
    kill = set(range(fn.lineno - 1, fn.end_lineno))
    j = fn.lineno - 2
    while j >= 0 and lines[j].lstrip().startswith("#"):
        kill.add(j)
        j -= 1
    while max(kill) + 1 < len(lines) and not lines[max(kill) + 1].strip():
        kill.add(max(kill) + 1)
    print(f"删除区间 L{min(kill) + 1}-{max(kill) + 1} ({len(kill)} 行)")

    # ---- ② 提取方法体 ----
    body = "\n".join(lines[fn.lineno - 1:fn.end_lineno])
    body = re.sub(r"^[ \t]*def _build_analysis_tab\(self, nb\):",
                  "    def build(self, nb):", body, count=1, flags=re.M)
    # ⚠️ _grid_row 被 4 个页面共用(50 处调用), **不能搬走**, 否则
    #    复杂度/分岔/基础三页的控件会全部消失。本页经 self.app. 调用。
    for d in APP_SHARED:
        body = re.sub(rf"\bself\.{re.escape(d)}\b", f"self.app.{d}", body)
    # 积分时长 t_end_var 仍留「系统定义」页(全局积分参数)
    body = re.sub(r"\bself\.t_end_var\b", "self.app.t_end_var", body)
    OUT.write_text(
        HEADER.replace("{DOC}", DOC).replace("{BODY}", body.rstrip())
        + "\n" + EXPORTS, encoding="utf-8")
    print(f"gui_analysis.py: "
          f"{len(OUT.read_text(encoding='utf-8').splitlines())} 行")

    # ---- ③ 调用点替换（删除前做，避免行号漂移） ----
    ci = [i for i, ln in enumerate(lines)
          if ln.strip().startswith(CALL_PREFIX)]
    if len(ci) != 1:
        print(f"X 调用点定位失败 ({len(ci)} 处)")
        return 1
    nl = list(lines)
    _old = nl[ci[0]]
    _cmt = _old[_old.index("#"):] if "#" in _old else ""
    _ind = len(_old) - len(_old.lstrip())
    nl[ci[0]] = " " * _ind + NEW_CALL + ("   " + _cmt if _cmt else "")
    print(f"调用点 L{ci[0] + 1} -> AnalysisPanel")

    # ---- ④ 群外引用改写（排除删除区间） ----
    pat = re.compile(r"\bself\.(" + "|".join(ALL_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        nl[i], k = pat.subn(r"self.analysis.\1", ln)
        n_ref += k
    print(f"群外引用改写 {n_ref} 处")

    # ---- ⑤ __init__ 里 6 个 BooleanVar：改成注释标记（不删，因可能被别处引用）----
    n_bool = 0
    for v in BOOL_VARS:
        for i, ln in enumerate(nl):
            if i in kill:
                continue
            if re.match(rf"^\s*self\.{v} = tk\.BooleanVar\(value=", ln):
                nl[i] = "# (已迁到 AnalysisPanel) " + ln.strip()
                n_bool += 1
                break
    print(f"__init__ 里 {n_bool} 个 BooleanVar 已注释标记")

    out = "\n".join(ln for i, ln in enumerate(nl) if i not in kill)

    imp = [i for i, ln in enumerate(out.split("\n"))
           if ln.startswith("from dynanasys.gui_ext import ExtPanel")]
    if len(imp) != 1:
        print("X import 锚点失败")
        return 1
    olines = out.split("\n")
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_analysis import AnalysisPanel"
                  "     # 基础性分析页")
    out = "\n".join(olines)

    GUI.write_text(out, encoding="utf-8")
    print(f"run_gui.py: {len(lines)} -> {len(out.split(chr(10)))} 行")

    for f in (GUI, OUT):
        r = subprocess.run([sys.executable, "-m", "py_compile", str(f)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(f"X py_compile 失败 {f.name}:\n"
                  + (r.stderr or "")[-1500:])
            return 1
    print("py_compile OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())