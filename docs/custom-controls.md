# custom 控件

在客户端用 `Control.register` 注册模板及回调，然后通过 `form.custom(params, style)` 添加实例。表单和绑定的 Observable 可以由客户端或服务端创建；回调使用传来的值，不查询另一端的 Observable 对象。

```python
from FormUI.lib import Control, Custom, Form, Observable

def on_create(args):
    label = args.control.GetChildByPath('/label').asLabel()
    label.SetText(str(args.params.get('text', '')))

def on_update(args):
    if args.key == 'text':
        label = args.control.GetChildByPath('/label').asLabel()
        label.SetText(str(args.newValue))

Control.register(
    'example:custom_label',
    'fui_ore_base.label',
    Custom(onCreate=on_create, onObservableUpdate=on_update),
)

text = Observable.create('初始内容')
form = Form.create('custom 示例', {'class': 'oreui:light_panel_thin'})
form.custom({'text': text}, {'class': 'example:custom_label', 'height': 24})
form.show()
text.setValue('更新内容')
```

`onCreate` 在控件创建并完成布局后调用一次。`args.control` 是本实例的原生控件，`args.screenNode` 是所属页面，`args.params` 是解包后的初始参数快照，`args.style` 是本实例合并默认配置后的样式快照。样式中的 Observable 同样解包为当前值，修改快照不会改动原始样式或绑定值；详见[创建回调中的实例样式](layout-parameters.md#创建回调中的实例样式)。

`onObservableUpdate` 提供同一实例的 `control`、`screenNode`，以及 `key`、`oldValue`、`newValue`。`args.params` 是回调时的当前参数快照。多个实例共用同一个注册回调时，直接使用 `args.control` 更新目标实例。

创建表单时设置 `layout={'combineUI': True}` 后，两个回调都可通过 `args.hostScreenNode` 取得实际的宿主 ScreenNode。`args.screenNode.addRepeatFunc(...)` 可调度动画，`args.screenNode.GetBaseUIControl(args.control.GetPath())` 可按宿主中的实际路径取得控件。

`params` 支持普通值、值为列表或字典的 Observable，以及包含 Observable 的嵌套列表/字典。嵌套更新按顶层参数名通知，例如 `{'config': {'angle': angle}}` 中的 `angle` 变化时，`key` 为 `'config'`，旧值和新值是整个 `config` 字典。同一顶层参数内多处绑定同一个 Observable，每次更新仅通知一次。

参数快照不暴露绑定编号，修改快照不会修改原始 Observable 或表单缓存。普通参数只用于初始化；需要运行时更新的值使用 Observable。

控件创建前收到的通知会排队，在 `onCreate` 完成后按接收顺序触发。初始化读取最新快照；旧值和新值仍描述各次变化，因此回调应使用 `newValue` 处理本次通知。关闭表单后停止向其 custom 实例发送通知。

`onCreate` 和 `onObservableUpdate` 均可省略。服务端可注册无回调的模板；需要原生 UI 操作的回调在客户端注册。

## 修改已显示的文本与图像

控件创建后，可在客户端通过 `Screen.getUIStructure()` 获取当前顶层界面，再用 `getControl` 按路径定位。示例中的路径对应界面里的文本和图像控件。

```python
# -*- coding: utf-8 -*-
from FormUI.lib import Observable, Screen
from FormUI.core.client.UIStructure import ImageControl, LabelControl

def updateUI():
    ui = Screen.getUIStructure()
    if ui is None:
        return
    title = ui.getControl('/panel/title')
    icon = ui.getControl('/panel/icon')
    if isinstance(title, LabelControl):
        status = Observable.create('已就绪')
        title.text = status
        title.textAlignment.setValue('center')
        status.setValue('已连接')
    if isinstance(icon, ImageControl):
        icon.sprite.setValue('textures/ui/white_bg')
        icon.rotateAngle.setValue(30)
```

属性首次访问时创建 `Observable`。图像的贴图路径、染色、透明度，以及文本的字体缩放倍率分别以空字符串、白色、`1.0`、`1.0` 初始化。`setValue` 在值变化时写入原生控件，`getValue` 读取该对象记录的值。

给控件属性赋一个 `Observable` 会立即应用它的当前值，后续跟随它更新。再次对同一个控件对象的属性赋值会解除旧绑定。把原始值直接赋给属性或轴会抛出 `TypeError`。要修改原始值，使用属性上当前 `Observable` 的 `setValue()`。

所有 `UIStructure` 控件都提供布尔值 `Observable` 属性 `visible`，包括 `LineControl`。首次读取会取得原生控件的显示状态。调用 `control.visible.setValue(False)` 可以隐藏控件，也可以用 `control.visible = Observable.create(True)` 绑定显示状态。

`size` 是 `[宽度, 高度]`，`offset` 是 `[横向位移, 纵向位移]`。两者都是固定为两个轴的列表，可按下标替换单个 `Observable`，也可用两个 `Observable` 整组替换。默认轴首次读取时会把原生参数转换为字符串，例如 `50%-8px`、`100%y` 或 `24px`。跟随子控件的参数会保留对应后缀，例如 `200%children+20px`。改绑到外部 `Observable` 后，读取的是该对象自己的值。各轴的值可以是像素数字或尺寸表达式字符串。

```python
width = Observable.create('50%-8px')
icon.size[0] = width
width.setValue('60%-8px')
icon.offset = [Observable.create('50%-8px'), Observable.create(12)]
icon.size[1].setValue(24)
icon.size[1].getValue()  # '24px'
```

文本和图像控件的 `color` 是固定三项的 `[R, G, B]` 列表。各通道可以绑定一个 `Observable`，也可用 `setValue()` 写入 `0` 到 `1` 的数值。整组颜色可绑定一个保存 RGB 的 `Observable`，也可传入三个通道的 `Observable`。改绑一个通道时，其余通道继续沿用原来的绑定。`color.getValue()` 和 `color.setValue(rgb)` 可读写整组 RGB，透明度通过 `alpha` 设置。

```python
palette = Observable.create((0.2, 0.4, 0.8))
icon.color = palette
red = Observable.create(0.9)
icon.color[0] = red
red.setValue(0.6)
palette.setValue((0.2, 0.5, 1.0))  # 只更新仍绑定到 palette 的绿、蓝通道
icon.color.getValue()  # (0.6, 0.5, 1.0)
```

## 动态添加子控件

`parent.addChild(definition, name)` 用已加载的 JSON UI 模板在 `parent` 下创建一级子控件。`definition` 使用 `namespace.controlName` 格式，`name` 是新实例在父控件下的名称。返回值会自动识别为 `ImageControl`、`LabelControl`、`LineControl` 或通用 `Control`，可直接使用对应的 Observable 属性。

```python
parent = ui.getControl('/panel')
children = parent.children
badge = parent.addChild('fui.w', 'badge')
badge.size[0].setValue(24)
badge.size[1].setValue(24)
badge in children  # True
```

`children` 立即包含 `badge`，先前取得的列表也会同步更新。同一父控件下使用相同的 `name` 会复用已有控件对象及其绑定。通过原生 API 增删控件后，可重新获取父控件以读取最新的列表。

## 绘制线段

`parent.addLine(start, end, color=(1, 1, 1), thickness=1)` 返回 `LineControl`。端点使用相对父控件左上角的 `(x, y)` 像素坐标，向右和向下为正。颜色用三个 `0` 到 `1` 的 RGB 通道表示，粗细使用正的像素值。四个参数都可直接传值或绑定 `Observable`。

```python
from FormUI.lib import Observable

tip = Observable.create((84, 48))
line = parent.addLine((12, 16), tip, color=(0.2, 0.6, 1.0), thickness=2)
tip.setValue((100, 64))
line.start.setValue((8, 16))
line.color.setValue((1, 0.5, 0))
line.thickness = Observable.create(3)
```

`start`、`end`、`color` 和 `thickness` 都是 `Observable`。对属性赋一个新的 `Observable` 会替换它的绑定。线段的位置、长度和角度由端点决定，访问或设置 `size` 和 `offset` 会抛出 `AttributeError`。创建时端点重合会抛出 `ValueError`，运行中更新到重合点时线段缩为零长。

线段使用继承自 `fui.w` 的模板，带有一个隐藏标记。`parent.children` 同步包含新线段，`getControl()` 也能按标记识别 `LineControl`。标记保留属性值，并让同一条线已有的绑定可被复用。
