# -*- coding: utf-8 -*-
"""面板基类 —— 「阶段化解耦」的通用骨架

背景
----
`run_gui.py` 曾是一个 6000 行的单文件巨型类（App 有 160+ 个方法、
418 个共享状态字段, 跨前缀调用边占 68.6%）。硬拆成多个文件会产生
**跨模块循环依赖**, 复杂度反而上升。

所以走的是另一条路: **不拆文件, 只拆类边界**。每个面板搬进一个独立的
Panel 类, 状态与控件跟着面板走; 需要全局状态时显式走 `self.app.xxx`。
凡是 `self.app.` 开头的地方, 就是该面板与全局的接缝 —— 一眼可见, 可审计。

本模块提供:
  * :class:`Panel`           —— 骨架: 持有 app 引用、控件命名、线程约定
  * :func:`register_panel`   —— 把面板挂到宿主类并生成 msgq 分发代码
  * 命名规范: 面板内控件一律带 ``<panel>_`` 前缀(见 2026-10-19 教训)

线程约定(硬性)
--------------
Tk 控件**只能在主线程**碰。面板里凡是后台任务,一律:
  1. worker 里只经 ``self.app.msgq.put((tag, ...))`` 回主线程;
  2. 宿主 ``_poll`` 收到后转给面板的 ``on_result(...)``;
  3. ``on_result`` 里才允许改控件。
:func:`register_panel` 生成的代码就是这条链路。

命名规范(硬性)
--------------
控件/状态一律带面板前缀(``ocont_btn`` 而非 ``btn``)。
这不是洁癖: `run_gui.py` 曾因 ``on_cont_run`` 重名导致**分数阶延拓面板
被静默覆盖**(Python 后定义覆盖先定义, 编译期无警告)。
"""
from __future__ import annotations

import re

__all__ = ["Panel", "register_panel", "gen_msgq_branch", "gen_poll_branch"]


class Panel:
    """所有面板的骨架。

    子类约定
    --------
    - ``__init__(self, app, parent)``  第一行 ``super().__init__(app, parent)``
    - ``self.tag``    msgq 消息标签(建议 ``"<panel前缀>run"``)
    - ``build()``     建控件(在 ``__init__`` 末尾调用)
    - ``on_result(text, status, extra)``  收到 worker 结果, **主线程**
    - ``sync_enabled(...)``  宿主解析成功后的下拉刷新 / 按钮启用

    共享状态一律经 ``self.app.<name>``, 不要在面板里另存一份。
    """

    #: msgq 消息标签, 子类必须覆盖
    tag: str = ""

    #: 控件前缀, 子类必须覆盖(与 tag 对应)
    prefix: str = ""

    def __init__(self, app, parent=None):
        self.app = app
        self.parent = parent

    # -- 便捷转发: 让子类写 self.log(...) 而不是 self.app._log(...) -----
    def log(self, msg: str) -> None:
        self.app._log(msg)

    @property
    def worker(self):
        return self.app.worker

    @property
    def token(self):
        return self.app.token

    def put(self, payload) -> None:
        """worker -> 主线程的唯一通道"""
        self.app.msgq.put(payload)

    def claim_worker(self) -> bool:
        """抢占全局 worker 槽位; 已被占用返回 False"""
        w = self.app.worker
        if w is not None and w.is_alive():
            return False
        self.token = _new_token()
        return True

    # 子类必须实现。注意 build 的签名各面板可能不同
    # (有的挂到 Notebook 上、有的挂到 Frame 上), 故基类用 *args 放行。
    def build(self, *args, **kwargs):  # pragma: no cover - 抽象
        raise NotImplementedError

    def on_result(self, text, status, extra=None):  # pragma: no cover
        raise NotImplementedError


def _new_token():
    from dynanasys.engine import CancelToken
    return CancelToken()


# ======================================================================
# 代码生成: 把面板挂到宿主类
# ======================================================================
def register_panel(cls, panel_cls, panel_attr: str, tag: str,
                   parent_expr: str = "f") -> str:
    """生成"在宿主 _build_X_tab 末尾实例化面板"那一行。

    Parameters
    ----------
    cls            宿主类(App)
    panel_cls      面板类
    panel_attr     实例存到宿主哪个属性名(建议等于面板前缀)
    tag            msgq 标签, 用于自动生成 _poll 分支
    parent_expr    父容器表达式

    Returns
    -------
    可直接插进 ``_build_X_tab`` 末尾的一行代码
    """
    return f"        self.{panel_attr} = {panel_cls.__name__}(self, {parent_expr})"


def gen_msgq_branch(panel_attr: str, tag: str, status_expr=None) -> str:
    """生成 ``_poll`` 里的 msgq 分发分支。

    形如::

        elif kind == "ocontrun":
            _, _text, _status, _extra = msg
            self.ocont.on_result(_text, _status, _extra)
    """
    st = status_expr or '_status'
    return (
        f'                elif kind == "{tag}":\n'
        f'                    _, _text, {st}, _extra = msg\n'
        f'                    self.{panel_attr}.on_result(_text, {st}, _extra)'
    )


def gen_poll_branch(panel_attr: str, tag: str) -> str:
    """``gen_msgq_branch`` 的别名, 语义更清楚"""
    return gen_msgq_branch(panel_attr, tag)


def validate_prefix(src: str, prefix: str) -> list[str]:
    """静态检查: 面板源码里的控件是否都带 ``prefix`` 前缀。

    找出 ``self.<name>`` 形态里**既不是 app.xxx / 方法调用 / 已知非控件**
    又没带前缀的名字, 返回可疑清单。用于 CI 卡住"忘加前缀导致撞名"。
    """
    suspicious = []
    for m in re.finditer(r"\bself\.([A-Za-z_]\w*)", src):
        name = m.group(1)
        if name.startswith(prefix) or name.startswith("app"):
            continue
        # tkinter/基类常见成员, 不算控件
        if name in ("master", "textvariable", "command", "variable"):
            suspicious.append(name)
    return sorted(set(suspicious))