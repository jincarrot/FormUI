# FormUI React JSX 转换库

把 JSX 源码字符串转换成网易 JSON UI。转换器在本地运行，不需要启动浏览器服务，不会运行输入的 JavaScript。游戏里由 FormUI 的 Python 渲染器创建控件、处理事件和动画。

## 导出已挂载的 DOM

页面用第三方库或自定义元素时，等界面完成渲染后调用 `capture`。它输出可以序列化的宿主元素树。绑定回调时返回事件名和游戏端注册名，网页上的函数对象不会写入 JSON。

```js
import FormUIReact, { capture } from './index.mjs'

const stylesheet = document.querySelector('style')?.textContent || ''

const tree = capture(document.querySelector('#app'), element => {
    if (element.id === 'save') return {onClick: 'saveSettings'}
})
const text = JSON.stringify(tree)
const result = FormUIReact.compile(tree, {namespace: 'my_page', css: stylesheet})
```

可以使用 `result.jsonUI` 走已有的注册流程，调用 `React.showUI('my_page', options={'events': {'saveSettings': save}})`。导出体积上限仍为 256 KiB。也可将 `text` 保存为 `tree.json`。在客户端给 `options.events.saveSettings` 提供 Python 函数。样式表单独传给 `React.show(tree, css, options)`。涉及图片、SVG 和导入的 CSS 时参见[资源打包步骤](../../docs/react.md#将本地样式和图像打包)。`capture` 记录当前 DOM 状态，动态行为由游戏端的交互绑定负责。

## 直接使用

打开 [index.html](index.html) 查看离线示例。左侧可编辑 JSX 和 CSS，也可导入文件。右侧可查看实际 JSON UI、解码后的组件数据和接入代码。勾选「生成 HUD 调用」会改变 Python 调用示例，同一份界面文件可用于两种模式。

使用自己的网页时只需引入 [formui-react.js](formui-react.js)。文件内已包含 JSX 解析器和许可。

```html
<script src="./formui-react.js"></script>
<script>
    const source = `import { useState } from 'react'

    export default function App() {
        const [count, setCount] = useState(0)
        return <button onClick={() => setCount(n => n + 1)}>
            点击次数 {count}
        </button>
    }`
    const ui = FormUIReact.toJSONUI(source, {
        namespace: 'fui_counter',
        css: 'button { width: 120px; height: 32px; border-radius: 8px; }'
    })
    const json = JSON.stringify(ui, null, 2)
</script>
```

### ES Module

将 `index.mjs` 和 `formui-react.js` 放在同一目录。支持默认导入和按名导入。

```js
import { compile, toJSONUI, stringify } from './index.mjs'

const result = compile(source, { namespace: 'fui_counter', entry: 'App', css })
```

### Node.js

库可以直接通过目录引用，也可将该目录作为本地依赖安装。已打包版本不需要安装 React 或 Babel。

```js
const fs = require('node:fs')
const FormUIReact = require('./tools/react_ui')

const source = fs.readFileSync('App.jsx', 'utf8')
const css = fs.readFileSync('style.css', 'utf8')
const result = FormUIReact.compile(source, { namespace: 'fui_counter', css })
fs.writeFileSync('resource/' + result.uiDef, JSON.stringify(result.jsonUI, null, 2))
```

| 方法 | 返回值 |
| --- | --- |
| `toJSONUI(source, options)` | 可直接序列化的 JSON UI 对象 |
| `stringify(source, options, space = 2)` | JSON 字符串，传 0 可取消缩进 |
| `compile(source, options)` | 包含 `jsonUI`、`namespace`、`fileName`、`uiDef`、`entry` 和 `components` 的对象 |

所有选项均可省略。`namespace` 默认是 `fui_app`，最多 64 个英文字母、数字或下划线，首位不能是数字。`entry` 默认优先选择默认导出，再选择 `App` 或第一个组件。`css` 用于传入样式表。语法错误和不支持的结构会抛出异常，遇到源码节点时包含行列位置。

## 接入游戏

1. 把 [fui_profile.json](example/fui_profile.json) 放到资源包的 `ui/fui_profile.json`。其他界面使用转换结果的 `uiDef` 路径。
2. 在资源包 `ui/_ui_defs.json` 的 `ui_defs` 数组中追加 `"ui/fui_profile.json"`，保留原有条目。加载 FormUI 的行为包与资源包。
3. 在客户端 `UiInitFinished` 后注册。下面三次调用分别放在初始化、打开和关闭的时机。

```python
# -*- coding: utf-8 -*-
from .FormUI import react as React

# 界面初始化后注册一次
React.registerUI('fui_profile')

# 在按钮回调等位置打开
root = React.showUI('fui_profile', isHud=False, props={'title': u'探险手册'})

# 在需要时关闭
# React.closeUI('fui_profile')
```

也可以给命名空间取别名，并传入包含 `isHud` 的字典。

```python
React.registerUI('profile', 'fui_profile')
root = React.showUI('profile', {'isHud': True, 'props': {'title': u'采集进度'}})
```

- `registerUI(name, namespace=None)` 将名称与导出文件中的命名空间绑定。相同注册可重复调用。命名空间参数不带文件路径或 `.screen` 后缀。
- `showUI(name, isHud=False, props=None)` 返回 React 根节点。普通模式用 `PushScreen`，HUD 用 `CreateUI` 并传入 `isHud: 1`。现有实例打开时再次用相同模式调用会返回该实例，初始属性保持不变。切换模式前请等待原界面销毁。
- `closeUI(name)` 只关闭指定实例。已关闭或不存在时返回 `False`。普通界面被覆盖时等它回到栈顶再弹出，HUD 直接移除自己的节点。组件内可用 `onClick={closeUI}` 关闭自身。
- 同名注册使用同一份导出文件。普通界面和 HUD 都从 `/panel/react_data` 读取数据。这个文字控件放在 `[-100000, -100000]`，隐藏并关闭本地化。文本由版本标记和 JSON 数据组成，包含组件、样式和受限指令。请保留它和 `content`、`screen`、`hud` 三个定义。
- 游戏端使用 `json.loads` 和固定的指令分支，不调用 `eval` 或 `exec`。导出文件依赖 FormUI 运行时，普通 JSON UI 编辑器只能看到挂载面板和数据标签。库的单份载荷上限为 256 KiB，实际可用长度也受客户端限制。

## 物品渲染

使用 `<item />` 或 `<ItemRenderer />` 显示原生物品图标。两种写法都生成 `item` 标签，CSS 选择器使用 `item`。如果在源文件中定义了同名的 `ItemRenderer` 组件，会优先使用你定义的组件。

```jsx
import { useState } from 'react'

export default function App() {
    const [count, setCount] = useState(12)
    return (
        <div style={{ display: 'flex', gap: 8 }}>
            <item itemName="minecraft:diamond" count={count}
                  isEnchanted={count >= 16} onClick={() => setCount(n => n + 1)} />
            <ItemRenderer itemName="minecraft:diamond_pickaxe"
                          isEnchanted durability={72} maxDurability={100} />
        </div>
    )
}
```

也可以在游戏里用 `React.showUI('inventory', props={'stack': itemDict})` 传入背包物品，组件接收 `function App({ stack })`，返回 `<item item={stack} />`。字典支持 `newItemName`、`newAuxValue`、`enchantData`、`modEnchantData`、`userData` 和 `count` 等。标签上指定的 `itemName`、`auxValue`、`isEnchanted` 等属性可以覆盖字典里的值。

- 数量默认 1，大于 1 显示角标，小于等于 0 隐藏物品。需要显示耐久条时，传入剩余耐久 `durability` 和实际耐久上限 `maxDurability`。
- 用 `width`、`height` 调整图标区域，默认 32 × 32。图标保持正向，不随 CSS 旋转或渐变透明。物品标签不放子元素。
- 请同步更新游戏端 FormUI 脚本和 `ui/fui_react.json`。[完整示例](example/profile.js) 包含输入框、钻石计数、附魔效果和耐久条。

## 字体与符号

JSX 可以直接传 `fontFamily`，CSS 可写 `font-family: MinecraftTen, "Noto Sans SC", sans-serif`。游戏端按字符回退，中文与符号可和英文字体混排。

```jsx
<span style={{ fontFamily: 'MinecraftTen', fontSize: 20 }}>FormUI 42 ✦ 冒险者 ⚔</span>
```

随新版 FormUI 提供 MinecraftTen、Pixelify Sans、Silkscreen 和 Noto Sans SC。导出的 JSON UI 保存字体名称，实际字形来自游戏端的资源包。支持 Unicode 18.0 的单色标点和符号。可编辑输入内容沿用网易原生字体。

## 可用语法

- 支持单段 JSX、函数组件、箭头组件、默认导出、Fragment、同文件子组件、props、简单解构和默认值、局部常量、对象、数组、模板字符串、数组 `map`、三元表达式和短路条件。
- 支持 `useState`、直接赋值、函数式更新、命名回调、事件中的 `if`、`preventDefault()`、`stopPropagation()` 和 `closeUI()`。输入事件可用 `event.target.value` 或 `event.value`。
- [输入框示例](example/profile.js) 演示了受控输入、计数和关闭。输入框外观可用 CSS 设置背景、边框、圆角、内边距、文字颜色及字号，`maxLength` 指定长度上限。编辑中的光标和输入法由网易管理。原生输入区不随 CSS 做任意角度旋转。
- 使用 FormUI 已实现的 CSS 属性。组件内支持 `style={{ backgroundColor: '#183445' }}`、`className` 和 `<style>`。图片使用资源包路径。
- 这是 React JSX 的可导出子集。不会加载外部模块、访问 DOM、请求网络或执行任意 JavaScript。暂不支持类组件、其他 Hook、异步操作、对象展开和递归组件。运算使用简单数据类型，避免依赖 JavaScript 的隐式类型转换和对象引用比较。数组 `map` 最多处理 2048 项。

## 维护库

在本目录执行 `npm install` 和 `npm run build` 可从 [src/compiler.js](src/compiler.js) 重新生成单文件库及示例 JSON。解析器采用 [@babel/parser 7.29.17](vendor/babel-parser.LICENSE.txt)。网页、JS 库和构建依赖均放在开发工具目录，游戏包只需要导出的 JSON UI 以及 FormUI 本身。
