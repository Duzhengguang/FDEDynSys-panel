# -*- coding: utf-8 -*-
"""把「绘图设置」页搬进 StylePanel（方案 A 闭环的最后一块）。

迁移 7 个方法 408 行：
  _build_style_tab 217 / _collect_style 66 / _load_style_into_widgets 48 /
  on_style_preview 37 / on_style_save 19 / on_style_load 14 / on_style_reset 7

关键改造：`_collect_style`（跨页聚合器）一分为三——
  StylePanel.collect()          本页字段（搬进面板）
  AnalysisPanel.scatter_style() 基础分析页 12 项（方案 A 已完成）
  ExtPanel.pl_colors()          扩展分析页 2 项（方案 A 已完成）
App 侧只剩合并层，**对外签名与返回值不变**。
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys1.0重构/dynsys50")
GUI = ROOT / "run_gui.py"
OUT = ROOT / "dynanasys" / "gui_style.py"
MARK = "    # @@BODY@@"

# _rebuild_series_rows / _on_palette_changed 也是 App 方法, 但**只被本页用**,
# 故一并搬进面板(build() 里的 cb.bind 直接引用它们)。
MOVED = ("_build_style_tab", "on_style_reset", "on_style_preview",
         "on_style_save", "on_style_load", "_load_style_into_widgets",
         "_rebuild_series_rows", "_on_palette_changed")
COLLECT = "_collect_style"
RENAME = {"_build_style_tab": "build", "on_style_reset": "on_reset",
          "on_style_preview": "on_preview", "on_style_save": "on_save",
          "on_style_load": "on_load",
          "_load_style_into_widgets": "load_into_widgets"}
PAGE_VARS = ("_axis_rows", "_series_parent", "_series_rows", "_style_left",
             "_style_nb", "_style_paned", "_style_preview", "_style_tab",
             "style_bg", "style_font", "style_grid", "style_legend_pos",
             "style_linestyles", "style_markers", "style_palette",
             "style_palette_note", "style_preview_label", "style_status",
             # 这 3 个在本页被创建, 语义上属本页(字号/线宽/轴宽)
             "style_font_size_var", "style_line_width_var", "style_axes_lw_var")
CALL_PREFIX = "self._build_style_tab(nb)"
NEW_CALL = "self.style = StylePanel(self, nb)"
APP_METHODS = ("_log",)
GLOBAL_ATTRS = ("msgq", "token", "worker")

MERGE = '''    def _collect_style(self):
        # 把三页的样式出口合并成一个 PlotStyle 对象（对外接口不变）。
        #
        # 方案 A 之前这里是个跨页聚合器，直摸三个页面共 22 个控件；
        # 现改为**只调三个面板方法**，页面之间不再有控件级耦合：
        #   StylePanel.collect() 本页（绘图设置页）
        #   AnalysisPanel.scatter_style()  基础分析页 12 项散点图样式
        #   ExtPanel.pl_colors()           扩展分析页 2 项色区颜色
        # 返回值仍是 PlotStyle，runner.py / plotting.py 无需改动。
        st = self.style.collect()

        sc = self.analysis.scatter_style()
        for k in ("font_size", "line_width", "axes_linewidth"):
            v = sc.get(k)
            if v is not None:
                setattr(st, k, v)
        for k in ("pc_marker", "pc_color", "pc_size",
                  "bf_marker", "bf_color", "bf_size",
                  "bf_marker2", "bf_color2", "bf_size2"):
            setattr(st, k, sc[k])

        st.pl_neg_color, st.pl_pos_color = self.ext.pl_colors()
        return st
'''


def main() -> int:
    src = GUI.read_text(encoding="utf-8")
    lines = src.split("\n")

    tree = ast.parse(src)
    cls = next(n for n in tree.body
               if isinstance(n, ast.ClassDef) and n.name == "App")
    funcs = {f.name: f for f in cls.body if isinstance(f, ast.FunctionDef)}
    need = MOVED + (COLLECT,)
    missing = [m for m in need if m not in funcs]
    if missing:
        print(f"X 未找到方法: {missing}")
        return 1

    # ---- ① 切出 collect() ----
    cf = funcs[COLLECT]
    cseg = "\n".join(lines[cf.lineno - 1:cf.end_lineno])
    for _a in ("# 散点图(庞加莱/分岔)的点型/颜色/大小",
               "# 逐图类型的坐标轴"):
        if _a not in cseg:
            print(f"X collect 切分锚点失败: {_a}")
            return 1
    # cseg 结构: [PlotStyle构造 + num()] [散点图12项] [色区2项] [坐标轴] [曲线]
    # 本页字段 = PlotStyle构造 + 坐标轴 + 曲线（摘掉中间两组跨页的）
    scat_at = cseg.index("# 散点图(庞加莱/分岔)的点型/颜色/大小")
    axis_at = cseg.index("# 逐图类型的坐标轴")
    collect_src = cseg[:scat_at] + cseg[axis_at:]
    collect_src = collect_src.replace(
        "def _collect_style(self):",
        "def collect(self):\n"
        "        # 本页的绘图设置 -> PlotStyle\n"
        "        # （不含散点图与色区：那两组分别由基础分析页/扩展分析页提供）",
        1)

    # ---- ② 其余 6 个方法 ----
    parts = []
    for name in MOVED:
        f = funcs[name]
        txt = "\n".join(lines[f.lineno - 1:f.end_lineno])
        new = RENAME.get(name, name)   # 不在表里的保持原名
        pat = r"^([ \t]*)def " + re.escape(name) + r"\((.*?)\):"
        txt = re.sub(pat, lambda m: f"{m.group(1)}def {new}({m.group(2)}):",
                     txt, count=1, flags=re.M)
        txt = re.sub(r"\bself\.msgq\.put\(", "self.put(", txt)
        for g in GLOBAL_ATTRS:
            txt = re.sub(rf"\bself\.{g}\b", f"self.app.{g}", txt)
        for d in APP_METHODS:
            txt = re.sub(rf"\bself\.{re.escape(d)}\b", f"self.app.{d}", txt)
        parts.append(txt.rstrip())

    body = "\n\n".join([collect_src.rstrip()] + parts)
    # ⚠️ 改名后 build() 里的 command=self.on_style_xxx **不会自动跟着变**,
    #    必须一并替换(漏了直接 AttributeError 起不来)。
    for _o, _n in (("self.on_style_reset", "self.on_reset"),
                   ("self.on_style_preview", "self.on_preview"),
                   ("self.on_style_save", "self.on_save"),
                   ("self.on_style_load", "self.on_load")):
        body = body.replace(_o, _n)
    skel = OUT.read_text(encoding="utf-8")
    if MARK not in skel:
        print("X 骨架缺占位符")
        return 1
    OUT.write_text(skel.replace(MARK, body), encoding="utf-8")
    print(f"gui_style.py: "
          f"{len(OUT.read_text(encoding='utf-8').splitlines())} 行")

    # ---- ③ 调用点 + 删除 + 引用改写 ----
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
    print(f"调用点 L{ci[0] + 1} -> StylePanel")

    tree2 = ast.parse("\n".join(nl))
    cls2 = next(n for n in tree2.body
                if isinstance(n, ast.ClassDef) and n.name == "App")
    kill = set()
    for f in cls2.body:
        if isinstance(f, ast.FunctionDef) and f.name in need:
            kill.update(range(f.lineno - 1, f.end_lineno))
            j = f.lineno - 2
            while j >= 0 and lines[j].lstrip().startswith("#"):
                kill.add(j)
                j -= 1
    for _ in range(2):
        if max(kill) + 1 < len(lines) and not lines[max(kill) + 1].strip():
            kill.add(max(kill) + 1)
    print(f"删除区间 {len(kill)} 行")

    pat = re.compile(r"\bself\.(" + "|".join(PAGE_VARS) + r")\b")
    n_ref = 0
    for i, ln in enumerate(nl):
        if i in kill:
            continue
        nl[i], k = pat.subn(r"self.style.\1", ln)
        n_ref += k
    print(f"群外引用改写 {n_ref} 处")

    out = "\n".join(ln for i, ln in enumerate(nl) if i not in kill)

    # ---- ④ 插入合并层 ----
    olines = out.split("\n")
    anchor = next((i for i, ln in enumerate(olines)
                   if ln.startswith("    def _collect_config")), None)
    if anchor is None:
        print("X 合并层插入点失败")
        return 1
    olines.insert(anchor, MERGE.rstrip("\n") + "\n")
    out = "\n".join(olines)

    imp = [i for i, ln in enumerate(out.split("\n"))
           if ln.startswith("from dynanasys.gui_codim import CodimPanel")]
    if len(imp) != 1:
        print("X import 锚点失败")
        return 1
    olines = out.split("\n")
    olines.insert(imp[0] + 1,
                  "from dynanasys.gui_style import StylePanel"
                  "          # 绘图设置页")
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