# FormUI

FormUI 是面向网易《我的世界》ModSDK 的 Python 界面库。你可以用它制作设置面板、背包、任务列表、HUD 和独立交互界面。库提供两套可以在同一项目中使用的接口。

**Form 表单**适合用少量代码组织标准控件。客户端可为本地玩家打开界面，服务端可向指定玩家显示表单。按钮、输入框、下拉框、滑动条和列表等控件可以绑定 Observable，让多个控件共享同一份状态。内置 OreUI、Flutter 和 Fluent 风格，支持自定义主题、网格布局、组合控件及原生 JSON UI 模板。

**FormUI React** 运行在客户端。你可以用 Python 函数组件、Hooks 和事件构建界面，也可以传入 HTML 或元素树，使用 CSS 描述布局、样式与动画。渲染器结合原生控件、贴图、纸娃娃和着色器绘制内容，支持自绘文字、物品、裁剪和背景模糊。它实现了部分 Web 标准，支持范围见文档。

开发时可以直接运行 Python 组件。发布时推荐用随库提供的离线编译器，将可复用的控件预先写入 JSON UI，并打包本地图片。编译不依赖浏览器，游戏内仍使用同一份 Python 组件处理布局、状态和交互，减少打开界面时动态创建控件的开销。

[使用文档](https://modsapi.nekoawa.com/docs/extra_lib/FormUI/intro/) · [示例工程](https://modsapi.nekoawa.com/docs/extra_lib/FormUI/examples/) · [MITNC-1.0 许可协议](LICENSE)

FormUI 采用 MITNC-1.0（MIT + NO CLAUDE）。除协议第 2 条列明的 Anthropic 等排除对象外，获许可者可商用、修改和收费分发。再分发时须保留版权声明、许可声明与第 2 条，衍生作品也受该条约束。第三方资源遵循各自的许可。
