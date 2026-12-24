# -*- coding: utf-8 -*-
import json
from collections import OrderedDict, namedtuple
from functools import partial
from itertools import count
from math import atan2, degrees, hypot
from weakref import WeakValueDictionary

from ..general.observable import Observable
from ..utils.ui import STRING_TYPES, _finiteNumber, getSizeDict, getSizeString


_LINE_MARKER = "_formui_line_state"
_LineState = namedtuple("_LineState", "start end color thickness")
_DEFAULT_LINE = _LineState((0.0, 0.0), (1.0, 0.0), (1.0, 1.0, 1.0), 1.0)
_lineIds = count(1)
_lineControls = WeakValueDictionary()


def _requireObservable(source):
    if not isinstance(source, Observable):
        raise TypeError("控件属性需要绑定 FormUI Observable。")


class _Binding(object):
    def __init__(self, setter, observable=None, stop=None):
        self.setter = setter
        self.observable = observable
        self._stop = stop

    def connect(self, source):
        def valueChanged(new):
            # 旧回调可能仍在 Observable 正在派发的回调列表中。
            if self._stop is stop:
                self.setter(new)

        stop = source.watch(valueChanged, immediate=False)
        previousStop = self._stop
        self.observable = source
        self._stop = stop
        if previousStop is not None:
            previousStop()

    def disconnect(self):
        stop = self._stop
        self._stop = None
        self.observable = None
        if stop is not None:
            stop()


def _bind(value, setter):
    binding = _Binding(setter)
    binding.connect(Observable(value))
    return binding


def _replaceBinding(binding, source, setter):
    _requireObservable(source)
    if binding is None:
        binding = _Binding(setter)
    if binding.observable is not source:
        if binding.setter(source.getValue()) is False:
            raise RuntimeError("无法应用 Observable 的当前控件属性值。")
        binding.connect(source)
    return binding


def _axisParams(value):
    params = getSizeDict(value, allowChildFollow=True)
    if params is None:
        raise ValueError("控件的尺寸和位移需要像素值或尺寸表达式。")
    return params


def _setAxis(setter, axis, params):
    if setter(axis, params) is False:
        raise RuntimeError("无法设置控件的 %s 轴尺寸或位移。" % axis)


def _bindAxis(value, setter, axis):
    # 解除默认 Observable 的绑定后，保留数值转换，停止写入原生轴。
    activeSetter = [setter]

    def dimensionChange(new, previous):
        params = _axisParams(new)
        expression = new if isinstance(new, str) else getSizeString(params)
        if activeSetter and expression != previous:
            _setAxis(activeSetter[0], axis, params)
        return expression

    def stop():
        del activeSetter[:]

    def apply(new):
        _setAxis(setter, axis, _axisParams(new))

    return _Binding(apply, Observable(value, _prepare=dimensionChange), stop)


def _observableSources(values, count):
    if not isinstance(values, (list, tuple)):
        raise TypeError("请用列表或元组提供各位置的 Observable。")
    values = tuple(values)
    for source in values:
        _requireObservable(source)
    if len(values) != count:
        raise ValueError("需要 %s 个 Observable。" % count)
    return values


class _ObservableList(list):
    """固定长度的 Observable 列表，替换时由属性重新建立绑定。"""

    def __setitem__(self, index, value):
        indices = tuple(range(len(self)))
        if isinstance(index, slice):
            selected = indices[index]
            self._replace(selected, _observableSources(tuple(value), len(selected)))
        else:
            _requireObservable(value)
            self._replace((indices[index],), (value,))

    def __setslice__(self, start, stop, values):
        self.__setitem__(slice(start, stop), values)

    def reverse(self):
        self[:] = self[::-1]

    def _fixedLength(self, *args, **kwargs):
        raise TypeError("此列表长度固定，可替换各位置的 Observable。")

    __delitem__ = __delslice__ = __iadd__ = __imul__ = _fixedLength
    append = clear = extend = insert = pop = remove = sort = _fixedLength


class _AxisList(_ObservableList):
    """可重新绑定两个轴的固定长度列表。"""

    _axes = ("x", "y")

    def __init__(self, getFullValue, getPixelValue, setter):
        self._getFullValue = getFullValue
        self._getPixelValue = getPixelValue
        self._setter = setter
        x = getSizeString(getFullValue("x"))
        y = getSizeString(getFullValue("y"))
        if x is None or y is None:
            pixelsX, pixelsY = getPixelValue()
            if x is None:
                x = getSizeString(getSizeDict(pixelsX))
            if y is None:
                y = getSizeString(getSizeDict(pixelsY))
        self._bindings = (_bindAxis(x, setter, "x"), _bindAxis(y, setter, "y"))
        list.__init__(self, [binding.observable for binding in self._bindings])

    def _replace(self, indices, sources):
        changes = [(index, source, _axisParams(source.getValue()))
                   for index, source in zip(indices, sources) if self[index] is not source]
        previous = {}
        if len(changes) > 1:
            for index, _, _ in changes:
                fullValue = self._getFullValue(self._axes[index])
                previous[index] = dict(fullValue) if fullValue else _axisParams(self._getPixelValue()[index])
        applied = []
        try:
            for index, _, params in changes:
                _setAxis(self._setter, self._axes[index], params)
                applied.append(index)
        except Exception:
            for index in reversed(applied):
                self._setter(self._axes[index], previous[index])
            raise
        for index, source, _ in changes:
            self._bindings[index].connect(source)
            list.__setitem__(self, index, source)


def _rgbValues(value):
    if not isinstance(value, (list, tuple)):
        raise TypeError("颜色需要包含三个数值的 RGB 列表或元组。")
    if len(value) != 3:
        raise ValueError("RGB 颜色需要三个通道。")
    values = tuple(_finiteNumber(channel, "RGB") for channel in value)
    if any(channel < 0.0 or channel > 1.0 for channel in values):
        raise ValueError("RGB 通道值需要在 0 到 1 之间。")
    return values


def _linePoint(value):
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError("线段端点需要两个像素坐标。")
    return _finiteNumber(value[0], "x"), _finiteNumber(value[1], "y")


def _lineThickness(value):
    value = _finiteNumber(value, "thickness")
    if value <= 0:
        raise ValueError("线段粗细需要大于 0。")
    return value


_lineValidators = {
    "start": _linePoint,
    "end": _linePoint,
    "color": _rgbValues,
    "thickness": _lineThickness,
}


def _lineGeometry(start, end):
    dx, dy = end[0] - start[0], end[1] - start[1]
    return _finiteNumber(hypot(dx, dy), "line length"), degrees(atan2(dy, dx))


class _ColorList(_ObservableList):
    """RGB 通道可以分别绑定，原生控件始终接收完整的颜色。"""

    def __init__(self, value, setter):
        self._value = _rgbValues(value)
        self._applied = False
        self._setter = setter
        self._channels = tuple(Observable(channel) for channel in self._value)
        self._channelIndices = {id(channel): index for index, channel in enumerate(self._channels)}
        self._stops = {}
        self._whole = _Binding(self._updateWhole)
        self._setChannels(self._channels)

    def _apply(self, value):
        value = _rgbValues(value)
        if self._applied and value == self._value:
            return
        if self._setter(value) is False:
            raise RuntimeError("无法设置控件的 RGB 颜色。")
        self._value = value
        self._applied = True

    def _watchChannel(self, source):
        sourceId = id(source)

        def changed(new):
            if self._stops.get(sourceId) is stop:
                self._apply(tuple(new if channel is source else current
                                  for channel, current in zip(self, self._value)))

        stop = source.watch(changed, immediate=False)
        return stop

    def _setChannels(self, sources):
        activeSources = {id(source): source for source in sources}
        for sourceId in list(self._stops):
            if sourceId not in activeSources:
                self._stops.pop(sourceId)()
        list.__init__(self, sources)
        for sourceId, source in activeSources.items():
            if sourceId not in self._stops:
                self._stops[sourceId] = self._watchChannel(source)

    def _replace(self, indices, sources):
        channels = list(self)
        color = list(self._value)
        changed = False
        for index, source in zip(indices, sources):
            if channels[index] is not source:
                channels[index] = source
                color[index] = source.getValue()
                changed = True
        if not changed:
            return
        self._apply(color)
        self._setChannels(channels)
        if not any(id(channel) in self._channelIndices for channel in channels):
            self._whole.disconnect()

    def _updateWhole(self, value):
        color = _rgbValues(value)
        channels = []
        for channel, current in zip(self, self._value):
            index = self._channelIndices.get(id(channel))
            channels.append(current if index is None else color[index])
        self._apply(channels)
        self._syncWholeChannels(color)

    def _syncWholeChannels(self, color):
        source = self._whole.observable
        for channel, component in zip(self._channels, color):
            if self._whole.observable is not source:
                return
            channel.setValue(component)

    def bind(self, source):
        if isinstance(source, Observable):
            color = _rgbValues(source.getValue())
            self._apply(color)
            self._setChannels(self._channels)
            if self._whole.observable is not source:
                self._whole.connect(source)
            self._syncWholeChannels(color)
        else:
            self._replace((0, 1, 2), _observableSources(source, 3))

    def getValue(self):
        """读取完整的 RGB 元组。"""
        return self._value

    def setValue(self, value):
        """一次更新完整的 RGB。"""
        color = _rgbValues(value)
        source = self._whole.observable
        if source is not None and all(left is right for left, right in zip(self, self._channels)):
            source.setValue(color)
            if (self._whole.observable is source and self._value != color
                    and _rgbValues(source.getValue()) == color):
                self._updateWhole(color)
            return

        updates = {}
        for channel, component in zip(self, color):
            key = id(channel)
            if key in updates and updates[key][1] != component:
                raise ValueError("绑定同一个 Observable 的颜色通道需要相同的值。")
            updates[key] = (channel, component)
        self._apply(color)
        for channel, component in updates.values():
            channel.setValue(component)

    getData = getValue
    setData = setValue


class Control(object):
    """控件对象"""

    _internalChildren = ()

    def __init__(self, controlBase, rootScreen):
        self._base = controlBase
        self._root = rootScreen
        self._children = None
        self._childrenByName = None
        self._visible = None
        self._size = None
        self._offset = None

    def render(self, element, css=''):
        """将函数组件或 HTML 挂到当前控件，返回可更新和卸载的界面。"""
        from ...react import render
        return render(element, self, css)

    def addLine(self, start, end, color=(1.0, 1.0, 1.0), thickness=1.0):
        """绘制线段并返回 LineControl，四个参数均可绑定 Observable。"""
        inputs = _LineState(start, end, color, thickness)
        values = []
        for field, source in zip(inputs._fields, inputs):
            value = source.getValue() if isinstance(source, Observable) else source
            values.append(_lineValidators[field](value))
        state = _LineState(*values)
        if not _lineGeometry(state.start, state.end)[0]:
            raise ValueError("线段的起点和终点需要不同。")

        while True:
            name = "_formui_line_%s" % next(_lineIds)
            if name not in (self._childrenByName or ()) and not self._base.GetChildByName(name):
                break
        line = None
        try:
            line = self.addChild("fui.line", name)
            if not isinstance(line, LineControl):
                raise RuntimeError("fui.line 模板缺少线段标记。")
            line._setState(state)
            for field, source in zip(inputs._fields, inputs):
                if isinstance(source, Observable):
                    line._bindValue(field, source)
        except Exception:
            if isinstance(line, LineControl):
                for binding in line._bindings.values():
                    binding.disconnect()
            native = line._base if line is not None else self._base.GetChildByName(name)
            if native and self._root.RemoveChildControl(native) and self._childrenByName is not None:
                cached = self._childrenByName.pop(name, None)
                if self._children is not None and cached in self._children:
                    self._children.remove(cached)
            raise
        return line

    def addChild(self, definition, name):
        """用 JSON UI 模板在当前控件下添加子控件并返回包装对象。"""
        if not isinstance(definition, STRING_TYPES) or not isinstance(name, STRING_TYPES):
            raise TypeError("控件模板和子控件名称需要使用字符串。")
        namespace, _, controlName = definition.partition(".")
        if not namespace.strip() or not controlName.strip():
            raise ValueError("控件模板需要使用 namespace.controlName 格式。")
        if not name.strip() or "/" in name:
            raise ValueError("子控件名称不能为空或包含斜杠。")
        if name in self._internalChildren:
            raise ValueError("该子控件名称由控件内部使用。")

        if self._childrenByName is not None and name in self._childrenByName:
            return self._childrenByName[name]
        native = self._root.CreateChildControl(definition, name, self._base)
        if not native:
            raise RuntimeError("无法用模板 %r 创建子控件 %r。" % (definition, name))

        if self._childrenByName is None:
            self._childrenByName = OrderedDict()
        child = self._childrenByName.get(name)
        if child is None:
            child = _wrapControl(native, self._root)
            self._childrenByName[name] = child
            if self._children is not None:
                self._children.append(child)
        return child

    @property
    def children(self):
        # type: () -> list[Control]
        """当前控件的一级子控件，随 addChild 和 addLine 同步更新。"""
        if self._children is None:
            cached = self._childrenByName
            childNames = self._root.GetChildrenName(self._base.GetPath())
            children = OrderedDict()
            for name in childNames or ():
                if name in self._internalChildren:
                    continue
                if cached is not None and name in cached:
                    children[name] = cached[name]
                else:
                    native = self._base.GetChildByName(name)
                    if native:
                        children[name] = _wrapControl(native, self._root)
            if cached:
                # 原生界面可能在下一帧刷新，已创建的控件要立即可读。
                children.update(cached)
            self._childrenByName = children
            self._children = list(children.values())
        return self._children

    @property
    def visible(self):
        """控件的显示状态，True 为显示，False 为隐藏。"""
        if self._visible is None:
            self._visible = _bind(self._base.GetVisible(), self._base.SetVisible)
        return self._visible.observable

    @visible.setter
    def visible(self, source):
        self._visible = _replaceBinding(self._visible, source, self._base.SetVisible)

    @property
    def size(self):
        """宽度和高度，可整体绑定或按下标替换每个轴的 Observable。"""
        if self._size is None:
            self._size = _AxisList(
                self._base.GetFullSize, self._base.GetSize, self._base.SetFullSize,
            )
        return self._size

    @size.setter
    def size(self, sources):
        sources = _observableSources(sources, 2)
        self.size._replace((0, 1), sources)

    @property
    def offset(self):
        """横向和纵向位移，可整体绑定或按下标替换每个轴的 Observable。"""
        if self._offset is None:
            self._offset = _AxisList(
                self._base.GetFullPosition, self._base.GetPosition, self._base.SetFullPosition,
            )
        return self._offset

    @offset.setter
    def offset(self, sources):
        sources = _observableSources(sources, 2)
        self.offset._replace((0, 1), sources)


class ImageControl(Control):
    """图像控件对象，可以调整贴图、颜色、透明度和旋转角度。"""

    def __init__(self, controlBase, rootScreen):
        Control.__init__(self, controlBase, rootScreen)
        self._rotateAngle = None
        self._alpha = None
        self._color = None
        self._sprite = None

    @property
    def rotateAngle(self):
        """绕自身锚点的旋转角度。"""
        if self._rotateAngle is None:
            self._rotateAngle = _bind(self._base.GetRotateAngle(), self._base.Rotate)
        return self._rotateAngle.observable

    @rotateAngle.setter
    def rotateAngle(self, value):
        self._rotateAngle = _replaceBinding(self._rotateAngle, value, self._base.Rotate)

    @property
    def alpha(self):
        """透明度，范围为 0 到 1，默认值为 1.0。"""
        if self._alpha is None:
            self._alpha = _bind(1.0, self._base.SetAlpha)
        return self._alpha.observable

    @alpha.setter
    def alpha(self, value):
        self._alpha = _replaceBinding(self._alpha, value, self._base.SetAlpha)

    @property
    def color(self):
        """贴图的 RGB 染色，三个通道均可单独绑定。"""
        if self._color is None:
            self._color = _ColorList((1.0, 1.0, 1.0), self._base.SetSpriteColor)
        return self._color

    @color.setter
    def color(self, value):
        self.color.bind(value)

    @property
    def sprite(self):
        """以 textures/ 开头的贴图路径，默认值为空字符串。"""
        if self._sprite is None:
            self._sprite = _bind("", self._base.SetSprite)
        return self._sprite.observable

    @sprite.setter
    def sprite(self, value):
        self._sprite = _replaceBinding(self._sprite, value, self._base.SetSprite)


class LineControl(Control):
    """以父控件为坐标系、通过端点定义的线段。"""

    _internalChildren = (_LINE_MARKER,)
    alpha = ImageControl.alpha

    def __init__(self, controlBase, rootScreen, marker, identifier, state):
        Control.__init__(self, controlBase, rootScreen)
        self._marker = marker
        self._identifier = identifier
        self._state = state
        self._bindings = {}
        self._alpha = None

    @classmethod
    def _fromMarker(cls, image, rootScreen, marker):
        identifier, _, payload = (marker.GetText() or "").partition("|")
        if payload:
            existing = _lineControls.get(identifier)
            if existing is not None:
                return existing
            start, end, color, thickness = json.loads(payload)
            state = _LineState(tuple(start), tuple(end), tuple(color), thickness)
        else:
            identifier = str(next(_lineIds))
            state = _DEFAULT_LINE
        line = cls(image, rootScreen, marker, identifier, state)
        if not payload:
            line._saveState(state)
        _lineControls[identifier] = line
        return line

    def _saveState(self, state):
        payload = json.dumps(state, separators=(",", ":"))
        if self._marker.SetText(self._identifier + "|" + payload) is False:
            raise RuntimeError("无法保存线段属性。")

    def _render(self, state, previous, geometry):
        image = self._base
        if geometry is not None:
            length, angle = geometry
            _setAxis(image.SetFullSize, "x", _axisParams(length))
            for axis, old, new in zip(("x", "y"), previous.start, state.start):
                if old != new:
                    _setAxis(image.SetFullPosition, axis, _axisParams(new))
            image.Rotate(angle)
        if state.thickness != previous.thickness:
            _setAxis(image.SetFullSize, "y", _axisParams(state.thickness))
        if state.color != previous.color and image.SetSpriteColor(state.color) is False:
            raise RuntimeError("无法设置线段颜色。")

    def _setState(self, state):
        previous = self._state
        if state == previous:
            return
        endpointsChanged = (state.start, state.end) != (previous.start, previous.end)
        geometry = _lineGeometry(state.start, state.end) if endpointsChanged else None
        try:
            self._render(state, previous, geometry)
            self._saveState(state)
        except Exception:
            oldGeometry = _lineGeometry(previous.start, previous.end) if endpointsChanged else None
            self._render(previous, state, oldGeometry)
            raise
        self._state = state

    def _setValue(self, field, value):
        value = _lineValidators[field](value)
        if value != getattr(self._state, field):
            self._setState(self._state._replace(**{field: value}))
        return value

    def _getValue(self, field):
        binding = self._bindings.get(field)
        if binding is None:
            setter = partial(self._setValue, field)
            activeSetter = [setter]
            normalize = _lineValidators[field]

            def prepare(new, previous):
                return activeSetter[0](new) if activeSetter else normalize(new)

            def stop():
                del activeSetter[:]

            observable = Observable(getattr(self._state, field), _prepare=prepare)
            binding = self._bindings[field] = _Binding(setter, observable, stop)
        return binding.observable

    def _bindValue(self, field, source):
        binding = self._bindings.get(field)
        self._bindings[field] = _replaceBinding(binding, source, partial(self._setValue, field))

    @property
    def start(self):
        """起点相对于父控件左上角的像素坐标。"""
        return self._getValue("start")

    @start.setter
    def start(self, source):
        self._bindValue("start", source)

    @property
    def end(self):
        """终点相对于父控件左上角的像素坐标。"""
        return self._getValue("end")

    @end.setter
    def end(self, source):
        self._bindValue("end", source)

    @property
    def color(self):
        """线段颜色，值为三个 0 到 1 的 RGB 通道。"""
        return self._getValue("color")

    @color.setter
    def color(self, source):
        self._bindValue("color", source)

    @property
    def thickness(self):
        """线段的粗细，单位为像素。"""
        return self._getValue("thickness")

    @thickness.setter
    def thickness(self, source):
        self._bindValue("thickness", source)

    @property
    def size(self):
        raise AttributeError("线段尺寸由 start、end 和 thickness 决定。")

    @property
    def offset(self):
        raise AttributeError("线段位置由 start 和 end 决定。")


class LabelControl(Control):
    """文本控件对象，可以调整文字内容和样式。"""

    def __init__(self, controlBase, rootScreen):
        Control.__init__(self, controlBase, rootScreen)
        self._text = None
        self._color = None
        self._alpha = None
        self._fontSize = None
        self._textAlignment = None
        self._textLinePadding = None

    @property
    def text(self):
        """文本内容。"""
        if self._text is None:
            self._text = _bind(self._base.GetText() or "", self._base.SetText)
        return self._text.observable

    @text.setter
    def text(self, value):
        self._text = _replaceBinding(self._text, value, self._base.SetText)

    @property
    def color(self):
        """文本的 RGB 颜色，三个通道均可单独绑定。"""
        if self._color is None:
            color = self._base.GetTextColor()
            self._color = _ColorList(color[:3], self._base.SetTextColor)
        return self._color

    @color.setter
    def color(self, value):
        self.color.bind(value)

    @property
    def alpha(self):
        """文本透明度，范围为 0 到 1。"""
        if self._alpha is None:
            self._alpha = _bind(self._base.GetTextColor()[3], self._base.SetAlpha)
        return self._alpha.observable

    @alpha.setter
    def alpha(self, value):
        self._alpha = _replaceBinding(self._alpha, value, self._base.SetAlpha)

    @property
    def fontSize(self):
        """相对于默认字体的缩放倍率，默认值为 1.0。"""
        if self._fontSize is None:
            self._fontSize = _bind(1.0, self._base.SetTextFontSize)
        return self._fontSize.observable

    @fontSize.setter
    def fontSize(self, value):
        self._fontSize = _replaceBinding(self._fontSize, value, self._base.SetTextFontSize)

    @property
    def textAlignment(self):
        """水平对齐方式，可设置为 left、center 或 right。"""
        if self._textAlignment is None:
            self._textAlignment = _bind(self._base.GetTextAlignment(), self._base.SetTextAlignment)
        return self._textAlignment.observable

    @textAlignment.setter
    def textAlignment(self, value):
        self._textAlignment = _replaceBinding(self._textAlignment, value, self._base.SetTextAlignment)

    @property
    def textLinePadding(self):
        """文本行距，单位为像素。"""
        if self._textLinePadding is None:
            self._textLinePadding = _bind(self._base.GetTextLinePadding(), self._base.SetTextLinePadding)
        return self._textLinePadding.observable

    @textLinePadding.setter
    def textLinePadding(self, value):
        self._textLinePadding = _replaceBinding(self._textLinePadding, value, self._base.SetTextLinePadding)


def _wrapControl(controlBase, rootScreen):
    image = controlBase.asImage()
    if image:
        marker = image.GetChildByName(_LINE_MARKER)
        if marker:
            label = marker.asLabel()
            if label:
                return LineControl._fromMarker(image, rootScreen, label)
        return ImageControl(image, rootScreen)
    label = controlBase.asLabel()
    if label:
        return LabelControl(label, rootScreen)
    return Control(controlBase, rootScreen)


class UIStructure(object):
    """UI结构对象。"""

    def __init__(self, screenNode):
        self.__screenNode = screenNode
        self.__screenName = self.__screenNode.GetScreenName()
        self.__tick = None

    @property
    def name(self):
        """界面名"""
        return self.__screenName

    @property
    def tick(self):
        """刻数，会跟随时间实时变化"""
        if self.__tick is None:
            tick = Observable(0)
            oldFunc = self.__screenNode.Update
            def newFunc():
                oldFunc()
                tick.setValue(tick.getValue() + 1)
            self.__screenNode.Update = newFunc
            self.__tick = tick
        return self.__tick

    def getControl(self, controlPath):
        """按路径获取控件，自动识别文本、图像和线段类型。"""
        controlBase = self.__screenNode.GetBaseUIControl(controlPath)
        if not controlBase:
            raise ValueError("无法获取到控件\"%s\"，请检查输入" % controlPath)
        return _wrapControl(controlBase, self.__screenNode)
