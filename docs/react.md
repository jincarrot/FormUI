# 用 Python 组件和 HTML 写界面

这个模块运行在网易 ModSDK 客户端的 Python 2.7 环境。把 FormUI 的行为包和资源包一起加载，在 `UiInitFinished` 后打开界面。

发布时推荐[预编译 Python 组件](react-compiled.md)，通过 `React.registerUI(name, controller=App)` 绑定原生控件。开发时可以直接调用 `React.show()`。两种入口共用布局、绘制和交互实现。JSX 项目可用 [formui-react-compile](../.agents/skills/formui-react-compile/SKILL.md) 移植组件。后续可写 DOM 接口见[设计记录](react-compiler-design.md)。

## 导入标准 React JSX

[JS 转换库和离线编辑器](../tools/react_ui/README.md) 支持函数组件、`useState`、输入事件、条件渲染和 CSS。把 [示例文件](../tools/react_ui/example/fui_profile.json) 放入资源包的 `ui/`，在 `ui/_ui_defs.json` 的 `ui_defs` 中追加 `"ui/fui_profile.json"`。客户端在 `UiInitFinished` 之后调用。

```python
from .FormUI import react as React

React.registerUI('fui_profile')
root = React.showUI('fui_profile', isHud=False, props={'title': u'探险手册'})

# 需要关闭时调用 React.closeUI('fui_profile')
```

HUD 可用 `React.showUI('fui_profile', {'isHud': True})` 打开。普通界面和 HUD 共用导出文件。屏外标签保存 JSON 格式的组件和交互指令，游戏端通过固定的指令分支解析。具体支持范围见[库文档](../tools/react_ui/README.md)。

## 直接传入网页元素树和样式表

已有浏览器 DOM 时，等组件完成挂载后调用 [capture](../tools/react_ui/README.md)。它会保留自定义标签、类、属性、内联样式和子节点，读取表单的实时值。也可以直接传入 HTML、字典或字典列表。字典使用 `tag / attributes / children` 时按 HTML 初值处理，用 `type / props / children` 时按组件属性处理。

```python
from .FormUI import react as React

def changed(event):
    print(event.target.id, event.target.checked)

tree = {'tag': 'label', 'children': [
    {'tag': 'input', 'attributes': {'type': 'checkbox', 'id': 'sound'}},
    u'音效'
]}
css = """
@layer base, state;
@layer base {
    label { display: inline-flex; gap: 6px; align-items: center; }
    input { appearance: none; border: 1px solid #999; }
}
@layer state {
    label:has(> input:checked) { color: #51d890; }
    input:checked::after { content: "\\2713"; color: #51d890; }
}
"""
root = React.show(tree, css, {'events': {'sound': {'onChange': changed}}})
```

导出 JSON UI 时也可调用 `FormUIReact.compile(tree, {namespace, css})`，然后在游戏端使用 `React.registerUI(name)` 和 `React.showUI(name, isHud=False, options=options)`。若页面含内联 SVG，构建时请使用同一份树以保留图像顺序。超过屏外文本容量时可以用下面的 Python 模块方式加载。

`options.events` 可以用元素 ID 映射处理函数，也可以把树里 `onClick: "save"` 的绑定名映射为 `{'save': save}`。也能显式调用 `React.fromTree(tree, events)`。浏览器中的监听器、组件函数、闭包和运行时产生的 CSS 变量更新需要用 Python 回调或现有 JSX 指令表达，导出的是当前元素状态。引擎不会执行网页脚本。

### 将本地样式和图像打包

构建机安装 Python 3、PyQt5。把浏览器导出的 JSON 保存为 `tree.json`。以下命令在项目根目录运行，输入文件的位置可以自行替换。

```powershell
python tools/compile_react_assets.py web/dist/styles.css --root web --tree tree.json --resource resource --module behavior/scripts/page_data.py
```

[资源生成器](../tools/compile_react_assets.py) 按每份 CSS 的位置读取本地 `@import` 和 `url()`，把 PNG、JPEG 和静态 SVG 写入 `textures/formui_web`。内联 SVG 由 `capture` 保存，构建阶段一同转换。不要将输出目录用于手工编辑的贴图。生成的 Python 模块只有树、原始 CSS 和资源表。省略 `--tree` 可以只生成样式和资源，在游戏里自行传入元素树。

```python
from . import page_data
from .FormUI import react as React

options = dict(page_data.options)
options['events'] = {'apply': {'onClick': lambda event: event.root.close()}}
options['fonts'] = {'Minecraft': 'MinecraftSeven'}
options['media'] = {'hover': 'hover', 'pointer': 'fine', 'prefers-reduced-motion': 'reduce'}
root = React.show(page_data.tree, page_data.css, options)
```

`fonts` 是可选的本地字体替换表，可用 CSS 字体族名或 `@font-face` 源路径作键。上例把网页的 Minecraft 正文字体映射到项目提供的 Seven。默认按 CSS 字体栈逐字回退。触屏可传 `hover: none` 和 `pointer: coarse`。没有构建脚本时，`options` 也可直接传入 `baseUrl`、`stylesheets` 和 `assets`。资源表的键是相对 URL 解析后的路径，值是游戏贴图路径或包含 `texture`、`width`、`height` 的字典。游戏端不联网加载资源。

## 打开展示页

进入加载了示例行为包和资源包的世界，在聊天栏输入小写 `test` 并发送。右上角的关闭按钮可以退出，再次发送即可重开。原有的攻击示例保留。

[服务端入口](../behavior/scripts/showcase_server.py) 会去掉消息两端的空白，仅拦截内容为 `test` 的消息，并通知发送者。[客户端入口](../behavior/scripts/showcase_client.py) 等聊天栏退出后打开界面。只使用渲染器时，无需注册这两个示例系统。也可以在客户端的 `UiInitFinished` 之后直接调用下面的代码。

```python
from . import react_showcase

root = react_showcase.show()
```

[展示页](../behavior/scripts/react_showcase/__init__.py) 默认打开光影。较短的组件示例见 [react_example.py](../behavior/scripts/react_example.py)。

| 标签 | 可以尝试的操作 |
| --- | --- |
| [光影](../behavior/scripts/react_showcase/glass.py) | 切换极光、星云、水波、落日、飞雪、雷达。按住滑轨可在 0～16 px 之间以 0.1 px 为单位调节场景模糊。点「查看原景」暂时关掉光效和模糊，再点「恢复光影」回到之前的设置 |
| [星轨](../behavior/scripts/react_showcase/orbit.py) | 切换速度和星体配色，暂停、续播或重播轨道动画 |
| [频谱](../behavior/scripts/react_showcase/spectrum.py) | 切换三种波形和三档节奏。柱体和倒影通过 CSS 关键帧与负延迟模拟，不采集音频 |
| [航线](../behavior/scripts/react_showcase/route.py) | 按任意顺序点击航点，点击已到达的航点回退，或用「下一站」自动补齐未访问的航点 |
| 交互 | 在旋转过程中点击计数按钮，试试包围盒四角，观察进度条 |
| 图鉴 | 用 HTML 按钮切换 Grid 列数，切换后保留行星选择 |
| [物品](../behavior/scripts/react_showcase/items.py) | 点图标切换钻石、钻石镐和金苹果。右侧可以调整堆叠数量或剩余耐久，开关附魔效果 |
| [字体](../behavior/scripts/react_showcase/fonts.py) | 切换四款字体，查看英文、中文与单色符号混排。点「加粗文字」和「旋转」观察笔画和位置 |

光影页用 `backdrop-filter` 模糊窗口下方的游戏场景。前景动画由[一个纸娃娃着色器](../resource/shaders/glsl/fui_showcase_aurora.fragment)绘制，水波模拟光纹，不会改变世界里的方块。把滑块调到 0 可以只看动态光效。

自定义光效用 `paper-doll` 的 `src` 指定实体标识，`uniforms` 传入两个四维向量。渲染器将位置、变换、宽高比和透明度写入前两组参数，组件的两个向量依次写入第三和第四组。光影页只更新这两组参数来切换背景。每个同时显示的自定义光效要独占一个实体标识，不占文字的 192 个编号。

## 写一个组件

```python
# -*- coding: utf-8 -*-
from .FormUI import react as React

h = React.createElement

def Counter(props):
    count, setCount = React.useState(0)

    def add(event):
        setCount(lambda old: old + 1)

    return h('div', {'className': 'page'},
        h('div', {'className': 'card'},
            h('span', {'id': 'count'}, u'数量 %d' % count),
            h('button', {'onClick': add}, u'增加'),
            h('button', {'onClick': lambda event: event.root.close()}, u'关闭')))

css = """
.page {
    display: flex;
    align-items: center;
    justify-content: center;
    height: 100%;
    color: white;
    font-size: 11px;
}
.card {
    display: flex;
    align-items: center;
    padding: 14px;
    gap: 12px;
    border-radius: 8px;
    background: rgba(28, 38, 55, .83);
    backdrop-filter: blur(5px);
}
#count { transform: rotate(-8deg); }
button { border-radius: 4px; padding: 6px 10px; }
button:active { background-color: #60e6c2; }
"""

def show():
    return React.show(Counter, css)
```

项目里已有导入前缀时沿用原前缀。比如可直接导入 `FormUI.lib` 的项目也能写 `from FormUI import react as React`。

- `React.h` 是 `React.createElement` 的简写。第一个参数可以是标签名或组件函数，第二个参数是属性字典，之后是子元素。省略字典时可以写 `h('span', u'文字')`。
- 函数组件接收一个字典，`props['children']` 保存子元素。函数可以返回元素、列表、文本或 `None`。用 `h(React.Fragment, None, ...)` 组合多个子元素。
- 同一层的列表子项使用不同的 `key`。例如 `[h(Row, {'key': item['id'], 'item': item}) for item in items]`。未指定时按类型和位置区分。调换顺序后，使用稳定 `key` 的组件可以保留状态。
- `style` 可以是 CSS 字符串、字典或二者的列表。字典可以写 `fontSize` 或 `font-size`。普通数字长度以界面单位计算，`opacity`、`flexGrow` 等保留数值语义。

## 直接用 HTML

```python
def close(event):
    event.root.close()

content = React.html(u"""
    <style>
        .box { margin: 12px; padding: 10px; background: #22304e; color: white; }
        .box > button { margin-left: 8px; }
    </style>
    <div class="box">
        <span style="transform:rotate(12deg)">已保存</span>
        <button onclick="close">关闭</button>
    </div>
""", {'close': close})

root = React.show(content)
```

根元素可以直接传 HTML 字符串。组件内部的普通字符串按文本绘制，要嵌入 HTML 时使用 `React.html`。事件属性仅从传入的回调表查找函数。脚本标签不执行，图片使用资源包路径，例如 `<img src="textures/ui/white_bg" width="20" height="20">`。用 `h('paper-doll', {'src': 'minecraft:cow', 'params': {'init_rot_y': 30}, 'width': 80})` 显示纸娃娃。

## 挂载、更新和卸载

| 调用 | 用途 |
| --- | --- |
| `root = React.show(element, css)` | 打开独立页面，页面关闭时自动卸载 |
| `root = React.render(element, args, css)` | 在现有 Custom 的 `onCreate(args)` 里挂载 |
| `root = control.render(element, css)` | 挂到 `Screen.getUIStructure().getControl(path)` 返回的控件上 |
| `root = React.createRoot(native, screenNode)` | 明确指定原生父控件和 ScreenNode，随后调用 `root.render(element, css)` |
| `root.render(element, css=None)` | 复用挂载点，省略 CSS 沿用上次样式表 |
| `root.refresh()` | 外部普通变量变化后重新执行组件 |
| `root.querySelector('.card')` 和 `root.getElementById('count')` | 读取本次布局节点，更新后重新查询 |
| `root.scrollTo('list', top=32)` | 设置可滚动元素的偏移 |
| `root.unmount()` 或 `root.close()` | 释放原生控件、标识、订阅及后处理。独立页面回到顶层后退出 |

`React.render` 每次调用都会创建一个独立挂载点。重复更新同一界面应保存返回的 `root`。在 FormUI Custom 或 Group 子控件销毁时，关联根随之卸载。外部场景也可以主动调用 `unmount()`。

## 状态与事件

`React.useState(initial)` 返回当前值和设置函数。设置函数接受新值或根据旧值返回新值的函数。同一个事件中的更新合并到事件结束时绘制。Hook 应始终按同一顺序调用。

`React.useObservable(source)` 会在组件里订阅现有 FormUI Observable。更新回调期间使用传入的新值。也可以直接把 Observable 放进文本子元素或标签的样式字典。组件移除后取消不再使用的订阅。

`React.useRef(value)` 返回持久的 `ref.current`。`React.useEffect(callback, dependencies)` 在控件更新后执行，回调可返回清理函数。依赖改变和卸载时清理，空列表表示仅首次挂载时执行。省略依赖时每次组件重新执行后调用。

透明按钮覆盖交互元素的轴对齐包围盒。事件先按绘制顺序从上到下查找，再用逆矩阵、圆角和祖先裁剪区判断命中。旋转后包围盒的空角不触发元素的点击。原生按钮仍可能吞掉到其他独立界面的触摸。

- 支持 `onClick`、`onMouseDown`、`onMouseUp`、`onMouseMove`、`onMouseEnter`、`onMouseLeave`、`onMoveIn`、`onMoveOut` 及触摸开始、移动、结束、取消。点击支持 `onClickCapture`、冒泡和 `event.stopPropagation()`。
- 拖动期间，`onTouchMove` 和 `onMouseMove` 继续发给按下时的目标。触屏使用原生回调。PC 键鼠下，`React.show` 通过 `PushScreen` 打开界面，按住可拖动元素时读取 `GetMousePosition`。该接口在其他宿主界面上可能无法取得有效坐标。自定义滑块可以在 `onTouchMove` 里调用 `event.preventDefault()`，防止同时滚动外层列表。
- [光影滑块](../behavior/scripts/react_showcase/glass.py) 在 `onTouchStart` 和 `onTouchMove` 中按 `event.localX` 更新数值。`onTouchEnd` 只调用 `event.preventDefault()`，避免松手时用旧位置重复计算或再次触发点击。
- `event.target` 是命中的交互元素，`event.currentTarget` 是当前处理事件的元素。`clientX/clientY` 相对挂载点，`localX/localY` 已换算到当前元素内。`event.nativeEvent` 保存原始参数。
- `onInput`、`onChange` 通过 `event.value` 取得输入。受控输入需要在回调里同步修改 `value` 或 `checked`。可编辑文本由原生输入框接收键盘与输入法。复选框和单选框由点击改变值。点击 `select` 会打开独立选项列表，可用方向键、Enter、Escape 操作。表单的 `onSubmit` 只回调 Python。
- 拖动 `input[type=range]` 时，`onInput` 连续读取步进后的值，松手时 `onChange` 提交变更。受控滑动条可以在 `onInput` 中更新组件状态。用 `writing-mode: vertical-lr` 和 `direction: rtl` 使数值向上增加。
- `event.type` 使用 `click`、`input` 等事件名，原回调名保存在 `event.name`。捕获、目标和冒泡阶段对应 `event.eventPhase` 的 1、2、3。调用 `preventDefault()` 取消默认操作。可在 `onPointerDown` 中调用 `event.currentTarget.setPointerCapture(event.pointerId)`，抬起或取消时自动释放。
- `root.showModal('id')`、`root.closeDialog('id')`、`root.showPopover('id')`、`root.togglePopover('id')` 和 `root.hidePopover('id')` 操作顶层元素。也可使用元素方法。选项面板和弹层独立绘制，模态窗口限制焦点和命中范围。
- `root.keyDown('Tab', shift=False)`、`root.keyUp('Tab')` 和 `root.dispatch('wheel', x, y, {'deltaY': 32})` 可供外部宿主转发输入。一般挂载时已有按键和滚轮监听，卸载时移除。显式 `user-select: text` 或 `all` 可在单个文本节点内选取，`root.getSelection()` 返回所选文字。
- `root.getComputedStyle('#id', '::before')` 返回当前样式副本，元素的 `parts` 保存内部布局节点。伪元素不计入普通元素的兄弟序号。
- 可编辑的 `input` 和 `textarea` 使用透明底的原生编辑区。可以设置 `background`、`border`、`border-radius`、`padding`、`color`、`font-size` 及 `maxLength`。编辑区保留原生字体、光标和输入法，文字不能随控件旋转。

## 过渡和关键帧

在已有的 Python 组件里给按钮设置 `className`，也可以直接写 HTML。两种方式使用同一份样式表。下面的按钮在悬停时变色，点击后暂停，再点继续。

```python
def App(props):
    paused, setPaused = React.useState(False)
    return h('button', {
        'className': 'floating',
        'style': {'animationPlayState': 'paused' if paused else 'running'},
        'onClick': lambda event: setPaused(not paused)
    }, u'继续' if paused else u'暂停')

css = """
@keyframes lift {
    from { transform: translateY(0px) rotate(-8deg); }
    to   { transform: translateY(-12px) rotate(8deg); }
}
.floating {
    margin: 32px;
    background: #8aefd4;
    transition: background-color 180ms ease-out;
    animation: lift 1.2s ease-in-out infinite alternate;
}
.floating:hover { background: #ffc595; }
"""
root = React.show(App, css)
```

- `transition` 在目标样式变化时启动。支持逗号分隔的属性列表和 `all`。中途改目标时，从当前值接续。初次挂载直接应用目标样式。
- `@keyframes` 支持 `from`、`to`、百分比和多段关键帧。缺少的首尾值取自元素样式。`animation` 支持多动画、延迟、次数、`infinite`、正反向及交替、填充和暂停，也可以用对应的 CSS 长属性。时间单位为 `ms` 或 `s`。
- 支持 `linear`、`ease`、`ease-in`、`ease-out`、`ease-in-out`、`cubic-bezier()` 和 `steps()` 的 `start`、`end`、`jump-start`、`jump-end`、`jump-none`、`jump-both`。可过渡的值包括透明度、颜色、显式宽高、位置、圆角、模糊半径、背景位置和尺寸、阴影、边距和变换。变换请保持两端函数的顺序和类型一致，可从 `none` 开始。暂不插值 `auto`、渐变色标或不匹配的变换列表。
- 正角度沿屏幕顺时针旋转。变换不会给布局额外留白，靠近屏幕边缘时可设置 `margin` 或用 Flex 居中。动画帧会更新点击区域。保留同一组件和 `key` 会延续进度，换 `key` 可重播。
- 界面被覆盖时暂停时间轴。卸载会释放动画和纸娃娃标识。只改变旋转、位移、透明度和颜色的帧无需重新排版或执行组件函数。
- 切页时，挂载面板下的图片、按钮和纸娃娃可以复用。每个挂载点最多保留 96 个闲置控件，关闭界面时随面板释放。组件状态仍由组件类型和 `key` 决定，复用原生控件不会保留已卸载组件的状态。

## 物品渲染

`item` 使用网易原生物品控件。可以直接传物品标识，也可以把背包里的一格物品传给 `item` 属性。

```python
from .FormUI import react as React

h = React.createElement

def Inventory(props):
    return h('div', {'style': {'display': 'flex', 'gap': 8}},
        h('item', {'itemName': 'minecraft:diamond', 'count': 16, 'width': 40}),
        h('item', {'item': props['stack'], 'maxDurability': 100, 'width': 40}))

stack = {'newItemName': 'minecraft:diamond_pickaxe', 'newAuxValue': 0,
         'count': 1, 'durability': 72, 'isEnchanted': True}
React.show(h(Inventory, {'stack': stack}))
```

HTML 可写 `<item itemName="minecraft:diamond" count="16" isEnchanted width="40" />`。JSX 使用同名标签或 [ItemRenderer](../tools/react_ui/README.md#物品渲染)。物品没有子元素，需要自定义底框或角标时可以用 `div` 包裹。

| 属性 | 用法 |
| --- | --- |
| `item` | 物品标识字符串或网易物品信息字典。直接写在标签上的属性优先 |
| `itemName`、`auxValue` | 物品标识和附加值。也支持 `newItemName`、`newAuxValue`，附加值默认 0 |
| `isEnchanted`、`userData` | 开关附魔光效、传入物品自定义数据字典。未指定开关时根据 `enchantData` 和 `modEnchantData` 判断 |
| `count` | 默认 1。大于 1 时在右下角显示数量。数量小于等于 0、空物品或空气保留布局，隐藏图标和角标 |
| `durability`、`maxDurability` | 同时提供剩余耐久和正数上限时，底部按两者的比例显示耐久条。示例中的 100 是演示刻度，实际使用时传入对应物品的上限 |

默认大小为 32 × 32，长方形区域内按短边居中。可设置 `width`、`height`、`onClick` 等，数量文字沿用纸娃娃字库，可用 `color` 和 `font-size` 调整。单独改变数量或耐久时复用已有图标。原生物品图标可移动和缩放，保持正向显示，不支持按 CSS 角度旋转或半透明淡入淡出。该控件只负责展示，点击不会自动修改背包。

## 字体和符号

普通文本、按钮、只读值、输入框占位文字和物品数量都可以用 `font-family`。可编辑输入框将键盘和输入法交给屏外 1 × 1 原生编辑框。可见文字、`::placeholder` 和 `caret-color` 由 React 渲染器绘制。

```python
h = React.createElement
title = h('div', {'style': {
    'fontFamily': 'MinecraftTen, "Pixelify Sans", sans-serif',
    'fontSize': 20,
    'color': '#8aefd4'
}}, u'Lv. 12  ✦  冒险者  ⚔')
```

```jsx
<span style={{ fontFamily: 'MinecraftTen', fontSize: 20 }}>FormUI 42 ✦ 冒险者</span>
```

```css
.title { font-family: MinecraftTen, "Noto Sans SC", sans-serif; }
.badge { font: bold 14px/1.4 "Pixelify Sans", sans-serif; }
.score { font-family: Silkscreen; }
.body { font-family: "Minecraft Seven v2", "Noto Sans SC", sans-serif; }
.column { writing-mode: vertical-rl; text-orientation: mixed; inline-size: 8em; }
```

字体名忽略大小写、空格、连字符和下划线。`MinecraftTen`、`Minecraft Ten`、`minecraft-ten` 和 `MC_TEN` 指向同一款字体。HTML 也可以写 `<font face="MinecraftTen">FormUI</font>`。字体样式向子元素继承，按每个字符依次查找指定字体，找不到时使用基础字库。因此可以直接写中英文混排的一段话。测宽、换行和绘制使用相同的字体与字宽。

基础字库保留原有 7,550 个字形，新增 9,381 个字符，覆盖 [Unicode 18.0 的 P 和 S 两类](https://www.unicode.org/Public/18.0.0/ucd/extracted/DerivedGeneralCategory.txt) 共 9,620 个标点和符号。例如 `✦ ✓ ✔ ✖ ⚔ ⛏ ⚡ ❤ ♫ 🚀`。可直接写入文本或在 HTML 中使用 `&#x1F680;`。单色符号跟随文字颜色，忽略 U+FE0E、U+FE0F 显示变体。没有彩色 Emoji、组合序列合成或复杂文字塑形。字库范围外的字符仍显示为方框。

默认平滑字体为 Noto Sans SC Regular，`Noto Sans` 也指向这套基础字库。附加字体包括 MinecraftTen、MinecraftSeven、Pixelify Sans 和 Silkscreen。`MinecraftSeven` 与 `Minecraft Seven v2` 使用同一套字形。两款 Minecraft 字体均由项目提供。另加字体或裁剪字库见[字库生成说明](react-fonts.md)。

## 文字和材质

这个渲染器的显示文字统一由 **网易纸娃娃和着色器** 绘制。无需选择文字控件类型。普通文本、按钮、只读值和旋转文字使用相同的排版与图集。输入框的文字、光标和选区由 FormUI 自绘。隐藏的原生控件接收系统输入法内容，单行框和多行框分开处理。手机端在多行框按回车换行，双击选词后可拖动两端手柄实时调整选区。

- [高清字库](../resource/textures/ui/fui_fonts) 使用三张图集，前两张为 4096 × 2048，第三张为 1024 × 2048。每格 32 × 32 像素，保留 64 × 64 个采样点。排版使用 26 像素字号基准，原有内容不需要改字号。
- 每个像素记录 2 × 2 个采样点的覆盖率。RGB 依次保存左上、右上、左下，A 保存四点均值。着色器用 `4A - R - G - B` 还原右下。请保留 PNG 的四个通道，避免调色、预乘透明度或有损压缩。
- 桌面 OpenGL 和 OpenGL ES 3.0 以上按屏幕像素覆盖范围过滤笔画。小字号直接读取 A，放大后逐步使用四个采样点，旋转或缩放时自动调整。旧版 OpenGL ES 使用固定采样宽度。
- 每个纸娃娃画同一行、同一段内最多 8 个非空白字形。每个字形可以独立选图集，同一段里的字体回退不会额外拆组。位置按 1/64 em 量化，字形中心与组首距离达到 8 em 时另起一组。每组占用一个实体标识。连续 24 个字在不换行且字距正常时需要 3 组。换行、分标签或不同样式会拆组。
- `SetEntityUIExtraUniforms` 按实体标识共享参数。随包提供 192 个标识，所有新界面共同使用。文字先分配，圆角和渐变面板可复用剩余标识。同组只写变化的向量。滚动区外完全不可见的文字组不提交。标识不足或接口失败的文字组不会显示，原因写入 `root.warnings` 并打印一次。
- 这 192 个实体共用 [entity.material](../resource/materials/entity.material) 中的 `fui_react_label`。实体的 `materials.default` 与这个材质名对应。原版高、低画质配置都加载 `materials/entity.material`，无需在 `common.json` 另行注册。
- 从旧版升级时同步更新 React 脚本、三张图集、192 组配套的行为包和资源包实体定义、[渲染控制器](../resource/render_controllers/fui_react_label.render_controllers.json)、材质、[顶点着色器](../resource/shaders/glsl/fui_react_label.vertex)和[片元着色器](../resource/shaders/glsl/fui_react_label.fragment)，再重新加载资源包。自定义光效仍可使用原来的单纹理控制器。文字实体只用于界面，无需在世界中生成。

## 样式范围和已知限制

| 范围 | 当前实现 |
| --- | --- |
| 样式 | 层叠层、嵌套规则、`@supports`、`@media`、本地导入、属性和结构选择器、`:is()`、`:where()`、`:not()`、`:has()`、变量继承与循环处理 |
| 尺寸 | 像素、百分比、字体与视口单位、嵌套 `calc`、`min`、`max`、`clamp` 及内容尺寸关键字 |
| 排版 | Flex、Grid、逻辑边距、网格区域与跨格、表格共用列宽、绝对定位包含块、固定定位、滚动容器内的粘性定位 |
| 绘制 | 多层背景与内外阴影、文字阴影、线性与径向渐变、sRGB 混色、描边、图片适配、蒙版贴图、二维变换、亮度与对比度 |
| 控件 | `appearance: none`、表单初值与受控值、标签联动、必填校验、折叠面板、顶层弹窗与下拉框、指针捕获 |
| 伪元素 | `::before`、`::after`、`::marker`、`::placeholder`、`::backdrop`、WebKit 滑动条、进度条和滚动条部件、对应的 Mozilla 滑动条与进度条别名 |
| 裁剪 | `overflow` 和 `clip-children` 使用原生矩形裁剪。基础裁剪路径用于局部贴图和命中检测。滚动支持拖动、滚轮和到达边界后传递给外层 |
| 毛玻璃 | `backdrop-filter: blur(5px)` 使用[场景后处理](../resource/shaders/glsl/fui_react_blur.fragment)。每个区域一个处理步骤，卸载或界面被覆盖时关闭 |

仍有以下边界需要在目标界面核对。

- 行内混排、双向与竖排文字、自动网格和表格边框冲突处理采用简化布局。普通图片不能精确表示剪切变换。
- 路径裁剪以有限数量的水平条带近似轮廓。原生子面板仍使用轴对齐矩形。贴图遮罩主要用于纯色填充，复杂遮罩合成、整棵子树的滤镜与混合效果不等同浏览器。盒阴影和文字模糊采用近似采样。
- 自绘输入光标以文本末端为准，原生输入法组合态和中间插入位置无法逐帧对应。一次跟踪一根活动指针。键盘事件依赖当前界面收到的网易回调。
- 本地静态 SVG 在构建时转为 PNG。没有浏览器脚本环境、远程资源加载、Canvas 或音视频。场景模糊无法保证覆盖其他 UI 图层。

旧版星轨、旋转按钮和网格示例已在网易 PC 3.10.0.467018、OpenGL、Python 2.7.13 环境中验证。新版聊天入口、光影滑块、频谱、航线、物品页和三图集字体待实机确认。触屏和 RenderDragon 尚未验证。

合并到其他模组时，同时带上 `ui/fui_react.json` 及其依赖、`materials`、`shaders`、字库、客户端实体、模型与渲染控制器。若已有 `_ui_defs.json`、`materials/entity.material` 或 `materials/postprocess.material`，请保留原文件的内容并合并相应条目。旧版若在 `common.json` 中注册了 `materials/fui_react.material`，只移除这一项。
