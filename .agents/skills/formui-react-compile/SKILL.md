---
name: formui-react-compile
description: 为网易 Minecraft 的 FormUI React 从需求设计 React 网页，或将已有 JSX、TSX 和 CSS 移植为等价的 Python 组件，使用项目工具预编译 JSON UI 和资源并接入游戏。适用于新界面、HUD、第三方组件库移植和已有界面重编译。新设计未指定风格时默认采用 OreUI。
---

# 从 React 网页到 FormUI React 游戏界面

默认走完 **React 网页设计 → JSX 等价移植 → 离线预编译 → 游戏内注册与使用**。已有 JSX 就从核对原页面开始，已有 FormUI React 组件就从需要变更的阶段开始。用户只要求其中一步时按指定范围交付。保留原始网页和已有 Python 业务逻辑。

先定位宿主的行为包、资源包、客户端初始化入口和配套 FormUI 工具。本仓库根目录在技能目录的 `../../..`。核对 `tools/compile_react.py`、`behavior/scripts/FormUI/react/__init__.pyi` 和实际运行时版本。沿用项目的模块路径、文件分类、命名和代码风格。网页源码、依赖和设计资源放独立开发目录，避免把前端工程或测试代码放进发布包。

## 1. 用 React 设计网页

- **新界面未指定风格时，默认采用 [OreUI 中文文档](https://katorly.dev/OreUI/zh-CN/) 的风格。** 优先使用 `@oreui-web/react` 与对应版本的 CSS，按[组件目录](https://katorly.dev/OreUI/zh-CN/docs/overview/)选取控件。用户指定的视觉语言、现有页面、设计稿和组件库优先。默认风格只影响设计，不改变 FormUI 的全局样式。
- 在现有前端工程或独立的 `web/` 目录写出可运行的 React JSX/TSX、CSS 和本地资源。让页面能用示例 props 完成实际操作。按用途设计独立界面或 HUD 的尺寸、层级、滚动、关闭方式及鼠标、触摸和键盘操作。覆盖相关的选中、禁用、加载、空数据和错误状态。
- 记录入口、样式导入顺序、字体、资源路径、代表性视口和操作前后的期望结果，作为移植对照。网页可在设计阶段预览。**编译时不启动或依赖浏览器**，也不依赖开发服务器、网页截图或在线资源。
- 默认风格的完整例子见 [OreUI 计数器](references/oreui.md)，包括 React 源码、第三方组件展开、Python 对照、构建命令与调用入口。

## 2. 把 JSX 移植为等价的 FormUI React

1. 由执行此技能的助手阅读源码并写入行为包 Python 模块。沿组件依赖核对实际输出的标签、嵌套、插槽、类名、`data-*`、`aria-*` 和状态属性。遇到 Web Components、Portal、CSS-in-JS 或浏览器测量，查清生成的元素、样式和事件，在应用组件中用通用能力还原。禁止给渲染器添加按库名判断的分支或硬编码第三方控件样式。
2. 保留组件边界、props、children、列表 key、条件渲染和 Hook 顺序。使用函数组件或 `React.UI.render(self, props)`，用 `React.h('div', props, *children)`、`React.h(Child, props)` 和 `React.Fragment` 构造树。依据公开接口转换 `useState`、`useRef`、`useEffect`。函数式更新可写成 `setCount(lambda old: old + 1)`。
3. 将事件绑定为 Python 回调，循环回调用默认参数固定当前项。区分受控值与初始值、连续输入与提交。按实际事件读取 `event.value`、`event.checked` 等字段，将第三方自定义事件转换成对应状态变化。保留禁用、焦点、拖动、默认行为和冒泡语义。通过 props 注入游戏回调，副作用随组件卸载清理。
4. 保留原 CSS、变量、层叠顺序及相对资源目录。将包导入、别名和 CSS Modules 解析成可在本地读取的文件及匹配的类名。把字体映射到现有字库。文本用普通文本子节点或 `span`，输入用 `input` 或 `textarea`，沿用自绘文字、选区和输入法代理。不要换成原生可见 label 或逐字贴图。
5. 运行端遵守网易 Python 2.7 与 SDK 白名单，使用 UTF-8 源码声明和 Unicode 字面量。不要使用 `eval`、`exec` 或在游戏内执行网页 JS。模块导入和首帧渲染保持可离线执行。遇到缺失依赖或无法等价实现的行为，指出具体组件、影响及已验证范围。

## 3. 用仓库工具离线预编译

按[编译用法](references/usage.md)在桌面 Python 3 中实际执行 `tools/compile_react.py`，传入可信的 **Python 文件、组件入口、JSON UI 命名空间**。工具采样同一组件，预置原生控件并打包样式和资源。JSX 的移植在上一步完成。`tools/react_ui` 的 JSX 指令导出是另一条可选路径，不要混用它的产物和 Python 控制器。

- 外部样式按原顺序重复传 `--css`，用 `--root` 指向共同资源根。模块样式用 `--style`，类的 `css` 自动加载。按实际工程指定 `--resource-pack`。
- 用 `--size`、`--props`、`--click`、`--at` 覆盖真实状态与控件数量峰值。点击会执行回调，只采样适合离线执行的操作。编译后用相同参数追加 `--check` 检查产物。修改组件、样式、资源或采样条件后同步重编译。
- 检查 `ui/formui_generated/react/<命名空间>.json`、`ui/_ui_defs.json` 中的登记及实际生成的贴图和图片实体。保留原有清单条目、隐藏的 `react_data`、同版本 FormUI 资源和行为包 Python 控制器。

## 4. 在游戏中注册、使用和核对

- 在客户端 `UiInitFinished` 后导入并绑定同一组件，调用 `React.registerUI('Counter', 'fui_counter', controller=Counter)`。第二项必须匹配构建命名空间，`controller` 传函数或类本身。注册名供后续打开和关闭使用。
- 把 `root = React.showUI('Counter', isHud=False, props={'initial': 0})` 接到实际打开入口。HUD 用 `isHud=True`。挂载后可用 `root.getElementById('add')`、`root.querySelector(...)` 查询节点，通过状态或业务回调驱动更新。离开时调用 `React.closeUI('Counter')`，切换模式前等原界面销毁。
- 分两次核对。先用网页设计检查外观、状态和交互，再在同一 props、CSS、资源映射、视口、时间和操作顺序下对照 `React.show(...)` 与 `React.showUI(...)`。比较布局、字形、图层、裁剪、事件、动画和关闭清理，另行记录是否发生动态补建。`--check` 只校验构建产物。
- 交付网页源码、Python 组件、可复现的构建命令、资源位置与游戏调用入口。按用户许可验证，分别说明静态检查、离线对照和网易实机结果。未做的验证和仍有差异的状态需明确列出。
