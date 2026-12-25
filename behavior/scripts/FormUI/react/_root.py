# -*- coding: utf-8 -*-
"""挂载点和组件生命周期。"""
from ..core.utils.ui import getTopScreenNode, STRING_TYPES
from ._animation import Timeline, _PAINT
from ._element import textValue
from ._component import Tree
from ._style import StyleSheet, matches
from ._events import EventMixin
from ._forms import FormMixin
from ._paint import Frame, staticBranches


def _layoutChanged(old, nodes):
    if len(old) != len(nodes):
        return True
    for key, node in nodes.items():
        if key not in old:
            return True
        previous, style = old[key]
        if previous is not node:
            if previous.props != node.props:
                return True
            for name in ('x', 'y', 'width', 'height', 'margin', 'border', 'inset', 'horizontal', 'vertical',
                         'clip', 'path', 'containing', 'scrollWidth', 'scrollHeight', 'lines', 'text', 'lineHeight', 'spacing', 'verticalText', 'radii'):
                if hasattr(previous, name):
                    setattr(node, name, getattr(previous, name))
        if style is node.style:
            continue
        for name in set(style) | set(node.style):
            if name in _PAINT or name.endswith('-color') or name.startswith(('background-', 'mask-', 'animation-', 'transition-')):
                continue
            if style.get(name) != node.style.get(name):
                return True
    return False


class Root(FormMixin, EventMixin):

    def __init__(self, size=None, options=None):
        self.options = dict(options or {})
        self._restyle = set()
        self._initForms()
        self._element = None
        self._submitted = False
        self._renderer = self._owner = None
        self._removeListener = None
        self._size = tuple(size) if size else None
        self._css = u''
        self._sheet = self._tree = None
        self._timeline = Timeline()
        self._static = {}
        self._nodes = {}
        self._hooks = {}
        self._stops = {}
        self._values = {}
        self._batch = 0
        self._paintPending = False
        self._dragPaint = self._dragCache = None
        self._editFrame = self._pendingEditor = None
        self._dirty = self._styleDirty = False
        self.closed = False
        self.warnings = []
        self._initEvents()

    def _warn(self, message):
        if message not in self.warnings:
            self.warnings.append(message)
            print('[FormUI] %s' % message)

    def _mount(self, screenNode, parent, slots=None):
        from ._native import Renderer
        self._renderer = Renderer(self, screenNode, parent, slots)
        self._renderer.listen()
        if self._owner is None:
            register = getattr(screenNode, '_registerReactRoot', None)
            if register:
                self._removeListener = register(parent, self)
            else:
                self._watchHost(screenNode)
        self.tick()

    def _watchHost(self, screen):
        """挂到外部界面时不替换宿主 Update、Destroy。"""
        import mod.client.extraClientApi as c
        from ..core.utils.environment import getClientSystem
        system = getClientSystem()
        path = self._renderer.panel.GetPath()
        def update(data):
            if self.closed:
                return
            if not screen.GetBaseUIControl(path):
                self._dispose(True)
                return
            self.tick(getTopScreenNode() is screen)
        listener = (c.GetEngineNamespace(), c.GetEngineSystemName(), 'GameRenderTickEvent', self, update)
        system.ListenForEvent(*listener)
        self._removeListener = lambda: system.UnListenForEvent(*listener)

    def render(self, element, css=None, options=None):
        """更新同一挂载点，类型和 key 未变的组件继续使用原状态。"""
        if self.closed:
            raise RuntimeError("已卸载的界面不能继续渲染。")
        self._element = element
        self._submitted = True
        if options is not None:
            self.options = dict(options)
            self._sheet = None
        if css is not None:
            self._css = textValue(css)
        self.refresh()
        return self

    def refresh(self):
        self._dirty = True
        self._flush()

    def _updateStyle(self, keys=()):
        self._restyle.update(keys)
        self._styleDirty = True
        self._flush()

    def _flush(self):
        if self.closed or self._batch or self._size is None or min(self._size) <= 0:
            return
        self._batch += 1
        try:
            count = 0
            while (self._dirty or self._styleDirty) and not self.closed:
                count += 1
                if count > 32:
                    raise RuntimeError("组件更新次数过多，请检查渲染函数和 useEffect。")
                build = self._dirty or self._tree is None
                self._dirty = self._styleDirty = False
                reused = None
                previous = self._nodes if build else None
                previousSheet = self._sheet
                if build:
                    submitted, self._submitted = self._submitted, False
                    tree = Tree(self)
                    if (submitted and self._tree and self._sheet and not self._top and not self._select and
                            self._size == self._sheet.viewport and
                            u'\n'.join(tree.styles + [self._css]) == self._sheet.css):
                        reused = tree.reconcile(self._tree)
                    self._tree = tree
                    if reused is not None and not reused and not self._restyle and not self._paintPending:
                        tree.commit()
                        continue
                    self._nodes = tree.nodes.copy()
                    self._syncForms()
                    for mapping in (self._inputs, self._scroll):
                        for key in list(mapping):
                            if key not in self._nodes:
                                del mapping[key]
                else:
                    tree = self._tree
                if not build or reused is not None:
                    for node in self._nodes.values():
                        node.states.difference_update(('focus', 'focus-visible', 'focus-within', 'active', 'hover'))
                        node._preferred = None
                self._setStates()
                css = u'\n'.join(tree.styles + [self._css])
                if reused is not None:
                    self._restyle.update(reused)
                dirty = self._restyle if self._restyle and (not build or reused is not None) else None
                self._restyle = set()
                if not self._sheet or self._sheet.viewport != self._size or css != self._sheet.css:
                    self._sheet = StyleSheet(css, self._size, self.options)
                    for warning in self._sheet.data.warnings:
                        self._warn(warning)
                    for node in tree.nodes.values():
                        node.rules = None
                    dirty = None
                if dirty and self._sheet.data.related:
                    for item in tree.nodes.values():
                        if item.key in dirty:
                            continue
                        for selector, target, matched in item.relatedStyle:
                            if selector.match(target) != matched:
                                dirty.add(item.key)
                                break
                old = dict((key, (node, node.style)) for key, node in self._nodes.items()) if dirty else None
                self._sheet.apply(tree.document, dirty)
                self._nodes = tree.nodes.copy()
                for node in tree.nodes.values():
                    for part in node.parts.values():
                        self._nodes[part.key] = part
                        for text in part.children:
                            self._nodes[text.key] = text
                unchanged = set(self._nodes).difference(self._sheet.updated) if dirty else None
                self._timeline.bind(self._nodes.values(), self._sheet, unchanged)
                if previous and reused is None and self._sheet is previousSheet:
                    # 延用未改变的纯图片指令；带节点引用的文字和着色器不得跨树复用。
                    for key, node in self._nodes.items():
                        prior = previous.get(key)
                        if (prior and prior.decorations and prior.style == node.style and not (hasattr(prior, "path") and prior.path)
                                and all(cmd[1] == 'image' for cmd in prior.decorations[1])):
                            node.decorations = prior.decorations
                self._draw(bool(reused) or old is None or _layoutChanged(old, self._nodes), True)
                if build:
                    tree.commit()
        finally:
            self._batch -= 1

    def _requestEditor(self, field):
        if self._renderer and field.key == self._focus and self._editFrame:
            if not self._paintPending or self._pendingEditor is field:
                self._paintPending = True
                self._pendingEditor = field
                return
        self._requestPaint()

    def _requestSelection(self, field):
        self._requestEditor(field)
        # 拖动时立即替换输入框的绘制命令。布局变更仍交给正常的帧更新。
        if (self._pendingEditor is field and self._renderer and self._renderer._pending is None
                and self._editFrame and not self._timeline.active and not self._dirty and not self._styleDirty):
            self._draw(False)

    def _requestPaint(self, panel=None):
        self._pendingEditor = None
        if not self._paintPending or panel is None:
            self._dragPaint = panel
        if self._renderer and self._batch:
            self._paintPending = True
        else:
            self._draw(False, not panel)

    def _draw(self, layout, reset=False):
        field, self._pendingEditor = self._pendingEditor, None
        if (field is not None and not layout and not reset and not self._timeline.active
                and self._editFrame and self._renderer and self._editFrame.repaintEditor(field)):
            self._paintPending = False
            self._renderer.update(self._editFrame)
            return
        panel, self._dragPaint = self._dragPaint, None
        if panel and (not self._panelDrag or self._nodes.get(panel.key) is not panel):
            panel, reset = None, True
        if panel is not self._dragCache or self._paintPending and not panel:
            reset = True
        self._paintPending = False
        document = self._tree.document
        if layout:
            width, height = self._size
            document.layout(width, height, width, height)
        if layout or reset:
            self._dragCache = panel
            self._static = staticBranches(document, self._timeline.active, panel)
        document.place(self._scroll, cache=None if layout or reset else self._static)
        frame = Frame(document, self._static)
        self._editFrame = frame if frame.edit and not frame.lenses and not self._timeline.active else None
        self._targets = frame.targets
        if self._renderer:
            self._renderer.update(frame)

    def tick(self, visible=True):
        if self.closed:
            return
        if self._renderer:
            # 在本帧布局和重绘前处理拖选与长按，选区无需等到下一帧才更新。
            if visible:
                self._renderer.pollEditor()
                if self.closed:
                    return
            size = tuple(self._renderer.parent.GetSize())
            if size != self._size:
                self._size = size
                self._updateStyle()
        if self._dirty or self._styleDirty:
            self._flush()
            if self.closed:
                return
        active = len(self._timeline.active)
        changed, layout = self._timeline.tick(visible)
        if visible and self._notices:
            self._expireNotices()
            if self.closed:
                return
        reset = active != len(self._timeline.active)
        if (changed or reset or self._paintPending) and self._tree and min(self._size) > 0:
            if layout:
                for node in self._nodes.values():
                    node._preferred = None
            self._draw(layout, reset)
        if self._renderer:
            self._renderer.tick(visible)

    def getElementById(self, identifier):
        return next((node for node in self._nodes.values() if node.id == identifier), None)

    def getComputedStyle(self, element, pseudo=None):
        node = self.querySelector(element) if isinstance(element, STRING_TYPES) else element
        if node and pseudo:
            from ._selectors import _ALIASES
            name = pseudo.lstrip(':')
            node = node.parts.get(_ALIASES.get(name, name))
        return dict(node.style) if node else {}

    def querySelector(self, selector):
        return next((node for node in self._nodes.values() if matches(node, selector)), None)

    def querySelectorAll(self, selector):
        return [node for node in self._nodes.values() if matches(node, selector)]

    def unmount(self):
        """移除控件、订阅和后处理，多次调用只卸载一次。"""
        if self.closed:
            return
        owner = self._owner
        self._dispose(False)
        if owner:
            owner.requestClose()

    close = unmount

    def _dispose(self, hostGone):
        if self.closed:
            return
        self.closed = True
        if self._removeListener:
            self._removeListener()
            self._removeListener = None
        for stop in self._stops.values():
            stop()
        self._stops.clear()
        self._values.clear()
        if self._renderer:
            self._renderer.dispose(hostGone)
            self._renderer = None
        self._owner = self._element = self._tree = self._sheet = None
        self._timeline.clear()
        self._css = u''
        self._restyle.clear()
        self.options.clear()
        self._static.clear()
        self._dragPaint = self._dragCache = None
        self._editFrame = self._pendingEditor = None
        self._nodes = {}
        self._initForms()
        self._initEvents()
        hooks, self._hooks = self._hooks, {}
        for entries in hooks.values():
            for hook in entries:
                hook.dispose()
