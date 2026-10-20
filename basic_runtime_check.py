# -*- coding: utf-8 -*-
"""运行时比对：重构版 vs 正式版 的「稳定性分析」页 Jacobian/特征多项式/特征值。

喂同一个 Van der Pol 系统，驱动面板 jacobian/charpoly/eigen，
比对 basic_result 文本。引擎 engine.equilibria / 解析都字节一致，
故文本应逐字符相同。

用法: python basic_runtime_check.py <版本根目录>
"""
from __future__ import annotations

import os
import sys

ROOT = sys.argv[1]
sys.path.insert(0, ROOT)

import run_gui as G  # noqa: E402


VDP = ["dx/dt = y", "dy/dt = mu*(1-x**2)*y - x"]


def main():
    app = G.App()
    # 喂 Van der Pol 系统到系统定义页的 eq_text（兼容重构版 app.sys.eq_text
    # 与正式版 app.eq_text 两种结构）
    eqw = getattr(app, "sys", None)
    eqw = getattr(eqw, "eq_text", None) or getattr(app, "eq_text", None)
    eqw.delete("1.0", "end")
    eqw.insert("1.0", "\n".join(VDP))
    # 放行 idle 守卫（无 worker 时本就 True，这里保险）
    app._require_idle = lambda: True

    panel = getattr(app, "basic", None)
    if panel is None:
        # 正式版：方法在 App 上，basic_result 是 App 属性
        panel = app

    def call(*names):
        for n in names:
            if hasattr(panel, n):
                return getattr(panel, n)()
        raise AttributeError(f"无方法 {names}")

    def result():
        w = getattr(panel, "basic_result", None) or getattr(app, "basic_result")
        return w.get("1.0", "end").strip()

    result_texts = {}
    call("jacobian", "on_basic_jacobian"); app.update()
    result_texts["jacobian"] = result()
    call("charpoly", "on_basic_charpoly"); app.update()
    result_texts["charpoly"] = result()
    call("eigen", "on_basic_eigen"); app.update()
    result_texts["eigen"] = result()

    for k, v in result_texts.items():
        print(f"===== {k} =====")
        print(v)
        print(f"[{k} 字节数 {len(v)}]")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
