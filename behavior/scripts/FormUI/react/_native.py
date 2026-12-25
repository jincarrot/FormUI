# -*- coding: utf-8 -*-
"""网易 UI 适配。只有本模块和毛玻璃模块需要操作原生控件。"""
from ._edit_repeat import arm_repeat, repeat_key
from ._edit_touch import reset_blink, update_blink
from itertools import count

from ._blur import Blur, parameters
from ._compiled import Slots, template, GROUP_SIZE as _GROUP_SIZE, SHADERS as _SHADERS
from ._element import textValue, nativeText


_names = count(1)
_RECEIVERS = ('input', 'multiline_input')
_POOL_LIMIT = 320
# 一帧创建约 30 个原生控件会造成卡顿，预留余量给其他 UI。
_CREATE_BUDGET = 16
_EDIT_KEYS = {'8': 'Backspace', '9': 'Tab', '13': 'Enter', '27': 'Escape', '32': ' ',
              '33': 'PageUp', '34': 'PageDown', '35': 'End', '36': 'Home', '37': 'ArrowLeft',
              '38': 'ArrowUp', '39': 'ArrowRight', '40': 'ArrowDown', '46': 'Delete'}
_SHORTCUTS = {'65': 'a', '67': 'c', '86': 'v', '88': 'x', '89': 'y', '90': 'z'}
_TOUCH = (('Down', 'down'), ('Up', 'up'), ('Cancel', 'cancel'), ('Move', 'move'),
          ('MoveIn', 'enter'), ('MoveOut', 'leave'))


def _inserted(before, after):
    """只读原生输入法本次新增的部分。编辑游标可能在缓存开头、末尾或中间。"""
    if not before:
        return after
    if after.startswith(before):
        return after[len(before):]
    if after.endswith(before):
        return after[:-len(before)]
    if before.startswith(after) or before.endswith(after):
        return u''
    start = 0
    end = min(len(before), len(after))
    while start < end and before[start] == after[start]:
        start += 1
    suffix = 0
    while suffix < end - start and before[-1 - suffix] == after[-1 - suffix]:
        suffix += 1
    return after[start:len(after) - suffix]


class _Control(object):

    def __init__(self, screen, parent, kind, name, native=None):
        self.parent = parent
        self.kind = kind
        self.compiled = native is not None
        self.native = native if self.compiled else screen.CreateChildControl('fui_react.' + template(kind), name, parent, False)
        if not self.native:
            raise RuntimeError("无法创建控件 fui_react.%s。" % kind)
        self.control = self.native
        self.geometry = self.data = self.layer = None
        self.identifier = None
        self.visible = not self.compiled
        if kind == 'clip':
            self.native.SetClipsChildren(True)
        elif kind == 'image':
            self.control = self.native.asImage()
        elif kind == 'item':
            self.control = self.native.asItemRenderer()
        elif kind in _RECEIVERS:
            self.control = self.native.asTextEditBox()
        elif kind == 'button':
            self.control = self.native.asButton()
        elif kind == 'doll' or kind in _SHADERS:
            self.control = self.native.asNeteasePaperDoll()

    def _edit(self, data):
        # 原生输入框仅接收输入法提交文本。自绘文档和选区不会被原生光标重置。
        if not self.data or self.data[1] != data[1]:
            self.control.SetEditTextMaxLength(max(32767, data[1] + 1))
        if not self.data or self.data[0] != data[0]:
            self.control.SetEditText(nativeText(data[0]))

    def update(self, geometry, data, layer, origin):
        x, y, width, height, rotation = geometry
        position = (x - origin[0], y - origin[1])
        size = (width, height)
        previous = self.geometry
        if previous == (position, size, rotation) and self.layer == layer and self.data == data:
            return False
        # 单独改变颜色、透明度、贴图时无需刷新整棵原生控件树。
        refresh = previous is None or previous[:2] != (position, size) or layer != self.layer
        if layer != self.layer:
            self.native.SetLayer(layer, False)
            self.layer = layer
        if not previous or size != previous[1]:
            self.native.SetSize(size, False)
        if not previous or position != previous[0]:
            self.native.SetPosition(position)
        if self.kind == 'image':
            if not previous or rotation != previous[2]:
                # CSS 和命中矩阵的正角度沿屏幕顺时针，网易图片的正方向相反。
                self.control.Rotate(-rotation)
            if self.data != data:
                texture, tint, alpha = data[:3]
                sprite = not self.data or self.data[0] != texture
                if sprite:
                    self.control.SetSprite(nativeText(textValue(texture)))
                if len(data) > 3 and data[3]:
                    if sprite or data[3:4] != self.data[3:4]:
                        self.control.SetSpriteUV(data[3][0])
                        self.control.SetSpriteUVSize(data[3][1])
                elif self.data and len(self.data) > 3 and self.data[3]:
                    self.control.SetSpriteUV((0., 0.))
                    self.control.SetSpriteUVSize((0., 0.))
                gray = len(data) > 4 and data[4]
                previousGray = bool(self.data and len(self.data) > 4 and self.data[4])
                if (gray != previousGray or sprite and gray) and hasattr(self.control, 'SetSpriteGray'):
                    self.control.SetSpriteGray(gray)
                if sprite or tint != self.data[1]:
                    self.control.SetSpriteColor(tint)
                if sprite or alpha != self.data[2]:
                    self.control.SetAlpha(alpha)
        elif self.kind == 'item' and self.data != data:
            # 重新绑定失败时不能让上一格的图标留在新位置。
            visible = bool(self.control and self.control.SetUiItem(*data))
            if self.visible != visible:
                self.native.SetVisible(visible, False)
                self.visible = visible
                refresh = True
        elif self.kind in _RECEIVERS and self.data != data:
            self._edit(data)
        elif self.kind == 'doll' and (self.data != data or not previous or rotation != previous[2]):
            params = dict(data)
            params['init_rot_z'] = params.get('init_rot_z', 0.0) + rotation
            if 'skeleton_model_name' in params:
                self.control.RenderSkeletonModel(params)
            elif 'block_geometry_model_name' in params:
                self.control.RenderBlockGeometryModel(params)
            else:
                self.control.RenderEntity(params)
        self.geometry = (position, size, rotation)
        self.data = data
        return refresh


class Renderer(object):
    _repeatDelete = None
    _enterEcho = None

    def __init__(self, root, screen, parent, slots=None):
        self.root = root
        self.screen = screen
        self.parent = parent
        self._canvas = None
        self._mouse = None
        self._pointer = None
        self.panel = (parent.GetChildByPath('/react') if slots is not None else
                      screen.CreateChildControl('fui.embedded_root', 'react_%s' % next(_names), parent))
        if not self.panel:
            raise RuntimeError("无法创建 React 挂载面板。")
        self._slots = Slots(self.panel, slots) if slots is not None else None
        self.controls = {}
        self._pool = {}
        self._groups = {}
        self._clipNeeds = {}
        self._pending = None
        self._created = 0
        self._keys = None
        self._sources = {}
        self.inputs = {}
        self.labels = {}
        self._actorRender = None
        self._labelFrame = None
        self.glass = []
        self.regions = []
        self._lastFrame = None
        self._visible = True
        self._selected = None
        self._listeners = []
        self._game = self._resume = None
        self._prefix = self._echo = self._buffer = u''
        self._echoTicks = 0

    def listen(self):
        import mod.client.extraClientApi as c
        from ..core.utils.environment import getClientSystem
        system = getClientSystem()
        # 触摸软键盘可能没有按键事件，用一个空格接收退格。
        reset_blink(self.root)
        self._prefix = u'' if c.GetPlatform() == 0 else u' '
        for name, callback in (('OnKeyPressInGame', self._key), ('MouseWheelClientEvent', self._wheel)):
            listener = (c.GetEngineNamespace(), c.GetEngineSystemName(), name, self, callback)
            system.ListenForEvent(*listener)
            self._listeners.append((system, listener))

    def _gameComponent(self):
        if self._game is None:
            import mod.client.extraClientApi as c
            self._game = c.GetEngineCompFactory().CreateGame(c.GetLevelId())
        return self._game

    def writeClipboard(self, text):
        return bool(self._gameComponent().SetClipboardContent(nativeText(text)))

    def readClipboard(self):
        # 只在用户粘贴时读取；原生框可能还会收到同一次 Ctrl+V。
        value = self._gameComponent().GetClipboardContent()
        self._echo = textValue(value) if value else u''
        self._echoTicks = 3
        return self._echo

    def _enter(self, source):
        # 同一次换行可能先到按键、也可能先到输入法。只配对不同来源的事件。
        control = self._selected
        key = self.root._focus
        node = self.root._nodes.get(key)
        if not control or not node or node.tag != 'textarea' or self.inputs.get(key) is not control:
            return False
        if self._prefix or source == 'key':
            self._resume = control
        now = self.root._timeline._now()
        last = self._enterEcho
        if last and source != last[0] and now <= last[1]:
            self._enterEcho = None
            return True
        self._enterEcho = source, now + .16
        return False

    def _readInput(self):
        control = self._selected
        key = self.root._focus
        if not control or self.inputs.get(key) is not control or key not in self.root._nodes:
            return
        raw = control.control.GetEditText()
        if raw is None:
            return
        value = textValue(raw)
        before = self._buffer
        if value == before:
            return
        # Windows 输入法保留着当前会话。每次 SetEditText('') 会让旧内容在下一次提交时重新出现。
        self._buffer = value
        inserted = _inserted(before, value)
        if self._prefix and not value:
            control.control.SetEditText(nativeText(self._prefix))
            self._buffer = self._prefix
        if not inserted and self._prefix and len(value) < len(before):
            self.root.keyDown('Backspace')
            return
        if not inserted:
            return
        if self._echoTicks:
            echoed = self._echo.replace(u'\r\n', u'\n')
            self._echoTicks = 0
            self._echo = u''
            if (value == echoed or inserted.replace(u'\r\n', u'\n') in (echoed, echoed.replace(u'\n', u''))):
                return
        # 手机输入法可把候选词和回车一起提交。配对时仅移除那一次换行。
        if inserted.endswith((u'\n', u'\r')) and (self._prefix or inserted in (u'\n', u'\r', u'\r\n')):
            if self._enter('ime'):
                inserted = inserted[:-2] if inserted.endswith(u'\r\n') else inserted[:-1]
        else:
            self._enterEcho = None
        if inserted:
            self.root.insertText(inserted)

    def _key(self, data):
        if not self._visible or self.root.closed:
            return
        code = str(data.get('key'))
        down = str(data.get('isDown')) == '1'
        pressed = self.root._keysDown
        if down:
            # 客户端有时也会重复发 Down，由界面时钟统一控制连发速度。
            if self._repeatDelete and self._repeatDelete[0] == code:
                return
            if code not in ('16', '17', '18'):
                self._repeatDelete = None
            reset_blink(self.root)
            pressed.add(code)
        else:
            pressed.discard(code)
            if self._repeatDelete and self._repeatDelete[0] == code:
                self._repeatDelete = None
        key = _EDIT_KEYS.get(code)
        if '17' in pressed and '18' not in pressed:
            key = _SHORTCUTS.get(code, key)
        if not key:
            return
        if down:
            # 方向键、删除、换行之前先提交同一帧已输入的字。
            if key != ' ' and not (key == 'v' and '17' in pressed):
                self._readInput()
                if self.root.closed:
                    return
            # 只跟踪有按下/抬起事件的物理键，软键盘合成的退格仍只删一次。
            if key == 'Enter' and self._enter('key'):
                return
            arm_repeat(self, code, key)
            self.root.keyDown(key, '16' in pressed, data)
        else:
            self.root.keyUp(key, data)

    def _repeatKey(self):
        repeat_key(self)

    def _wheel(self, data):
        if not self._visible or self.root.closed:
            return
        mouse = self._mousePosition()
        if mouse:
            x, y = self.panel.GetGlobalPosition()
            delta = -32 if str(data.get('direction')) == '1' else 32
            self.root.dispatch('wheel', mouse[0] - x, mouse[1] - y, dict(data, deltaY=delta))

    def _select(self, control):
        if self._selected is control:
            return
        self._repeatDelete = None
        if self._selected:
            self.screen.SetSelectControl(self._selected.native.GetPath(), False)
            if self._buffer != self._prefix:
                self._selected.control.SetEditText(nativeText(self._prefix))
        self._buffer = self._prefix
        self._selected = control
        self._enterEcho = self._resume = None
        self._echoTicks = 0
        self._echo = u''
        if control:
            self.screen.SetSelectControl(control.native.GetPath(), True)

    def _mousePosition(self):
        if self._mouse is None:
            import mod.client.extraClientApi as c
            self._mouse = c.GetEngineCompFactory().CreateActorMotion(c.GetLocalPlayerId())
        return self._mouse.GetMousePosition() if self._mouse else None

    def _startGrip(self, gesture, point):
        # 只有选区手柄需要在缺少 Move 回调时补采触点。按下时校准 UI 缩放。
        import mod.client.extraClientApi as c
        gesture.lastNative = point
        if not hasattr(c, 'GetTouchPos'):
            return
        touch = c.GetTouchPos()
        if not touch or min(touch) < 0 or not any(touch):
            return
        sx = sy = 1.
        game = self._gameComponent()
        size = game.GetScreenSize() if game and hasattr(game, 'GetScreenSize') else None
        if size and min(size) > 0:
            view = self._viewport()[0]
            rx, ry = float(view[0])/size[0], float(view[1])/size[1]
            if (abs(touch[0]*rx-point[0]) + abs(touch[1]*ry-point[1]) <
                    abs(touch[0]-point[0]) + abs(touch[1]-point[1])):
                sx, sy = rx, ry
        # 某些客户端只提供上一次世界点击的位置，不能用它代替当前手指。
        if max(abs(touch[0]*sx-point[0]), abs(touch[1]*sy-point[1])) <= 8:
            gesture.sample = (tuple(touch), tuple(touch), point, sx, sy)

    def _pollGrip(self, gesture):
        key = self.root._editDrag
        if key is None or key != self.root._active or key != self.root._focus:
            return
        import mod.client.extraClientApi as c
        touch = c.GetTouchPos()
        reported, gesture.nativeMove = gesture.nativeMove, False
        if not touch or min(touch) < 0 or not any(touch):
            return
        start, last, down, sx, sy = gesture.sample
        touch = tuple(touch)
        if last == touch:
            return
        gesture.sample = (start, touch, down, sx, sy)
        if reported:
            return
        # 原生回调优先，缺帧时走同一套捕获、坐标变换和选区更新。
        px = down[0] + (touch[0]-start[0])*sx
        py = down[1] + (touch[1]-start[1])*sy
        x, y = self.panel.GetGlobalPosition()
        self.root.dispatch('move', px-x, py-y, dict(TouchEvent=4, TouchPosX=px, TouchPosY=py, pointerType='touch'))

    def pollEditor(self):
        if not self._visible or self.root.closed:
            return
        gesture = self.root._touchEdit
        if gesture and gesture.sample:
            self._pollGrip(gesture)
        if self.root.closed or self._pending is not None:
            return
        if self._pointer and (self._pointer[3] is not None or self.root._panelDrag):
            self._movePointer()
        if self._repeatDelete and not self.root.closed:
            self._repeatKey()
        if not self.root.closed:
            update_blink(self.root)

    def _movePointer(self, release=None):
        # SetButtonTouchMoveCallback 只在触屏模式触发。键鼠按下期间从界面更新里补发移动。
        if self._pointer is None:
            return
        key, previous, data, pressed = self._pointer
        if self.root._active != key or key not in self.root._nodes:
            self._pointer = None
            return
        # 输入法可能截走 Up。仅在原生按钮仍处于按下态时用鼠标位置扩展选区。
        if pressed is not None and release is None:
            if self.root._editDrag != key or not pressed.GetVisible():
                self._pointer = None
                # 没有收到过移动的设备仍可用 Up 终点完成两点拖选。
                if self.root._dragged:
                    self.root._endEditDrag()
                return
        point = self._mousePosition()
        if point is None:
            self._pointer = None
            return
        point = tuple(point)
        if point == previous:
            return
        # 两次 Update 之间松手时，只补发能确认的末次移动，忽略按钮回传的按下位置。
        if release is not None:
            start = data['TouchPosX'], data['TouchPosY']
            if release == start or point != release:
                return
        self._pointer = key, point, data, pressed
        x, y = self.panel.GetGlobalPosition()
        move = dict(data, TouchEvent=4, TouchPosX=point[0], TouchPosY=point[1])
        self.root.dispatch('move', point[0] - x, point[1] - y, move)

    def _bind(self, button):
        button.AddTouchEventParams({'isSwallow': True})
        for suffix, action in _TOUCH:
            def handle(data, action=action):
                if self.root.closed or not self._visible:
                    return
                gesture = self.root._touchEdit
                movingGrip = action == 'move' and gesture and gesture.handle is not None
                if self._pending is not None and not movingGrip and action not in ('up', 'cancel'):
                    return
                if action == 'down':
                    self._repeatDelete = None
                    reset_blink(self.root)
                if action == 'down' and self.root._focus in self.root._editors:
                    self._readInput()
                    if self.root.closed:
                        return
                x, y = self.panel.GetGlobalPosition()
                point = data['TouchPosX'], data['TouchPosY']
                if movingGrip:
                    # 重复的按下坐标不是新移动，不得覆盖已补采的手指位置。
                    if point == (0, 0) or point == gesture.lastNative:
                        return
                    gesture.lastNative = point
                    gesture.nativeMove = True
                if point == (0, 0) and action != 'move' and not self._prefix:
                    point = tuple(self._mousePosition() or point)
                elif action == 'up' and self._pointer is not None:
                    self._movePointer(point)
                    if self.root.closed:
                        return
                if action in ('down', 'up', 'cancel', 'move'):
                    # 收到原生移动时改由触屏回调接管，移出按钮仍保留按下目标。
                    self._pointer = None
                self.root.dispatch(action, point[0] - x, point[1] - y, data)
                if action == 'down' and not self.root.closed and self._prefix:
                    gesture = self.root._touchEdit
                    if gesture and gesture.handle is not None:
                        self._startGrip(gesture, point)
                        return
                if action == 'down' and not self.root.closed and self.root._needsMove():
                    key = self.root._active
                    pressed = None
                    if self.root._panelDrag and (self._prefix or data.get('pointerType') in ('touch', 'pen')):
                        return
                    if self.root._editDrag is not None:
                        # 复用按钮模板中已有的 pressed 子面板，不创建额外控件。
                        control = self.controls.get((key, 'button', 0))
                        if self._prefix or data.get('pointerType') in ('touch', 'pen') or not control:
                            return
                        pressed = control.native.GetChildByPath('/pressed')
                        if not pressed or not hasattr(pressed, 'GetVisible'):
                            return
                    self._pointer = key, point, dict(data, TouchPosX=point[0], TouchPosY=point[1]), pressed
            getattr(button, 'SetButtonTouch' + suffix + 'Callback')(handle)

    def _viewport(self):
        if self._canvas is None:
            self._canvas = (self.screen.GetBaseUIControl('/variables_button_mappings_and_controls')
                            or self.screen.GetBaseUIControl('/panel') or self.parent)
        return tuple(self._canvas.GetSize()), tuple(self.panel.GetGlobalPosition())

    def _allocate(self, parent, kind, prepare):
        if self._slots:
            native = self._slots.take(parent, kind)
            if native is not None:
                return _Control(self.screen, parent, kind, None, native)
        groups = self._groups.get(id(parent))
        if groups is None:
            # 预置控件占用的同级位置也计入分组宽度。
            used = self._slots.widths.get(id(parent), 0) if self._slots else 0
            groups = self._groups[id(parent)] = [[parent, used]]
        group = next((entry for entry in groups if entry[1] < _GROUP_SIZE), None)
        if prepare and self._created + (1 if group else 2) > _CREATE_BUDGET:
            return None
        if group is None:
            panel = self.screen.CreateChildControl('fui_react.mount', 'g%s' % next(_names), parent, False)
            if not panel:
                raise RuntimeError("无法创建原生控件分组。")
            panel.SetLayer(0, False)
            group = [panel, 0]
            groups.append(group)
            self._created += 1
        control = _Control(self.screen, group[0], kind, 'r%s' % next(_names))
        control.parent = parent
        control.group = group
        group[1] += 1
        self._created += 1
        return control

    def _remove(self, control):
        self._groups.pop(id(control.native), None)
        self.screen.RemoveChildControl(control.native)
        group = control.group
        group[1] -= 1
        if not group[1] and group[0] is not control.parent:
            self._groups[id(control.parent)].remove(group)
            self.screen.RemoveChildControl(group[0])

    def _put(self, control):
        # 控件不能跨原生父面板搬动。裁剪面板本身也可复用，子池随面板保留。
        kind = template(control.kind)
        self._pool.setdefault((id(control.parent), kind), []).append(control)

    def _recycle(self, keys):
        needed = set(keys)
        for key, control in list(self.controls.items()):
            if key in needed or (len(key) > 3 and key[:3] in needed):
                continue
            if control is self._selected:
                self._select(None)
            if control.kind in ('input', 'multiline_input', 'item'):
                control.data = None
            self._put(self.controls.pop(key))

    def _hideUnused(self):
        changed = False
        # 从叶子开始回收超限控件。父面板保留到其子控件全部释放。
        count = sum(len(pool) for pool in self._pool.values())
        if self._slots and count > _POOL_LIMIT:
            count -= sum(control.compiled for pool in self._pool.values() for control in pool)
        for name in sorted(list(self._pool), key=lambda key: key[1] == 'clip'):
            controls = self._pool[name]
            for control in list(reversed(controls)):
                if count > _POOL_LIMIT and not control.compiled and (control.kind != 'clip' or
                        not any(key[0] == id(control.native) for key in self._pool)):
                    controls.remove(control)
                    self._remove(control)
                    count -= 1
                    changed = True
                elif control.visible:
                    control.native.SetVisible(False, False)
                    control.visible = False
                    changed = True
            if not controls:
                del self._pool[name]
        return changed

    def _clipMatch(self, key, candidates):
        # React 重挂载时标识会变。优先匹配真实子控件需求，避免大列表被短文本抢占。
        needs = self._clipNeeds.get(key, {})
        best = None
        for i, candidate in enumerate(candidates):
            ident = id(candidate.native)
            missing = spare = 0
            for kind in ('clip', 'image', 'run', 'button', 'item', 'input', 'multiline_input', 'doll'):
                delta = needs.get(kind, 0) - len(self._pool.get((ident, kind), ()))
                if self._slots:
                    delta -= self._slots.count(candidate.native, kind)
                if delta > 0:
                    missing += delta
                else:
                    spare -= delta
            cost = (missing, candidate.clipKey != key, spare, i)
            if best is None or cost < best:
                best = cost
        return best[-1]

    def _control(self, key, kind, parent, prepare=False):
        control = self.controls.get(key)
        if control and control.parent is not parent:
            if control is self._selected:
                self._select(None)
            self._put(self.controls.pop(key))
            control = None
        if control is None:
            name = (id(parent), template(kind))
            available = self._pool.get(name)
            if available:
                if kind in _SHADERS and key in self.labels:
                    # 优先保留已经绑定该实体标识的控件，避免换页反复 RenderEntity。
                    target = self.labels[key].identifier
                    index = next((i for i, candidate in enumerate(available) if candidate.identifier == target), -1)
                    control = available.pop(index)
                elif kind == 'clip':
                    # 优先恢复同一路径的裁剪树，保住其全部子控件。
                    control = available.pop(self._clipMatch(key, available))
                else:
                    control = available.pop()
                if not available:
                    del self._pool[name]
                control.kind = kind
            else:
                control = self._allocate(parent, kind, prepare)
                if control is None:
                    return None
                if kind == 'button':
                    self._bind(control.control)
                if prepare and control.visible:
                    control.native.SetVisible(False, False)
                    control.visible = False
            if kind == 'clip':
                control.clipKey = key
            self.controls[key] = control
        if not prepare and not control.visible and (control.kind != 'item' or control.data is None):
            control.native.SetVisible(True, False)
            control.visible = True
            control.layer = None
        return control

    def _reserve(self, frame):
        # 只准备原生对象；整页就绪后才改位置、显隐和命中，避免逐行闪现。
        for key, kind, clip, geometry, data in frame.commands:
            if kind in _SHADERS and key not in self.labels:
                continue
            parent = self.controls[clip].native if clip else self.panel
            if self._control(key, kind, parent, True) is None:
                return False
        return True

    def _prepareControls(self, commands):
        """动画只改变坐标和外观时，保留已有的原生控件和标识。"""
        keys = [command[0] for command in commands]
        sources = dict((key, data.identifier) for key, kind, clip, geometry, data in commands
                       if kind == 'shader' or kind == 'surface' and hasattr(data, 'identifier'))
        if self._keys == keys and self._sources == sources:
            return False
        self._keys, self._sources = keys, sources
        self._clipNeeds.clear()
        for key, kind, clip, geometry, data in commands:
            if clip is not None:
                kinds = self._clipNeeds.setdefault(clip, {})
                kind = template(kind)
                kinds[kind] = kinds.get(kind, 0) + 1
        self._prepareLabels([key for key in keys if key[1] in _SHADERS], sources)
        self._recycle(keys)
        return True

    def _prepareLabels(self, keys, sources):
        """预留文字所需标识，其余才用于着色器面板。"""
        from ._label import Label
        keys.sort(key=lambda key: key[1] != 'run')
        active = set(keys)
        available = []
        for key in list(self.labels):
            label = self.labels[key]
            identifier = None if isinstance(label.index, int) else label.identifier
            if key not in active or sources.get(key) != identifier:
                label = self.labels.pop(key)
                if not isinstance(label.index, int):
                    label.dispose()
                else:
                    available.append(label)
        for key in keys:
            if key in self.labels:
                continue
            if available and key not in sources:
                label = available.pop()
            else:
                label = Label.create(sources.get(key), self._actorRender)
            if label is None and key[1] == 'shader':
                self.root._warn('着色器面板需要独占实体标识 %s。' % sources[key])
            if label is None and key[1] == 'run':
                spare = next((item for item in self.labels if item[1] == 'surface' and item not in sources), None)
                if spare:
                    label = self.labels.pop(spare)
                else:
                    self.root._warn('纸娃娃文字需要 SetEntityUIExtraUniforms 和可用的独立实体标识。')
            if label is not None:
                self.labels[key] = label
                self._actorRender = label.component
        for label in available:
            label.dispose()
        if len(self.labels) != len(keys):
            # 标识可能暂时被别的挂载点占用，下一次绘制时重新分配。
            self._keys = None

    def _fallbackPanel(self, key, parent, surface, origin, layer, active):
        from ._paint import Frame
        frame = Frame(None)
        if hasattr(surface, 'fallback'):
            surface.fallback(frame)
        else:
            frame._background(surface.node, None, surface.alpha, shader=False)
        changed = False
        for index, command in enumerate(frame.commands):
            imageKey = key + (index,)
            image = self._control(imageKey, 'image', parent)
            layer += 1
            changed |= image.update(command[3], command[4], layer, origin)
            active.add(imageKey)
        return changed, layer

    def update(self, frame):
        active = set()
        origins = {None: (0.0, 0.0)}
        layers = {}
        offsets = {None: 0}
        overlays = frame.overlays
        highest = 0
        if self._selected and self.inputs.get(self.root._focus) is not self._selected:
            self._select(None)
        previousFrame = self._labelFrame
        rebuilt = self._prepareControls(frame.commands) or self._pending is not None
        if rebuilt and not self._reserve(frame):
            self._pending = frame
            return
        self._pending = None
        self.inputs = {}
        changed = False
        if self.labels:
            self._labelFrame = self._viewport()
        failedItem = None
        for key, kind, clip, geometry, data in frame.commands:
            # 子控件的层相对裁剪面板叠加。弹层要高于所有已绘制的子树。
            if key in overlays:
                layers[None] = highest
            if failedItem == key[0] and kind in ('image', 'run'):
                if key in self.labels:
                    self.labels.pop(key).dispose()
                    self._keys = None
                continue
            parent = self.controls[clip].native if clip else self.panel
            if kind in _SHADERS:
                label = self.labels.get(key)
                if label is None:
                    if kind == 'surface':
                        dirty, layers[clip] = self._fallbackPanel(key, parent, data, origins[clip],
                                                                 layers.get(clip, 0), active)
                        changed |= dirty
                    continue
                control = self._control(key, kind, parent)
                changed |= control.update(geometry, None, layers.get(clip, 0) + 1, origins[clip])
                bound = label.bind(control)
                dirty = label.previous is None or label.group is not data or previousFrame != self._labelFrame
                if not bound or (dirty and not label.update(data, *self._labelFrame)):
                    self.labels.pop(key).dispose()
                    self._keys = None
                    self.root._warn('无法设置纸娃娃材质参数，请检查实体、材质和当前渲染后端。')
                    if kind == 'surface':
                        dirty, layers[clip] = self._fallbackPanel(key, parent, data, origins[clip],
                                                                 layers.get(clip, 0), active)
                        changed |= dirty
                    continue
                data = None
            else:
                control = self._control(key, kind, parent)
            if kind == 'clip':
                origins[key] = geometry[:2]
            if kind in _RECEIVERS:
                self.inputs[key[0]] = control
                data = (self._prefix, data[1])
            layer = layers.get(clip, 0) + 1
            layers[clip] = layer
            absolute = offsets[clip] + layer
            highest = max(highest, absolute)
            if kind == 'clip':
                offsets[key] = absolute
            if kind not in _SHADERS:
                changed |= control.update(geometry, data, layer, origins[clip])
            if kind == 'item' and not control.visible:
                failedItem = key[0]
                self.root._warn('无法渲染物品 %s，请检查物品标识、附加值和资源包。' % data[0])
            active.add(key)
        if self._selected and self._selected not in self.inputs.values():
            self._select(None)
        # 先移除子控件，再移除裁剪面板，避免使用已经失效的原生对象。
        removed = [key for key in self.controls if key not in active]
        for key in sorted(removed, key=lambda item: len(item[0]), reverse=True):
            unused = self.controls.pop(key)
            if unused.kind == 'clip' or unused.compiled:
                if unused.compiled:
                    unused.data = None
                self._put(unused)
            else:
                self._remove(unused)
            changed = True
        if rebuilt or removed:
            changed |= self._hideUnused()
        if changed:
            self.screen.UpdateScreen()
        if self._visible:
            self._focusInput()
        self.regions = frame.glass
        while len(self.glass) > len(self.regions):
            self.glass.pop().dispose()
        while len(self.glass) < len(self.regions):
            self.glass.append(Blur())
        self._updateGlass(True, self._labelFrame if self.labels else None)

    def _updateGlass(self, force=False, frame=None):
        if not self.glass or not self._visible:
            return
        viewport, origin = frame or self._viewport()
        if not force and (viewport, origin) == self._lastFrame:
            return
        self._lastFrame = viewport, origin
        if min(viewport) <= 0:
            return
        for effect, (node, blur, alpha, clip) in zip(self.glass, self.regions):
            values = parameters(node, blur, alpha, viewport, origin, clip)
            if not effect.update(values):
                self.root._warn('当前客户端无法开启场景模糊，保留原生背景。')

    def _focusInput(self):
        # 自绘光标立即显示，首次拖选结束后再让隐藏的输入法接收框取得焦点。
        if self._pointer is None or self._pointer[3] is None:
            self._select(self.inputs.get(self.root._focus))

    def followLabels(self):
        frame = None
        if self.labels:
            frame = self._viewport()
            if self._labelFrame != frame:
                self._labelFrame = frame
                for label in self.labels.values():
                    if not label.update(label.group, *frame):
                        self.root._warn('无法更新纸娃娃文字的位置。')
                        break
        return frame

    def tick(self, visible):
        if visible and self._pending is not None and not self._created:
            self.update(self._pending)
        self._created = 0
        if self._visible != visible:
            self._visible = visible
            self._select(self.inputs.get(self.root._focus) if visible else None)
            if not visible:
                reset_blink(self.root)
                self.root._keysDown.clear()
                self._repeatDelete = self._pointer = None
                for effect in self.glass:
                    effect.hide()
                self._lastFrame = None
                if self.root._active is not None:
                    self.root.dispatch('cancel', 0, 0)
        if not visible or self._pending is not None:
            return
        if self._pointer and self._pointer[3] is None and not self.root._panelDrag:
            self._movePointer()
        if self.root.closed:
            return
        if self._selected is None and self.root._focus in self.inputs:
            self._focusInput()
        frame = self.followLabels()
        self._updateGlass(frame=frame)
        if self._selected and not self.root.closed:
            if self._resume is self._selected and self.inputs.get(self.root._focus) is self._selected:
                self._resume = None
                self.screen.SetSelectControl(self._selected.native.GetPath(), True)
            self._readInput()
            if self._echoTicks:
                self._echoTicks -= 1
                if not self._echoTicks:
                    self._echo = u''

    def dispose(self, hostGone):
        self._repeatDelete = None
        self._mouse = self._pointer = self._game = self._resume = None
        self._echo = u''
        if not hostGone:
            self._select(None)
        self._buffer = u''
        self._selected = None
        for system, listener in self._listeners:
            system.UnListenForEvent(*listener)
        self._listeners = []
        for label in self.labels.values():
            label.dispose()
        self.labels.clear()
        self._actorRender = None
        for effect in self.glass:
            effect.dispose()
        self.glass = []
        self.inputs.clear()
        self.controls.clear()
        self._pool.clear()
        self._groups.clear()
        self._clipNeeds.clear()
        self._pending = None
        self._keys = None
        self._sources.clear()
        if not hostGone:
            if self._slots:
                self.panel.SetVisible(False)
            else:
                self.screen.RemoveChildControl(self.panel)
        self._slots = None
