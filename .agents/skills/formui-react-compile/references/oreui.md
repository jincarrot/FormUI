# 从 OreUI 网页到游戏内计数器

以下示例以 `@oreui-web/react` 和 `oreui-web` 0.0.1 为例。新项目先核对[中文文档](https://katorly.dev/OreUI/zh-CN/)、[React 接入](https://katorly.dev/OreUI/docs/getting-started/react/)和项目锁定的包版本。其他组件库也按实际输出移植，保留项目已有的设计和业务逻辑。

## 1. 实现网页

在独立的 `web/` React 工程中使用项目的包管理器安装 `@oreui-web/react`。例子假定已有 React、React DOM 和带 `id="root"` 的挂载元素。在 `web/main.jsx` 中引入库样式一次，页面样式放在其后。

```jsx
import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Button } from '@oreui-web/react/button'
import '@oreui-web/react/styles.css'
import './counter.css'

function Counter({ initial = 0 }) {
    const [count, setCount] = useState(initial)
    return (
        <div className="counter">
            <Button id="add" type="button" color="primary" variant="default"
                    onClick={() => setCount(old => old + 1)}>
                {`数量 ${count}`}
            </Button>
        </div>
    )
}

createRoot(document.getElementById('root')).render(<Counter initial={0} />)
```

将网页布局保存在 `web/counter.css`。按钮使用库本身的颜色、边框、字形和交互样式。

```css
html, body, #root {
    height: 100%;
    margin: 0;
}

.counter {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 100%;
    height: 100%;
}
```

以首次显示“数量 0”、单击一次显示“数量 1”、再单击显示“数量 2”为对照。也检查按钮居中、按下反馈、键盘焦点和文字换行。

## 2. 展开组件并移植

在该版本中，React 包的 `dist/components/button.js` 包装了核心包的自定义元素。结合核心组件实现和[按钮文档](https://katorly.dev/OreUI/zh-CN/docs/buttons/button/)核对标签、默认属性和交互。普通可用按钮的宿主是 `ore-button`，原 CSS 依赖这个标签及属性选择器。保留这一结构，在应用组件中直接绑定事件。只写标签不会运行第三方 JS，加载、禁用、链接或表单场景还需移植对应的子节点、状态和行为。

在行为包的 `behavior/scripts/counter.py` 中写入对应组件。示例假定该模块与 `FormUI` 包同级。

```python
# -*- coding: utf-8 -*-
from .FormUI import react as React


def Counter(props):
    count, setCount = React.useState(props.get('initial', 0))

    def add(event):
        setCount(lambda old: old + 1)

    return React.h('div', {'className': 'counter'},
        React.h('ore-button', {
            'id': 'add', 'type': 'button', 'color': 'primary', 'variant': 'default',
            'role': 'button', 'tabIndex': 0, 'aria-disabled': 'false',
            'name': '', 'value': '', 'onClick': add
        }, u'数量 %d' % count))
```

## 3. 解析 CSS 并离线编译

网页打包器能解析 npm 包名。这里的 React 样式入口仅转引 `oreui-web/styles.css`，对应核心包的 `dist/styles.css`。FormUI 编译器按本地文件路径解析导入。将锁定版本的核心包 `dist/` 中的样式和引用资源按原相对层级准备到 `web/vendor/oreui/`，使 `styles.css`、`icons/`、`assets/` 位于该目录下。保留关联的许可说明。避免重复导入同一份样式，也不要把包含 npm 包名的转引文件直接传给编译器。

在 FormUI 工程根目录执行以下命令。示例使用桌面 Python 3，处理 SVG 和图片时需要 PyQt5。若资源包位置不同，两条命令都加上同一 `--resource-pack` 参数。

```console
python -B tools/compile_react.py behavior/scripts/counter.py Counter fui_counter --root web --css web/vendor/oreui/styles.css --css web/counter.css --size 520x256 --size 800x450 --click "#add" "#add"
python -B tools/compile_react.py behavior/scripts/counter.py Counter fui_counter --root web --css web/vendor/oreui/styles.css --css web/counter.css --size 520x256 --size 800x450 --click "#add" "#add" --check
```

工具会采样首帧和连续两次点击后的状态。默认写入 `resource/ui/formui_generated/react/fui_counter.json`，更新 `resource/ui/_ui_defs.json`，并将生成的贴图写入 `resource/textures/formui_react/fui_counter/`。游戏端保留原有 FormUI 资源、生成文件和 Python 模块。网页源码、开发依赖与构建工具留在开发目录。

## 4. 注册与使用

在客户端接入下面三个函数。将 `registerCounter` 接到项目已有的 `UiInitFinished` 初始化流程，打开和关闭分别接到实际业务入口。三个函数无需在导入模块时执行。

```python
# -*- coding: utf-8 -*-
from .FormUI import react as React
from .counter import Counter


def registerCounter():
    React.registerUI('Counter', 'fui_counter', controller=Counter)


def openCounter():
    return React.showUI('Counter', isHud=False, props={'initial': 0})


def closeCounter():
    return React.closeUI('Counter')
```

`Counter` 是注册名，`fui_counter` 是编译命名空间，`controller` 指向同一 Python 组件。挂载完成后可通过 `openCounter()` 返回的根查询 `root.getElementById('add')`。若改为 HUD，在打开时传 `isHud=True`。同名界面已打开时会复用现有根，需要切换模式时先关闭并等待销毁。

按网页的操作顺序验证初值、连续点击和关闭后重新打开。与动态渲染对照时，给 `React.show(React.h(Counter, {'initial': 0}), css, options)` 提供与编译产物一致的 CSS、样式表和资源映射。只给动态入口传裸组件会漏掉这里的两份外部 CSS。更多示例和验证项见[编译用法](usage.md)。
