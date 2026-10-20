# -*- coding: utf-8 -*-
"""数值一致性比对：重构版 vs 正式版，同参数出图逐点比 maxdiff。

用法: python cmp_refac.py <正式版目录> <重构版目录> [维数选项...]

这是「零数值变更」唯一的硬凭据 —— 比任何测试都有说服力。
"""
from __future__ import annotations

import sys

import numpy as np
import matplotlib  # noqa: E402

matplotlib.use("Agg")


class V:
    """冒充 tk.BooleanVar 的最小对象（runner 只读 .get()）。"""

    def __init__(self, v):
        self._v = v

    def get(self):
        return self._v


def run(root, dim3=False):
    sys.path.insert(0, root)
    for m in [k for k in sys.modules if k.startswith("dynanasys")]:
        del sys.modules[m]
    from dynanasys.parser import ODESystem
    from dynanasys.runner import AnalysisConfig, run_all

    if dim3:
        # Gen3D Sprott-B（用户的论文模型）
        s = ODESystem(
            ["dx/dt = a*y*z",
             "dy/dt = b*(x-y) + c*x*z",
             "dz/dt = d*(1-x*y) + p*z"],
            ["x", "y", "z"],
            {"a": 2.8, "b": 1.75, "c": 3.0, "d": 1.4, "p": 0.7})
        ic, pcvar, pcval = [0.95, 0.95, 0.0], "z", 0.0
    else:
        # Van der Pol（所有版本都有）
        s = ODESystem(["dx/dt = y",
                       "dy/dt = mu*(1-x**2)*y - x"],
                      ["x", "y"], {"mu": 1.0})
        ic, pcvar, pcval = [2.0, 0.0], "y", 0.0

    cfg = AnalysisConfig()
    cfg.t_end = 300.0
    cfg.ic_list = [ic]   # 注意是「初值的列表」(支持多初值)
    cfg.do_time = V(True)
    cfg.do_phase2d = V(True)
    cfg.do_phase3d = V(dim3)
    cfg.do_poincare = V(True)
    cfg.do_bifurcation = V(False)
    cfg.do_lyapunov = V(False)
    cfg.pc_plane_var, cfg.pc_plane_val = pcvar, pcval
    cfg.pc_direction, cfg.pc_record_var = "up", "x"

    # ⚠️ dynsys11/12/13 的 runner 无条件给 simulate 传 token=,
    #   而 simulate 签名里没有该参数 -> TypeError(既存缺陷, 与重构无关)。
    #   故此处传 token=None 并给 simulate 打一个**只吞 token 的**兼容垫片,
    #   让比对能跑完 —— 垫片对两个版本完全相同, 不影响比对结论。
    import dynanasys.engine as _eng
    _orig_sim = _eng.simulate
    def _sim(*a, **kw):
        kw.pop("token", None)
        return _orig_sim(*a, **kw)
    _eng.simulate = _sim
    out = run_all(s, cfg)
    _eng.simulate = _orig_sim
    figs = out[0] if isinstance(out, tuple) else out
    res = []
    for t, f in figs:
        ax = f.axes[0]
        for ln in ax.lines:
            res.append((t, np.asarray(ln.get_ydata(), dtype=float)))
        for col in ax.collections:
            try:
                res.append((t,
                            np.asarray(col.get_offsets(), dtype=float).ravel()))
            except Exception:  # noqa: BLE001
                pass
    sys.path.remove(root)
    return res


def main():
    formal = sys.argv[1]
    refac = sys.argv[2]
    dim3 = len(sys.argv) > 3 and sys.argv[3] == "3d"
    model = "Gen3D Sprott-B" if dim3 else "Van der Pol"

    A = run(formal, dim3)
    B = run(refac, dim3)
    print(f"  模型 {model}: 正式版 {len(A)} 图元 / 重构版 {len(B)} 图元")

    ok = len(A) == len(B)
    if not ok:
        print("  图元数不一致")
    for (ta, xa), (tb, xb) in zip(A, B):
        n = min(len(xa), len(xb))
        d = (np.max(np.abs(xa[:n] - xb[:n]))
             if len(xa) == len(xb) else float("inf"))
        if d != 0.0:
            ok = False
        print(f"  {'OK' if d == 0.0 else 'X '} {ta[:26]:28} "
              f"n={n:6d} maxdiff={d:.3e}")
    print()
    print("  结论:", "逐点完全一致（零数值变更）" if ok else "存在差异，需排查")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
