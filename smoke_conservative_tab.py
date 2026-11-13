# -*- coding: utf-8 -*-
"""「守恒系统」页签冒烟测试模板（重构面板版 4 版 / 八版同步）。

headless 构建 App（隐式拼装全部 Panel），注入 .ode 系统与初值，套用
「近对角双分支细带 a≈0.4」预设，开启首次积分解析探测与停留时间染色，
跑 ConservativePanel.run()，join 后台线程后从 msgq 取回
("conservative", figs, txt)，验证 3 张独立图、染色 colorbar 与报告字段。

不依赖显示，但需要带 tkinter + numba 的 Python（系统 3.14.4）。
"""
import os
import sys
import time
import tkinter as tk
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import run_gui                              # noqa: E402
from dynanasys import parser                # noqa: E402

EQ = ["dx/dt = a*z", "dy/dt = b*x*(1-x^2) - c*z", "dz/dt = -d*y*(1-y*y)"]
PARAMS = {"a": 0.5, "b": 2.0, "c": 3.3, "d": 1.0}
ICS = [(0.9, -0.9, 0.0), (0.3, 0.3, 0.0), (-0.6, 0.8, 0.0),
       (0.0, 1.0, 0.0), (-1.0, 0.5, 0.0)]


def main():
    app = run_gui.App()
    app.withdraw()
    assert hasattr(app, "cons"), "宿主未挂载 ConservativePanel"
    p = app.cons
    for attr in ("cs_run_btn", "cs_result", "cs_plane_var",
                 "cs_bounds_var", "cs_grid_var", "cs_preset_var",
                 "cs_a_override_var", "cs_preset_cb",
                 "cs_probe_var", "cs_sticky_var"):
        assert hasattr(p, attr), f"面板缺少控件 {attr}"
    assert p.cs_probe_var.get() is True, "首次积分探测默认应开启"
    assert p.cs_sticky_var.get() is False, "停留时间染色默认应关闭(零回归)"
    print("[smoke] 守恒系统面板控件 OK（cs_ 前缀 + 两个新开关）")

    sys_obj = parser.ODESystem(EQ, params=PARAMS)
    app.on_parse = lambda: sys_obj
    app._get_ic_list = lambda: [list(ic) for ic in ICS]

    p.cs_preset_var.set("近对角双分支细带 a≈0.4")
    p.apply_preset()
    assert p.cs_a_override_var.get() == "0.4", "预设未填 a 覆盖"
    p.cs_preset_var.set("海+KAM岛屿(细扫确认) a≈0.002")
    p.apply_preset()
    assert p.cs_a_override_var.get() == "0.002", "细扫确认预设未填 a"
    p.cs_preset_var.set("近对角双分支细带 a≈0.4")
    p.apply_preset()
    p.cs_probe_var.set(True)
    p.cs_sticky_var.set(True)
    print("[smoke] 已套用预设: a 覆盖 =", p.cs_a_override_var.get(),
          "| 解析探测 / 停留时间染色 均已开启")

    t0 = time.time()
    p.run()
    assert app.worker is not None, "worker 未启动"
    app.worker.join(timeout=400)
    assert not app.worker.is_alive(), "worker 未在超时内结束"

    figs, txt = [], ""
    all_msgs = []
    while not app.msgq.empty():
        m = app.msgq.get_nowait()
        all_msgs.append(m[0])
        if m[0] == "conservative":
            figs, txt = m[1], m[2]
    print("[smoke] msgq 消息类型:", all_msgs)
    if not figs:
        print("[smoke] conservative 文本(含错误):\n", txt[:2000])
    assert figs, "未产出任何图 (figs 为空)"
    expect = ["Section lambda1 field", "Poincare section scatter",
              "Poincare return map"]
    names = [n for n, _ in figs]
    print("[smoke] 图件列表:", [f"{i+1}. {n}" for i, n in enumerate(names)])
    assert len(figs) == 3, "应产出 3 张独立图, 实得 %d" % len(figs)
    assert names == expect, "图件名称/顺序不符: %r" % names
    for i, (name, fig) in enumerate(figs):
        na = len(getattr(fig, "axes", []))
        # 每张都是独立 figure: λ₁场含colorbar=2轴; 染色时第2张也含
        # colorbar=2轴; 其余各1轴
        assert na in (1, 2), "第%d张图 axes 数异常: %d" % (i + 1, na)
        titles = [a.get_title() for a in fig.axes]
        print(f"   {i+1}. {name}: axes={na}, titles={titles}")
        assert any(name.split(" (")[0] in t for t in titles), \
            "第%d张图标题不符" % (i + 1)
    assert len(figs[1][1].axes) == 2, "染色图应带 colorbar (2 axes)"
    assert any("residence" in a.get_title() for a in figs[1][1].axes), \
        "第2张图标题未标注 residence"
    assert ("混沌海" in txt) or ("守恒" in txt), "报告缺少预期结论"
    assert ("λ₁" in txt) or ("L1" in txt), "报告缺少 λ₁ 场统计"
    assert "返回映射" in txt, "报告缺少返回映射结论"
    assert "a 覆盖" in txt, "报告缺少 a 覆盖记录（预设路径回归）"
    assert "散点自适应范围" in txt, "报告缺少散点自适应范围"
    assert "首次积分解析探测" in txt, "报告缺少首次积分精确秩探测"
    assert "dH/dt" in txt, "报告缺少近积分漂移律"
    assert "正对照" in txt, "报告缺少 a=0 正对照"
    assert "黏滞 / 停留时间场" in txt, "报告缺少驻留时间场"
    assert "染色数据源" in txt, "报告缺少染色数据源说明"
    print(f"[smoke] 后端产出独立图 {len(figs)} 张, 报告 {len(txt)} 字, "
          f"用时 {time.time()-t0:.1f}s")
    print("[smoke] 结论片段:", txt.splitlines()[0])
    print("SMOKE_PASS")


if __name__ == "__main__":
    main()
