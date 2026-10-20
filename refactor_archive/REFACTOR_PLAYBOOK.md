# DynAnaSys GUI 面板拆分手册

> 写给**下一个要拆面板的人**（或下一个会话的我自己）。
> 素材来源：`dynsys50` 分支 `refactor/ocont-panel` 上 10 个面板的实战，
> 累计踩坑 **20 个**，全部有据可查。
> 配套行为锁定测试：`verify_{ocont,homo,ext,pyconsole,analysis,codim,style,complexity,system,bifurcation}_panel.py`

---

## 0. 为什么按「面板」拆，而不是按「文件」拆

先看一组实测数据（`dynsys10` 原始状态）：

| 指标 | 数值 | 含义 |
|---|---|---|
| `run_gui.py` 行数 | 6000 | 单文件巨型类 |
| App 方法数 | 161 | — |
| App 属性数 | 434（含 418 个共享状态） | 全在一个命名空间 |
| **跨前缀方法调用边** | **238 条，占 68.6%** | 逻辑耦合，不是文件组织问题 |
| 面板私有属性 | 130 | ← **这才是能安全搬走的部分** |
| 跨面板/与 CORE 共享 | 109 | 必须留在 App，走 `self.app.` |
| 叶子方法（无依赖） | **1 个** | 几乎没有能独立搬的单元 |

**结论**：耦合根源是 `self.<共享状态>` 的普遍使用，**拆文件一个都不会少** ——
只是从「同文件内调用」变成「跨模块 import」，还多一层 import 环风险。
所以先做 **类隔离**（Panel 基类），最后才考虑文件拆分。

---

## 1. 标准流程（五步，不可跳）

```
① 先写行为锁定测试，跑绿  ← 必须在动代码之前
② AST 分析依赖边界
③ 搬迁（代码逐行原样搬）
④ 复跑同一测试，必须仍全绿
⑤ 跑全套回归 + 静态检查 → 提交
```

**① 为什么必须先写**：只有「重构前后各跑一次、两次都绿」才叫**行为未变**。
先写测试还能顺手校准出你**以为**的语义与**实际**语义的差异（见 §5.1）。

---

## 2. 架构约定

```python
class Panel:                      # dynanasys/gui_panel.py, 159 行
    tag = "xxx"                   # msgq 消息 tag
    prefix = "xxx_"               # 控件名前缀（命名铁律）
    def __init__(self, app, parent):
        self.app = app            # 唯一持有的引用
    # 便捷转发（替代散乱的 self.app.xxx）
    def log(self, msg): ...       # → self.app._log
    def put(self, msg): ...       # → self.app.msgq.put
    @property token / worker
```

规则：
1. **Panel 只持有一个 `app` 引用**。共享状态一律 `self.app.xxx`，
   于是**所有跨面板依赖一眼可见、可审计**。
2. **凡是 `self.app.` 开头处就是接缝。** 迁移脚本只改这一类。
3. **App 侧不写转发层**（`@property` / `__getattr__` 代理）。
   中途试过，加了又删 —— 直接 `self.xxx_panel.method()` 更干净。
4. **控件沿用原名不改**（`do_*` / `bf_*` / `pc_*`）。
   它们是既有对外契约（`_collect_config`、`.dses` 会话文件都读它们），
   改名会波及一片。

---

## 3. ⚠️ 十个坑（每个都实际翻过车）

### 坑 1：`tk.Tk` **不能用 `@property` 转发**（最隐蔽）

```python
# ❌ 11 个控件全部失效
@property
def ocont_param(self):
    return self.ocont.ocont_param
```

**症状**：`AttributeError: '_tkinter.tkapp' object has no attribute 'ocont_param'`

**原因**：`tk.Tk` 自己实现了 `__getattr__`。实例属性找不到时它被调用，
而它在 **tkinter 层**直接抛 `AttributeError`，**抢在 `@property` 的
数据描述符协议之前** —— 所以 property 永远不会被执行。编译、import、
GUI 冒烟**全都通过**，只有真访问才炸。

**正解**：不要转发层。若必须转发，用 `__getattr__` + frozenset 白名单：
```python
def __getattr__(self, name):
    if name in _ALLOWED:
        panel = self.__dict__.get("panel_name")
        return None if panel is None else getattr(panel, name, None)
    raise AttributeError(...)
```
**更好的正解**：干脆不转发，App 侧直接写 `self.ocont.ocont_param`。
（本项目最终走了这条。）

---

### 坑 2：菜单项必须 lambda 延迟绑定

```python
# ❌ 建菜单那一刻就 AttributeError
command=self.pyc.py_file_new
```
**原因**：`_build_menubar()` 在 `_build_layout()` **之前**执行，
那时 `self.pyc` 面板实例还没创建。而 `command=` 存的是**绑定方法对象**
—— 求值即取属性，不是延迟调用。

**正解**：
```python
command=lambda _m="py_file_new": self.pyc.py_file_new()
```
**判定规则**：凡是**面板实例化晚于菜单构建**的场景，都要这么处理。

---

### 坑 3：AST 的 `f.lineno` 指向 **def 行**，装饰器在**上面**

```python
s = f.lineno - 1                      # ← 默认起点是 def 行
while s-1 >= 0 and pre[s-1].lstrip().startswith("@"):
    s -= 1                            # ← 必须先把装饰器并进来
```
**症状**：删方法后留下孤立 `@staticmethod`，后面跟注释块再跟
`MENU_FONT = ...` 就是**语法错误**，报错位置离真正原因很远。

---

### 坑 4：切片 `lines[f.lineno:]` 会**丢掉 def 行**

```python
b = lines[f.lineno:f.end_lineno]        # ❌ 丢了 def 行
b = lines[f.lineno - 1:f.end_lineno]    # ✅ 含 def 行
```
**症状**：面板文件里只剩 `__init__`，后面跟一堆孤立代码（方法体在、函数头没了）。

---

### 坑 5：搬迁三步的**顺序陷阱**（连翻 3 次）

| 顺序 | 症状 | 根因 |
|---|---|---|
| 先替换调用点 | `self.ocont = OcontPanel(...)` 被插到委托层**后面**成悬空代码 | 调用点与委托层**共用锚点文本** |
| 先做 AST 删除 | 调用行被连带清掉（它紧贴被删方法的注释块） | 注释并入范围过大 |
| 委托层插在调用点**前** | 实例化行落进方法体，`self.ocont` 永远 `None` | 插入点在调用点之前 |

**正解顺序**：**替换调用点 → AST 删除方法 → 插委托层**，三步**都按行号定位**。

---

### 坑 6：`_grid_row` 用 `setattr` **动态建控件**，AST 看不到

```python
def _grid_row(self, f, row, label, key, values, default, **kw):
    var = tk.StringVar(master=self, value=default)
    setattr(self, key + "_var", var)      # ← 静态分析完全不可见
    ...
```
**症状**：我据此判定「7 个样式变量功能缺失、四版都有问题」并向你汇报 ——
**那个结论是错的**。实际运行时 `pc_marker_var` 等全部存在且可改。

**铁律 · 判定「变量/控件是否存在」必须运行时核实三件事**：
```python
v in app.__dict__      # 真的建了吗
obj.set(x)             # 改得动吗
consumer().field       # 用得上吗
```
**永远不要**用「静态搜不到赋值」就下「功能缺失」的结论。
`setattr` / `__getattr__` / 反射代理都会让静态分析失真。

**顺带**：`App._grid_row` 被 **4 个页面共用 50 处**，**绝对不能搬走** ——
搬走会让复杂度/分岔/基础三页的控件**全部消失**。面板经 `self.app._grid_row` 调用，
于是 `_grid_row` 生成的控件**仍留在 App 上**，面板经 `self.app.<key>_var` 访问。

**提取这些 key 必须用 AST**（正则 `_grid_row\([^)]*"cx_..."\)` 跨不过多行调用，
我因此漏了 `cx_var`）：
```python
keys = set()
for n in ast.walk(ast.parse(src)):
    if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and n.func.attr == "_grid_row"):
        for a in list(n.args) + [k.value for k in n.keywords]:
            if isinstance(a, ast.Constant) and a.value.startswith("cx_"):
                keys.add(a.value)
```

---

### 坑 7：改名后 `build()` 里的 `command=` **不会自动跟着改**

搬迁脚本改了 `def on_style_reset` → `def on_reset`，但方法体内
`command=self.on_style_reset` 是**字符串式引用原名**，脚本的正则改不到。

**症状**：`AttributeError` 起不来。

**正解**：在搬迁脚本里**统一替换**（不要事后手工补）：
```python
for _o, _n in (("self.on_style_reset", "self.on_reset"), ...):
    body = body.replace(_o, _n)
```

---

### 坑 8：整段文本替换因**空白 / 中文标点差异**匹配失败

用 `str.replace()` 搬一整段代码，会因不可见空格、全角标点失配。
**正解**：改用**行号切片**（由关键字定位起止）：
```python
a = next(i for i, ln in enumerate(lines) if "def _t_changed" in ln)
b = next(i for i in range(a, len(lines)) if "trace_add" in lines[i])
del lines[a:b]
```

---

### 坑 9：脚本改「某行」前必须确认那行**搬家后是否唯一**

时序图那次：脚本按 `t_end_var.trace_add` 行号定位「系统定义页的转发逻辑」，
但**搬家后分析页也有同名 `trace_add`**，于是转发逻辑被塞进分析页自己 →
自我转发 → **联动实测失效**（改 T=500 右端没动）。

**正解**：trace 全部注册在**控件所在的页面**，转发方法删掉。
**判定规则**：定位某行做改写前，先 `grep -c` 确认它在「改动之后」仍唯一。

---

### 坑 10：回滚必须**连新建文件一起删**

style 首次搬迁失败，回滚时只 `git checkout run_gui.py`，
**漏删半成品 `gui_style.py`（545 行）**。它能存在但 import 不了也不报错，
却让后来人以为已经拆过。

---

## 4. ⚠️ 脚本编写教训：骨架手写，别用脚本生成

我试图让搬迁脚本**生成**面板骨架（`DOC = '''...'''` + `HEADER = '''...'''`
+ `EXPORTS`），内部 docstring 的引号**互相提前闭合**，连修 4 次都过不了：
`SyntaxError` 位置离真正原因隔了 80 行。

**正解**：
1. **骨架文件手写好**，方法体位置留 `# @@BODY@@` 占位符；
2. 脚本只负责**填充方法体** + 改 `run_gui.py`。

生成式写文件比手写更容易在引号/缩进上翻车 —— 骨架固定后脚本才干净。

---

## 5. 语义校准：不要相信方法名给你的直觉

### 5.1 codim 的两个解析函数，与 ocont 的同类函数**语义相反**

```
_ocont._parse_ocont_guess(dim)   读控件
    空输入   -> None
    非法输入 -> None

_codim._codim_parse_guess(s, dim)  收字符串，纯函数
    空串     -> 返回原点 [0.0]*dim
    非法输入 -> raise ValueError
```
不实测就写测试，必然写错。**逐项锁定**（本次锁了 11 条解析用例）。

### 5.2 其他实测校准

| 函数 | 直觉 | 实际 |
|---|---|---|
| `_collect_config()` | 返回 dict | 返回 **AnalysisConfig 对象**（用 `getattr`） |
| `_collect_complexity_config()` | 返回 cfg 对象 | 返回 **dict（22 键）** |
| `_collect_style()` | 会消失 | **故意留在 App**，它是合并层 |
| `py_buttons` | list | **dict**（len 17） |
| `py_insert_template` | `_py_insert_template` | **无下划线前缀**；签名 `(name, run_now)`，按**模板名**调用 |
| `_py_tip` / `_py_default_snippet` | 普通方法 | **staticmethod**（签名无 `self`） |
| 6 个任务开关默认值 | 全 False | `do_time`/`do_phase2d`/`do_phase3d` **默认 True** |
| 复杂度 4 个开关 | 全 False | `shannon`/`pe`/`cjs`/`lz` **默认 True** |
| 积分时长 T | 300 | 默认预设（Van der Pol）加载时**设为 60** |
| `do_time`/`plot_t1` 联动 | 改 T 总是带动右端 | 只在**用户没手动改过时**才带动（`_plot_t1_manual` 标记） |

---

## 6. 静态检查六次抓出漏改 —— 全部是**方法调用**

`verify_no_name_collision.py` 的「失效的 self.方法调用」检测
（AST 找 `self.X()` 但类内无 `def X`），六次抓出我漏改的地方：

| 次 | 漏改内容 | 何时炸 |
|---|---|---|
| 1 | ocont 重命名的调用处 | **GUI 启动即闪退** |
| 2 | msgq tag + `_set_cont_result` | 点按钮才炸（潜伏 bug） |
| 3 | `_poll` 的 `_set_codim_result` | 跑余维分岔时 |
| 4 | `self._rebuild_series_rows` | 换配色时 |
| 5 | `_poll` 的 `_set_complexity_result` | 跑复杂度时 |
| 6 | `_collect_bif_marks` + `_set_bif_result` + `_bif_running` | 出分岔图 / 跑引擎①②时 |

**共同点：全是方法调用，不是属性引用。** 我的「属性名改写清单」按
`self.<name>` 匹配，虽然能匹配到，但**我改的是清单里的属性名，
方法名不在清单里**。

**结论**：`py_compile` 查不出的错，只能靠
**静态检查（AST）+ 行为测试（运行时）** 双重兜住。两者缺一不可。

---

## 7. `_refresh_choices` 里的**字符串元组**也要改

```python
for cb_name, var_name in (("codim_param_cb", "codim_p_var"), ...):
    cb = getattr(self, cb_name, None)      # ← 元组里的字符串, 正则改不到
```
面板搬走后控件不在 App 上，`getattr` 拿到 `None`，下拉框静默失效。

**正解**：名字带点时先取面板再取属性。
```python
_own = self
if "." in cb_name:
    _pn, cb_name = cb_name.split(".", 1)
    _own = getattr(self, _pn, None)
cb = getattr(_own, cb_name, None) if _own else None
```

---

## 8. 拆下一个面板的检查清单

```
□ AST 核准边界：_build_X_tab 行数 + 配套方法群（别只看前者！）
□ 查本页控件：直接赋值 vs _grid_row 生成（后者留 App）
□ 查跨面板引用：谁读本页控件、读的是属性还是方法调用
□ 查 msgq / 菜单 / _build_menubar 的接缝
□ 写行为锁定测试，跑绿 → 提交（安全网）
□ 手写骨架（含 # @@BODY@@ 占位符）
□ 写搬迁脚本：替换调用点 → AST 删除 → 插委托层（全按行号）
□ 脚本内统一处理改名（含 build() 里的 command=）
□ 改 external 引用：属性名 + 方法名 + 字符串元组
□ py_compile
□ 跑本面板测试 → 全绿
□ 跑全套面板测试 + pytest + 静态检查
□ 截图验收（PrintWindow，避免 ImageGrab 抓到别的窗口）
□ 提交
```

---

## 9. 数值与作图红线（勿破坏）

- **Kuznetsov l1 = 2s**：`s` 是径向 Hopf 的 `ṙ = μr + s·r³` 系数。
  `s = −1` ⇒ **l1 = −2**，不是 −1。
- **0-1 检验的 K 受 Pearson 相关界 [−1,1] 限制**，不会大于 1；
  **白噪声的 K 也→1** ⇒ K→1 **不能**直接断言混沌，须配合 IAAFT 替代数据。
- **IAAFT 保持功率谱**，对 K 无判别力；用**排列熵 PE** 判别力最强。
- **加性噪声不改变 Lyapunov 指数**：`dx = a·x·dt + b·dW` 的 λ₁ = a，与 b 无关。
- **Caputo 分数阶无半群性质** ⇒ 无经典 Floquet 乘子。分岔分析只适用整数阶。
- **Matignon 判据**：稳定 ⟺ `|arg λⱼ| > απ/2`。
- **VdP μ=3 的极限环不是圆**（r 从 1.26 到 5.16）。要精确圆环用简谐振子。
- **图内文字一律英文**：中文在 Times New Roman 下渲染成豆腐块，
  matplotlib 直接报 `Glyph 38797 missing from Times New Roman`。
  用 `PD`/`SN`/`NS`/`H`/`FE` 等缩写。
- **性能红线**：`poincare_section` 必须保持 `T = traj[:, mask_t]` 只复制一次，
  **绝不要**写 `traj[k][mask_t]` 进逐交点循环 —— 那会击穿 v1.5.1
  那次提速 50~185 倍的成果（3.2 s/点 vs 0.015 s/点）。

---

## 10. 倍周期标注为什么必须用引擎②

引擎① 靠庞加莱交点**聚类**判周期数，前提是每个参数点都落在**同一周期轨**上。
但出图（`engine.bifurcation`）用的是各点**独立初值**，瞬态不足时不同点落到
不同吸引子 —— **实测周期数在 5/6/9/13/17/18/19/20/21 间乱跳**，
根本不是整数倍级联。这种数据上标出来的「倍周期」是**错的**。

引擎②（Newton 打靶 + Floquet 乘子）**不依赖聚类**，位置与类型都可靠，
且是精确值 —— 论文里可直接引用。代价是要多跑一步。

---

## 12. ⚠️ 坑 11：面板模块**漏 import**（最隐蔽，编译/静态检查全绿）

2026-10-20 三项质量验证时**真跑 GUI 逐页切换**才抓出 **7 处**：

| 文件 | 缺失 | 触发条件 |
|---|---|---|
| `gui_pyconsole.py` | `threading` / `os` / `_example_dir` | 切到「通用计算」页 / 打开脚本 |
| `gui_bifurcation.py` | `CancelToken` | 点「开始扫描」 |
| `gui_codim.py` | `plotting` | 出余维分岔图 |
| `gui_complexity.py` | `complexity as _cx` / `engine` | 跑复杂性分析 |
| `gui_style.py` | `_style_sample_figs` | 点样式预览 |

**为什么查不出**：`NameError` 只在**运行时执行到该行**才炸。
`py_compile` 只查语法；前三类静态检测（全在 `run_gui.py` 上）也覆盖不到。

### 正解

`verify_no_name_collision.py` 第四类检测「**未导入即使用的名字**」：
AST 找 `ast.Name` 且 `ctx == Load`、但**任何作用域都没绑定过**的名字。

写这个检测时踩了两个坑（**都靠反向验证发现**）：

1. **必须作用域感知** —— 只扫模块级 import/赋值，会把函数内的
   局部 import、局部赋值、函数参数**全误报为缺失**（第一版误报 6 个）。
   解法：收集**所有作用域**的绑定名当白名单，
   再找「Load 但哪都没绑定」的 —— **宁可漏报也不误报**。
2. **扫描范围必须含全部 `dynanasys/gui_*.py`** —— 起初只扫
   `run_gui.py`，注入了 threading bug 后仍报 PASS（**假绿**）。

**反向验证是必须的**：删掉 `import complexity as _cx` → 应报 FAIL；
还原 → 应 PASS。没做这步就不知道检测是真是假。

### 循环依赖：模块级 import 会成环

`_example_dir` / `_style_sample_figs` 是 **`run_gui` 的顶层函数**。
模块级 `from run_gui import ...` 会形成
`gui_xxx → run_gui → gui_xxx` 环。

```python
def py_file_open(self):
    # 惰性 import: 避免 gui_pyconsole -> run_gui -> gui_pyconsole 循环依赖
    from run_gui import _example_dir
    path = filedialog.askopenfilename(initialdir=_example_dir(), ...)
```

⚠️ **惰性 import 不能插在关键字参数中间**：
```python
# ❌ SyntaxError
path = filedialog.askopenfilename(initialdir=...,
                                  from run_gui import _example_dir)   # 语法错误
# ✅ 必须放函数体首行
```

---

## 13. 质量验证三件套（每次收尾必做）

### ① 计算准确性 —— 与原始版逐点比对

```python
# 同参数跑两个版本, 逐点比 maxdiff
for (ta, pa), (tb, pb) in zip(refac, orig):
    for x, y in zip(pa, pb):
        assert np.max(np.abs(x - y)) == 0.0
```
2026-10-20 实测：**14000 点 × 7 张图 maxdiff = 0.000e+00**。
这是「零数值变更」唯一的硬凭据，比任何测试都有说服力。

### ② 运行稳定性 —— 必须**真跑 GUI**

```python
app = G.App(); app.update()
for i in range(app.nb.index("end")):      # 逐页切换
    app.nb.select(i); app.update()
# 再逐个触发关键回调(collect_config / set_result / parse_guess ...)
```
⚠️ 静态检查**不能替代**这一步 —— 坑 11 就是靠它抓出来的。
**弹出框要先 stub**（`messagebox.showinfo = lambda *a, **k: None`），
否则会阻塞。

### ③ 作图正确性 —— 用用户真实模型目视核验

用 **Gen3D Sprott-B**（用户的论文模型）：
`dx/dt = a·y·z`，`dy/dt = b(x−y)+c·x·z`，`dz/dt = d(1−x·y)+p·z`
参数 `a=2.8, b=1.75, c=3.0, d=1.4, p=0.7`，初值 `[0.95, 0.95, 0]`。

正确判据：**双涡卷吸引子的两卷结构清晰可辨**，坐标轴 $x/y/z$ 标注正常。

**加载预设要用 `app.load_preset("Gen3D Sprott-B")`** ——
直接 `on_parse()` 读的是文本框内容（默认 Van der Pol），不是你要的模型。

---

## 14. 版本号同步（五处，缺一不可）

结构性重构走 **minor+1、patch 归零**（1.15.0 → **1.16.0**）：

```
dynanasys/__init__.py   __version__ = "1.16.0"      ← 单一来源
dynanasys/help.html     title / sub / 页脚 三处
更新日志.md             插 v1.16.0 条目（表格列出全部面板）
使用说明.txt            首行版本号
README.md               插条目 + 把「（当前）」标记上移
```
⚠️ help.html 里**历史版本串不要动**（只改当前那几处）。

---

## 15. 收尾清理清单

```
□ 先归档再删（顶层无 git，删了就没了）
    refactor_archive/  ← 10 个搬迁脚本 + 本手册
□ 删顶层临时诊断脚本（_*_diag* / _calib_* / _smoke_*）
□ 删临时 png（字体检查图等）
□ 包内 __pycache__ / *.pyc 归零
□ 删临时 log
□ 保留 example/（用户模型算例）、output/、screenshots/（验收用）
□ 提交
```

---

## 16. ⚠️ 坑 12：属性级依赖静态检查**查不出**（2026-10-20 dynsys60 亲历）

`verify_no_name_collision` 覆盖三类：同名方法 / 失效方法调用 / 未导入名字。
但**属性级的跨面板依赖**（面板里 `self.<App 的属性或方法>`）它**管不了** ——
因为在面板文件里 `self._require_idle` 就是合法的 `self.x`，
检查无从知道它其实该是 `self.app._require_idle`。

**只能靠运行时**。dynsys60 拆 pyconsole 时静态检查全绿，
真跑 GUI 逐个回调才炸出 3 处：

| 漏改 | 触发 | 静态检查 |
|---|---|---|
| `self._require_idle` | 点「新建 py 文件」 | ✅ 通过 |
| `self._set_running` | 运行脚本 | ✅ 通过 |
| `self._example_dir`（惰性 import 只插了一个方法） | 点「保存 py 文件」 | ✅ 通过 |

**根治：脚本里把 App 依赖分成两类显式列出**
```python
APP_DEPS  = ("on_stop", "_log", "_require_idle", "_set_running")  # 方法
APP_ATTRS = ("nb",)                                                # 属性
# msgq 走基类 self.put, 不改成 self.app.msgq
```
**每拆一个面板都要重新核准这两张表** —— 不要照抄上一版的。

**验收必须包含「逐个回调真调一遍」**，不能只靠逐页切换：
```python
for nm, fn in [("_py_write", ...), ("file_new", ...), ("file_save", ...)]:
    try:
        fn(); app.update()
    except Exception as e:
        print(f"ERR {nm}: {e}")
```

---

## 17. ⚠️ 坑 13：改名 / 惰性 import 的五个隐蔽失败（同一页连踩）

### ① 改名后**整段 body** 都要改 `self.<旧名>`

我最初只在「提取单个方法时」改该方法体内的引用，于是
`build()` 里的 `command=self.py_run_all` 没改 →
`AttributeError: 'PyConsolePanel' object has no attribute 'py_run_all'`。

**正解**：提取完全部方法后，**对整段 body 统一扫一遍**：
```python
for name in MOVED:
    new = RENAME.get(name)
    if new:
        parts = [(nm, nw, re.sub(rf"\bself\.{name}\b", f"self.{new}", t))
                 for nm, nw, t in parts]
```

### ② 惰性 import 要放在 **docstring 之后**

插在 `def` 行紧后面会把 docstring 挤到 import 之后 →
`IndentationError: expected an indented block`。

**正解：行号扫描 + 跳过 docstring**（不要用大正则，会回溯到超时）：
```python
DQ = ('"' * 3, "'" * 3)
blines = body.split("\n")
di = next(i for i, ln in enumerate(blines)
          if ln.lstrip().startswith(f"def {want}("))
j = di + 1
while not blines[j].strip():
    j += 1
q = next((t for t in DQ if blines[j].lstrip().startswith(t)), None)
if q:
    if blines[j].count(q) >= 2:          # 单行 docstring
        j += 1
    else:
        j += 1
        while q not in blines[j]:
            j += 1
        j += 1
```

### ③ 惰性 import **每个用到它的方法都要插**

`file_open` / `file_save` / `file_save_as` **三处**都用 `_example_dir`，
只插第一个会 `NameError`。
⇒ 遍历 `parts` 找出**所有**用到它的方法，逐个插。

### ④ 菜单项那一行**不一定以 `command=` 结尾**

可能带 `accelerator=` 等参数：
```python
m_py.add_command(label="新建 py 文件", accelerator="Ctrl+Alt+N",
                 command=self.py_file_new)     # ← 右括号不在 command 后
```
按 `command=self.py_file_new)` 精确匹配会**得到 0 处**。
**只替换 `command=self.<名>` 片段**，其余参数与右括号保留。

### ⑤ 顺序：菜单项必须在群外引用改写**之前**

否则 `command=self.py_file_new` 已被改成 `self.pyc.file_new`，锚点失效。
⇒ 脚本步骤：**提取 → 填骨架 → 菜单项 → 群外引用改写 → 删除 → import**。

### ⑥ 类级常量删除**不要并入上方注释**

`PY_CODE_FONT` 上方是 `# === 通用计算页签 ===` **分节说明**，
并进去会误伤。类级常量只删自己那两行。

---

## 18. ⚠️ 坑 14：面板里**不能**直接用 `self.msgq` / `self.worker`

基类 `Panel`（`dynanasys/gui_panel.py`）的共享状态接口是**刻意设计**的：

| 正确用法 | 说明 |
|---|---|
| `self.put(payload)` | worker → 主线程的**唯一通道**（转发 `app.msgq.put`） |
| `self.app.worker = Thread(...)` | 占用全局 worker 槽位 |
| `self.app.worker.start()` | 启动 |
| `self.claim_worker()` | 抢占槽位（已被占用返回 False） |
| `self.token` | 只读 property（转发 `app.token`） |
| `self.log(msg)` | 转发 `app._log` |

**两个高频误用**（2026-10-20 dynsys60 实测，静态检查全绿、只有运行时才炸）：

```python
# ❌ AttributeError: 'XxxPanel' object has no attribute 'msgq'
self.msgq.put(("homoclinic", [], txt))

# ❌ AttributeError: property 'worker' of 'XxxPanel' object has no setter
self.worker = threading.Thread(target=..., daemon=True)
self.worker.start()
```

**为什么静态检查查不出**：
`self.msgq` / `self.worker` 在面板文件里语法完全合法，
`verify_no_name_collision` 的四类检测都管不到。

**已加第五类检测**（`verify_no_name_collision.py`）：
「面板不直用 msgq/worker」—— 扫 `dynanasys/gui_*.py`，
命中 `self.msgq` 或 `(?<!app\.)\bself\.worker\s*=` 即报 FAIL。
**反向验证**：注入 → 报 FAIL；还原 → PASS。

**根治**：搬迁脚本的 `APP_DEPS` 里**不要**列 `msgq` / `worker` ——
它们该走基类。面板里若出现 `self.msgq` / `self.worker =`，
在脚本里统一改写成 `self.put(...)` / `self.app.worker = ...`。

---

## 19. ⚠️ 坑 15：`_grid_row` 生成的控件名带 **`_var` / `_cb` 后缀**

`_grid_row` 内部（`App` 的方法，被 4 页共用必须留 App）：

```python
def _grid_row(self, f, row, label, key, values, default, **kw):
    var = tk.StringVar(master=self, value=default)
    setattr(self, key + "_var", var)      # ← 变量名带 _var
    cb = ttk.Combobox(..., textvariable=var)
    setattr(self, key + "_cb", cb)        # ← 控件名带 _cb
```

所以 `_grid_row(f, 0, "数据源:", "cx_source", ...)` 产生的是
`self.cx_source_var` 和 `self.cx_source_cb`，**不是** `self.cx_source`。

**我一开始按 key 写测试，18 个控件全部 `hasattr = False`**，
误以为「这些控件不存在」。实际 20 个都在（18 个 `_var` + 2 个 `_cb`）。

**判定方法**（别猜，跑一下）：
```python
for k in keys:
    for suf in ("_var", "_cb"):
        if hasattr(app, k + suf):
            print(k + suf)
```

**提取 key 必须用 AST**（正则跨不过多行调用）：
```python
for n in ast.walk(func):
    if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and n.func.attr == "_grid_row"):
        if len(n.args) >= 4 and isinstance(n.args[3], ast.Constant):
            keys.append(n.args[3].value)   # ← 第 4 个位置参数才是 key
```
⚠️ `_grid_row` 的**其它位置参数里也有字符串**（标签、默认值、方向…），
全量收集会混进 51 个无关字符串 —— **只取第 4 个位置参数**。

---

## 20. ⚠️ 坑 16：动态 `getattr(self, key + "_var")` 正则扫不到

`_collect_complexity_config` 用动态方式取值：
```python
def num(key, default):
    try:
        return float(getattr(self, key + "_var").get())
    except Exception:
        return default
...
t_trans = num("cx_ttrans", 50.0)   # 9 个 key 全部这样取
```

正则 `self\.(cx_\w+)` **扫不到**这些（源码里根本没有 `self.cx_ttrans`）。

**正解**：搬迁脚本里**显式改写**：
```python
# getattr(self, key + "_var")  ->  getattr(self.app, key + "_var")
t, k = re.subn(r'getattr\(self,\s*(key\s*\+\s*"_var")',
               r'getattr(self.app, \1', t)
```
且 `key` 列表要**从源码里提出来**（`num("xxx"` 模式）：
```python
re.findall(r'num\("([a-z_0-9]+)"', src)
```

---

## 21. ⚠️ 坑 17：属性级依赖（`self.prog` / `self.system` 等）只能靠运行时

`complexity` 页引用了 4 个 **App 的属性**：
`self.prog`（全局进度条）/ `self.prog_lbl` / `self.system`（当前系统）
/ `self.var_list`（变量名列表）。

**静态检查全都通过**（它们在面板文件里就是合法的 `self.x`），
只有**真调那个方法**才炸 `AttributeError`。

**根治**：搬迁脚本的 `APP_ATTRS` 与 `APP_DEPS` 分开列，
**每拆一个面板都要重新核准**（不要照抄上一版）：
```python
APP_DEPS  = ("_require_idle", "_set_running", "_log", "on_parse",
             "_get_ic_list", "on_stop", "on_cx_extra_run")
APP_ATTRS = ("var_list", "prog", "prog_lbl", "system")
```

**核准方法**（比逐个试快得多）：
```python
own  = set(re.findall(r"self\.([a-z_]\w*)\s*=", panel_src)) | base
grid = set(re.findall(r"self\.app\.(cx_[a-z_0-9]+)", panel_src))
refs = set(re.findall(r"\bself\.([a-z_]\w*)", panel_src))
miss = sorted(r for r in refs - own - base - grid)
# miss 里每一个都要判断: 是 App 的方法还是属性 -> 归入 APP_DEPS/APP_ATTRS
```

---

## 22. ⚠️ 坑 18：`num(var.get, default)` —— **静默失效**（最隐蔽的一类）

我写样式出口时这样取数值：
```python
def num(var, default):
    try:
        return float(var.get())
    except Exception:
        return default
...
"pc_size": num(a.pc_size_var.get, None),      # ❌ 传的是 .get 方法
```

`num` 收的是**变量对象**（内部调 `.get()`），我却传了 `.get` **方法本身** ⇒
`float(<bound method>)` 抛 `TypeError` ⇒ 被 `except` 吞掉 ⇒ **返回 None**。

**症状**：不崩、不报、界面正常，只是**尺寸类样式永远读不到值**
（`pc_size` / `bf_size` / `bf_size2` 全是 None）。
回填也「成功」（变量里确实写进了 "3.5"），但**读出来还是 None** ——
所以只看「回填后变量有值」会误判为通过。

**正解**：
```python
"pc_size": num(a.pc_size_var, None),          # ✅ 传变量对象
```

**这类错的通用判据**：**静默失效**（有 try/except 兜底）比崩溃更危险 ——
崩溃会告诉你，静默失效只会让结果悄悄变错。
凡是 `try: ... except: return default` 的取值，
**必须单独写一条断言确认它真能取到值**（本例：
`check("回填后 9 项全部一致", not bad, ...)`，逐项比而不是只比数量）。

**两种 num 写法别混**：
```python
num(self.bf_size2_var.get, None)   # App 原码: num 收**方法**
num(self.bf_size2_var, None)       # 我写的: num 收**对象**
```
搬迁时若原码用前者、面板里用后者，**要么统一、要么别混**。
（`app._collect_style` 里原码就是 `num(self.pc_size_var.get, None)` 形式。）

---

## 23. ⚠️ 坑 19：模块级常量**可能跨多行**

```python
DEFAULT_OUTDIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output")
```

按行匹配 `ln.startswith("DEFAULT_OUTDIR = ")` 只取到**第一行**，
写进面板后是 `DEFAULT_OUTDIR = os.path.join(` —— **语法错误**。

**正解：用 AST 提取整段**
```python
for node in ast.parse(src).body:
    if isinstance(node, ast.Assign):
        for t in node.targets:
            if isinstance(t, ast.Name) and t.id in MODULE_CONSTS:
                text = "\n".join(src.split("\n")[node.lineno-1:node.end_lineno])
                kill.update(range(node.lineno-1, node.end_lineno))
```

**搬走常量后还要改 App 侧的引用**（第四类检测会抓出）：
```python
# App 侧
init = ... or DEFAULT_OUTDIR         →  or self.analysis.DEFAULT_OUTDIR
```
⇒ 面板里把常量同时做成**类属性**，外部才能访问：
```python
class AnalysisPanel(Panel):
    DEFAULT_OUTDIR = DEFAULT_OUTDIR      # 模块级常量 -> 类属性
```

---

## 24. ⚠️ 坑 20：把「前置改动」写进搬迁脚本

有些页面需要**先**在 App 侧改一处（把跨面板读取改成走样式出口），
**然后**才能搬。若前置改动是手工做的，`git checkout` 回滚会把它冲掉，
重跑脚本后又要手工补一遍 —— 上午 ext 那次因此重做了一遍。

**正解**：把前置改动写成脚本里的**第 ⓪ 步**（带锚点校验）：
```python
_pre = [ (原文本, 新文本), ... ]
for _o, _n in _pre:
    if _n in src:
        continue          # 已应用
    if _o not in src:
        print("X 前置锚点未找到"); return 1
    src = src.replace(_o, _n, 1)
```
⇒ 「回滚 → 重跑脚本」一次到位。

---

## 11. 提交信息模板

```
refactor(<面板>): <页面名>搬进 <X>Panel(第 N 个)

**四版未同步**。run_gui.py <起> -> <终> 行(App <起> -> <终> 方法)。

## 改动
新增 dynanasys/gui_<x>.py —— <X>Panel(Panel), <N> 行
迁移 <M> 个方法 <K> 行: ...
App 侧引用改写 <J> 处

## <本页特殊之处>
...

## 坑
1. ...（现象 → 根因 → 正解）

## 验证(重构前后各一次, 两次全绿)
verify_<x>_panel.py  <前> -> <后> ALL PASS
前 N 个面板零回归: ...
pytest 5/5 + 静态检查 4/4 ALL PASS
```
