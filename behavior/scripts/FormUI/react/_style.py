# -*- coding: utf-8 -*-
"""样式表解析、选择器匹配及样式继承。"""
import re

from ..core.utils.ui import STRING_TYPES
from ._element import textValue
from ._font import fontFamily
from ._values import Units, sides, splitValues, number
from ._animation import shorthand
from ._cascade import compileSheet
from ._css import variables, resolve, urls
from ._selectors import matches
from ._shorthand import layers, logical
from ._parts import generate, appearance


_INHERIT = ('color', 'font-size', 'font-weight', 'font-style', 'font-family', 'line-height',
            'text-align', 'white-space', 'letter-spacing', 'word-break', 'text-transform',
            'text-decoration', 'visibility', 'pointer-events', 'writing-mode', 'direction', 'text-shadow',
            'user-select', 'overflow-wrap', 'text-orientation', 'caret-color', 'border-collapse', 'border-spacing', 'list-style-type')
_INLINE = set('a b i code em small span font strong label u s mark sub sup img item input button select textarea paper-doll br'.split())
_SIDES = ('top', 'right', 'bottom', 'left')
_BORDERS = ('border', 'border-top', 'border-right', 'border-bottom', 'border-left')
_CAMEL = re.compile('[A-Z]')




def _defaults(tag):
    style = {'display': 'inline' if tag in _INLINE else 'block'}
    if tag in ('head', 'meta', 'style', 'title', 'script', 'link', 'template', 'noscript', 'defs', 'filter'):
        style['display'] = 'none'
    elif tag == 'option':
        style.update({'padding-left': 5, 'padding-top': 3, 'padding-bottom': 3})
    elif tag in ('b', 'strong', 'th'):
        if tag == 'th':
            style['display'] = 'table-cell'
        style['font-weight'] = 'bold'
    elif tag in ('i', 'em'):
        style['font-style'] = 'italic'
    elif tag == 'small':
        style['font-size'] = '.8em'
    elif tag in ('u', 'a', 's'):
        style['text-decoration'] = 'line-through' if tag == 's' else 'underline'
        if tag == 'a':
            style['color'] = '#4f91ff'
    elif tag == 'item':
        style.update({'color': 'white', 'font-weight': 'bold'})
    elif tag in ('button', 'input', 'textarea', 'select'):
        style.update({'display': 'inline-block', 'background-color': '#e9e9ed', 'color': '#111',
                      'padding-left': 6, 'padding-right': 6, 'padding-top': 3, 'padding-bottom': 3,
                      'box-sizing': 'border-box', 'text-align': 'center' if tag == 'button' else 'left'})
    elif tag == 'hr':
        style.update({'height': 1, 'background-color': 'currentColor'})
    elif tag == 'pre':
        style['white-space'] = 'pre'
    elif tag in ('p', 'ul', 'ol', 'blockquote'):
        style.update({'margin-top': '1em', 'margin-bottom': '1em'})
    elif tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
        style.update({'font-size': ('2em', '1.5em', '1.17em', '1em', '.83em', '.67em')[int(tag[1]) - 1],
                      'font-weight': 'bold', 'margin-top': '.67em', 'margin-bottom': '.67em'})
    elif tag in ('table', 'thead', 'tbody', 'tfoot', 'tr', 'td'):
        style['display'] = {'table': 'table', 'tr': 'table-row', 'td': 'table-cell'}.get(tag, 'table-row-group')
    elif tag in ('dialog', 'progress'):
        style['display'] = 'inline-block' if tag == 'progress' else 'block'
    return style


def _fontStyle(value):
    """font: italic bold 18px/1.4 MinecraftTen, sans-serif"""
    if value in ('initial', 'inherit', 'unset'):
        for key in ('font-style', 'font-weight', 'font-size', 'line-height', 'font-family'):
            yield key, value
        return
    weight = style = 'normal'
    parts = splitValues(re.sub(r'\s*/\s*', '/', value))
    for index, part in enumerate(parts):
        if part in ('italic', 'oblique'):
            style = part
        elif part in ('bold', 'bolder', 'lighter') or re.match(r'^[1-9]00$', part):
            weight = part
        elif part != 'normal':
            size, slash, height = part.partition('/')
            if index + 1 == len(parts) or not re.match(r'^[\d.]', size):
                return
            yield 'font-style', style
            yield 'font-weight', weight
            yield 'font-size', size
            yield 'line-height', height or 'normal'
            yield 'font-family', u' '.join(parts[index + 1:])
            return


def _expand(name, value):
    if name == 'font' and isinstance(value, STRING_TYPES):
        for item in _fontStyle(value):
            yield item
    elif name == 'list-style' and value == 'none':
        yield 'list-style-type', 'none'
    elif name in ('animation', 'transition'):
        for item in shorthand(name, value):
            yield item
    elif name in ('padding', 'margin', 'inset', 'border-width', 'border-color', 'border-style', 'border-radius'):
        items = splitValues(value) if isinstance(value, STRING_TYPES) else [value]
        if not items:
            return
        for side, item in zip(_SIDES, sides(items)):
            if name == 'inset':
                yield side, item
            elif name == 'border-radius':
                corner = ('top-left', 'top-right', 'bottom-right', 'bottom-left')[_SIDES.index(side)]
                yield 'border-' + corner + '-radius', item
            elif name.startswith('border-'):
                yield 'border-' + side + name[6:], item
            else:
                yield name + '-' + side, item
    elif name in _BORDERS or name == 'outline':
        width, kind, tint = 1, 'solid', 'currentColor'
        for part in splitValues(textValue(value)):
            if part in ('none', 'hidden', 'solid', 'dashed', 'dotted', 'double'):
                kind = part
            elif re.match(r'^[\d.]|^(calc|min|max|clamp)\(', part):
                width = part
            else:
                tint = part
        for side in _SIDES if name == 'border' else (name[7:],):
            prefix = 'outline' if name == 'outline' else 'border-' + side
            yield prefix + '-width', width
            yield prefix + '-style', kind
            yield prefix + '-color', tint
    elif name in ('background', 'mask'):
        for item in layers(name, value):
            yield item
    elif name in ('gap', 'grid-gap', 'place-items', 'place-self', 'place-content', 'overflow'):
        parts = splitValues(value) if isinstance(value, STRING_TYPES) else [value]
        if parts:
            keys = {'overflow': ('overflow-x', 'overflow-y')}
            if name.startswith('place-'):
                keys[name] = ('align-' + name[6:], 'justify-' + name[6:])
            first, last = keys.get(name, ('row-gap', 'column-gap'))
            yield first, parts[0]
            yield last, parts[-1]
    elif name in ('grid-template', 'grid') and isinstance(value, STRING_TYPES):
        parts = splitValues(value, '/')
        if len(parts) == 2:
            yield 'grid-template-rows', parts[0]
            yield 'grid-template-columns', parts[1]
    elif name == 'flex':
        parts = splitValues(textValue(value))
        if value in ('none', 'auto', 'initial'):
            parts = {'none': ['0', '0', 'auto'], 'auto': ['1', '1', 'auto'], 'initial': ['0', '1', 'auto']}[value]
        if parts:
            yield 'flex-grow', number(parts[0], 1.0)
            yield 'flex-shrink', number(parts[1], 1.0) if len(parts) > 1 else 1.0
            yield 'flex-basis', parts[-1] if len(parts) > 2 or number(parts[-1], None) is None else '0%'
    elif name == 'flex-flow':
        for part in value.split():
            yield ('flex-wrap' if 'wrap' in part else 'flex-direction'), part
    else:
        yield name, value


def declarations(style):
    if isinstance(style, (tuple, list)):
        for item in style:
            for entry in declarations(item):
                yield entry
        return
    if isinstance(style, dict):
        entries = style.items()
    else:
        entries = (part.split(':', 1) for part in splitValues(textValue(style or ''), ';') if ':' in part)
    for name, value in entries:
        if value is None:
            continue
        name = name.strip()
        if not name.startswith('--'):
            name = _CAMEL.sub(lambda match: '-' + match.group().lower(), name) if isinstance(style, dict) else name.lower()
        important = False
        if isinstance(value, STRING_TYPES):
            value = textValue(value).strip()
            if value.lower().endswith('!important'):
                important = True
                value = value[:-10].strip()
        if name.startswith('-webkit-') and name[8:] in ('mask', 'mask-image', 'mask-size', 'mask-position',
                'mask-repeat', 'appearance', 'user-select', 'backdrop-filter', 'filter', 'backface-visibility'):
            name = name[8:]
        yield name, value, important


def _current(value, style):
    if isinstance(value, STRING_TYPES) and 'currentcolor' in value.lower():
        tint = style.get('color', 'black')
        if isinstance(tint, STRING_TYPES):
            return re.sub('currentcolor', lambda m: tint, value, flags=re.I)
    return value


class StyleSheet(object):

    def __init__(self, css, viewport, options=None):
        self.viewport = viewport
        self.css = css
        self.options = options or {}
        self.data = compileSheet(textValue(css), viewport, self.options, declarations)
        self.keyframes = self.data.keyframes
        self.rootFont = 16.0
        self.updated = set()
        self._resolved = {}
        self._expansions = {}
        self._empty = {}
        self.fonts = dict((key.lower(), value) for key, value in self.options.get('fonts', {}).items())
        for name, sources in self.data.fonts.items():
            for path in sources:
                mapped = self.fonts.get(path.lower())
                if mapped or fontFamily(path):
                    self.fonts.setdefault(name, mapped or path)
                    break

    def _entries(self, node):
        entries = []
        host = node.parent if node.pseudo else node
        if node.tag == '#text' or node.tag == '#root':
            return entries
        if node.rules is None:
            node.rules = self.data.candidates(host, node.pseudo)
        node.pointerStyle = node.tag == 'option' or getattr(node, 'triggerStyle', False)
        node.relatedStyle = []
        node.focusStyle = False
        for priority, selector, items in node.rules:
            matched = selector.match(node)
            if 'focus-within' in selector.dependencies:
                host.focusStyle = True
            if selector.dynamic and selector.related:
                node.relatedStyle.append((selector, node, matched))
            if (not node.pseudo and selector.dependencies.intersection(('hover', 'active'))
                    and selector.match(node, potential=True)):
                node.pointerStyle = True
            if matched:
                entries.extend(items)
        if not node.pseudo:
            inline = declarations(node.props.get('style'))
            if node.tag == 'input' and node.props.get('type') == 'range':
                # 普通样式仍由页面控制。只同步组件在行内样式中声明的实时进度变量。
                props = node.props
                low, high = number(props.get('min')), number(props.get('max'), 100.)
                value = (number(props.get('value')) - low) / (high - low) if high > low else 0.
                for key, item, important in inline:
                    if key.startswith('--') and key.endswith(('-progress-end', '--range-progress')):
                        item = str(max(0., min(1., value)))
                    entries.append((key, item, important))
            else:
                entries.extend(inline)
        entries.sort(key=lambda entry: entry[2])
        return entries

    def frames(self, name, values):
        for position, entries in self.keyframes.get(name, ()):
            style = {}
            for key, value, important in entries:
                if not important:
                    item = resolve(value, values)
                    if item is not None:
                        style.update(_expand(key, item))
            yield position, style

    def _resolve(self, node, entries):
        # 只复用匹配后的 CSS 声明。控件的动态状态、父级继承、尺寸与动画单独计算。
        parent = node.parent.variables if node.parent else self._empty
        if not entries:
            return parent, ()
        key = (id(parent), tuple(entries))
        try:
            hit = self._resolved.get(key)
        except TypeError:
            key = hit = None
        if hit is not None and hit[0] is parent:
            return hit[1], hit[2]
        values = variables(parent, entries)
        applied = []
        for name, value, important in entries:
            if not name.startswith('--'):
                value = resolve(value, values)
                if value is not None:
                    applied.append((name, value))
        if key is not None:
            if len(self._resolved) >= 512:
                self._resolved.clear()
            self._resolved[key] = parent, values, applied
        return values, applied

    def _expandEntries(self, applied, writing, rtl):
        # 对同一组声明，逻辑方向和书写模式决定简写如何展开。
        if not applied:
            return ()
        key = id(applied), writing, rtl
        cached = self._expansions.get(key)
        if cached and cached[0] is applied:
            return cached[1]
        result = []
        for name, value in applied:
            for prop, val in logical(name, value, writing.startswith('vertical'), rtl, writing == 'vertical-rl'):
                result.extend(_expand(prop, val))
        if len(self._expansions) >= 512:
            self._expansions.clear()
        self._expansions[key] = applied, result
        return result

    def compute(self, node, defaults=None):
        self.updated.add(node.key)
        node.decorations = None
        node._edgeKey = None
        parent = node.parent.style if node.parent else {}
        entries = self._entries(node)
        values, applied = self._resolve(node, entries)
        props = node.props
        style = dict((name, parent[name]) for name in _INHERIT if name in parent)
        base = dict(defaults) if defaults is not None else _defaults(node.tag)
        if node.tag == 'svg' and not props.get('src') and node.children and all(
                child.tag in ('defs', 'filter', 'title', 'desc', '#text') for child in node.children):
            base['display'] = 'none'
        if node.tag == 'font' and props.get('face'):
            base['font-family'] = props['face']
        if node.tag == 'option' and ('highlight' in node.states or 'hover' in node.states):
            base.update({'background-color': '#1967d2', 'color': 'white'})
        if 'dir' in props:
            base['direction'] = props['dir']
        for name in ('width', 'height'):
            if name in props:
                base[name] = props[name]
        for name, value in applied:
            if name in ('writing-mode', 'direction', 'appearance'):
                style[name] = value
        if not node.pseudo:
            appearance(node, base, style.get('appearance') == 'none')
        node.inheritColor = 'color' not in base
        style.update(base)
        writing = style.get('writing-mode', 'horizontal-tb')
        for key, item in self._expandEntries(applied, writing, style.get('direction') == 'rtl'):
            if key == 'color':
                node.inheritColor = item in ('inherit', 'unset', 'currentcolor', 'currentColor')
            if item == 'inherit' or (item == 'unset' and key in _INHERIT):
                if key in parent:
                    style[key] = parent[key]
                else:
                    style.pop(key, None)
            elif item in ('initial', 'unset'):
                style.pop(key, None)
            else:
                style[key] = item
        if node.tag == 'option' and ('highlight' in node.states or 'hover' in node.states):
            if isinstance(style.get('color'), STRING_TYPES) and style['color'].lower() == 'canvastext':
                style['color'] = 'HighlightText'
            if isinstance(style.get('background-color'), STRING_TYPES) and style['background-color'].lower() == 'canvas':
                style['background-color'] = 'Highlight'
        style.setdefault('display', 'inline')
        if props.get('hidden') or (node.tag == 'input' and props.get('type') == 'hidden'):
            style['display'] = 'none'
        if (node.tag == 'dialog' and not props.get('open')) or ('popover' in props and 'popover-open' not in node.states):
            style['display'] = 'none'
        if node.parent and node.parent.tag == 'details' and not node.parent.props.get('open') and node.tag != 'summary' and not node.pseudo:
            style['display'] = 'none'
        if style.get('color') in ('currentColor', 'currentcolor'):
            style['color'] = parent.get('color', 'black')
        for key in list(style):
            if key != 'color' and key.startswith(('background', 'border', 'outline', 'box-shadow', 'text-shadow', 'caret')):
                style[key] = _current(style[key], style)
        font = parent.get('font-size', 16.0)
        units = Units(self.viewport, font, self.rootFont)
        units.font = style['font-size'] = max(0.0, units.length(style.get('font-size'), font, font))
        if node.tag == 'html':
            self.rootFont = units.rootFont = units.font
        node.style, node.units, node.variables = style, units, values
        node.assets = self.options.get('assets', {})
        family = style.get('font-family')
        if node.parent and family == parent.get('font-family'):
            node.fonts = node.parent.fonts
        else:
            node.fonts = fontFamily(family, self.fonts) if isinstance(family, STRING_TYPES) else ()
        node._preferred = None

    def apply(self, node, dirty=None):
        if node.parent is None:
            self.updated.clear()
            if dirty is None:
                self.rootFont = 16.0
        if dirty is not None and node.key not in dirty:
            for child in node.children:
                if not child.pseudo:
                    self.apply(child, dirty)
            return
        previous = node.style
        variables = getattr(node, 'variables', {})
        self.compute(node)
        if dirty is not None and (variables != node.variables or any(
                previous.get(name) != node.style.get(name) for name in _INHERIT)):
            dirty = None
        if node.tag == '#text':
            return
        if not node.pseudo:
            generate(self, node)
        for child in node.children:
            if child.pseudo:
                for text in child.children:
                    self.apply(text)
            else:
                self.apply(child, dirty)
