# 从 Python 组件到游戏界面

命令从 FormUI 仓库根目录执行。已有 Python 组件时直接编译。JSX 或 TSX 先按 [SKILL.md](../SKILL.md) 移植为 Python。为用户接入时按项目的实际路径替换示例文件名、导入前缀和界面名称。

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

## 交付和对照

1. 同一构建命令追加 `--check` 核对 JSON UI、资源清单和贴图。保留行为包 Python 组件及依赖。资源包保留 `ui/formui_generated/react/<命名空间>.json`、`ui/_ui_defs.json` 新条目、生成的 `textures/formui_react/<命名空间>/` 和库已有资源。目标包不同可用 `--resource-pack` 指定。发布包无需开发工具。
2. 用完全相同的元素、属性、CSS、资源映射、视口、时间和操作顺序对照 `React.show(...)` 与 `React.showUI(...)`。比较文本、控件坐标、裁剪、图层、着色器参数、命中、状态和关闭后清理。截图应固定背景、缩放与时间，区分原生像素、压缩截图和离线指令的证据。不要把动态创建数减少当成外观一致的证明。
3. 若注册后没有画面，先核对运行时包版本、命名空间、controller、资源清单、控件路径以及客户端报错。

更多用法见[编译参数](https://modsapi.nekoawa.com/docs/extra_lib/FormUI/react-compiled/)与[独立示例工程](https://modsapi.nekoawa.com/docs/extra_lib/FormUI/examples/)。展示页需要先组装示例工程，加载这对包后在聊天中发送 `test`。
