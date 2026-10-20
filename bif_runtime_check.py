# -*- coding: utf-8 -*-
"""运行时比对：重构版 vs 正式版 的「周期性分析」引擎①扫描结果。

驱动面板 scan() 包装层（含网格控件读取），在两边跑同一个
Van der Pol 分岔扫描，比对最终写入结果框的文本。
引擎 bifscan.py 两版字节一致，故文本应逐字符相同 —— 证明
「面板搬迁」未改变任何数值行为。

用法: python bif_runtime_check.py <版本根目录>
"""
from __future__ import annotations

import os
import sys
import time
import queue

ROOT = sys.argv[1]
sys.path.insert(0, ROOT)

import run_gui as G  # noqa: E402
from dynanasys.parser import ODESystem  # noqa: E402


def make_system():
    return ODESystem(
        ["dx/dt = y", "dy/dt = mu*(1-x**2)*y - x"],
        ["x", "y"], {"mu": 1.0})


def main():
    app = G.App()
    # 绕过「系统定义」页的解析，直接喂整数阶系统
    app.on_parse = make_system
    app._get_ic_list = lambda: [[2.0, 0.0]]

    # 设置分岔扫描网格控件（bif_*_var 在 App 上，由 _grid_row 创建）
    app.bif_param_var.set("mu")
    app.bif_start_var.set("0")
    app.bif_end_var.set("4")
    app.bif_steps_var.set("20")
    app.bif_plane_var.set("x")
    app.bif_dir_var.set("up")
    app.bif_rec_var.set("x")
    app.bif_trans_var.set("100")
    app.bif_win_var.set("300")
    app.bif_dt_var.set("0.01")
    app.bif_tol_var.set("1e-3")
    app.bif_pmax_var.set("40")
    app.bif_discard_var.set("0.4")
    app.bif_passes_var.set("2")

    panel = getattr(app, "bif", None)
    if panel is not None and hasattr(panel, "scan"):
        panel.scan()
    elif hasattr(app, "on_bif_scan"):
        app.on_bif_scan()
    else:
        raise RuntimeError("找不到 scan 入口")

    widget = getattr(app, "bif_result", None)
    if widget is None and panel is not None:
        widget = panel.bif_result

    # 反复驱动 _poll（它 drain 整个队列并把结果刷进结果框），
    # 直到结果文本不再是「正在扫描…」表头。不提前消费消息。
    header = widget.get("1.0", "end").strip()
    done = False
    for _ in range(600):  # 最多 60s
        try:
            app._poll()
        except Exception as exc:  # noqa: BLE001
            print("X _poll 异常:", type(exc).__name__, exc)
            return 1
        cur = widget.get("1.0", "end").strip()
        if cur != header:
            done = True
            break
        time.sleep(0.1)
    if not done:
        print("TIMEOUT: 60s 内未收到扫描结果")
        return 1

    text = widget.get("1.0", "end").strip()
    print("=== bif_result 文本 ===")
    print(text)
    print("=== 字节数 ===", len(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
