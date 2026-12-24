# -*- coding: utf-8 -*-
"""自绘文本框。编辑和绘制共用字宽、换行位置、选区和滚动窗口。"""
from ._element import textValue
from ._font import characters
from ._layout import _align
from ._values import number


def _floor(values, x):
    lo, hi = 0, len(values)
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if values[mid] <= x:
            lo = mid
        else:
            hi = mid
    return lo


def _clusters(text):
    # 在窄 Unicode 的 Python 2 也不拆分代理项、组合音标、变体符和 ZWJ 序列。
    first, i = 0, 0
    while i < len(text):
        char = text[i]
        code = ord(char)
        if i and not (0x300 <= code <= 0x36f or 0xfe00 <= code <= 0xfe0f
                      or char == u'\u200d' or text[i-1] == u'\u200d'):
            yield first, i, text[first:i]
            first = i
        i += 1
        if 0xd800 <= code <= 0xdbff and i < len(text) and 0xdc00 <= ord(text[i]) <= 0xdfff:
            i += 1
    if first < i:
        yield first, i, text[first:i]


def _fit(text, limit):
    if len(text) <= limit:
        return text
    for start, end, char in _clusters(text):
        if end > limit:
            return text[:start]
    return text


def _wordChar(char):
    return char == u'_' or char.isalnum()


class Line(object):
    def __init__(self, start):
        self.start = start
        self.indices = [start]
        self.widths = [0.]
        self.glyphs = []
        self.x = 0.

    def add(self, end, glyph, width):
        self.indices.append(end)
        self.glyphs.append(glyph)
        self.widths.append(self.widths[-1] + width)

    def target(self, x):
        x -= self.x
        i = _floor(self.widths, x)
        if i < len(self.glyphs) and x > (self.widths[i] + self.widths[i+1]) * .5:
            i += 1
        return self.indices[i]

    def offset(self, index):
        return self.x + self.widths[_floor(self.indices, index)]


class Editor(object):
    """索引指向原文。自动折行只影响绘制，不会在提交内容里插入换行。"""
    def __init__(self, node):
        self.anchor = self.caret = len(textValue(node.value))
        self.left = self.top = 0
        self.wish = self.metrics = self.row = None
        self.undo, self.redo = [], []
        self.pending = None
        self.value = textValue(node.value)
        self.touchSelection = self.touchPan = False
        self.bind(node)

    def bind(self, node):
        value = textValue(node.value)
        self.multiline = node.tag == 'textarea'
        self.secret = node.props.get('type') == 'password'
        self.readonly = node.props.get('readonly') or node.props.get('disabled')
        self.limit = max(0, int(number(node.props.get('maxLength', node.props.get('maxlength', 512)), 512)))
        style = node.style
        font = node.units.font
        node.spacing = node.units.length(style.get('letter-spacing'))
        self.width = max(1., node.width - node.horizontal)
        self.height = max(1., node.height - node.vertical)
        raw = style.get('line-height')
        scale = number(raw, None)
        self.step = max(1., font * 1.2, font * scale if scale is not None else node.units.length(raw, font))
        self.rows = max(1, int((self.height - font) / self.step) + 1)
        self.wrap = self.multiline and node.props.get('wrap') != 'off' and style.get('white-space') not in ('nowrap', 'pre')
        align = style.get('text-align', 'start')
        metrics = (value, self.width, self.height, self.multiline, self.wrap, self.secret,
                   node.spacing, font, self.step, node.fonts, align)
        if metrics == self.metrics:
            return self
        if value != self.value:
            # 外部替换和表单重置不能让撤销恢复另一份文档。
            if self.pending != value:
                self.undo, self.redo = [], []
            self.value = value
            self.row = self.wish = None
        self.pending = None
        self.metrics = metrics
        self.lines = [Line(0)]
        self.breaks = [0]
        widths = {}
        for start, end, char in _clusters(value):
            self.breaks.append(end)
            if self.multiline and char == u'\n':
                self.lines.append(Line(end))
                continue
            glyph = u'•' if self.secret else char
            width = widths.get(glyph)
            if width is None:
                width = sum(node.charWidth(c) for c in characters(glyph))
                widths[glyph] = width
            line = self.lines[-1]
            if self.wrap and line.glyphs and line.widths[-1] + width > self.width + .001:
                line = Line(start)
                self.lines.append(line)
            line.add(end, glyph, width)
        for line in self.lines:
            line.x = _align(align, max(0., self.width - line.widths[-1]))
        self.widest = max(line.widths[-1] for line in self.lines)
        self.starts = [line.start for line in self.lines]
        self.anchor = self.boundary(self.anchor)
        self.caret = self.boundary(self.caret)
        self.reveal()
        return self

    def boundary(self, index):
        return self.breaks[_floor(self.breaks, max(0, index))]

    def lineIndex(self):
        if self.row is not None and 0 <= self.row < len(self.lines):
            line = self.lines[self.row]
            if line.start <= self.caret <= line.indices[-1]:
                return self.row
        return _floor(self.starts, self.caret)

    def reveal(self):
        i = self.lineIndex()
        self.top = max(0, min(len(self.lines) - self.rows, i, max(self.top, i - self.rows + 1)))
        line = self.lines[i]
        x = line.offset(self.caret)
        self.left = max(0., min(x, line.widths[-1] - self.width + 1., max(self.left, x - self.width + 1.)))
        if self.wrap:
            self.left = 0

    def scroll(self, dy):
        previous = self.top
        distance = max(1, int(abs(dy) / self.step))
        self.top = max(0, min(len(self.lines) - self.rows, previous + (distance if dy > 0 else -distance)))
        return previous != self.top

    def move(self, index, extend=False, row=None, wish=None):
        self.caret = self.boundary(index)
        if not extend:
            self.anchor = self.caret
        self.row, self.wish = row, wish
        self.reveal()

    def point(self, node, point, extend):
        x, y = node.matrix.inverse(*point) or (0., 0.)
        x += self.left - node.inset[3]
        y -= node.inset[0]
        row = self.top + int(y // self.step) if self.multiline else 0
        row = max(0, min(len(self.lines) - 1, row))
        self.move(self.lines[row].target(x), extend, row)

    def bounds(self):
        return min(self.anchor, self.caret), max(self.anchor, self.caret)

    def selected(self):
        a, b = self.bounds()
        return self.value[a:b] if not self.secret else u''

    def adjacent(self, forward, word):
        i = _floor(self.breaks, self.caret)
        if not word:
            return self.breaks[max(0, min(len(self.breaks)-1, i + (1 if forward else -1)))]
        step = 1 if forward else -1
        stop = len(self.breaks)-1 if forward else 0
        def at(j):
            return self.value[self.breaks[j if forward else j-1]]
        if not forward:
            while i != stop and at(i).isspace():
                i -= 1
        if i != stop and not at(i).isspace():
            word = _wordChar(at(i))
            while i != stop and not at(i).isspace() and _wordChar(at(i)) == word:
                i += step
        if forward:
            while i != stop and at(i).isspace():
                i += 1
        return self.breaks[i]

    def snapshot(self):
        return self.value, self.anchor, self.caret

    def commit(self, node, state, data=None):
        value, self.anchor, self.caret = state
        self.row = self.wish = None
        if value == self.value:
            self.reveal()
            node.root._requestEditor(node)
            return
        self.pending = value
        node.root._change(node, value, (0., 0.), data)

    def replace(self, node, text, data=None, cut=None):
        if self.readonly:
            return
        a, b = self.bounds() if cut is None else cut
        text = textValue(text).replace(u'\r\n', u'\n').replace(u'\r', u'\n')
        if not self.multiline:
            text = text.replace(u'\n', u'')
        if text:
            text = _fit(text, max(0, self.limit - len(self.value) + b - a))
            if not text:
                return
        elif a == b:
            return
        if not self.secret:
            self.undo.append(self.snapshot())
            del self.undo[:-32]
            self.redo = []
        pos = a + len(text)
        self.commit(node, (self.value[:a] + text + self.value[b:], pos, pos), data)

    def key(self, node, key, shift, ctrl, data):
        root = node.root
        a, b = self.bounds()
        char = key.lower() if ctrl else ''
        if char == 'a':
            self.anchor = 0
            self.move(len(self.value), True)
        elif char in ('c', 'x', 'v'):
            if char == 'v':
                if not self.readonly:
                    value = root._paste()
                    if value:
                        self.replace(node, value, data)
            elif a != b and not self.secret and root._copy(self.selected()) and char == 'x':
                self.replace(node, u'', data)
            return True
        elif char in ('z', 'y'):
            source, target = (self.redo, self.undo) if shift or char == 'y' else (self.undo, self.redo)
            if source and not self.readonly:
                target.append(self.snapshot())
                self.commit(node, source.pop(), data)
            return True
        elif key in ('ArrowLeft', 'ArrowRight'):
            forward = key == 'ArrowRight'
            if not shift and a != b and not ctrl:
                self.move(b if forward else a)
            else:
                self.move(self.adjacent(forward, ctrl), shift)
        elif key in ('ArrowUp', 'ArrowDown', 'PageUp', 'PageDown'):
            i = self.lineIndex()
            wish = self.lines[i].offset(self.caret) if self.wish is None else self.wish
            step = self.rows if key.startswith('Page') else 1
            j = i + (step if key.endswith('Down') else -step)
            if 0 <= j < len(self.lines):
                self.move(self.lines[j].target(wish), shift, j, wish)
            else:
                self.move(0 if j < 0 else len(self.value), shift, wish=wish)
        elif key in ('Home', 'End'):
            end = key == 'End'
            i = self.lineIndex()
            if ctrl:
                self.move(len(self.value) if end else 0, shift)
            else:
                self.move(self.lines[i].indices[-1 if end else 0], shift, i)
        elif key in ('Backspace', 'Delete'):
            if a == b:
                other = self.adjacent(key == 'Delete', ctrl)
                a, b = min(a, other), max(b, other)
            self.replace(node, u'', data, (a, b))
            return True
        elif key == 'Enter' and self.multiline:
            self.replace(node, u'\n', data)
            return True
        else:
            return False
        root._requestEditor(node)
        return True


class EditorMixin(object):
    def _editor(self, node):
        if node.key not in self._editors:
            self._editors[node.key] = Editor(node)
        return self._editors[node.key].bind(node)

    def _copy(self, text):
        if not text:
            return False
        if self._renderer:
            return self._renderer.writeClipboard(text)
        self._clipboard = text
        return True

    def _paste(self):
        if self._renderer:
            return self._renderer.readClipboard()
        return self._clipboard

    def insertText(self, text, data=None):
        node = self._nodes.get(self._focus)
        if node and node.editable() and text:
            self._endEditDrag()
            self._editor(node).replace(node, text, data)

    def _editKey(self, node, key, shift, data):
        ctrl = '17' in self._keysDown or isinstance(data, dict) and (data.get('ctrlKey') or data.get('metaKey'))
        if node and node.editable():
            self._endEditDrag()
            return self._editor(node).key(node, key, shift, ctrl, data)
        if ctrl and key.lower() == 'c' and self._selection:
            return self._copy(self.getSelection())
        return False
