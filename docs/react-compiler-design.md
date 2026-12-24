# FormUI React 离线编译与 DOM 操作设计记录

首要目标是编译前后使用同一组件和绘制路径，减少游戏端动态创建控件。现已提供[Python 预编译工具](react-compiled.md)和 [JSX 转换 Skill](../.agents/skills/formui-react-compile/SKILL.md)，编译不依赖浏览器。可见文字继续使用字形着色器，事件直接绑定 Python 组件。下文保留早期方案与后续可写 DOM 用例，当前可用接口以 [React 使用文档](react.md) 为准。

## 核心工作流

在 FormUI 原工程中集成通用的 React 原生 UI 编译器。开发者用 React JSX、CSS 和本地资源设计界面，开发时继续用浏览器预览。内置工具一次构建配套文件，游戏端通过 `React.registerUI()` 注册，用 `React.showUI()` 打开，随后通过根对象查询节点、修改属性、绑定事件并执行交互逻辑。

| 构建产物 | 用途 |
| --- | --- |
| JSON UI 布局 | 预先声明固定控件、层级、布局和可复用的控件状态 |
| PNG 贴图与资源映射 | 保存适合提前绘制的固定样式、图像和按钮状态贴图 |
| DOM 节点映射与事件绑定 | 关联逻辑节点、原生控件、属性更新和事件处理函数，避免交互时反复遍历原生控件树 |
| 运行时逻辑与可选 Python 控制器 | 保存状态、表达式、条件和事件指令，允许项目接入 Python 函数 |

**BlocklySAPI** 作为首个完整采用这套工作流的大型项目，用于验证功能、性能和开发体验。编译器和运行时保持通用，项目特有的组件、样式和业务逻辑留在应用侧。

## 目标示例

在 `Counter.jsx` 中设计界面。示例中的 `Container`、`Text` 和 `Button` 是组件名，具体来源和导入方式待定。

```jsx
function Counter() {
    const [count, setCount] = useState(0)

    return (
        <Container>
            <Text id="count">数量：{count}</Text>
            <Button id="add" onClick={() => setCount(count + 1)}>
                增加
            </Button>
        </Container>
    )
}
```

目标是用一条命令完成离线构建。

```console
formui build Counter.jsx
```

游戏端沿用现有注册和显示入口。以下示例假定界面已挂载，节点支持持久修改和事件监听。

```python
# -*- coding: utf-8 -*-
from .FormUI import react as React

React.registerUI('Counter')
root = React.showUI('Counter')

button = root.getElementById('add')
button.style.backgroundColor = '#3C8527'
button.style.width = 120
button.disabled = False
root.querySelector('#count').textContent = u'数量：100'

def onClick(event):
    print(event.target.id)

button.addEventListener('click', onClick)

control = button.getNativeControl()
control.SetVisible(False)
```

## 现有能力与缺口

- [注册模块](../behavior/scripts/FormUI/react/_registry.py)已有 `registerUI`、`showUI`、`closeUI`，支持 HUD 和独立界面。运行时已有 React Hooks。
- [根对象](../behavior/scripts/FormUI/react/_root.py)已有 `getElementById`、`querySelector`、`querySelectorAll` 和 `getComputedStyle`。目前查询返回当前渲染树中的节点，计算样式返回副本。仍需提供跨渲染稳定的节点引用、能触发更新的属性写入、事件监听和原生控件访问。
- [界面创建流程](../behavior/scripts/FormUI/core/client/ui/react.py)按注册的控制器选择入口。[Python 编译器](../tools/compile_react.py)按绘制指令预置控件，游戏端按父级和模板查找。已有 [JS 转换库](../tools/react_ui/README.md) 的输出仍由 [Program](../behavior/scripts/FormUI/react/_program.py) 解释。

## 静态预编译与动态更新

| 对象 | 目标处理方式 |
| --- | --- |
| 固定布局和样式 | 构建时生成 JSON UI 和静态贴图，依赖屏幕尺寸或运行时数据的部分保留动态计算 |
| 普通按钮 | 尽量复用原生按钮和状态贴图 |
| 文字 | 纸娃娃文字保留旋转、字库和着色器效果，仅更新受影响的字形组。原生 label 仅保存屏外数据 |
| 样式与 React 状态 | 只更新受影响的节点及必要的关联节点，区分布局变化和纯视觉变化 |
| 条件渲染 | 对可以保留的控件用 `SetVisible` 切换，同时遵守组件挂载、卸载及事件清理语义 |
| 动态列表 | 结合控件池和虚拟列表，按可见范围复用控件 |
| 动画 | Python 逐帧更新活动属性，结束后停止对应更新 |
| 输入框 | FormUI 自绘外观，原生编辑区负责键盘与输入法 |

## 逻辑执行与状态一致性

- **React** 支持明确列出的状态、表达式、条件判断和事件函数。遇到无法转换的语法，编译器报告源文件、行列和原因。
- **Python** 允许开发者直接绑定函数，也可接入构建时生成的控制器。运行时解析屏外文本只解释约定的数据和指令，禁止使用 `eval`。
- **JavaScript** 计划由 SAPI 执行，通过通信桥与客户端交换事件和状态。桥接接口和生命周期待设计。

DOM 修改与 React 状态更新应统一管理。无关重渲染不能无意覆盖手动修改。仍需明确同一属性被两边写入时的优先级、如何撤销手动覆盖，以及列表复用或节点卸载后旧引用如何失效。

以计数器为例，手动把显示文字改为“数量：100”后，再点“增加”时，组件状态与显示文字如何同步需要单独确定。直接调用原生控件方法后的同步规则也需要明确，尤其是同一逻辑节点对应多个绘制控件时，`getNativeControl()` 应返回哪个控件。
