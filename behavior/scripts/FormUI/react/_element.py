# -*- coding: utf-8 -*-
"""组件和 HTML 共用的元素描述。这个模块不依赖客户端。"""
import re

from ..core.utils.ui import STRING_TYPES


class Element(object):
    """只保存创建参数，同一个元素可以在不同位置重复使用。"""

    def __init__(self, tag, props, children):
        self.type = tag
        self.props = props
        self.children = children


def Fragment(props):
    """组合多个子元素，不在布局或原生界面中增加一层面板。"""
    return props['children']


def createElement(tag, props=None, *children, **options):
    """h('div', {'className': 'card'}, h('span', '标题'))。"""
    if not callable(tag) and not isinstance(tag, STRING_TYPES):
        raise TypeError("元素类型需要使用标签名或组件函数。")
    if props is None:
        props = {}
    elif not isinstance(props, dict):
        children = (props,) + children
        props = {}
    else:
        props = dict(props)
    props.update(options)
    if 'children' in props:
        value = props.pop('children')
        if not children:
            children = value if isinstance(value, (list, tuple)) else (value,)
    return Element(tag, props, tuple(children))


def textValue(value):
    if isinstance(value, bytes):
        return value.decode('utf-8')
    return type(u'')(value)


def nativeText(value):
    return value.encode('utf-8') if str is bytes else value


_VOID = set('area base br col embed hr img input item link meta param source track wbr'.split())
_ENTITIES = {
    'lt': u'<', 'gt': u'>', 'amp': u'&', 'quot': u'"', 'apos': u"'", 'nbsp': u'\xa0',
    'copy': u'©', 'hellip': u'…', 'mdash': u'—', 'ndash': u'–', 'times': u'×', 'middot': u'·'
}
_TAG = re.compile(r"""<!--.*?-->|<![^>]*>|</?[\w:-]+(?:[^"'<>]|"[^"]*"|'[^']*')*>|[^<]+|<""", re.S)
_ATTR = re.compile(r"""([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?""")
_BOOLEAN = set('checked disabled hidden open selected required readonly multiple autofocus novalidate formnovalidate'.split())
_EVENTS = dict((name.lower(), name) for name in (
    'onClick', 'onMouseEnter', 'onMouseLeave', 'onMouseDown', 'onMouseUp', 'onMouseMove',
    'onTouchStart', 'onTouchMove', 'onTouchEnd', 'onTouchCancel', 'onChange', 'onInput',
    'onFocus', 'onBlur', 'onScroll', 'onSubmit', 'onReset', 'onToggle', 'onBeforeToggle', 'onInvalid',
    'onClose', 'onCancel', 'onKeyDown', 'onKeyUp', 'onPointerDown', 'onPointerMove', 'onPointerUp',
    'onPointerCancel', 'onGotPointerCapture', 'onLostPointerCapture', 'onWheel', 'onMoveIn', 'onMoveOut',
    'onDragStart', 'onDrag', 'onDragEnd', 'onDragCancel'
))
_EVENTS.update(dict((key + 'capture', name + 'Capture') for key, name in list(_EVENTS.items())))


def _entity(match):
    name = match.group(1)
    if not name.startswith('#'):
        return _ENTITIES.get(name, match.group())
    number = int(name[2:], 16) if name[1] in 'xX' else int(name[1:])
    if not 0 < number <= 0x10ffff or 0xd800 <= number <= 0xdfff:
        return u'\ufffd'
    if str is not bytes:
        return chr(number)
    try:
        return unichr(number)
    except ValueError:
        number -= 0x10000
        return unichr(0xd800 + (number >> 10)) + unichr(0xdc00 + (number & 1023))


def _decode(value):
    return re.sub(r'&(#\d{1,8}|#[xX][\da-fA-F]{1,6}|\w+);', _entity, value)


def html(source, events=None):
    """将 HTML 片段转为元素。事件名只查传入的回调表，不执行字符串代码。"""
    events = events or {}
    root = Element(Fragment, {}, [])
    stack = [root]
    source = re.sub(r'<script\b[^>]*>.*?</script\s*>', '', textValue(source), flags=re.I | re.S)
    for match in _TAG.finditer(source):
        token = match.group()
        parent = stack[-1]
        if token.startswith('<!'):
            continue
        if token.startswith('</'):
            name = token[2:-1].strip().lower()
            for index in range(len(stack) - 1, 0, -1):
                if stack[index].type == name:
                    del stack[index:]
                    break
            continue
        if token == '<' or not token.startswith('<'):
            parent.children.append(token if parent.type == 'style' else _decode(token))
            continue
        tag = re.match(r'<([\w:-]+)', token).group(1).lower()
        attrs = token[1 + len(tag):-1].rstrip()
        closed = attrs.endswith('/')
        props = {'_html': True}
        for attr in _ATTR.finditer(attrs[:-1] if closed else attrs):
            name = attr.group(1).lower()
            value = next((_decode(item) for item in attr.groups()[1:] if item is not None), True)
            if name in _EVENTS:
                if not callable(events.get(value)):
                    raise ValueError("没有为事件 %s 提供回调 %r。" % (name, value))
                name, value = _EVENTS[name], events[value]
            props[name] = True if name in _BOOLEAN else value
        if events and isinstance(events.get(props.get('id')), dict):
            props.update(events[props['id']])
        if tag in ('li', 'p', 'option', 'tr', 'td', 'th', 'summary') and parent.type == tag:
            stack.pop()
        element = Element(tag, props, [])
        stack[-1].children.append(element)
        if not closed and tag not in _VOID:
            stack.append(element)
    return root

def fromTree(tree, events=None):
    """接收浏览器导出的元素字典或 React 的宿主元素树。事件名称只从传入的表中取值。"""
    if isinstance(tree, (tuple, list)):
        return [fromTree(child, events) for child in tree]
    if not isinstance(tree, dict):
        return tree
    tag = tree.get('type', tree.get('tag', tree.get('tagName')))
    if tag == '#text':
        return tree.get('text', tree.get('value', ''))
    if not isinstance(tag, STRING_TYPES):
        raise ValueError('元素树需要包含已展开的 HTML 标签名。')
    props = dict(tree.get('attributes') or {})
    if 'attributes' in tree:
        props['_html'] = True
        for name in _BOOLEAN.intersection(props):
            props[name] = True
    props.update(tree.get('props') or {})
    children = tree.get('children', props.pop('children', ()))
    if not isinstance(children, (list, tuple)):
        children = [children]
    if tree.get('key') is not None:
        props['key'] = tree['key']
    if events and props.get('id') in events and isinstance(events[props['id']], dict):
        props.update(events[props['id']])
    for name, value in list(props.items()):
        if name.lower() in _EVENTS:
            del props[name]
            if not callable(value):
                value = (events or {}).get(value) if isinstance(value, STRING_TYPES) else None
            if callable(value):
                props[_EVENTS[name.lower()]] = value
    return Element(tag.lower(), props, tuple(fromTree(child, events) for child in children))
