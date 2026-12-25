# 从 Python 组件到游戏界面

从需求或 JSX 开始时，先按[完整工作流](../SKILL.md)设计和移植，默认风格见 [OreUI 网页与 Python 对照示例](oreui.md)。本页的函数组件示例使用独立的自定义样式，可与 OreUI 示例二选一。已有 Python 组件时直接编译。命令从 FormUI 仓库根目录执行，按宿主实际路径替换文件名、导入前缀和界面名称。

## 编译函数组件

在 `behavior/scripts/counter.py` 中写入以下内容。已有组件时使用项目里的原文件与入口。

```python
# -*- coding: utf-8 -*-
from .FormUI import react as React

STYLE = u'.action { background: #3c8527; color: white; padding: 6px; }'


def Counter(props):
    count, setCount = React.useState(props.get('initial', 0))

    def add(event):
        setCount(lambda old: old + 1)

    return React.h('button', {'id': 'add', 'className': 'action', 'onClick': add},
                   u'数量 %d' % count)
```

```console
python -B tools/compile_react.py behavior/scripts/counter.py Counter fui_counter --style STYLE --click "#add"
```

三个位置参数依次指定 Python 文件、组件名和 JSON UI 命名空间。默认入口是 `App`，默认命名空间取组件名。入口应返回元素树。编译会执行模块顶层代码和指定事件，先检查源码，在可信组件上操作。SDK 调用留在游戏端生命周期内。不要把调用 `show()` 打开窗口的函数当作组件入口。

```python
# -*- coding: utf-8 -*-
from .FormUI import react as React
from .counter import Counter

# 在客户端 UiInitFinished 后注册
React.registerUI('Counter', 'fui_counter', controller=Counter)

# 在需要显示时打开
root = React.showUI('Counter', isHud=False, props={'initial': 0})
# 挂载完成后可查询 root.getElementById('add')
# 在需要关闭时调用 React.closeUI('Counter')
```

注册名 `Counter` 供 showUI 和 closeUI 使用。`fui_counter` 必须与构建命名空间一致，二者相同可以省略第二项。controller 传已导入的组件或 `React.UI` 子类。独立界面与 HUD 共用资源，切换模式前先关闭并等销毁。

## 编译类组件

下面保存为 `behavior/scripts/profile.py`。普通函数组件同样适用。需要每个窗口独立的控制器实例、额外字体映射或组件样式时可使用类。

```python
# -*- coding: utf-8 -*-
from .FormUI import react as React

class Profile(React.UI):
    css = u'.save { padding: 6px; background: #23755d; color: white; }'

    def render(self, props):
        name, setName = React.useState(props.get('name', u'玩家'))

        def save(event):
            if props.get('onSave'):
                props['onSave'](name)

        return React.h('div', None,
            React.h('input', {'id': 'name', 'value': name,
                              'onInput': lambda event: setName(event.value)}),
            React.h('button', {'className': 'save', 'id': 'save', 'onClick': save}, u'保存'))
```

```console
python -B tools/compile_react.py behavior/scripts/profile.py Profile
```

```python
from .profile import Profile
from .FormUI import react as React

def saveName(value):
    print(value)

React.registerUI('Profile', controller=Profile)
React.showUI('Profile', props={'name': u'小明', 'onSave': saveName})
```

## 样式、资源和多状态采样

- 入口模块已有 CSS 字符串可传 `--style STYLE`。类的 `css` 自动加载，无需重复指定。第三方库使用其发布的 CSS 和对应元素树，保留 class、data、aria 属性和嵌套结构。
- 本地 CSS 文件可按顺序追加 `--root web --css web/vendor/styles.css --css web/custom.css`。相对 @import 和图片从引用所在文件解析。img 路径相对资源根。把字体名称映射到已有的本地字库。构建图片需要 PyQt5，额外资源用 `--asset icons/check.svg`。
- 多种宽高用 `--size 520x256 --size 800x450`，动画用 `--at 0.5`。JSON 属性样本用 `--props` 传入对象或对象数组。多页用 `--click "#tab1" "#tab2"` 顺序采样，确保按钮可命中，回调不会调用游戏或产生外部副作用。超出预置容量时保留原有运行时补建逻辑。

## 拖动面板

在容器上设置 `draggable`。省略 `dragBoundary` 可自由移动，`screen` 限制在当前 React 挂载区域内，`parent` 限制在父元素的外接矩形内。超出边界尺寸的面板可以在两端之间移动。限制和命中都使用变换后的位置。

```python
def Dashboard(props):
    position, setPosition = React.useState((24, 18))

    def savePosition(event):
        setPosition((event.x, event.y))

    return React.h('div', {
        'className': 'card',
        'draggable': True,
        'dragBoundary': 'screen',
        'style': {'position': 'absolute', 'left': position[0], 'top': position[1],
                  'width': 160, 'height': 92},
        'onDragEnd': savePosition
    }, u'拖动面板')
```

- 位移超过 3 个 UI 单位后开始拖动，轻点子按钮仍能点击。输入框、滑条和内层滚动区保留各自的手势。嵌套面板优先移动最内层。可通过 `onDragStart` 的 `event.preventDefault()` 取消启动。
- `onDrag` 在位置变化时触发，`onDragEnd` 在成功拖动后触发一次。取消手势时恢复起点并触发 `onDragCancel`。事件的 `x`、`y` 是外接矩形左上角相对挂载点的坐标，`deltaX`、`deltaY` 是从起点算起的位移。指针坐标使用 `clientX`、`clientY`。嵌套或旋转面板写回 CSS 时应换算到父级局部坐标。
- 默认在当前节点生命周期内记住位移，滑动时无需逐帧调用状态更新。上例在根级绝对定位容器上把结果写回状态。关界面后仍需保留位置时，在业务层保存并在下次打开时传入。
- `tools/react_ui` 也支持 JSX 中的 `<div draggable dragBoundary="screen" onDragEnd={({ x, y }) => savePosition(x, y)} />`。在组件内定义 `function savePosition(x, y) { setPosition({ x, y }) }` 和对应的 `useState`。事件只解释转换器支持的指令。

## OpenGL 视觉效果

在 CSS 中使用标准属性。Python 行内样式也可以写 `backdropFilter`、`mixBlendMode`、`perspectiveOrigin` 等驼峰名称。运行时和预编译界面需要同一版 FormUI 脚本、材质和 GLSL 资源。

```css
.card {
    background: rgba(255, 255, 255, .12);
    border-radius: 18px;
    backdrop-filter: blur(6px) saturate(145%) contrast(105%);
    -fui-refraction: .38;
    -fui-thickness: 14px;
    -fui-dispersion: .08;
    -fui-highlight: .75;
    transition: backdrop-filter .2s, -fui-refraction .2s;
}
.card:hover {
    backdrop-filter: blur(9px) saturate(170%) contrast(105%);
    -fui-refraction: .55;
}
```

- 四个 `-fui-` 属性是 FormUI 扩展，分别控制边缘折射、折射带宽、色散和高光。Python 行内样式也接受 `'glass': {'refraction': .38, 'thickness': 14, 'dispersion': .08, 'highlight': .75}`。需要过渡时使用单独的 CSS 属性。
- `-fui-refraction` 同时作用于游戏场景和同一 React 根内先绘制的二维文字、色块、边框、渐变、软阴影以及已绑定贴图的图片。玻璃的内容和后绘制的控件保持清晰。玻璃移动时按重叠范围更新下层图元，原图元只绘制一次。形变期间可能增加文字分组数量，空间不足时优先保留文字。
- 对本地 PNG 和已栅格化的 SVG，Python 编译器会生成对应的 `entity/fui_image_*.entity.json`，直接挂载时也要带入同一份 assets 映射。没有实体绑定的原生图片、物品、独立纸娃娃、透视投影图元和其他根的内容保持原样。一个图元与多块玻璃相交时使用绘制顺序最靠上的一块。
- `backdrop-filter` 的模糊、调色和噪声位移读取游戏场景，不读取其他 JSON UI 控件的帧缓冲。对元素自身使用 `filter`。模糊和投影按绘制对象处理，混合模式依据已知背景颜色计算。复杂重叠和透明组的结果与浏览器可能有差异。
- 支持 `conic-gradient`、`repeating-conic-gradient`、`perspective`、`rotateX`、`rotateY`、`rotate3d` 和 `matrix3d`。文字和自绘面板使用透视投影，原生图片依靠纹理像素尺寸近似分片。层序仍由 UI 绘制顺序决定。
- `url(#fx)` 引用元素树中的 SVG filter。外部文件用 `url("./filters.svg#fx")`，编译器打包可识别的滤镜声明。支持常用颜色矩阵、高斯模糊和投影，场景支持噪声位移和边缘高光近似。任意 SVG 图像处理图仍需单独评估。
- 彩色图片的反色、色相和饱和度等调整优先使用编译器按状态生成的贴图。用 `--at`、`--props` 和 `--click` 覆盖要使用的状态。直接挂载时带入同一份 assets 映射。未采样或没有本地源文件的图片只能使用原生乘色、置灰等能力。构建不需要浏览器。

## 交付和对照

1. 同一构建命令追加 `--check` 核对 JSON UI、资源清单和贴图。保留行为包 Python 组件及依赖。资源包保留 `ui/formui_generated/react/<命名空间>.json`、`ui/_ui_defs.json` 新条目、生成的 `textures/formui_react/<命名空间>/`、图片折射用到的 `entity/fui_image_*.entity.json` 和库已有资源。目标包不同可用 `--resource-pack` 指定。发布包无需开发工具。
2. 用完全相同的元素、属性、CSS、资源映射、视口、时间和操作顺序对照 `React.show(...)` 与 `React.showUI(...)`。比较文本、控件坐标、裁剪、图层、着色器参数、命中、状态和关闭后清理。截图应固定背景、缩放与时间，区分原生像素、压缩截图和离线指令的证据。不要把动态创建数减少当成外观一致的证明。
3. 若注册后没有画面，先核对运行时包版本、命名空间、controller、资源清单、控件路径以及客户端报错。

更多用法见[编译参数](https://modsapi.nekoawa.com/docs/extra_lib/FormUI/react-compiled/)与[独立示例工程](https://modsapi.nekoawa.com/docs/extra_lib/FormUI/examples/)。展示页需要先组装示例工程，加载这对包后在聊天中发送 `test`。
