# 预编译 FormUI React 界面

发布时推荐先编译 Python 组件。开发时可用 `React.show()` 直接预览。两种入口都运行同一个 Python 组件、Hooks、CSS、布局、动画和绘制代码。预编译把原生控件声明放到 JSON UI，减少打开界面、切换标签页时逐个调用 `CreateChildControl` 的开销。构建工具使用桌面 Python 3，全程无需浏览器或 Node.js。

## 从已有组件开始

在仓库根目录运行下面的命令即可编译[采集计数器](../behavior/scripts/react_example.py)。工具会导入目标模块，调用组件和明确指定的点击回调，只对可信代码执行。保持模块顶层和组件渲染函数可在桌面 Python 导入，将 SDK 操作放到客户端回调或 `useEffect`。采样时跳过挂载副作用和 Observable 订阅。

```console
python -B tools/compile_react.py behavior/scripts/react_example.py Counter fui_counter --style STYLE --click "#add"
```

构建后的文件分工如下。

- 保留行为包内原来的 `react_example.py`。它就是控制器，事件、状态与业务代码只维护一份。重复编译不会覆写源码。
- 工具写入 `resource/ui/formui_generated/react/fui_counter.json`，合并 `resource/ui/_ui_defs.json` 中的条目，保留已有界面。
- 有本地图片时，PNG 写到 `resource/textures/formui_react/fui_counter/`。文件名取自内容，相同图片只写一次。项目原有的材质、实体、着色器、字体图集和 `ui/fui_react.json` 要随库保留。

在已接入 FormUI 的客户端中，等 `UiInitFinished` 后注册。第二个参数绑定 JSON UI 命名空间，省略时与注册名相同。直接传入已导入的组件，不执行文本代码。

```python
# -*- coding: utf-8 -*-
from .FormUI import react as React
from .react_example import Counter

React.registerUI('Counter', 'fui_counter', controller=Counter)
root = React.showUI('Counter', isHud=False)
button = root.getElementById('add')
# 关闭时调用 React.closeUI('Counter')
```

HUD 用 `isHud=True`。同一个名字的重复注册需要指向同一命名空间和控制器。重复打开会得到当前根对象，销毁后再打开会重新挂载。已有 JS 库导出的 `FUIR1` 文件继续用无 controller 的 `React.registerUI(name)`。

## 可选的类写法

也可以在 `behavior/scripts/counter.py` 中写一个 `React.UI` 子类。每次打开实例化一次，`render` 接收组件属性。类属性 `options` 支持资源映射、字体和媒体条件等现有选项。

```python
# -*- coding: utf-8 -*-
from .FormUI import react as React

class CounterUI(React.UI):
    css = u'.action { background: #3c8527; color: white; padding: 6px; }'

    def render(self, props):
        count, setCount = React.useState(props.get('initial', 0))

        def add(event):
            setCount(lambda old: old + 1)

        return React.h('button', {'id': 'add', 'className': 'action', 'onClick': add},
                       u'数量 %s' % count)
```

```console
python -B tools/compile_react.py behavior/scripts/counter.py CounterUI
```

```python
from .counter import CounterUI

React.registerUI('CounterUI', controller=CounterUI)
root = React.showUI('CounterUI', props={'initial': 10})
```

## 自定义样式与第三方风格库

```console
python -B tools/compile_react.py behavior/scripts/counter.py CounterUI inventory --root web --css web/vendor/styles.css --css web/custom.css --asset icons/empty.svg
```

按命令行顺序打包本地 CSS，再追加 `--style` 指定的模块字符串和控制器的 `css`。不要把同一份 CSS 重复传入。相对 `@import` 和图片 `url()` 按样式表位置解析，`img` 与 `--asset` 的本地路径相对 `--root`。根目录默认取第一份 CSS 所在目录，没有外部 CSS 时取组件目录。处理本地图片时需要 PyQt5，`--scale` 控制 SVG 栅格化倍率，默认 4。已有 `textures/...` 无扩展名的游戏贴图路径沿用原资源。字体映射见[字体说明](react-fonts.md)。

第三方库使用编译好的 CSS 和对应的元素结构。需要移植 JSX 或 TSX 时，可让 AI 使用项目内的 [formui-react-compile 技能](../.agents/skills/formui-react-compile/SKILL.md)，保留类名、属性、组件状态及交互后编译 Python 模块。依赖 JS 或浏览器 API 的行为需要单独转换，CSS 支持范围与[运行时](react.md)相同。

## 控件采样与复验

| 参数 | 用途 |
| --- | --- |
| `source [entry] [name]` | Python 文件、入口、命名空间。入口默认 App，命名空间默认取入口名 |
| `--resource-pack` | 指定已有资源包目录，默认本项目 resource |
| `--size 520x256` | 采样视口，可重复，单位为 UI 逻辑像素 |
| `--props` | JSON 对象或对象数组。每组独立挂载，仅用于采样，不覆盖 showUI 的属性 |
| `--at 0.5` | 在首帧及每次点击后再采样经过指定秒数的动画，可重复 |
| `--click "#tab1" "#add"` | 顺序点击各选择器中心，执行实际事件并收集各状态的绘制指令 |
| `--check` | 校验 JSON UI、清单和图片是否与本次构建相符，不写资源包 |

下面是仓库[展示页](../behavior/scripts/react_showcase/__init__.py)的完整构建命令。进游戏后发送 `test` 打开该预编译界面。同一命令加 `--check` 可检查提交的产物。

```console
python -B tools/compile_react.py behavior/scripts/react_showcase/__init__.py Showcase fui_showcase --style STYLE --at 0.5 --click "#tab0" "#tab1" "#plus" "#tab2" "#columns" "#tab4" "#tab5" "#tab6" "#tab7" "#tab3"
```

每个裁剪父级分别统计模板需要的数量，多个样本共用控件。加载时从屏外隐藏标签 `react_data` 读取版本、控件结构、CSS 和资源映射。大样式表会压缩。可见文字始终走 `fui_react.run` 纸娃娃和字形着色器，输入框沿用自绘编辑器，原生输入控件只接收输入法。卡片、遮罩、物品、按钮与滚动区域均沿用现有绘制和事件处理。

采样尺寸不会锁定布局。文本变长、换行、新数据、挂载副作用或未覆盖的状态超过采样容量时，渲染器优先复用空闲控件，再按原有预算动态补建。修改结构、样式或交互后建议重编译。编译仍保留运行时布局和着色器开销，无法保证任意输入都不会触发补建。

[离线对照测试](../tests/test_react_compiled.py)固定时间，比较加载、切页、动画、缩放后的原生属性、纸娃娃参数、模糊区域和点击目标，同时记录动态创建次数。实际帧耗时、画面和输入法体验还需在目标客户端核对。
