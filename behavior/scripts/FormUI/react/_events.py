# -*- coding: utf-8 -*-
"""将原生按钮回调换算成元素局部坐标，按元素树分发。"""
from ..core.utils.ui import STRING_TYPES
from ._matrix import inside
from ._font import characters
from ._layout import _align
from ._edit_touch import EditTouch, mouse_tap, touch_input
from ._forms import focusable, _inside
from ._drag import draggable, PanelDrag


def _parents(node):
    while node and node.parent:
        yield node
        node = node.parent


def scrollable(node):
    return any(node.style.get('overflow-' + axis) in ('auto', 'scroll') for axis in ('x', 'y'))


def interactive(node):
    if node.pseudo:
        return False
    if node.tag == '#text':
        return node.style.get('user-select') in ('text', 'all') and not node.parent.pseudo
    return (node.topLayer or node.pointerStyle or node.field or draggable(node) or focusable(node) or 'popovertarget' in node.props or
            node.tag in ('button', 'select', 'input', 'textarea', 'a', 'label', 'summary', 'option') or scrollable(node) or
            any(key.startswith('on') and callable(value) for key, value in node.props.items()))


def _contains(node, x, y):
    if not inside(node, x, y):
        return False
    if node.topLayer:
        return True
    for parent in _parents(node.parent):
        if (parent.clip or getattr(parent, 'path', None)) and not inside(parent, x, y):
            return False
        if parent.topLayer:
            break
    return True


class Event(object):

    def __init__(self, root, name, target, point, native, value=None):
        self.root = root
        self.name = name
        self.type = name[2:].lower()
        self.target = self.currentTarget = target
        self.clientX, self.clientY = point
        self.x, self.y = value if name.startswith('onDrag') else point
        self.localX, self.localY = target.matrix.inverse(*point) or (0, 0)
        self.nativeEvent = native
        self.value = value if value is not None else target.value
        self.checked = target.checked
        self.bubbles = name not in ('onMouseEnter', 'onMouseLeave', 'onInvalid')
        self.deltaX = native.get('deltaX', 0) if isinstance(native, dict) else 0
        self.deltaY = native.get('deltaY', 0) if isinstance(native, dict) else 0
        if name.startswith('onDrag') and root._panelDrag:
            x, y = root._panelDrag.origin
            self.deltaX, self.deltaY = self.x - x, self.y - y
        self.key = value if name.startswith('onKey') else None
        self.pointerId = root._pointerId
        self.pointerType = (native or {}).get('pointerType', 'mouse') if isinstance(native, dict) else 'mouse'
        self.eventPhase = 0
        self.newState = 'open' if value else 'closed'
        self.oldState = 'closed' if value else 'open'
        self.defaultPrevented = False
        self.propagationStopped = False

    def stopPropagation(self):
        self.propagationStopped = True

    def preventDefault(self):
        self.defaultPrevented = True


class EventMixin(object):

    _caretLit = True

    def _initEvents(self):
        self._dismissOnUp = None
        self._hover = self._active = self._focus = None
        self._drag = None
        self._panelDrag = None
        self._positions = {}
        self._dragged = False
        self._caretLit, self._blinkState = True, None
        self._touchEdit = self._lastEditTap = None
        self._inputs = {}
        self._scroll = {}
        self._targets = []
        self._pointerId = 1
        self._lastPoint = (0, 0)
        self._selecting = False

    def _setStates(self):
        for name, key in (('hover', self._hover), ('active', self._active), ('focus', self._focus)):
            for node in _parents(self._nodes.get(key)):
                node.states.add(name)
                if name == 'focus':
                    if self._keyboard or node.editable():
                        node.states.add('focus-visible')
                    for item in _parents(node):
                        item.states.add('focus-within')
                    break

    def _setCapture(self, node, pointerId):
        previous = self._nodes.get(self._capture)
        if node is previous or self._pointerId != pointerId:
            return
        self._capture = node.key if node else None
        if previous:
            self._emit(previous, 'onLostPointerCapture', self._lastPoint)
        if node:
            self._emit(node, 'onGotPointerCapture', self._lastPoint)

    def hitTest(self, x, y):
        """按实际绘制顺序从上向下查找，过滤包围盒中旋转和裁剪后不可点击的部分。"""
        layer = self._layer()
        for node in reversed(self._targets):
            if layer and layer.tag == 'dialog' and not _inside(node, layer):
                continue
            if not _contains(node, x, y):
                continue
            if any(item.props.get('disabled') for item in _parents(node)):
                return None
            return node
        return None

    def _needsMove(self):
        """只在按下的元素或其父级处理拖动时跟踪鼠标。"""
        if self._panelDrag or self._drag or self._capture or self._scrollDrag:
            return True
        for node in _parents(self._nodes.get(self._active)):
            for name in ('onPointerMove', 'onPointerMoveCapture', 'onMouseMove', 'onTouchMove', 'onMouseMoveCapture', 'onTouchMoveCapture'):
                if callable(node.props.get(name)):
                    return True
        return False

    def _emit(self, node, name, point, native=None, value=None, bubble=True):
        event = Event(self, name, node, point, native, value)
        path = list(_parents(node)) if bubble else [node]
        for current, key in ([(item, name + 'Capture') for item in reversed(path)] +
                             [(item, name) for item in path]):
            callback = current.props.get(key)
            if callable(callback):
                event.eventPhase = 2 if current is node else 1 if key == name + 'Capture' else 3
                event.currentTarget = current
                event.localX, event.localY = current.matrix.inverse(*point) or (0, 0)
                callback(event)
                if event.propagationStopped or self.closed:
                    break
        return event

    def _move(self, node, point, data):
        previous = self._nodes.get(self._hover)
        if previous is node:
            return
        self._hover = node.key if node else None
        old = list(_parents(previous))
        new = list(_parents(node))
        for item in old:
            if item not in new:
                self._emit(item, 'onMouseLeave', point, data, bubble=False)
                if 'onMoveOut' in item.props:
                    self._emit(item, 'onMoveOut', point, data, bubble=False)
        for item in reversed(new):
            if item not in old:
                self._emit(item, 'onMouseEnter', point, data, bubble=False)
                if 'onMoveIn' in item.props:
                    self._emit(item, 'onMoveIn', point, data, bubble=False)
        self._pointerStyle('hover', old, new)

    def _pointerStyle(self, name, old, new):
        """保持伪类查询同步，只有相关元素用到了交互样式才重新排版。"""
        dirty = set()
        for item in old:
            if item is not None:
                item.states.discard(name)
                if item.pointerStyle:
                    dirty.add(item.key)
        for item in new:
            if item is not None:
                item.states.add(name)
                if item.pointerStyle:
                    dirty.add(item.key)
        if dirty and self._sheet:
            self._updateStyle(dirty)

    def _focusNode(self, node, point, data):
        previous = self._nodes.get(self._focus)
        if previous is node:
            if node and not node.editable():
                self._updateStyle([node.key])
            return
        self._lastEditTap = None
        if previous and previous.key in self._editors:
            self._editors[previous.key].touchPan = False
        self._focus = node.key if node else None
        if previous:
            self._emit(previous, 'onBlur', point, data)
        if node:
            self._emit(node, 'onFocus', point, data)
        keys = [n.key for n in list(_parents(previous)) + list(_parents(node))
                if n is previous or n is node or (hasattr(n, 'focusStyle') and n.focusStyle)]
        if keys:
            self._updateStyle(keys)

    def scrollTo(self, node, left=0, top=0):
        if isinstance(node, STRING_TYPES):
            node = self.getElementById(node)
        if not node or not scrollable(node):
            return
        left = max(0, min(left, node.scrollWidth - node.width))
        top = max(0, min(top, node.scrollHeight - node.height))
        if (left, top) != (node.scrollLeft, node.scrollTop):
            node.scrollLeft, node.scrollTop = left, top
            self._scroll[node.key] = (left, top)
            self._emit(node, 'onScroll', (0, 0), value=(left, top))
            self._requestPaint()

    def getSelection(self):
        field = self._nodes.get(self._focus)
        if field and field.editable():
            return self._editor(field).selected()
        if self._selection:
            key, a, b = self._selection
            node = self._nodes.get(key)
            if node:
                return u'\n'.join(item[0] for item in node.lines)[min(a, b):max(a, b)]
        return u''

    def _selectText(self, node, point, start=False):
        x, y = node.textMatrix().inverse(*point)
        if node.style.get('writing-mode') == 'vertical-lr':
            y = node.width - y
        index = 0
        for i, (line, width) in enumerate(node.lines):
            if y > (i + 1) * node.lineHeight and i + 1 < len(node.lines):
                index += len(line) + 1
                continue
            x -= _align(node.style.get('text-align'), (node.height if node.verticalText else node.width) - width)
            for char in characters(line):
                size = node.charWidth(char)
                if x < size * .5:
                    break
                x -= size
                index += len(char)
            break
        if start:
            node.setPointerCapture(self._pointerId)
            self._selecting = True
            self._selection = (node.key, index, index)
        if node.style.get('user-select') == 'all':
            self._selection = (node.key, 0, sum(len(line) + 1 for line, width in node.lines))
        elif self._selection:
            self._selection = (node.key, self._selection[1], index)
        self._requestPaint()

    def _change(self, node, value, point, data=None, commit=True):
        self._batch += 1
        try:
            previous = node.props.get(node.field or 'value')
            if not node.controlled:
                self._inputs[node.key] = value
            node.props[node.field or 'value'] = value
            self._emit(node, 'onInput', point, data, value)
            if commit and not self.closed:
                self._emit(node, 'onChange', point, data, value)
            if not self.closed:
                if (node.editable() and not self._dirty and
                        (not node.controlled or self.options.get('deferControlled'))):
                    # 光标、普通字符和选区变更只重绘。是否为空才影响占位符等选择器。
                    if bool(previous) != bool(value) or node.props.get('pattern'):
                        self._updateStyle([node.key])
                    else:
                        self._requestEditor(node)
                elif node.props.get('type') == 'range' and not self._dirty:
                    self._updateStyle([node.key])
                elif node.field == 'checked' and not self._dirty:
                    props = node.props
                    if node.controlled and not self.options.get('deferControlled'):
                        # 本地受控组件没有提交新状态，保持声明值。
                        props['checked'] = previous
                        return
                    if props.get('role'):
                        props['aria-checked'] = 'true' if value else 'false'
                    keys = [node.key]
                    if props.get('name') and props.get('type', props.get('role')) == 'radio':
                        for sibling in self._nodes.values():
                            if (sibling is not node and sibling.props.get('name') == props['name']
                                    and sibling.field == 'checked' and not self._inputs.get(sibling.key, True)):
                                sibling.props['checked'] = False
                                if sibling.props.get('role'):
                                    sibling.props['aria-checked'] = 'false'
                                keys.append(sibling.key)
                    self._updateStyle(keys)
                else:
                    self.refresh()
        finally:
            self._batch -= 1
            self._flush()

    def _click(self, node, point, data):
        if node.props.get('disabled'):
            return
        checked = node.checked
        if node.field == 'checked':
            node.props['checked'] = node.props.get('type') == 'radio' or node.props.get('role') == 'radio' or not checked
        event = self._emit(node, 'onClick', point, data)
        if node.field == 'checked':
            node.props['checked'] = checked
        if not self.closed and not event.defaultPrevented:
            self._activate(node, point, data)

    def _scrollBy(self, node, dx, dy):
        if node.tag == 'textarea' and dy and self._editor(node).scroll(dy):
            self._requestEditor(node)
            return
        for item in _parents(node):
            if scrollable(item):
                old = item.scrollLeft, item.scrollTop
                self.scrollTo(item, old[0] + dx, old[1] + dy)
                if old != (item.scrollLeft, item.scrollTop) or item.style.get('overscroll-behavior') in ('contain', 'none'):
                    break
            if item.topLayer:
                break

    def _startScroll(self, node, point):
        allowDrag = True
        for item in _parents(node):
            if allowDrag and draggable(item):
                self._panelDrag = PanelDrag(item, point)
                return
            if item.tag in ('input', 'textarea', 'select', 'option') or item.topLayer:
                allowDrag = False
            if item.style.get('touch-action') == 'none':
                return
            if not scrollable(item):
                continue
            for part in item.parts.values():
                if part.pseudo.startswith('-webkit-scrollbar') and not getattr(part, 'autoHidden', False) and part.isVisible() and inside(part, *point):
                    vertical = 'vertical' in part.states
                    thumb = item.parts['-webkit-scrollbar-thumb' + ('vertical' if vertical else 'horizontal')]
                    if part is not thumb:
                        direction = -1 if (thumb.matrix.inverse(*point) or (0, 0))[int(vertical)] < 0 else 1
                        self._scrollBy(item, 0 if vertical else item.width * direction, item.height * direction if vertical else 0)
                    self._scrollDrag = (item.key, vertical)
                    self._dragged = True
                    item.setPointerCapture(self._pointerId)
                    break
            self._drag = item.key, item.matrix.inverse(*point)
            break

    def _dragScroll(self, node, point):
        key, start = self._drag
        item = self._nodes.get(key)
        if not item or not start:
            return
        x, y = item.matrix.inverse(*point) or start
        dx, dy = start[0] - x, start[1] - y
        if self._dragged or dx * dx + dy * dy > 9:
            self._dragged = True
            self._drag = key, (x, y)
            if self._scrollDrag:
                vertical = self._scrollDrag[1]
                thumb = item.parts['-webkit-scrollbar-thumb' + ('vertical' if vertical else 'horizontal')]
                if vertical:
                    dy = -dy * (item.scrollHeight - item.height) / max(1, item.height - thumb.height)
                    dx = 0
                else:
                    dx = -dx * (item.scrollWidth - item.width) / max(1, item.width - thumb.width)
                    dy = 0
            action = node.style.get('touch-action')
            self._scrollBy(item, 0 if action == 'pan-y' else dx, 0 if action == 'pan-x' else dy)

    def dispatch(self, action, x, y, data=None):
        """坐标相对于挂载点。一次事件中的状态变更合并为一次绘制。"""
        if self.closed:
            return
        self._batch += 1
        try:
            self._dispatch(action, (x, y), data)
        finally:
            self._batch -= 1
            # 原生回调中先完成命中与事件，控件变更留给下一次界面更新。
            if not self._renderer:
                self._flush()

    def _endEditDrag(self):
        self._touchEdit = None
        if self._editDrag is not None:
            active = self._nodes.get(self._editDrag)
            self._editDrag = self._active = None
            self._setCapture(None, self._pointerId)
            self._pointerStyle('active', _parents(active), ())

    def _dispatch(self, action, point, data):
        if self._panelDrag and action == 'down':
            if isinstance(data, dict) and data.get('pointerId', self._pointerId) != self._pointerId:
                return
            self._dispatch('cancel', self._lastPoint, None)
            if self.closed:
                return
        self._lastPoint = point
        if action == 'down':
            if self._editDrag is not None:
                self._endEditDrag()
            self._pointerId = data.get('pointerId', 1) if isinstance(data, dict) else 1
        elif isinstance(data, dict) and data.get('pointerId', self._pointerId) != self._pointerId:
            return
        captured = self._nodes.get(self._capture)
        node = self.hitTest(*point) if action not in ('leave', 'cancel') else None
        active = self._nodes.get(self._active)
        if action in ('down', 'click'):
            self._keyboard = False
            layer = self._layer()
            self._dismissOnUp = None
            if (action == 'down' and self._renderer and layer and layer.tag != 'dialog'
                    and layer.props.get('popover') != 'manual' and not _inside(node, layer)):
                # 透明遮罩收到了 Down，提前移走会让引擎丢弃同一手势的 Up。
                self._dismissOnUp = layer.key
            elif self._dismiss(node, point):
                return
        self._move(captured or node, point, data)
        if action == 'down':
            self._active = node.key if node else None
            self._dragged = False
            self._editDrag = None
            self._drag = None
            if self._selection:
                self._selection = None
                self._requestPaint()
            self._pointerStyle('active', _parents(active), _parents(node))
            if node:
                if self._emit(node, 'onPointerDown', point, data).defaultPrevented:
                    return
                mouse = self._emit(node, 'onMouseDown', point, data)
                touch = self._emit(node, 'onTouchStart', point, data)
                if self.closed or mouse.defaultPrevented or touch.defaultPrevented:
                    return
                if node.editable():
                    # Wait for release to focus, so a swipe does not open the IME.
                    if touch_input(self, data):
                        self._touchEdit = EditTouch(node, point)
                        self._editDrag = node.key
                        node.setPointerCapture(self._pointerId)
                        return
                    self._editor(node).touchSelection = False
                    extend = '16' in self._keysDown or isinstance(data, dict) and data.get('shiftKey')
                    self._editor(node).point(node, point, extend)
                    self._editDrag = node.key
                    self._editStart = point
                    node.setPointerCapture(self._pointerId)
                    self._requestEditor(node)
                elif node.tag == '#text':
                    self._selectText(node, point, True)
                elif node.props.get('type') == 'range' and node.field:
                    self._sliding = node.value, node.value
                    node.setPointerCapture(self._pointerId)
                    self._slide(node, point, data)
                elif not self._capture:
                    self._startScroll(node, point)
            self._focusNode(next((n for n in _parents(node) if focusable(n)), None), point, data)
        elif action == 'move':
            target = captured or active or node
            if target:
                pointer = self._emit(target, 'onPointerMove', point, data)
                self._emit(target, 'onMouseMove', point, data)
                if not active or self.closed:
                    return
                event = self._emit(target, 'onTouchMove', point, data)
                if event.defaultPrevented or pointer.defaultPrevented:
                    if self._panelDrag:
                        self._panelDrag.last = point
                    return
                if self._editDrag == active.key:
                    editor = self._editor(active)
                    if self._touchEdit:
                        self._touchEdit.move(active, point)
                        return
                    previous = editor.caret, editor.row, editor.top, editor.left
                    editor.point(active, point, True)
                    self._dragged = self._dragged or editor.anchor != editor.caret
                    if previous != (editor.caret, editor.row, editor.top, editor.left):
                        self._requestEditor(active)
                elif self._selecting:
                    self._selectText(active, point)
                    self._dragged = bool(self.getSelection())
                elif self._sliding:
                    self._slide(active, point, data)
                elif self._panelDrag:
                    self._panelDrag.move(self, point, data)
                elif self._drag and (not captured or self._scrollDrag):
                    self._dragScroll(active, point)
        elif action in ('up', 'cancel'):
            if self._panelDrag:
                self._panelDrag.finish(self, point, data, action == 'cancel')
                self._panelDrag = None
                if self.closed:
                    return
                captured = self._nodes.get(self._capture)
            if self._touchEdit:
                gesture, self._touchEdit = self._touchEdit, None
                self._editDrag = None
                if active and active.editable():
                    gesture.finish(active, action, point, data)
                    if self.closed:
                        return
            if (active and self._editDrag == active.key and not self._dragged and action == 'up'
                    and data and 'TouchPosX' in data and self._editStart != point):
                # 键鼠模式有时仅返回按下与松开两点。
                x, y = self._editStart
                if (x - point[0]) ** 2 + (y - point[1]) ** 2 > 4:
                    editor = self._editor(active)
                    editor.point(active, point, True)
                    self._dragged = editor.anchor != editor.caret
                    self._requestEditor(active)
            if active and self._editDrag == active.key:
                mouse_tap(active, action, self._editStart, point, data)
            if self._dismissOnUp is not None:
                layer = self._layer()
                if layer and layer.key == self._dismissOnUp and action == 'up':
                    self._dismiss(node, point)
                self._dismissOnUp = None
            self._editDrag = self._active = self._drag = self._scrollDrag = None
            target = captured or active
            if target and action == 'cancel':
                self._emit(target, 'onPointerCancel', point, data)
                self._emit(target, 'onTouchCancel', point, data)
            elif target:
                self._emit(target, 'onPointerUp', point, data)
                self._emit(target, 'onMouseUp', point, data)
                event = self._emit(target, 'onTouchEnd', point, data)
                if self._sliding and self._sliding[0] != self._sliding[1]:
                    target.props['value'] = self._sliding[1]
                    self._emit(target, 'onChange', point, data, self._sliding[1])
                    self._updateStyle([target.key])
                if active is node and not self._dragged and not event.defaultPrevented and not self.closed:
                    self._click(node, point, data)
            self._setCapture(None, self._pointerId)
            self._sliding = None
            self._selecting = False
            self._pointerStyle('active', _parents(active), ())
        elif action == 'click' and node:
            if node.editable():
                self._editor(node).point(node, point, False)
                self._requestEditor(node)
            self._focusNode(next((n for n in _parents(node) if focusable(n)), None), point, data)
            self._click(node, point, data)
        elif action == 'wheel' and node:
            data = data or {}
            if not self._emit(node, 'onWheel', point, data).defaultPrevented:
                self._scrollBy(node, data.get('deltaX', 0), data.get('deltaY', 0))
