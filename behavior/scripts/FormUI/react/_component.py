# -*- coding: utf-8 -*-
"""函数组件的状态按根、组件路径、调用顺序保存。"""
from collections import OrderedDict

from ..core.utils.ui import STRING_TYPES
from ._element import Element, Fragment, textValue, html, fromTree, _BOOLEAN, _EVENTS
from ._layout import Node
from ._item import Item


_rendering = []


class _Hook(object):
    def __init__(self, root, kind):
        self.root = root
        self.kind = kind
        self.value = None
        self.cleanup = None
        self.dependencies = None

    def setValue(self, value):
        if self.root is None:
            return
        new = value(self.value) if callable(value) else value
        if self.value != new:
            self.value = new
            self.root.refresh()

    def dispose(self):
        self.root = None
        if self.cleanup is not None:
            cleanup, self.cleanup = self.cleanup, None
            cleanup()


class Ref(object):
    def __init__(self, value):
        self.current = value


def _hook(kind):
    if not _rendering:
        raise RuntimeError("只能在函数组件内使用 %s。" % kind)
    tree, key, hooks = _rendering[-1]
    previous = tree.root._hooks.get(key, ())
    index = len(hooks)
    created = index >= len(previous)
    hook = _Hook(tree.root, kind) if created else previous[index]
    if hook.kind != kind:
        raise RuntimeError("同一组件的 Hook 调用顺序不能改变。")
    hooks.append(hook)
    return hook, created


def useState(initial):
    """返回当前值和设置函数。设置函数也接受根据旧值计算新值的函数。"""
    hook, created = _hook('useState')
    if created:
        hook.value = initial() if callable(initial) else initial
    return hook.value, hook.setValue


def useRef(initial=None):
    hook, created = _hook('useRef')
    if created:
        hook.value = Ref(initial)
    return hook.value


def useEffect(callback, dependencies=None):
    """原生控件更新完后调用。返回的清理函数在依赖变化或卸载时执行。"""
    hook, created = _hook('useEffect')
    values = tuple(dependencies) if dependencies is not None else None
    if created or values is None or values != hook.dependencies:
        _rendering[-1][0].effects.append((hook, callback, values))


def useObservable(source):
    """读取并订阅 FormUI Observable，更新回调期间使用传入的新值。"""
    if not _rendering:
        raise RuntimeError("只能在函数组件内使用 useObservable。")
    return _rendering[-1][0].observe(source)


class Tree(object):

    def __init__(self, root):
        self.root = root
        self.nodes = OrderedDict()
        self.hooks = {}
        self.effects = []
        self.sources = {}
        self.styles = []
        self.document = Node('#root', {}, None, ())
        self.document.root = root
        self.document.visible = True
        element = root._element
        if isinstance(element, STRING_TYPES):
            element = html(element, root.options.get('events'))
        elif isinstance(element, (list, dict, tuple)):
            element = fromTree(element, root.options.get('events'))
        if callable(element):
            element = Element(element, {}, ())
        self._children(self.document, (element,), ())

    def observe(self, source):
        key = id(source)
        self.sources[key] = source
        if key in self.root._values:
            return self.root._values[key]
        return source.getValue()

    def _resolve(self, value):
        if isinstance(value, dict):
            return dict((key, self._resolve(item)) for key, item in value.items())
        if isinstance(value, (list, tuple)):
            return type(value)(self._resolve(item) for item in value)
        if hasattr(value, 'watch') and hasattr(value, 'getValue'):
            return self.observe(value)
        return value

    def _flatten(self, children):
        for child in children:
            if hasattr(child, 'watch') and hasattr(child, 'getValue'):
                child = self.observe(child)
            if child is None or isinstance(child, bool):
                continue
            if isinstance(child, (list, tuple)):
                for item in self._flatten(child):
                    yield item
            else:
                yield child

    def _children(self, parent, children, path):
        keys = set()
        previousText = None
        for index, child in enumerate(self._flatten(children)):
            if not isinstance(child, Element):
                value = textValue(child)
                if not value or (not value.strip(' \t\r\n') and '\n' in value and parent.tag != 'pre'):
                    continue
                if previousText is not None:
                    # 同一标签的相邻字符串、数字和 Observable 共用一行字形。
                    previousText.props['value'] += value
                    continue
                child = Element('#text', {'value': value}, ())
            previousText = None
            tag = child.type
            props = dict(child.props) if callable(tag) else self._resolve(child.props)
            identifier = props.pop('key', None)
            if identifier is not None:
                if identifier in keys:
                    raise ValueError("同级元素的 key 不能重复：%r" % identifier)
                keys.add(identifier)
            key = path + ((tag, identifier is not None, identifier if identifier is not None else index),)
            if tag is Fragment:
                self._children(parent, child.children, key)
                continue
            if callable(tag):
                props['children'] = child.children
                hooks = self.hooks[key] = []
                _rendering.append((self, key, hooks))
                try:
                    result = tag(props)
                finally:
                    _rendering.pop()
                if key in self.root._hooks and len(self.root._hooks[key]) != len(hooks):
                    raise RuntimeError("同一组件的 Hook 调用次数不能改变。")
                self._children(parent, (result,), key)
                continue
            tag = tag.lower()
            if tag != '#text':
                events = self.root.options.get('events') or {}
                if isinstance(events.get(props.get('id')), dict):
                    props.update(events[props['id']])
                if props.get('_html'):
                    for name in _BOOLEAN.intersection(props):
                        if props[name] is not False and props[name] is not None:
                            props[name] = True
                for name in list(props):
                    if name.lower() in _EVENTS and isinstance(props[name], STRING_TYPES):
                        callback = events.get(props.pop(name))
                        if callable(callback):
                            props[_EVENTS[name.lower()]] = callback
            if 'readOnly' in props:
                props['readonly'] = props.pop('readOnly')
            if tag == 'link' and props.get('rel', '').lower() == 'stylesheet' and props.get('href'):
                self.styles.append(u'@import "%s" %s;' % (props['href'], props.get('media', '')))
                continue
            if tag == 'style':
                self.styles.append(u''.join(textValue(value) for value in child.children))
                continue
            if tag in ('script', 'title', 'link', 'meta', 'template'):
                continue
            if 'className' in props:
                props['class'] = props.pop('className')
            if 'class' in props:
                props['class'] = textValue(props['class'] or '')
            node = Node(tag, props, parent, key)
            node.root = self.root
            self.nodes[key] = node
            if tag == '#text':
                previousText = node
            elif tag == 'item':
                node.item = Item(props)
            elif tag not in ('input', 'textarea', 'img', 'paper-doll'):
                self._children(node, child.children, key)
            self.root._prepareField(node, child.children)

    def reconcile(self, previous):
        # 元素顺序和类型完全相同时沿用布局节点、动画和装饰。只替换最新属性及回调。
        # 先完成检查再写入，结构或选择器条件改变时仍走完整构建。
        if self.styles != previous.styles or list(self.nodes) != list(previous.nodes):
            return None
        dirty = set()
        for key, current in self.nodes.items():
            old = previous.nodes[key]
            if old.topLayer or old.parent.key != current.parent.key:
                return None
            a, b = old.props, current.props
            if a == b:
                continue
            for name in set(a).union(b):
                if name in a and name in b and (a[name] == b[name] or
                        name.startswith('on') and callable(a[name]) and callable(b[name])):
                    continue
                if name not in ('style', 'src', 'value', 'defaultValue', 'width', 'height'):
                    return None
                if name in ('value', 'defaultValue') and current.tag not in ('#text', 'input', 'textarea', 'progress'):
                    return None
                dirty.add(key)
        for key, current in self.nodes.items():
            old = previous.nodes[key]
            old.props = current.props
            old.controlled = current.controlled
            if current.field:
                old.initial = current.initial
            if current.tag == 'item':
                old.item = current.item
        self.document, self.nodes = previous.document, previous.nodes
        return dirty

    def commit(self):
        root = self.root
        previous, root._hooks = root._hooks, self.hooks
        for key, hooks in previous.items():
            if key not in self.hooks:
                for hook in hooks:
                    hook.dispose()
        # 构建机只采样绘制结构，不订阅游戏数据或执行挂载副作用。
        if getattr(root, '_compiling', False):
            return
        for key in list(root._stops):
            if key not in self.sources:
                root._stops.pop(key)()
                root._values.pop(key, None)
        for key, source in self.sources.items():
            if key not in root._stops:
                def changed(value, key=key):
                    if key in root._stops:
                        root._values[key] = value
                        root.refresh()
                root._stops[key] = source.watch(changed, immediate=False)
        for hook, callback, values in self.effects:
            if root.closed:
                break
            if hook.cleanup is not None:
                cleanup, hook.cleanup = hook.cleanup, None
                cleanup()
            if root.closed:
                break
            hook.dependencies = values
            hook.cleanup = callback()
            if hook.cleanup is not None and not callable(hook.cleanup):
                hook.cleanup = None
                raise TypeError("useEffect 只能返回清理函数或 None。")
            if root.closed:
                hook.dispose()
