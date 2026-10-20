# -*- coding: utf-8 -*-
"""静态检查: 四版引擎文件的跨版一致性

为什么需要
----------
四版引擎靠两条规则维持同步:
  * **整文件复制** 的模块 (homoclinic / complexity / cont ...)必须字节一致;
  * **逐处 Edit** 的模块 (run_gui / runner / plotting ...)按版本分层, 允许差异。

但这规则全靠**人工记忆**。以前我每次靠手动 `md5sum` 核对, 迟早会漏。
本脚本把规则固化成可执行检查。

判定规则
--------
对每个引擎模块声明 `expect`(期望的存在模式):

  "all"      四版都存在且 md5 相同   —— 整文件复制的模块
  "234"      仅 2/3/4 存在且三者一致  —— 分数阶模块
  "34"       仅 3/4 存在且两者一致    —— 随机模块
  "4"        仅 4 存在
  分层模式    允许指定分组, 组内一致    —— 如 parser "123"/"234"
             分组写法 "1|23" 表示 1.0 一组、2.0+3.0+4.0 一组
  "free"     不校验内容 (仅校验存在性) —— __init__.py 含版本号

用法
----
python verify_cross_version.py            # 扫四版
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

# 两组目录: 正式版 与 重构版(2026-10-20 起)。
# 引擎未改动 => 同一张 EXPECT 表对两组都适用;
# run_gui.py 已面板化 => 与正式版必然不同, 故**分组独立**, 绝不混检。
# 用 `--refac` 切换组(默认正式版, 保持既有行为不变)。
# ⚠️ 两组的标签**保持一致**("1.0".."4.0"), 只是指向不同目录 ——
#    这样 parse_groups / TAGS.index 的逻辑一行都不用改。
_GROUPS = {
    "formal": [
        ("1.0", "D:/DZG/dynanasys1.0/dynsys10"),
        ("2.0", "D:/DZG/dynanasys2.0/dynsys11"),
        ("3.0", "D:/DZG/dynanasys3.0/dynsys12"),
        ("4.0", "D:/DZG/dynanasys4.0/dynsys13"),
    ],
    "refac": [
        ("1.0", "D:/DZG/dynanasys1.0重构/dynsys50"),
        ("2.0", "D:/DZG/dynanasys2.0重构/dynsys60"),
        ("3.0", "D:/DZG/dynanasys3.0重构/dynsys70"),
        ("4.0", "D:/DZG/dynanasys4.0重构/dynsys80"),
    ],
}
_GROUP = "refac" if "--refac" in sys.argv else "formal"
VERSIONS = _GROUPS[_GROUP]
TAGS = [t for t, _ in VERSIONS]

# 期望规则(基于 2026-10-19 实测的 md5 分布 + 设计意图)
#   "all"      四版均存在且字节一致
#   "234"/"34"/"4"  仅指定版本存在, 组内字节一致
#   "1|23"     分组, 组内字节一致(不同组允许不同)
#   "free"     只校验存在性, 不校验内容
EXPECT = {
    # ---- 整文件复制, 四版必须一致 ----
    "_accel.py":      "all",
    "bifpoint.py":    "all",
    "bifmark.py":     "all",   # 分岔点标注(v1.15.0)
    "bifscan.py":     "all",
    "codim2.py":      "all",
    "complexity.py":  "all",
    "cont.py":        "all",     # 整数阶延拓(v1.15.0 新增)
    "engine.py":      "all",
    "extra.py":       "all",
    "floquet.py":     "all",
    "homoclinic.py":   "all",
    "normalform.py":  "all",
    "pyconsole.py":   "all",
    # ---- 按版本分层 ----
    "parser.py":      "1.0|2.0 3.0 4.0",  # 1.0 独立(整数阶基线); 2/3/4 共用
    "models.py":      "1.0|2.0|3.0 4.0",  # 预设随引擎可用性递增: 33/34/40/40
    "plotting.py":    "1.0|2.0|3.0 4.0",  # 逐版适配 sde/dde 绘图
    "runner.py":      "1.0|2.0|3.0 4.0",  # 逐版适配任务编排
    # ---- 仅特定版本存在 ----
    "fractional.py":  "234",
    "fengine.py":     "234",
    "fdecont.py":     "234",
    "sde.py":         "34",
    "sbifur.py":      "34",
    "dde.py":         "4",
    "pdelite.py":     "4",
    # ---- 存在性即可 ----
    "__init__.py":    "free",
}

results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""),
          flush=True)


def md5(p: pathlib.Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def parse_groups(spec: str) -> list[list[str]]:
    """把 "all" / "234" / "1.0|2.0 3.0 4.0" 解析成 [[版本tag...], ...]

    - "all"      -> 全部四版一组
    - "234"      -> 紧凑写法, 展开成 ["2.0","3.0","4.0"]
    - "a|b c"    -> 竖线分组, 组内空格分隔版本号
    """
    if spec == "all":
        return [list(TAGS)]
    if "|" in spec:
        # 竖线分组, 组内空格分隔显式版本号 ("1.0|2.0 3.0 4.0")
        return [g.split() for g in spec.split("|")]
    # 紧凑写法 "234" -> ["2.0", "3.0", "4.0"]
    return [[".".join([ch, "0"]) for ch in spec]]


print("=== verify_cross_version · 四版引擎一致性 ===", flush=True)

# ---------------------------------------------------------------- 存在性
for mod in EXPECT:
    row = []
    for _t, root in VERSIONS:
        p = pathlib.Path(root) / "dynanasys" / mod
        row.append(p)
    spec = EXPECT[mod]
    groups = parse_groups(spec)

    if spec == "free":
        missing = [TAGS[i] for i, p in enumerate(row) if not p.exists()]
        check(f"{mod:16} 存在性", not missing, f"缺失于 {missing}" if missing else "")
        continue

    # 各组内部必须齐全
    bad = []
    for g in groups:
        absent = [t for t in g if not row[TAGS.index(t)].exists()]
        present = [t for t in g if row[TAGS.index(t)].exists()]
        if absent:
            bad.append(f"{'/'.join(g)}缺 {'/'.join(absent)}")
        elif len({md5(row[TAGS.index(t)]) for t in present}) > 1:
            hs = [md5(row[TAGS.index(t)])[:6] for t in present]
            bad.append(f"{'/'.join(g)} 内容不一致 {hs}")
    # 组外不应出现
    in_group = {t for g in groups for t in g}
    extra = [TAGS[i] for i in range(len(TAGS)) if TAGS[i] not in in_group]
    for t in extra:
        if row[TAGS.index(t)].exists():
            bad.append(f"{t} 不应存在此模块")

    check(f"{mod:16} {spec:6} 一致性", not bad, "; ".join(bad[:2]) if bad else "")

# ---------------------------------------------------------------- 汇总
n_ok = sum(1 for _n, ok in results if ok)
n_all = len(results)
print(f"\n结果: {n_ok}/{n_all} 通过", flush=True)
if n_ok == n_all:
    print("ALL PASS", flush=True)
    sys.exit(0)
print("FAIL", flush=True)
sys.exit(1)
