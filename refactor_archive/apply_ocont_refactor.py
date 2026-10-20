# -*- coding: utf-8 -*-
"""把 ocont 面板从 App 巨类搬进 OcontPanel 类(试点 R2)。

用 AST 定位方法边界(不用文本锚点), 改完立即 py_compile。
脚本可重复执行: 已是重构态则直接退出。
"""
from __future__ import annotations

import ast
import pathlib
import subprocess
import sys

ROOT = pathlib.Path("D:/DZG/dynanasys1.0重构/dynsys50")
GUI = ROOT / "run_gui.py"

OLD_METHODS = ("_build_ocont_frame", "_toggle_ocont", "_set_ocont_result",
               "_parse_ocont_guess", "on_ocont_run")

CONSTS_LINES = [
    "",
    "# App.__getattr__ 的转发白名单 -- OcontPanel 的公开控件与状态。",
    "# tk.Tk 实现了 __getattr__ 且会在 tkinter 层直接抛 AttributeError,",
    "# 抢在 @property 的数据描述符协议之前, 故委托层只能用 __getattr__ + 白名单。",
    "_OCONT_ATTRS = frozenset({",
    '    "_ocont_body", "_ocont_open", "_ocont_result_text",',
    '    "ocont_param", "ocont_mu0", "ocont_mu1", "ocont_guess",',
    '    "ocont_ds", "ocont_maxp", "ocont_btn", "ocont_result",',
    "})",
    "",
]
CONSTS = "\n".join(CONSTS_LINES)

DELEGATE_LINES = [
    "",
    "    # ------------------------------------------------------------------",
    "    # ocont 面板委托层",
    "    #",
    "    # 面板实现在 dynanasys/gui_ocont.py 的 OcontPanel 类。",
    "    # 这里只做**转发**, 让 App 侧现有调用点(_collect_bif_marks /",
    "    # msgq 的 ocontrun 分支 / verify_ocont_panel.py)一行都不用改。",
    "    #",
    "    # 必须用 __getattr__ 而不能用 @property: tk.Tk 实现了 __getattr__,",
    "    # 实例属性找不到时它在 tkinter 层直接抛 AttributeError,",
    "    # 抢在 @property 的数据描述符协议之前 -- property 永不执行。",
    "    # ------------------------------------------------------------------",
    "    def _ocont_attr(self, name):",
    '        """取ocont 面板的控件/状态; 面板还没建时返回 None"""',
    '        panel = self.__dict__.get("ocont")',
    "        return None if panel is None else getattr(panel, name, None)",
    "",
    "    def __getattr__(self, name):",
    "        # 只在 name 命中 ocont 白名单时转发, 其余交回 tkinter 正常报错",
    "        if name in _OCONT_ATTRS:",
    "            return self._ocont_attr(name)",
    "        raise AttributeError(",
    "            f\"{type(self).__name__!r} object has no attribute {name!r}\")",
    "",
    "    def _toggle_ocont(self, holder=None):",
    "        self.ocont.toggle()",
    "",
    "    def _set_ocont_result(self, text):",
    "        self.ocont.set_result(text)",
    "",
    "    def _parse_ocont_guess(self, dim):",
    "        return self.ocont.parse_guess(dim)",
    "",
    "    def on_ocont_run(self):",
    "        self.ocont.run()",
    "",
]
DELEGATES = "\n".join(DELEGATE_LINES)

IMP_OLD = "from dynanasys import cont                         # 平衡点分支延拓 · 引擎③"
IMP_NEW = IMP_OLD + "\nfrom dynanasys.gui_ocont import OcontPanel           # ocont 面板(重构试点)"

CALL_OLD = "        self._build_ocont_frame(f)"
CALL_NEW = "        self.ocont = OcontPanel(self, f)"

# 委托层插入锚点: 删除 ocont 方法后仍唯一存在的一行
ANCHOR = "        self._bif_refine_items = None  # v1.15.0 引擎② 结果(供分岔图标注)"

CALL_OLD = "        self._build_ocont_frame(f)"
CALL_NEW = "        self.ocont = OcontPanel(self, f)"


def main() -> int:
    src = GUI.read_text(encoding="utf-8")
    if "class OcontPanel" not in (ROOT / "dynanasys" / "gui_ocont.py").read_text(
            encoding="utf-8"):
        print("X gui_ocont.py 不存在, 请先创建")
        return 1
    if "OcontPanel" in src:
        print("已处于重构态, 跳过")
        return 0

    # ---- ① 调用点: **在删除之前**先按行号定位并替换 ----
    # ⚠️ 顺序陷阱: self._build_ocont_frame(f) 那行紧贴在 _bif_refine_items 之后,
    #    而删除 ocont 方法时会连带清掉它上方的注释块 —— 若先删后找, 这行
    #    可能已被当作残留处理。**必须先替换调用点, 再做删除。**
    pre = src.split("\n")
    call_idx = [i for i, ln in enumerate(pre)
                if ln.strip() == CALL_OLD.strip()]
    if len(call_idx) != 1:
        print(f"X 调用点定位失败 (找到 {len(call_idx)} 处: "
              f"{[i + 1 for i in call_idx]})")
        return 1
    pre[call_idx[0]] = CALL_NEW
    src = "\n".join(pre)

    tree = ast.parse(src)
    cls = next(n for n in tree.body
               if isinstance(n, ast.ClassDef) and n.name == "App")

    lines = src.split("\n")
    drop: set[int] = set()
    spans = []
    for f in cls.body:
        if isinstance(f, ast.FunctionDef) and f.name in OLD_METHODS:
            s, e = f.lineno - 1, f.end_lineno
            while s - 1 >= 0 and lines[s - 1].lstrip().startswith("#"):
                s -= 1
            drop.update(range(s, e))
            spans.append((f.name, s + 1, e))

    missing = [m for m in OLD_METHODS if not any(sp[0] == m for sp in spans)]
    if missing:
        print(f"X 未找到方法: {missing}")
        return 1

    src2 = "\n".join(ln for i, ln in enumerate(lines) if i not in drop)

    # ---- ② import + 白名单(模块级, 用行号定位更稳) ----
    imp_idx = [i for i, ln in enumerate(src2.split("\n"))
               if ln.startswith("from dynanasys import cont")]
    if len(imp_idx) != 1:
        print(f"X cont import 定位失败 (找到 {len(imp_idx)} 处)")
        return 1
    olines = src2.split("\n")
    olines.insert(imp_idx[0] + 1,
                  "from dynanasys.gui_ocont import OcontPanel"
                  "           # ocont 面板(重构试点)")
    olines[imp_idx[0] + 2:imp_idx[0] + 2] = CONSTS_LINES
    src2 = "\n".join(olines)

    # ---- ③ 委托层: 插到 **调用点之后**(OcontPanel 实例化之后) ----
    # ⚠️ 委托层必须排在 self.ocont = OcontPanel(...) **后面**:
    #    两者锚点只隔一个空行, 插错顺序会让实例化行落进委托层方法体里,
    #    变成永远不执行的悬空代码(self.ocont 永远是 None)。
    olines = src2.split("\n")
    inst_idx = [i for i, ln in enumerate(olines)
                if ln.strip() == CALL_NEW.strip()]
    if len(inst_idx) != 1:
        print(f"X 实例化行定位失败 (找到 {len(inst_idx)} 处)")
        return 1
    olines[inst_idx[0] + 1:inst_idx[0] + 1] = DELEGATE_LINES
    src2 = "\n".join(olines)

    GUI.write_text(src2, encoding="utf-8")
    print(f"已删除 {len(spans)} 个方法:")
    for n, s, e in spans:
        print(f"   {n:22} L{s}-{e}")
    print(f"run_gui.py: {len(lines)} -> {len(src2.split(chr(10)))} 行")

    r = subprocess.run([sys.executable, "-m", "py_compile", str(GUI)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("X py_compile 失败:\n" + (r.stderr or "")[-1500:])
        return 1
    print("py_compile OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
