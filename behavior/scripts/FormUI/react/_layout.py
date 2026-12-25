# -*- coding: utf-8 -*-
"""布局用父控件内的界面坐标。算完尺寸和位置后统一应用变换。"""
import re

from ._matrix import Matrix, transform
from ._drag import draggable, place as placeDrag
from ._values import number, clamp, splitValues
from ._element import textValue
from ._font import advance, characters


_SIDES = ('top', 'right', 'bottom', 'left')
_CORNERS = ('top-left', 'top-right', 'bottom-right', 'bottom-left')
_REPLACED = ('img', 'item', 'paper-doll', 'input', 'textarea', 'select', 'progress', 'svg')
_SPACES = re.compile(r'[ \t\r\n\f]+')
_WORDS = re.compile(u'[\u2e80-\u9fff\uff00-\uffef]|[ \t]+|[^ \t\u2e80-\u9fff\uff00-\uffef]+')


class Node(object):
    """某次渲染的布局结果。key 是包含祖先的路径，id 来自 HTML。"""

    def __init__(self, tag, props, parent, key):
        self.tag = tag
        self.props = props
        self.id = props.get('id')
        self.parent = parent
        self.key = key
        self.children = []
        self.states = set()
        self.style = {}
        self.fonts = ()
        self.pseudo = ''
        self.rules = None
        self.pointerStyle = False
        self._edgeKey = None
        self.relatedStyle = []
        self.decorations = None
        self.topLayer = False
        self.assets = {}
        self.parts = {}
        self.root = None
        self.field = None
        self.controlled = False
        self.x = self.y = self.width = self.height = 0.0
        self.scrollLeft = self.scrollTop = 0.0
        self.scrollWidth = self.scrollHeight = 0.0
        self.lines = []
        self.verticalText = False
        self.text = u''
        self.radii = (0, 0, 0, 0)
        self.matrix = Matrix()
        self.visible = True
        self.path = None
        self.containing = None
        self._deferred = False
        self.clip = False
        self._preferred = None
        if parent is not None:
            parent.children.append(self)

    @property
    def value(self):
        return self.props.get('value', u'')

    @property
    def checked(self):
        return bool(self.props.get('checked'))

    def editable(self):
        return self.tag == 'textarea' or self.tag == 'input' and self.props.get('type') not in (
            'button', 'submit', 'reset', 'range', 'checkbox', 'radio', 'hidden')


    @property
    def selectionStart(self):
        return self.root._editor(self).bounds()[0] if self.editable() else None

    @property
    def selectionEnd(self):
        return self.root._editor(self).bounds()[1] if self.editable() else None

    def setSelectionRange(self, start, end, direction='forward'):
        if self.editable() and not self.props.get('disabled'):
            editor = self.root._editor(self)
            start = min(start, end)
            if direction == 'backward':
                start, end = end, start
            editor.anchor = editor.boundary(start)
            editor.move(end, True)
            self.root._requestEditor(self)

    def select(self):
        self.setSelectionRange(0, len(textValue(self.value)))

    def valid(self):
        if not self.props.get('required') or self.props.get('disabled') or self.props.get('readonly'):
            return True
        if self.props.get('type') == 'radio' and self.props.get('name'):
            from ._forms import _ancestor
            return any(item.checked and item.props.get('type') == 'radio' and
                       item.props.get('name') == self.props['name'] and _ancestor(item, 'form') is _ancestor(self, 'form')
                       for item in self.root._nodes.values())
        return self.checked if self.field == 'checked' else self.value not in (None, '')

    def isVisible(self):
        node = self
        while node:
            if node.style.get('display') == 'none' or node.style.get('visibility') == 'hidden':
                return False
            node = node.parent
        return True

    def focus(self):
        if not self.props.get('disabled'):
            self.root._focusNode(self, (0, 0), None)

    def blur(self):
        if self.root._focus == self.key:
            self.root._focusNode(None, (0, 0), None)

    def setPointerCapture(self, pointerId=1):
        self.root._setCapture(self, pointerId)

    def releasePointerCapture(self, pointerId=1):
        if self.hasPointerCapture(pointerId):
            self.root._setCapture(None, pointerId)

    def hasPointerCapture(self, pointerId=1):
        return self.root._capture == self.key and self.root._pointerId == pointerId

    def showModal(self):
        self.root.showModal(self)

    def close(self, value=''):
        self.root.closeDialog(self, value)

    def showPopover(self):
        self.root.showPopover(self)

    def hidePopover(self):
        self.root.hidePopover(self)

    def togglePopover(self):
        self.root.togglePopover(self)

    @property
    def size(self):
        return self.width, self.height

    @property
    def bounds(self):
        return self.matrix.bounds(self.width, self.height)

    @property
    def outerWidth(self):
        return self.width + self.margin[1] + self.margin[3]

    @property
    def outerHeight(self):
        return self.height + self.margin[0] + self.margin[2]

    def _edges(self, width):
        edgeKey = (id(self.style), self.units, width, self.units.font, self.units.rootFont)
        if self._edgeKey == edgeKey:
            return
        self._edgeKey = edgeKey
        length = self.units.length
        style = self.style
        self.margin = [length(style.get('margin-' + side), width) for side in _SIDES]
        self.border = []
        self.inset = []
        for side in _SIDES:
            key = 'border-' + side
            kind = style.get(key + '-style', 'none')
            border = 0 if kind in ('none', 'hidden') else max(0, length(style.get(key + '-width', 1), width))
            self.border.append(border)
            self.inset.append(border + max(0, length(style.get('padding-' + side), width)))
        self.horizontal = self.inset[1] + self.inset[3]
        self.vertical = self.inset[0] + self.inset[2]

    def _dimension(self, name, base, extra):
        value = self.style.get(name)
        if value is None or value in ('auto', 'none'):
            return None
        if base is None and '%' in textValue(value):
            return None
        size = self.units.length(value, base or 0, None)
        if size is None:
            if name.endswith('width') and (value in ('min-content', 'max-content', 'fit-content') or
                                           textValue(value).startswith('fit-content(')):
                return self._intrinsic(value, base or 0) + extra
            return None
        if self.style.get('box-sizing') != 'border-box':
            size += extra
        return max(size, extra)

    def _limit(self, size, axis, base, extra):
        minimum = self._dimension('min-' + axis, base, extra)
        maximum = self._dimension('max-' + axis, base, extra)
        if maximum is not None:
            size = min(size, maximum)
        return max(size, minimum or 0, extra)

    def _prepareText(self):
        style = self.style
        value = self.props.get('value', u'')
        if style.get('white-space') == 'pre-line':
            value = re.sub(r'[ \t\f]+', ' ', value)
        elif style.get('white-space') not in ('pre', 'pre-wrap', 'break-spaces'):
            value = _SPACES.sub(' ', value)
        mode = style.get('text-transform')
        if mode == 'uppercase':
            value = value.upper()
        elif mode == 'lowercase':
            value = value.lower()
        elif mode == 'capitalize':
            value = value.title()
        self.text = value
        self.verticalText = self.tag == '#text' and style.get('writing-mode', '').startswith('vertical')
        height = style.get('line-height')
        scale = number(height, None)
        font = self.units.font
        self.lineHeight = max(0.0, font * scale if scale is not None else self.units.length(height, font, font * 1.2))
        self.spacing = self.units.length(style.get('letter-spacing'))

    def upright(self, char):
        orientation = self.style.get('text-orientation', 'mixed')
        return self.verticalText and (orientation == 'upright' or orientation == 'mixed' and ord(char[0]) >= 0x2e80)

    def textMatrix(self):
        if self.verticalText:
            return self.matrix.multiply(Matrix(0., 1., -1., 0., self.width, 0.))
        return self.matrix

    def charWidth(self, char):
        size = self.units.font if self.upright(char) else advance(char, self.units.font, self.fonts)
        return max(0.0, size + self.spacing)

    def textWidth(self, text):
        return sum(self.charWidth(char) for char in characters(text))

    def _intrinsic(self, mode, width):
        if mode.startswith('fit-content'):
            width = self.units.length(mode[12:-1], width, width) if mode.endswith(')') else width
            return max(self._intrinsic('min-content', width), min(width, self._intrinsic('max-content', width)))
        if self.tag == '#text':
            self._prepareText()
            words = self.text.split('\n')
            if mode == 'min-content' and self.style.get('white-space') not in ('nowrap', 'pre'):
                words = _WORDS.findall(self.text)
                if self.style.get('word-break') == 'break-all' or self.style.get('overflow-wrap') == 'anywhere':
                    words = characters(self.text)
            return max([self.textWidth(word) for word in words] or [0])
        values = []
        row = self.style['display'] in ('flex', 'inline-flex') and not self.style.get('flex-direction', '').startswith('column')
        children = [item for item in self.children if item.inFlow()]
        for child in children:
            child._edges(width)
            if 'width' in child.style or child.tag in _REPLACED:
                values.append(child.preferred(width))
            else:
                values.append(child._intrinsic(mode, width) + child.horizontal + child.margin[1] + child.margin[3])
        if row or mode == 'max-content' and all(item.inline() for item in children):
            return sum(values) + max(0, len(values) - 1) * self.units.length(self.style.get('column-gap'), width)
        return max(values or [0])

    def preferred(self, width):
        """用于行内、flex 和自动列的内容宽度，避免在深层容器中反复测量。"""
        if self._preferred is not None and self._preferred[0] == width:
            return self._preferred[1]
        self._edges(width)
        size = self._dimension('width', width, self.horizontal)
        if size is None:
            if self.tag == '#text':
                self._prepareText()
                content = self.lineHeight if self.verticalText else max(self.textWidth(line) for line in self.text.split('\n'))
            elif self.tag == 'item':
                content = 32
            elif self.tag in _REPLACED:
                small = self.props.get('type') in ('checkbox', 'radio')
                content = self.units.font if small else (64 if self.tag in ('img', 'svg', 'paper-doll') else 120)
                if self.tag in ('img', 'svg'):
                    from ._visual import asset
                    _, iw, ih = asset(self, self.props.get('src', ''))
                    content = iw or content
            else:
                children = [item for item in self.children if item.inFlow()]
                sizes = [item.preferred(width) for item in children]
                row = self.style.get('display') in ('flex', 'inline-flex') and not self.style.get('flex-direction', '').startswith('column')
                inline = all(item.inline() for item in children)
                content = sum(sizes) if row or inline else max(sizes or [0])
                if row:
                    content += max(0, len(sizes) - 1) * self.units.length(self.style.get('column-gap'), width)
            size = content + self.horizontal
        result = self._limit(size, 'width', width, self.horizontal) + self.margin[1] + self.margin[3]
        self._preferred = width, result
        return result

    def inFlow(self):
        return self.style['display'] != 'none' and self.style.get('position') not in ('absolute', 'fixed')

    def inline(self):
        return self.tag == '#text' or self.style.get('display', '').startswith('inline')

    def _wrap(self, width):
        self._prepareText()
        lines = []
        wrap = self.style.get('white-space') not in ('pre', 'nowrap')
        preserve = self.style.get('white-space') in ('pre', 'pre-wrap', 'break-spaces')
        anywhere = self.style.get('overflow-wrap') in ('break-word', 'anywhere') or self.style.get('word-break') == 'break-word'
        for paragraph in self.text.split('\n'):
            line, used = u'', 0.0
            words = characters(paragraph) if self.style.get('word-break') == 'break-all' else _WORDS.findall(paragraph)
            if self.style.get('word-break') == 'keep-all':
                words = re.findall(r'\s+|\S+', paragraph)
            for word in words:
                size = self.textWidth(word)
                if wrap and line and used + size > width + .001:
                    lines.append(line if preserve else line.rstrip(' '))
                    line, used = u'', 0.0
                    if not preserve and word == ' ':
                        continue
                if wrap and size > width and anywhere:
                    for char in characters(word):
                        size = self.charWidth(char)
                        if line and used + size > width + .001:
                            lines.append(line)
                            line, used = u'', 0.0
                        line += char
                        used += size
                else:
                    line += word
                    used += size
            lines.append(line)
        if self.parent.style.get('text-overflow') == 'ellipsis' or self.style.get('text-overflow') == 'ellipsis':
            for i, line in enumerate(lines):
                if self.textWidth(line) > width:
                    used = self.textWidth(u'…')
                    parts = []
                    for char in characters(line):
                        used += self.charWidth(char)
                        if used > width:
                            break
                        parts.append(char)
                    lines[i] = u''.join(parts) + u'…'
        if len(lines) > 1 and self.lineHeight < self.units.font and any(ord(c) >= 0x2e80 for c in self.text):
            # 短行高适合像素字体，中文回退字形在多行时至少需要完整的字高。
            self.lineHeight = self.units.font * 1.2
        self.lines = [(line, self.textWidth(line)) for line in lines]
        return len(lines) * self.lineHeight

    def layout(self, available, parentHeight=None, width=None, height=None, shrink=False):
        self._edges(available)
        if width is None:
            width = self._dimension('width', available, self.horizontal)
        if height is None:
            height = self._dimension('height', parentHeight, self.vertical)
        if width is None:
            space = min(available, self.preferred(available)) if shrink or self.inline() else available
            width = space - self.margin[1] - self.margin[3]
        self.width = self._limit(width, 'width', available, self.horizontal)
        inner = self.width - self.horizontal
        if height is None and 'aspect-ratio' in self.style:
            parts = textValue(self.style['aspect-ratio']).split('/')
            ratio = number(parts[0]) / (number(parts[1]) or 1.0) if len(parts) == 2 else number(parts[0])
            if ratio > 0:
                height = self.width / ratio
        if height is not None:
            height = self._limit(height, 'height', parentHeight, self.vertical)
        room = height - self.vertical if height is not None else None
        flow = [item for item in self.children if item.inFlow()]
        display = self.style['display']
        if display in ('table', 'inline-table'):
            from ._table import table
            used = table(self, flow, inner, room)
        elif self.tag == '#text':
            if self.style.get('writing-mode', '').startswith('vertical'):
                columns = self._wrap(room if room is not None else parentHeight if parentHeight is not None else 1.e8)
                self.width = columns + self.horizontal
                used = max([size for line, size in self.lines] or [0.])
                if parentHeight is not None:
                    used = min(used, parentHeight)
            else:
                used = self._wrap(inner)
        elif self.tag in _REPLACED and not flow:
            if self.tag in ('img', 'svg', 'item', 'paper-doll'):
                from ._visual import asset
                _, iw, ih = asset(self, self.props.get('src', ''))
                used = inner * ih / iw if iw and ih else inner
            else:
                used = self.units.font * (3.6 if self.tag == 'textarea' else 1.2)
        elif display in ('flex', 'inline-flex'):
            used = self._flex(flow, inner, room)
        elif display in ('grid', 'inline-grid'):
            used = self._grid(flow, inner, room)
        else:
            used = self._flow(flow, inner, room)
        if self.tag in ('td', 'th') or display == 'table-cell':
            # 表格行高是下限，垂直对齐使用内容排版的实际高度。
            self.cellHeight = used + self.vertical
            if height is not None:
                height = max(height, self.cellHeight)
        if height is None:
            height = self._limit(used + self.vertical, 'height', parentHeight, self.vertical)
            if abs(height - used - self.vertical) > .01 and display in ('flex', 'inline-flex'):
                self._flex(flow, inner, height - self.vertical)
        self.height = height
        self._positionChildren()
        if self.parts:
            from ._parts import positionParts
            positionParts(self)
        self._corners()
        self.path = None
        if self.style.get('clip-path', 'none') != 'none':
            from ._shape import shape
            self.path = shape(self)

    def _flow(self, flow, width, height):
        left, top = self.inset[3], self.inset[0]
        y = top
        line = []
        used = 0.0
        for index, child in enumerate(flow):
            child.layout(width, height)
            inline = child.inline()
            if line and (not inline or child.tag == 'br' or used + child.outerWidth > width + .01):
                y += self._line(line, left, y, width, used)
                line, used = [], 0.0
            if child.tag == 'br':
                if not index or flow[index - 1].tag == 'br':
                    y += self.units.font * 1.2
            elif inline:
                line.append(child)
                used += child.outerWidth
            else:
                leftAuto = child.style.get('margin-left') == 'auto'
                rightAuto = child.style.get('margin-right') == 'auto'
                offset = max(0, width - child.outerWidth) / (1.0 + rightAuto) if leftAuto else 0
                child.x = left + offset + child.margin[3]
                child.y = y + child.margin[0]
                y += child.outerHeight
        if line:
            y += self._line(line, left, y, width, used)
        return y - top

    def _line(self, line, x, y, width, used):
        height = max(item.outerHeight for item in line)
        align = self.style.get('text-align', 'start')
        if self.style.get('direction') == 'rtl' or self.style.get('writing-mode') == 'vertical-rl':
            align = {'start': 'right', 'end': 'left'}.get(align, align)
        x += _align(align, width - used)
        for item in line:
            item.x = x + item.margin[3]
            item.y = y + item.margin[0] + _align(item.style.get('vertical-align', 'middle'), height - item.outerHeight)
            x += item.outerWidth
        return height

    def _flex(self, flow, width, height):
        direction = self.style.get('flex-direction', 'row')
        column = direction.startswith('column') != self.style.get('writing-mode', '').startswith('vertical')
        main = height if column else width
        cross = width if column else height
        gap = self.units.length(self.style.get('row-gap' if column else 'column-gap'), main or 0)
        otherGap = self.units.length(self.style.get('column-gap' if column else 'row-gap'), cross or 0)
        wrap = self.style.get('flex-wrap', 'nowrap')
        lines, line, used = [], [], 0.0
        measured = set()
        for child in sorted(flow, key=lambda item: number(item.style.get('order'))):
            child._edges(width)
            extra = child.vertical if column else child.horizontal
            basis = child._dimension('flex-basis', main, extra)
            if basis is None:
                if column:
                    alignment = child.style.get('align-self', 'auto')
                    if alignment == 'auto':
                        alignment = self.style.get('align-items', 'stretch')
                    child.layout(width, height, shrink=alignment != 'stretch')
                    measured.add(child)
                    basis = child.height
                else:
                    basis = child.preferred(width) - child.margin[1] - child.margin[3]
            margins = child.margin[0] + child.margin[2] if column else child.margin[1] + child.margin[3]
            if line and main is not None and wrap != 'nowrap' and used + gap + basis + margins > main + .01:
                lines.append((line, used))
                line, used = [], 0.0
            used += basis + margins + (gap if line else 0)
            line.append((child, basis))
        if line:
            lines.append((line, used))
        groups = []
        for line, used in lines:
            free = 0 if main is None else main - used
            weights = [max(0, number(item.style.get('flex-grow')) if free > 0 else
                           number(item.style.get('flex-shrink'), 1.0) * basis) for item, basis in line]
            sizes = [basis for item, basis in line]
            # 触及上下限的项目先冻结，再把剩余空间分到其余项目。
            pending = set(range(len(line)))
            axis = 'height' if column else 'width'
            while pending:
                total = sum(weights[i] for i in pending) or 1.
                frozen = []
                for i in pending:
                    item, basis = line[i]
                    requested = basis + free * weights[i] / total
                    extra = item.vertical if column else item.horizontal
                    sizes[i] = item._limit(max(0., requested), axis, main, extra)
                    if abs(sizes[i] - requested) > .001:
                        frozen.append(i)
                if not frozen:
                    break
                for i in frozen:
                    pending.remove(i)
                    free -= sizes[i] - line[i][1]
            items = []
            for (item, basis), size in zip(line, sizes):
                if column:
                    align = item.style.get('align-self', 'auto')
                    if align == 'auto':
                        align = self.style.get('align-items', 'stretch')
                    if item not in measured or abs(size - item.height) > .01:
                        item.layout(width, height, height=size, shrink=align != 'stretch')
                else:
                    item.layout(width, height, width=size)
                items.append(item)
            extent = max(item.outerWidth if column else item.outerHeight for item in items)
            groups.append((items, extent))
        if not groups:
            return 0.0
        if wrap == 'wrap-reverse':
            groups.reverse()
        total = sum(group[1] for group in groups) + otherGap * (len(groups) - 1)
        align = self.style.get('align-content', 'stretch')
        spare = max(0.0, cross - total) if cross is not None else 0.0
        extra = spare / len(groups) if align == 'stretch' else 0.0
        offset, spacing = _spacing(align, spare, len(groups))
        if len(groups) == 1 and cross is not None and wrap == 'nowrap':
            offset, extra = 0.0, cross - groups[0][1]
        result = 0.0
        for items, extent in groups:
            extent += extra
            occupied = sum(item.outerHeight if column else item.outerWidth for item in items) + gap * (len(items) - 1)
            room = (main - occupied) if main is not None else 0.0
            justify = self.style.get('justify-content', 'start')
            if direction.endswith('reverse') != (not column and self.style.get('direction') == 'rtl'):
                items.reverse()
                if justify in ('start', 'flex-start', 'end', 'flex-end'):
                    justify = 'start' if justify.endswith('end') else 'end'
            names = ('margin-top', 'margin-bottom') if column else ('margin-left', 'margin-right')
            auto = sum(item.style.get(name) == 'auto' for item in items for name in names)
            share = max(room, 0.) / auto if auto else 0.
            cursor, interval = _spacing(justify, room - share * auto, len(items))
            for item in items:
                alignment = item.style.get('align-self', 'auto')
                if alignment == 'auto':
                    alignment = self.style.get('align-items', 'stretch')
                if alignment == 'stretch' and not column and item.style.get('height', 'auto') == 'auto':
                    newHeight = extent - item.margin[0] - item.margin[2]
                    if abs(item.height - newHeight) > .01:
                        item.layout(width, height, item.width, newHeight)
                if item.style.get(names[0]) == 'auto':
                    cursor += share
                shift = _align(alignment, extent - (item.outerWidth if column else item.outerHeight))
                item.x = self.inset[3] + item.margin[3] + (offset + shift if column else cursor)
                item.y = self.inset[0] + item.margin[0] + (cursor if column else offset + shift)
                cursor += (item.outerHeight if column else item.outerWidth) + interval + gap
                if item.style.get(names[1]) == 'auto':
                    cursor += share
            result = max(result, occupied)
            offset += extent + otherGap + spacing
        return result if column else total

    def _grid(self, flow, width, height):
        length = self.units.length
        dx = length(self.style.get('column-gap'), width)
        dy = length(self.style.get('row-gap'), height or 0)
        # place-content 居中的隐式网格列应收缩到内容宽度，不能先用 1fr 撑满。
        stretchX = self.style.get('justify-content', 'normal') in ('normal', 'stretch')
        stretchY = self.style.get('align-content', 'normal') in ('normal', 'stretch')
        implicit = self.style.get('grid-auto-columns', '1fr' if stretchX else 'auto')
        columns = _tracks(self.style.get('grid-template-columns', implicit), width, dx, length)
        areas = {}
        lines = re.findall(r"""["']([^"']+)["']""", self.style.get('grid-template-areas', ''))
        for y, line in enumerate(lines):
            for x, name in enumerate(line.split()):
                if name.startswith('.'):
                    continue
                first, top, span, down = areas.get(name, (x, y, 1, 1))
                areas[name] = (first, top, x - first + 1, y - top + 1)
        if lines and 'grid-template-columns' not in self.style:
            columns = ['1fr'] * max(1, len(lines[0].split()))
        content = [0.] * len(columns)
        if columns and any('content' in track or 'auto' in track for track in columns):
            for i, child in enumerate(flow):
                col, span = _placement(child.style.get('grid-column'), len(columns))
                j = i % len(columns) if col is None else min(col, len(columns) - 1)
                child._edges(width)
                value = (child._intrinsic('min-content', width) + child.horizontal if 'min-content' in columns[j]
                         else child.preferred(width))
                content[j] = max(content[j], value / span)
        if self.tag == 'tr' and 'grid-template-columns' not in self.style:
            columns *= max(1, len(flow))
        widths = _trackSizes(columns, width, dx, length, content, stretchX)
        rows = _tracks(self.style.get('grid-template-rows', ''))
        heights = _trackSizes(rows, height, dy, length, stretch=stretchY) if rows else []
        while len(heights) < len(lines):
            heights.append(0.)
        cells, filled = [], set()
        for child in sorted(flow, key=lambda item: number(item.style.get('order'))):
            col, span = _placement(child.style.get('grid-column'), len(widths))
            row, down = _placement(child.style.get('grid-row'), len(heights))
            area = child.style.get('grid-area')
            if area in areas:
                col, row, span, down = areas[area]
            elif area and '/' in area:
                values = splitValues(area, '/')
                row, down = _placement(' / '.join(values[::2]), len(heights))
                col, span = _placement(' / '.join(values[1::2]), len(widths))
            span = min(span, len(widths))
            if col is not None:
                col = min(col, len(widths) - span)
            y = row if row is not None else 0
            while True:
                choices = [col] if col is not None else range(len(widths) - span + 1)
                x = next((i for i in choices if not any((i + j, y) in filled for j in range(span))), None)
                if x is not None or row is not None:
                    x = x if x is not None else choices[0]
                    break
                y += 1
            filled.update((i, j) for i in range(x, x + span) for j in range(y, y + down))
            while len(heights) < y + down:
                heights.append(length(self.style.get('grid-auto-rows'), height or 0))
            cellWidth = sum(widths[x:x + span]) + dx * (span - 1)
            align = child.style.get('justify-self', self.style.get('justify-items', 'stretch'))
            child._edges(cellWidth)
            stretch = align in ('normal', 'stretch') and child.style.get('width', 'auto') == 'auto'
            size = cellWidth - child.margin[1] - child.margin[3] if stretch else None
            child.layout(cellWidth, height, size, shrink=not stretch)
            cells.append((child, x, y, down, cellWidth, align))
            if y >= len(rows) or rows[y] in ('auto', 'min-content', 'max-content') or not height and 'fr' in rows[y]:
                missing = max(0, child.outerHeight - sum(heights[y:y + down]) - dy * (down - 1))
                for index in range(y, y + down):
                    heights[index] += missing / down
        if height is not None and not rows and heights and 'grid-auto-rows' not in self.style:
            spare = max(0, height - sum(heights) - dy * (len(heights) - 1))
            if self.style.get('align-content', 'stretch') in ('stretch', 'normal'):
                heights = [size + spare / len(heights) for size in heights]
        offsetX, extraX = _spacing(self.style.get('justify-content'), width - sum(widths) - dx * (len(widths) - 1), len(widths))
        offsetY, extraY = _spacing(self.style.get('align-content'), (height or 0) - sum(heights) - dy * (len(heights) - 1), len(heights)) if height and heights else (0, 0)
        for child, x, y, down, cellWidth, align in cells:
            cellHeight = sum(heights[y:y + down]) + dy * (down - 1)
            vertical = child.style.get('align-self', self.style.get('align-items', 'stretch'))
            if (vertical == 'stretch' and child.style.get('height', 'auto') == 'auto'
                    and abs(child.outerHeight - cellHeight) > .01):
                child.layout(cellWidth, cellHeight, child.width, cellHeight - child.margin[0] - child.margin[2])
            child.x = self.inset[3] + sum(widths[:x]) + dx * x + child.margin[3] + _align(align, cellWidth - child.outerWidth)
            child.x += offsetX + extraX * x
            if self.style.get('direction') == 'rtl':
                child.x = self.inset[3] * 2 + width - child.x - child.width
            child.y = self.inset[0] + offsetY + extraY * y + sum(heights[:y]) + dy * y + child.margin[0] + _align(vertical, cellHeight - child.outerHeight)
        return sum(heights) + max(0, len(heights) - 1) * dy

    def _container(self, child):
        if child.topLayer or child.pseudo == 'backdrop':
            return None
        fixed = child.style.get('position') == 'fixed'
        parent = self
        while parent:
            style = parent.style
            if draggable(parent) or any(style.get(name, 'none') != 'none' for name in ('transform', 'filter', 'perspective')):
                return parent
            if not fixed and (style.get('position', 'static') != 'static' or parent.parent is None):
                return parent
            parent = parent.parent

    def _absolute(self, child, container):
        if container:
            top, right, bottom, left = container.border
            width, height = container.width - left - right, container.height - top - bottom
        else:
            top = left = 0
            width, height = self.units.width, self.units.height
        length = child.units.length
        x, y, right, bottom = [length(child.style.get(name), base, None) for name, base in (
            ('left', width), ('top', height), ('right', width), ('bottom', height))]
        child._edges(width)
        margin = child.margin
        w = width - x - right - margin[1] - margin[3] if None not in (x, right) and child.style.get('width', 'auto') == 'auto' else None
        h = height - y - bottom - margin[0] - margin[2] if None not in (y, bottom) and child.style.get('height', 'auto') == 'auto' else None
        popup = child.topLayer and child.props.get('role') == 'listbox'
        child.layout(width, height, self.width if popup else w, h, shrink=True)
        child.x = left + (width - right - child.outerWidth if x is None and right is not None else x or 0) + child.margin[3]
        child.y = top + (height - bottom - child.outerHeight if y is None and bottom is not None else y or 0) + child.margin[0]
        # 未指定一对相对边时，绝对定位子项在该轴仍使用 flex 静态位置。
        if (container is self and not child.topLayer and self.style['display'] in ('flex', 'inline-flex')
                and ((x is None and right is None) or (y is None and bottom is None))):
            direction = self.style.get('flex-direction', 'row')
            column = direction.startswith('column') != self.style.get('writing-mode', '').startswith('vertical')
            align = child.style.get('align-self', 'auto')
            if align == 'auto':
                align = self.style.get('align-items', 'stretch')
            justify = self.style.get('justify-content', 'flex-start')
            reverse = direction.endswith('reverse')
            if x is None and right is None:
                free = self.width - self.horizontal - child.outerWidth
                dx = _align(align, free) if column else _spacing(justify, free, 1)[0]
                child.x = self.inset[3] + (free - dx if reverse and not column else dx) + child.margin[3]
            if y is None and bottom is None:
                free = self.height - self.vertical - child.outerHeight
                dy = _spacing(justify, free, 1)[0] if column else _align(align, free)
                child.y = self.inset[0] + (free - dy if reverse and column else dy) + child.margin[0]
        if None not in (x, right) and child.style.get('margin-left') == 'auto':
            child.x += max(0, width - x - right - child.outerWidth) / (1. + (child.style.get('margin-right') == 'auto'))
        if None not in (y, bottom) and child.style.get('margin-top') == 'auto':
            child.y += max(0, height - y - bottom - child.outerHeight) / (1. + (child.style.get('margin-bottom') == 'auto'))

    def _positionChildren(self):
        self.scrollWidth, self.scrollHeight = self.size
        self.clip = self.style.get('clip-children') in (True, 'true', '1') or any(
            self.style.get('overflow-' + axis) in ('hidden', 'clip', 'scroll', 'auto') for axis in ('x', 'y'))
        for child in self.children:
            if child.style['display'] == 'none' or child.pseudo == 'placeholder' or child.pseudo.startswith('-webkit-'):
                continue
            position = child.style.get('position')
            if position == 'relative':
                dx = child.units.length(child.style.get('left'), self.width, None)
                dy = child.units.length(child.style.get('top'), self.height, None)
                child.x += dx if dx is not None else -child.units.length(child.style.get('right'), self.width)
                child.y += dy if dy is not None else -child.units.length(child.style.get('bottom'), self.height)
            elif position in ('absolute', 'fixed'):
                child.containing = self._container(child)
                if child.containing and child.containing is not self:
                    child._deferred = True
                    continue
                self._absolute(child, child.containing)
            if position != 'fixed':
                self.scrollWidth = max(self.scrollWidth, child.x + child.width + child.margin[1] + self.inset[1])
                self.scrollHeight = max(self.scrollHeight, child.y + child.height + child.margin[2] + self.inset[2])

    def _corners(self):
        size = min(self.size)
        self.radii = tuple(clamp(self.units.length(self.style.get('border-' + name + '-radius'), size),
                                 0.0, size * .5) for name in _CORNERS)

    def place(self, scroll, parent=None, cache=None):
        if self.containing and self.containing is not self.parent:
            if self._deferred:
                self.parent._absolute(self, self.containing)
                self._deferred = False
            parent = self.containing.childMatrix.translate(-self.containing.scrollLeft, -self.containing.scrollTop)
        elif parent is None or self.style.get('position') == 'fixed' and not self.containing:
            parent = Matrix()
        self.matrix = transform(self, parent)
        if self.root and draggable(self):
            placeDrag(self)
        self.visible = self.style.get('visibility') != 'hidden' and self.matrix.inverse(0, 0) is not None
        self.childMatrix = self.matrix
        self.culled = False
        if hasattr(self.matrix, 'rows') or 'perspective' in self.style:
            from ._space import children
            self.childMatrix = children(self)
            m = self.matrix
            if hasattr(m, 'rows'):
                self.culled = (self.style.get('backface-visibility') == 'hidden' and not m.facing() or
                               m.w + max(0., m.p * self.width) + max(0., m.q * self.height) <= 0)
                if self.culled:
                    self.visible = False
        x, y = scroll.get(self.key, (0, 0))
        self.scrollLeft = clamp(x, 0, self.scrollWidth - self.width)
        self.scrollTop = clamp(y, 0, self.scrollHeight - self.height)
        if self.parts and (self.scrollTop or self.scrollLeft or self.clip or self.props.get('type') == 'range'):
            from ._parts import positionParts
            positionParts(self)
        content = self.childMatrix.translate(-self.scrollLeft, -self.scrollTop)
        for child in self.children:
            if child.style['display'] != 'none' and not (cache and child in cache):
                space = content
                if child.topLayer and child.props.get('role') == 'listbox':
                    x, y, w, h = self.bounds
                    child.x = max(0, min(x, self.units.width - child.width))
                    child.y = max(0, y - child.height) if y + h + child.height > self.units.height and y > self.units.height - y - h else y + h
                elif child.topLayer and child.props.get('role') == 'tooltip':
                    x, y, w, h = self.bounds
                    cw, ch = child.width, child.height
                    side = self.props.get('data-side', 'top')
                    px, py = x + (w - cw) / 2., y + (h - ch) / 2.
                    if side in ('left', 'right'):
                        px = x - cw - 4 if side == 'left' else x + w + 4
                        if px < 0 or px + cw > self.units.width:
                            px = x + w + 4 if side == 'left' else x - cw - 4
                    else:
                        py = y - ch - 4 if side == 'top' else y + h + 4
                        if py < 0 or py + ch > self.units.height:
                            py = y + h + 4 if side == 'top' else y - ch - 4
                    child.x = max(0., min(px, self.units.width - cw))
                    child.y = max(0., min(py, self.units.height - ch))
                elif child.pseudo.startswith('-webkit-scrollbar'):
                    space = self.matrix
                elif child.style.get('position') == 'sticky':
                    dx, dy = 0, 0
                    if 'top' in child.style:
                        dy = max(0, self.scrollTop - child.y + child.units.length(child.style['top'], self.height))
                    if 'left' in child.style:
                        dx = max(0, self.scrollLeft - child.x + child.units.length(child.style['left'], self.width))
                    space = content.translate(dx, dy)
                child.place(scroll, space, cache)


def _align(mode, free):
    if mode in ('center', 'middle'):
        return free * .5
    if mode in ('end', 'flex-end', 'right', 'bottom'):
        return free
    return 0.0


def _spacing(mode, free, count):
    if free > 0:
        if mode == 'space-between' and count > 1:
            return 0.0, free / (count - 1)
        if mode == 'space-around':
            return free / (2 * count), free / count
        if mode == 'space-evenly':
            return free / (count + 1), free / (count + 1)
    return _align(mode, free), 0.0


def _tracks(value, size=None, gap=0, length=None):
    tracks = []
    for part in splitValues(value):
        if part.startswith('repeat(') and part.endswith(')'):
            items = splitValues(part[7:-1], ',')
            if len(items) == 2:
                template = _tracks(items[1])
                count = number(items[0], 1)
                if items[0] in ('auto-fill', 'auto-fit') and length:
                    floor = sum(length(splitValues(v[7:-1], ',')[0] if v.startswith('minmax(') else v, size) for v in template)
                    count = (size + gap) / max(1, floor + gap * len(template))
                tracks.extend(template * int(clamp(count, 1, 1024)))
        elif part != 'none':
            tracks.append(part)
    return tracks


def _trackSizes(tracks, size, gap, length, content=None, stretch=True):
    fixed, weights, automatic = [], {}, []
    for i, part in enumerate(tracks):
        value = content[i] if content else 0.
        floor = 0.
        if part.startswith('minmax('):
            limits = splitValues(part[7:-1], ',')
            floor = length(limits[0], size or 0, value)
            part = limits[-1]
        if part.endswith('fr'):
            weights[i] = max(0, number(part[:-2], 1.))
        elif part == 'auto':
            automatic.append(i)
        if part.startswith('fit-content('):
            part = min(value, length(part[12:-1], size or 0))
        fixed.append(max(floor, length(part, size or 0, 0. if i in weights else value)))
    space = (size or 0) - (len(tracks) - 1) * gap
    if weights:
        while weights:
            free = space - sum(v for i, v in enumerate(fixed) if i not in weights)
            unit = max(0., free / max(1., sum(weights.values())))
            frozen = [i for i in weights if weights[i] * unit < fixed[i]]
            if not frozen:
                for i in weights:
                    fixed[i] = weights[i] * unit
                break
            for i in frozen:
                del weights[i]
    elif automatic and stretch:
        extra = max(0., space - sum(fixed)) / len(automatic)
        for i in automatic:
            fixed[i] += extra
    return fixed or [size or 0]


def _placement(value, count):
    start, span = None, 1
    parts = textValue(value or 'auto').split('/')
    for index, part in enumerate(parts):
        part = part.strip()
        if part.startswith('span '):
            span = int(number(part[5:]))
        elif index == 0 and number(part) > 0:
            start = int(number(part)) - 1
        elif index and start is not None:
            end = int(number(part))
            span = (end - 1 if end > 0 else count + end + 1) - start
    return (min(1023, start) if start is not None else None), min(1024, max(1, span))
