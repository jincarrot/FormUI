# -*- coding: utf-8 -*-
"""由 CSS 和表单状态生成的布局节点，不参与 DOM 兄弟序号或 :has 查询。"""
import re

from ..core.utils.ui import STRING_TYPES
from ._element import textValue
from ._layout import Node
from ._values import number, clamp, splitValues


def appearance(node, style, custom):
    tag, props = node.tag, node.props
    if tag in ('button', 'input', 'select', 'textarea'):
        if custom or props.get('type') in ('range', 'checkbox', 'radio'):
            for key in list(style):
                if key.startswith(('background', 'padding', 'border', 'color')):
                    del style[key]
        if tag == 'input' and props.get('type') in ('checkbox', 'radio'):
            style.update({'width': '1em', 'height': '1em'})
            if not custom:
                style['background-color'] = '#dedede'
                if props['type'] == 'radio':
                    for name in ('top-left', 'top-right', 'bottom-left', 'bottom-right'):
                        style['border-' + name + '-radius'] = '50%'
        if tag == 'input' and props.get('type') == 'range':
            style.update({'width': 129, 'height': 16})
    if tag == 'progress':
        style.update({'width': '10em', 'height': '1em'})
    if tag == 'dialog' or 'popover' in props:
        style.update({'position': 'fixed', 'width': 'fit-content', 'height': 'fit-content', 'background-color': 'white', 'color': 'black'})
        for side in ('left', 'right', 'top', 'bottom'):
            style[side] = 0
            style['margin-' + side] = 'auto'
            style['padding-' + side] = '1em' if tag == 'dialog' else 4


def _content(value, node):
    result = []
    for part in splitValues(value):
        if part[:1] in ('"', "'"):
            result.append(re.sub(r'\\([0-9a-fA-F]{1,6})\s?', _escape, part[1:-1]).replace('\\"', '"').replace("\\'", "'"))
        elif part.startswith('attr('):
            key, sep, default = part[5:-1].partition(',')
            result.append(textValue(node.props.get(key.strip(), default.strip(' "\''))))
    return u''.join(result)


def _escape(match):
    from ._element import _entity
    return _entity(re.match(r'(.*)', '#x' + match.group(1)))


def _part(sheet, node, name, defaults, value=None, axis=''):
    key = node.key + (('::' + name, True, axis),)
    part = Node('::' + name, {}, None, key)
    part.parent = node
    part.pseudo = name
    part.root = node.root
    part.states.update(node.states)
    if axis:
        part.states.add(axis)
    part.rules = sheet.data.candidates(node, name)
    if not part.rules and name in ('before', 'after'):
        return
    sheet.compute(part, defaults)
    node.relatedStyle.extend(part.relatedStyle)
    style = part.style
    if any(rule.dependencies.intersection(('hover', 'active')) for _, rule, entries in part.rules):
        node.pointerStyle = True
    content = style.get('content')
    if name in ('before', 'after') and content in (None, 'none', 'normal'):
        return
    if name == 'marker' and content == 'none':
        return
    if content and content not in ('none', 'normal'):
        if content.startswith('url('):
            style['background-image'] = content
            style.setdefault('background-size', 'contain')
        else:
            value = _content(content, node)
    if value:
        Node('#text', {'value': textValue(value)}, part, key + (('#text', False, 0),))
    node.parts[name + axis] = part
    if name in ('before', 'marker', 'backdrop'):
        node.children.insert(0, part)
    else:
        node.children.append(part)
    return part


def generate(sheet, node):
    if node.parts:
        node.children = [child for child in node.children if not child.pseudo]
        node.parts.clear()
    if node.tag == '#root':
        return
    pseudos = sheet.data.pseudos
    style, props = node.style, node.props
    custom = style.get('appearance') == 'none'
    kind = props.get('type')
    if 'before' in pseudos:
        _part(sheet, node, 'before', {'display': 'inline'})
    if node.tag == 'optgroup' and node.props.get('label'):
        _part(sheet, node, 'marker', {'display': 'block', 'font-weight': 'bold', 'padding-left': 4}, props['label'])
    if node.tag in ('li', 'summary') and style.get('list-style-type') != 'none':
        value = u'• '
        if node.tag == 'summary':
            value = u'▼ ' if node.parent.props.get('open') else u'▶ '
        elif node.parent.tag == 'ol':
            value = '%d. ' % (1 + sum(1 for c in node.parent.children[:node.parent.children.index(node)] if c.tag == 'li'))
        _part(sheet, node, 'marker', {'display': 'inline'}, value)
    if node.tag in ('textarea', 'input') and props.get('placeholder') and not props.get('value'):
        _part(sheet, node, 'placeholder', {'position': 'absolute', 'opacity': .6,
              'pointer-events': 'none', 'display': 'block'}, props['placeholder'])
    if node.tag == 'input' and kind == 'range':
        vertical = style.get('writing-mode', '').startswith('vertical') or props.get('orient') == 'vertical'
        if vertical and style.get('width') == 129 and style.get('height') == 16:
            style['width'], style['height'] = 16, 129
        for name, thumb in (('-webkit-slider-runnable-track', False), ('-webkit-slider-thumb', True)):
            part = {'position': 'absolute', 'display': 'block', 'pointer-events': 'none',
                    'width': 14 if thumb else (4 if vertical else '100%'),
                    'height': 14 if thumb else ('100%' if vertical else 4)}
            if not custom:
                part['background-color'] = style.get('accent-color', '#246fdc') if thumb else '#b8b8b8'
            _part(sheet, node, name, part)
    if node.tag == 'progress':
        for name in ('-webkit-progress-bar', '-webkit-progress-value'):
            part = {'position': 'absolute', 'display': 'block', 'pointer-events': 'none', 'height': '100%'}
            if not custom:
                part['background-color'] = '#ddd' if name.endswith('bar') else style.get('accent-color', '#246fdc')
            _part(sheet, node, name, part)
    if 'after' in pseudos:
        _part(sheet, node, 'after', {'display': 'inline'})
    if 'modal' in node.states or 'popover-open' in node.states:
        _part(sheet, node, 'backdrop', {'display': 'block', 'position': 'fixed', 'top': 0, 'left': 0,
              'width': '100vw', 'height': '100vh', 'background-color': '#0006' if 'modal' in node.states else 'transparent'})
    for dim, axis in (('y', 'vertical'), ('x', 'horizontal')):
        if style.get('overflow-' + dim) not in ('auto', 'scroll') or style.get('scrollbar-width') == 'none':
            continue
        colors = splitValues(style.get('scrollbar-color', '#999 #eee'))
        for kind in ('', '-track', '-thumb', '-button', '-corner'):
            name = '-webkit-scrollbar' + kind
            if kind in ('-button', '-corner') and (name not in pseudos or kind == '-corner' and dim == 'x'):
                continue
            part = {'position': 'absolute', 'display': 'block', 'pointer-events': 'none'}
            if kind in ('-track', '-thumb') and len(colors) == 2:
                part['background-color'] = colors[int(kind == '-track')]
            _part(sheet, node, name, part, axis=axis)


def fraction(node):
    props = node.props
    low = number(props.get('min')) if node.tag == 'input' else 0.
    high = number(props.get('max'), 100. if node.tag == 'input' else 1.)
    return clamp((number(props.get('value')) - low) / (high - low)) if high > low else 0.


def positionParts(node):
    left, top = node.inset[3], node.inset[0]
    w, h = node.width - node.horizontal, node.height - node.vertical
    for part in node.parts.values():
        name = part.pseudo
        if name == 'placeholder':
            part.layout(w, h, w)
            part.x, part.y = left, top if node.tag == 'textarea' else top + (h - part.height) * .5
        elif name.startswith('-webkit-slider-'):
            part.layout(w, h)
            part.x, part.y = left + (w - part.width) * .5, top + (h - part.height) * .5
            if name.endswith('thumb'):
                t = fraction(node)
                if node.style.get('direction') == 'rtl':
                    t = 1 - t
                if node.style.get('writing-mode', '').startswith('vertical') or node.props.get('orient') == 'vertical':
                    part.y = top + t * (h - part.height)
                else:
                    part.x = left + t * (w - part.width)
        elif name.startswith('-webkit-progress-'):
            part.layout(w, h, w if name.endswith('bar') else w * fraction(node))
            part.x, part.y = left, top
        elif name.startswith('-webkit-scrollbar'):
            vertical = 'vertical' in part.states
            axis = 'vertical' if vertical else 'horizontal'
            bar = node.parts['-webkit-scrollbar' + axis]
            thick = bar.units.length(bar.style.get('width' if vertical else 'height'), w if vertical else h, 8.)
            size, total = (node.height, node.scrollHeight) if vertical else (node.width, node.scrollWidth)
            corner = node.scrollHeight > node.height and node.scrollWidth > node.width
            length = size - (thick if corner else 0)
            if total <= size or (name.endswith('corner') and not corner):
                part.autoHidden = True
                continue
            part.autoHidden = False
            offset = 0.
            if name.endswith('thumb'):
                length = min(length, max(thick, length * size / total))
                offset = (size - length - (thick if corner else 0)) * (node.scrollTop if vertical else node.scrollLeft) / (total - size)
            elif name.endswith(('button', 'corner')):
                if name.endswith('corner'):
                    offset = size - thick
                length = thick
            part.layout(w, h, thick if vertical else length, length if vertical else thick)
            part.x, part.y = (node.width - thick, offset) if vertical else (offset, node.height - thick)
