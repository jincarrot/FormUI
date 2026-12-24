---
name: formui-react-compile
description: 将 JSX、TSX 或第三方 React 组件和 CSS 转换为网易 FormUI React 的 Python 组件，使用项目自带的 compile_react.py 编译并接入 JSON UI。适用于需要保留 Hooks、交互、样式、资源和自绘文字的界面移植或重编译。
---

# JSX 转 FormUI React

先在目标项目找到 `tools/compile_react.py`、`behavior/scripts/FormUI/react/__init__.pyi` 和 [编译用法](references/usage.md)。本库内可从技能目录回到 `../../..`。以当前库的公开接口为准，复用宿主的导入路径。构建过程无需浏览器。保留用户 JSX 和已手写的 Python 逻辑。

## 还原组件

1. 确认入口、初始 props、路由、状态分支、回调、字体和资源。顺着本地依赖读取组件实现和发布的 CSS。区分只提供 CSS 的库与需要运行 JS 的组件。未取得依赖时说明具体缺少哪个组件或资源。
2. 将组件移植到行为包 Python 模块。保留函数组件的边界、Hook 顺序和列表 key。使用 `React.h('div', props, *children)`、`React.h(Child, props)` 和 `React.Fragment`。字符使用 UTF-8 源码声明和 Unicode 字面量。运行端遵守网易 Python 2.7 和 SDK 白名单，禁止 eval、exec 和运行时加载 JS。游戏系统注册、网络和 SDK 调用留在组件模块导入与首帧纯渲染之外。
3. 从第三方组件的实际输出还原标签、嵌套、类名、data/aria 属性和受控状态。保留原始 CSS 与变量，不在 FormUI 内添加按库名判断的分支。CSS Modules 的选择器必须和产出的类名对应。遇到 DOM 测量、Portal、CSS-in-JS 或浏览器专有行为，使用当前公开能力重建等价交互，逐项说明无法验证的差异。
4. JSX 的 `onClick` 函数要传回调。循环回调用默认参数固定当前项。函数式更新写成 `setCount(lambda old: old + 1)`。文本和范围输入优先读 `event.value`，勾选读 `event.checked`，按原需求区分 onInput、onChange。副作用放在 useEffect 中并返回清理函数。业务回调或游戏状态可从 showUI 的 props 注入。
5. 文字使用普通文本子节点或 span，输入框使用 input 与 textarea，沿用库内字形、光标、选区和输入法代理。不要改成原生 label 或逐字贴图。图片按本地相对路径或已有资源包纹理路径引用。核对 [React 文档](https://modsapi.nekoawa.com/docs/extra_lib/FormUI/react/) 中的资源、表单与动画约定。

## 编译与接入

[编译用法](references/usage.md) 给出可独立运行的函数、类组件、注册代码、资源打包和对照流程。更多参数见[预编译文档](https://modsapi.nekoawa.com/docs/extra_lib/FormUI/react-compiled/)。

以下为函数组件的最小示例。可选控制器类继承 React.UI，render(self, props) 中仍可用 Hooks。

```python
# -*- coding: utf-8 -*-
from .FormUI import react as React

def Counter(props):
    count, setCount = React.useState(props.get('initial', 0))
    return React.h('button', {'id': 'add', 'className': 'action',
        'onClick': lambda event: setCount(lambda old: old + 1)}, u'数量 %d' % count)
```

在工程根目录对可信 Python 模块执行构建。内嵌 CSS 用 `--style STYLE`，外部 CSS 按层叠顺序重复 `--css`，相对导入和贴图限定在 `--root` 下。只对需要的选项传参。

```console
python -B tools/compile_react.py behavior/scripts/counter.py Counter counter --click "#add"
```

对有多页、长列表、条件分支或动画的界面，用 `--size`、`--props`、`--at` 和 `--click` 采样实际场景。点击会执行组件事件，只选择适合离线执行的操作。用同一命令追加 `--check` 校验产物。保留 JSON UI 的 react_data 隐藏标签和 _ui_defs.json 中已有条目。

在 UiInitFinished 后从客户端导入同一组件，调用 `React.registerUI('counter', controller=Counter)`，再调用 `React.showUI('counter', isHud=False)`。关闭用 `React.closeUI('counter')`。运行时保留 Python 模块和 FormUI 原有行为包、资源包。若目标项目要求只交付转换结果，提供接入片段即可。

## 验证

核对两种加载方式在相同 props、视口和时间下的布局、字形与交互，特别是表单、焦点、弹层、切页和卸载。在用户允许时验证项目已有用例。区分静态构建、离线回放和网易实机结果，说明未覆盖的运行时依赖、需要动态补建控件的状态及已知差异。输出 Python 模块、编译命令、JSON UI、贴图位置和注册入口。
