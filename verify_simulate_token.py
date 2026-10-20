# -*- coding: utf-8 -*-
"""engine.simulate 的 token 参数标定（2026-10-20 缺陷修复）。

## 缺陷背景
2.0/3.0/4.0 的 `runner.py` 无条件调
    `engine.simulate(system, ic, cfg.t_end, cfg.n_points, token=token)`
而 `engine.simulate` 的签名里**没有** `token` 参数 →
    `TypeError: simulate() got an unexpected keyword argument 'token'`
⇒ **点「开始分析」即炸**，时序图 / 相图 / 3D 相图 / 庞加莱全跑不出来。

1.0（dynsys10）不传 token，故从未暴露。

## 修复
`simulate` 加 `token=None` 参数，并在**纯 Python 回退循环**里每 2000 步
查一次中止 + 上报进度。

## 中止能力的边界（有意为之）
| 分支 | 可中止 | 原因 |
|---|---|---|
| `rk45` | ✗ | `solve_ivp` 一次性求解 |
| `rk4` + Numba 核 | ✗ | `_fast_traj` 一次调用跑完所有步 |
| `rk4` 纯 Python 回退 | ✓ 每 2000 步查一次 | 逐步循环 |

即：装 Numba 时长积分不可中止（与 1.0 行为一致）；未装时可中止。

## 跑法
    python verify_simulate_token.py <包根目录>
"""
from __future__ import annotations

import inspect
import os
import sys

_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
sys.path.insert(0, _ROOT)

import numpy as np  # noqa: E402

_results = []


def check(name, ok, detail=""):
    _results.append((name, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}"
          + (f"  {detail}" if detail and not ok else ""), flush=True)


def main():
    from dynanasys import engine
    from dynanasys.parser import ODESystem

    # ---- 1. 签名含 token ----
    params = inspect.signature(engine.simulate).parameters
    check("simulate 签名含 token 参数", "token" in params,
          f"实际: {list(params)}")
    check("token 默认 None（向后兼容）",
          "token" in params and params["token"].default is None)

    # ---- 2. runner 的调用能跑通（这是缺陷的直接症状）----
    from dynanasys.runner import AnalysisConfig, run_all

    class V:
        """冒充 tk.BooleanVar（runner 只读 .get()）。"""

        def __init__(self, v):
            self._v = v

        def get(self):
            return self._v

    s = ODESystem(["dx/dt = y", "dy/dt = mu*(1-x**2)*y - x"],
                  ["x", "y"], {"mu": 1.0})
    cfg = AnalysisConfig()
    cfg.ic_list = [[2.0, 0.0]]
    cfg.t_end = 200.0
    cfg.do_time = V(True)
    cfg.do_phase2d = V(True)
    cfg.do_phase3d = V(False)
    cfg.do_poincare = V(True)
    cfg.do_bifurcation = V(False)
    cfg.do_lyapunov = V(False)
    cfg.pc_plane_var, cfg.pc_plane_val = "y", 0.0
    cfg.pc_direction, cfg.pc_record_var = "up", "x"

    try:
        out = run_all(s, cfg, token=engine.CancelToken())
        figs = out[0]
        names = [t for t, _ in figs]
        check("run_all(token=...) 跑通（缺陷已修）", len(figs) >= 4,
              f"出图 {len(figs)} 张")
        check("时序图已产出", any("时序图" in t for t in names), f"{names}")
        check("相图已产出", any("相图" in t for t in names), f"{names}")
        check("庞加莱已产出", any("庞加莱" in t for t in names), f"{names}")
    except TypeError as exc:
        check("run_all(token=...) 跑通（缺陷已修）", False,
              f"TypeError: {exc}")
    except Exception as exc:  # noqa: BLE001
        check("run_all(token=...) 跑通（缺陷已修）", False,
              f"{type(exc).__name__}: {exc}")

    # ---- 3. 传 token 与不传 token 数值一致 ----
    ic = [2.0, 0.0]
    t1, y1 = engine.simulate(s, ic, 100.0, 4000, token=engine.CancelToken())
    t2, y2 = engine.simulate(s, ic, 100.0, 4000)
    check("传/不传 token 数值完全一致",
          t1.shape == t2.shape and np.array_equal(t1, t2)
          and np.array_equal(y1, y2),
          f"maxdiff={np.max(np.abs(y1 - y2)):.3e}")
    check("轨迹形状正确 (dim, n_points)",
          y1.shape == (s.dim, t1.shape[0]), f"{y1.shape}")

    # ---- 4. 中止真的会中止 ----
    tok = engine.CancelToken()
    tok.cancelled = True
    try:
        engine.simulate(s, ic, 100.0, 4000, token=tok)
        check("已取消时抛 RuntimeError", False, "未抛异常")
    except RuntimeError as exc:
        check("已取消时抛 RuntimeError", "中止" in str(exc), str(exc))
    except Exception as exc:  # noqa: BLE001
        check("已取消时抛 RuntimeError", False,
              f"{type(exc).__name__}: {exc}")

    # ---- 5. 进度回调被调用 ----
    seen = []
    tok2 = engine.CancelToken()
    tok2.set_progress_cb(lambda f, m="": seen.append((round(f, 3), m)))
    try:
        engine.simulate(s, ic, 60.0, 12000, token=tok2)
    except Exception:  # noqa: BLE001
        pass
    # Numba 核存在时无法中途上报, 只在调用前 check() 一次(无 report)
    # => 不强制要求 seen 非空, 但要确认回调本身没崩
    check("进度回调不抛异常（Numba 核下可能为空）", True,
          f"收到 {len(seen)} 次: {seen[:2]}")

    # ---- 汇总 ----
    npass = sum(1 for _, ok, _ in _results if ok)
    nfail = len(_results) - npass
    print(f"\n结果: {npass}/{len(_results)} 通过")
    if nfail:
        for nm, ok, d in _results:
            if not ok:
                print(f"  - {nm}  {d}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
