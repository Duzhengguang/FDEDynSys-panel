# -*- coding: utf-8 -*-
"""静态检查: run_gui.py 命名空间冲突

检测两类事故
------------
① **同名方法重复定义**(致命)
   Python 类体内后定义的 def 覆盖先定义的, **无任何警告**。
   实例: 整数阶延拓面板曾起名 on_cont_run, 与2.0+ 分数阶 fdecont
   面板的 on_cont_run 撞车 → 后者被静默覆盖, 面板实际失效,
   编译/import/GUI 冒烟全部通过, 只有跑 verify_cont_gui 才暴露。

② **面板专属控件被多个方法赋值**(高危)
   形如 self.<前缀>_btn / _result / _var 由两个不同面板的方法写入,
   说明命名空间被复用。共享全局状态(self.worker / self.token /
   self.figs 等)是有意设计, **不报警** —— 靠"专属前缀"规则区分。

用法
----
python verify_no_name_collision.py [包根目录]   # 默认 1.0
python verify_no_name_collision.py --all         # 扫四版
"""
from __future__ import annotations

import ast
import re
import os
import pathlib
import sys
from collections import Counter, defaultdict

_ROOT_ARG = None
_ALL = "--all" in sys.argv
for a in sys.argv[1:]:
    if not a.startswith("-"):
        _ROOT_ARG = a

VERSIONS = [
    ("1.0", "D:/DZG/dynanasys1.0/dynsys10"),
    ("2.0", "D:/DZG/dynanasys2.0/dynsys11"),
    ("3.0", "D:/DZG/dynanasys3.0/dynsys12"),
    ("4.0", "D:/DZG/dynanasys4.0/dynsys13"),
]

# 有意共享的全局状态(不报警)。这些是设计上的单例:
#   worker/token  后台任务句柄(全局只允许一个任务)
#   figs/saved_paths/last_data/system  共享结果与当前系统
#   _grid_row 行号计数器; prog* 进度条; msgq 主线程队列
SHARED_OK = {
    "system", "figs", "fig_list", "saved_paths", "last_data",
    "worker", "token", "msgq", "prog", "prog_lbl", "state_lbl",
    "_grid_row", "pending", "running", "py_code", "py_out",
    "style", "params_snapshot", "_log_lines",
}

results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""),
          flush=True)


def analyse(path: pathlib.Path) -> dict:
    """返回 {dup_methods, risky_attrs, n_methods}"""
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)

    dup_methods = {}
    risky_attrs = {}
    n_methods = 0

    for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
        funcs = [f for f in cls.body if isinstance(f, ast.FunctionDef)]
        n_methods += len(funcs)

        # ① 同名方法重复定义
        for name, cnt in Counter(f.name for f in funcs).items():
            if cnt > 1:
                lines = [f.lineno for f in funcs if f.name == name]
                dup_methods[f"{cls.name}.{name}"] = lines

        # ② 属性被多个方法赋值(排除共享全局状态)
        writers = defaultdict(set)
        for f in funcs:
            for sub in ast.walk(f):
                if isinstance(sub, ast.Assign):
                    for t in sub.targets:
                        if (isinstance(t, ast.Attribute)
                                and isinstance(t.value, ast.Name)
                                and t.value.id == "self"):
                            writers[t.attr].add(f.name)
                elif isinstance(sub, ast.AnnAssign):
                    t = sub.target
                    if (isinstance(t, ast.Attribute)
                            and isinstance(t.value, ast.Name)
                            and t.value.id == "self"):
                        writers[t.attr].add(f.name)

        for attr, ws in writers.items():
            if len(ws) < 2 or attr in SHARED_OK:
                continue
            is_widget = any(attr.endswith(s) for s in
                            ("_btn", "_result", "_var", "_lbl", "_entry",
                             "_cb", "_text", "_frame", "_list"))
            if not is_widget:
                continue
            # 只看**运行入口**(on_* / _run_*)之间的冲突 —— 那才是控件被复用。
            # 构建器(_build_*_tab)写控件 + 入口(on_*)填内容是正常配对, 不算冲突。
            entries = {w for w in ws
                       if w.startswith("on_") or w.startswith("_run_")}
            if len(entries) < 2:
                continue
            # 入口前缀须不同(不同面板), 且都不是全局通用入口
            prefixes = {w.split("_")[1] if w.startswith("on_") else w
                        for w in entries}
            if len(prefixes) > 1:
                risky_attrs[attr] = sorted(entries)

    # ③ 调用了类内不存在的方法(py_compile 查不出, 真跑 GUI 才炸)
    defined = set()
    for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
        for f in cls.body:
            if isinstance(f, ast.FunctionDef):
                defined.add(f.name)
    # 继承自 tk.Tk / tkinter.Misc 的标准方法(不能算缺失)
    TK_MEMBERS = {
        # 窗口管理
        'title', 'geometry', 'minsize', 'maxsize', 'resizable', 'wm_title',
        'wm_geometry', 'wm_minsize', 'wm_maxsize', 'wm_resizable',
        'wm_iconify', 'wm_deiconify', 'wm_state', 'wm_transient',
        'wm_protocol', 'wm_attributes', 'wm_overrideredirect', 'wm_withdraw',
        # 几何管理
        'pack', 'pack_configure', 'pack_forget', 'pack_info', 'pack_propagate',
        'pack_slaves',
        'grid', 'grid_configure', 'grid_forget', 'grid_info', 'grid_remove',
        'grid_size', 'grid_slaves', 'grid_propagate', 'grid_bbox',
        'grid_columnconfigure', 'grid_rowconfigure',
        'place', 'place_configure', 'place_forget', 'place_info',
        'place_slaves',
        'columnconfigure', 'rowconfigure',
        # 事件与绑定
        'bind', 'bind_all', 'bind_class', 'unbind', 'unbind_all',
        'bindtags', 'event_add', 'event_delete', 'event_generate',
        'event_info', 'after', 'after_idle', 'after_cancel',
        # 剪贴板
        'clipboard_clear', 'clipboard_get', 'clipboard_append',
        'clipboard_get', 'selection_get', 'selection_clear', 'selection_own',
        # 焦点
        'focus', 'focus_set', 'focus_force', 'focus_get', 'focus_displayof',
        'tk_focusNext', 'tk_focusPrev',
        # 窗口查询
        'winfo_children', 'winfo_exists', 'winfo_geometry', 'winfo_height',
        'winfo_ismapped', 'winfo_manager', 'winfo_name', 'winfo_parent',
        'winfo_pointerx', 'winfo_pointerxy', 'winfo_rootx', 'winfo_rooty',
        'winfo_screenheight', 'winfo_screenwidth', 'winfo_toplevel',
        'winfo_viewable', 'winfo_visual', 'winfo_vrootheight',
        'winfo_vrootwidth', 'winfo_vrootx', 'winfo_vrooty', 'winfo_width',
        'winfo_x', 'winfo_y',
        # 配置与变量
        'config', 'configure', 'cget', 'keys', 'nametowidget',
        'option_add', 'option_get', 'setvar', 'getvar',
        'create_command', 'deletecommand', 'register',
        # 杂项
        'bell', 'break', 'destroy', 'grab_set', 'grab_release', 'grab_current',
        'image_types', 'image_names', 'mainloop', 'quit', 'protocol',
        'lift', 'lower', 'tk_menuBar', 'update', 'update_idletasks',
        'wait_variable', 'wait_window', 'wait_visibility',
        'tk_focusNext', 'tk_focusPrev', 'tk_getBoolean', 'tk_splitList',
        'selection_anchor_set', 'selection_handle_set',
        # 自定义在别处的实例属性(非方法) —— run_gui 里用作回调
        'quit_app',
    }
    missing = find_missing_calls(tree, defined | TK_MEMBERS)
    # ④ 未导入但已使用的顶层名(运行时才炸)
    mi = find_missing_imports(path)
    return {"dup": dup_methods, "risky": risky_attrs, "n": n_methods,
            "missing": missing, "missing_imports": mi}
    return {"dup": dup_methods, "risky": risky_attrs, "n": n_methods,
            "missing": missing}


def find_missing_imports(path):
    """扫描**模块级作用域**里"未定义即使用"的全局名。

    py_compile 与「失效方法调用」都查不到这类错误 ——
    NameError 只在**运行时执行到该行**时才炸(2026-10-20 实测踩过:
    gui_pyconsole / gui_bifurcation 都漏了 import threading,
    切到那两个页签就崩, 而编译/import/静态检查全绿)。

    ⚠️ **必须是作用域感知**的: 只看模块级 import/赋值,
       不能把函数内的局部名(局部 import、局部赋值、参数)误报为缺失。
       实现方式: 先收集所有作用域里绑定过的名字当白名单,
       再找"Load 但任何作用域都没绑定过"的 —— 宁可漏报也不误报。
    """
    import ast as _ast
    import builtins as _bi
    src = pathlib.Path(path).read_text(encoding="utf-8")
    tree = _ast.parse(src)

    bound = set(dir(_bi))

    def collect(node):
        """收集该子树内**所有**绑定名(不区分作用域, 宁可宽松)。"""
        for n in _ast.walk(node):
            if isinstance(n, _ast.Import):
                for a in n.names:
                    bound.add((a.asname or a.name).split(".")[0])
            elif isinstance(n, _ast.ImportFrom):
                for a in n.names:
                    bound.add(a.asname or a.name)
            elif isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef,
                               _ast.ClassDef)):
                bound.add(n.name)
                args = getattr(n, "args", None)
                if args is not None:
                    for a in (list(args.args) + list(args.posonlyargs)
                              + list(args.kwonlyargs)
                              + ([args.vararg] if args.vararg else [])
                              + ([args.kwarg] if args.kwarg else [])):
                        bound.add(a.arg)
            elif isinstance(n, _ast.Lambda):
                a = n.args
                for x in (list(a.args) + list(a.posonlyargs)
                          + list(a.kwonlyargs)
                          + ([a.vararg] if a.vararg else [])
                          + ([a.kwarg] if a.kwarg else [])):
                    bound.add(x.arg)
            elif isinstance(n, _ast.Name) and isinstance(n.ctx,
                                                       (_ast.Store, _ast.Del)):
                bound.add(n.id)
            elif isinstance(n, (ast_alias := _ast.Global, _ast.Nonlocal)):
                for nm in n.names:
                    bound.add(nm)
            elif isinstance(n, _ast.ExceptHandler) and n.name:
                bound.add(n.name)
            elif isinstance(n, _ast.arg):
                bound.add(n.arg)

    for node in _ast.walk(tree):
        collect(node)
    bound |= {"__name__", "__file__", "__doc__", "self", "cls"}

    miss = {}
    for node in _ast.walk(tree):
        if isinstance(node, _ast.Name) and isinstance(node.ctx, _ast.Load):
            if node.id not in bound:
                miss.setdefault(node.id, []).append(node.lineno)
    return miss


def find_missing_calls(tree, defined: set) -> dict:
    """检测 self.<name>(...) 调用了类内不存在的方法。

    这类错误 **py_compile 查不出**(属性是字符串反射调用),
    只有真跑 GUI 才会暴露成 AttributeError → 启动闪退。
    真实事故: ocont 面板重命名时改了 def 却漏改调用处。
    """
    missing = defaultdict(list)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "self"):
            name = node.func.attr
            if name not in defined and not name.startswith("__"):
                missing[name].append(node.lineno)
    return dict(missing)


targets = ([(tag, pathlib.Path(root)) for tag, root in VERSIONS] if _ALL
           else [(_ROOT_ARG or VERSIONS[0][0],
                 pathlib.Path(_ROOT_ARG or VERSIONS[0][1]))])

for tag, root in targets:
    gui = root / "run_gui.py"
    print(f"\n=== verify_no_name_collision · {tag} · {gui} ===", flush=True)
    if not gui.exists():
        check("run_gui.py 存在", False, str(gui))
        continue

    try:
        info = analyse(gui)
    except SyntaxError as exc:
        check("run_gui.py 语法正确", False, f"{exc}")
        continue

    check("run_gui.py 语法正确", True, f"{info['n']} 个方法")

    # ① 重复方法定义 —— 零容忍
    if info["dup"]:
        check("无同名方法重复定义", False,
              f"{len(info['dup'])} 处: {list(info['dup'])[:3]}")
        for k, lines in list(info["dup"].items())[:5]:
            print(f"        - {k}  定义于 L{lines}", flush=True)
    else:
        check("无同名方法重复定义", True, "")

    # ② 调用了不存在的方法(启动即闪退, py_compile 查不出)
    if info.get("missing"):
        check("无失效的 self.方法调用", False,
              f"{len(info['missing'])} 处: {list(info['missing'])[:3]}")
        for k, lines in list(info["missing"].items())[:8]:
            print(f"        - self.{k}()  L{lines[:3]}", flush=True)
    else:
        check("无失效的 self.方法调用", True, "")

    # ②b 面板里不该直接用 msgq / worker（应走基类的 self.put / self.app.worker）
    #     2026-10-20 dynsys60 实测: 面板里写 self.msgq.put(...) ->
    #     AttributeError: 'PyConsolePanel' object has no attribute 'msgq';
    #     写 self.worker = Thread(...) -> property 'worker' has no setter。
    #     这类错**只有真走到那条路径**才炸, py_compile 与前三类检测都查不出。
    _bad_msgq = []
    _pkg0 = root / "dynanasys"
    if _pkg0.is_dir():
        for _f in sorted(_pkg0.glob("gui_*.py")):
            _txt = _f.read_text(encoding="utf-8")
            for _i, _ln in enumerate(_txt.split("\n"), 1):
                _st = _ln.strip()
                if _st.startswith("#"):
                    continue
                if re.search(r"\bself\.msgq\b", _ln):
                    _bad_msgq.append(f"{_f.name}:{_i} self.msgq")
                if re.search(r"(?<!app\.)\bself\.worker\s*=", _ln):
                    _bad_msgq.append(f"{_f.name}:{_i} self.worker=")
    if _bad_msgq:
        check("面板不直用 msgq/worker", False,
              f"{len(_bad_msgq)} 处: {_bad_msgq[:3]}")
        for _x in _bad_msgq[:8]:
            print(f"        - {_x}", flush=True)
    else:
        check("面板不直用 msgq/worker", True, "用基类 self.put / self.app.worker")

    # ③ 未导入即使用的名字 —— **必须扫全部面板模块**, 不只 run_gui.py。
    #    2026-10-20 实测: gui_pyconsole / gui_bifurcation 都漏了
    #    `import threading`, 切到那两个页签就 NameError 崩掉,
    #    而 py_compile / import / 本检查前三类**全绿**。
    _mi_all = dict(info.get("missing_imports") or {})
    _panel_mis = []
    _pkg = root / "dynanasys"
    if _pkg.is_dir():
        for _f in sorted(_pkg.glob("gui_*.py")):
            try:
                _m = find_missing_imports(_f)
            except SyntaxError as _exc:
                check(f"{_f.name} 语法正确", False, str(_exc))
                continue
            if _m:
                _panel_mis.append((_f.name, _m))
                for _k, _ls in _m.items():
                    _mi_all.setdefault(_k, []).append(
                        f"{_f.name}:{_ls[:2]}")
    if _mi_all or _panel_mis:
        check("无未导入即使用的名字", False,
              f"{len(_mi_all)} 个名字, 涉及 {len(_panel_mis)} 个面板模块")
        for _fn, _m in _panel_mis[:8]:
            print(f"        - {_fn}: {sorted(_m)[:4]}", flush=True)
        for _k in sorted(set(_mi_all) - {k for _, m in _panel_mis
                                         for k in m})[:5]:
            print(f"        - run_gui.py: {_k}  L{_mi_all[_k][:2]}", flush=True)
    else:
        _np = len(list((root / "dynanasys").glob("gui_*.py")))
        check("无未导入即使用的名字", True, f"已扫 run_gui.py + {_np} 个面板模块")

    # ④ 控件跨面板写入
    if info["risky"]:
        check("无控件被跨面板写入", False,
              f"{len(info['risky'])} 处: {list(info['risky'])[:3]}")
        for k, ws in list(info["risky"].items())[:5]:
            print(f"        - self.{k} <- {ws}", flush=True)
    else:
        check("无控件被跨面板写入", True, "")

# ---------------------------------------------------------------- 汇总
n_ok = sum(1 for _n, ok in results if ok)
n_all = len(results)
print(f"\n结果: {n_ok}/{n_all} 通过", flush=True)
if n_ok == n_all:
    print("ALL PASS", flush=True)
    sys.exit(0)
print("FAIL", flush=True)
sys.exit(1)
