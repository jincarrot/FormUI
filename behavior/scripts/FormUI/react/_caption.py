# -*- coding: utf-8 -*-
"""Draw classic form captions with the same atlas and paper-doll shader as React."""
from ._element import nativeText, textValue
from ._font import advance, characters, fontFamily
from ._label import Label, TextGroup
from ._matrix import Matrix
from ._native import _Control, _names
from ._values import color

_IDENTITY = Matrix()
_COLORS = dict(zip('0123456789abcdefghijmnpqstuv', (
    '000000', '0000aa', '00aa00', '00aaaa', 'aa0000', 'aa00aa', 'ffaa00', 'aaaaaa',
    '555555', '5555ff', '55ff55', '55ffff', 'ff5555', 'ff55ff', 'ffff55', 'ffffff',
    'ddd605', 'e3d4d1', 'cecaca', '443a3b', '971607', 'b4684d', 'deb12d', '47a036',
    '2cbaa8', '21497b', '9a5cc6', 'eb7114')))
_COLORS = dict((key, color('#' + value)[:3]) for key, value in _COLORS.items())


class _Face(object):
    def __init__(self, size, family):
        self.font, self.fonts = size, fontFamily(family)
        self.style = {}

    @property
    def units(self):
        return self

    def upright(self, char):
        return False

    def textMatrix(self):
        return _IDENTITY


def _lines(face, text, width, ink):
    line, x, rgb, code = [], 0., ink, False
    bold = italic = False
    for ch in characters(text.replace(u'\r\n', u'\n').replace(u'\r', u'\n')):
        if code:
            code = False
            ch = ch.lower()
            if ch in _COLORS:
                rgb = _COLORS[ch]
            elif ch == 'l':
                bold = True
            elif ch == 'o':
                italic = True
            elif ch == 'r':
                rgb, bold, italic = ink, False, False
            continue
        if ch == u'§':
            code = True
            continue
        step = advance(ch, face.font, face.fonts)
        if ch == u'\n' or (line and x + step > width + .5):
            yield line, x
            line, x = [], 0.
        if ch != u'\n':
            if not ch.isspace():
                line.append((ch, x, (rgb, bold, italic)))
            x += step
    yield line, x


class Caption(object):
    """Keep the original transparent label for JSON UI sizing and data bindings.
    Place runs under its parent so they inherit scroll clips and button states."""
    def __init__(self, screen, base, parent, align=None, title=False):
        self.screen, self.base, self.parent = screen, base, parent
        self.label = base.asLabel()
        self.align = align or (self.label.GetTextAlignment() if hasattr(self.label, 'GetTextAlignment') else 'left')
        self.color = tuple(self.label.GetTextColor())
        self.alpha = self.color[3] if len(self.color) > 3 else 1.
        self.padding = (self.label.GetTextLinePadding() or 0.) if hasattr(self.label, 'GetTextLinePadding') else 0.
        self.size = None
        self.family = 'Minecraft Ten, Noto Sans' if title else 'Noto Sans'
        self.value = self.last = self.metrics = None
        self.runs, self.groups = [], []
        self.masked, self.retry = False, 0
        self.layer = base.GetLayer() if hasattr(base, 'GetLayer') else 1

    def set(self, value):
        value = textValue(value) if value is not None else u''
        if self.value != value:
            self.label.SetText(nativeText(value))
            self.value, self.last, self.metrics = value, None, None
            self.retry = 0
            self._mask(True)

    def scale(self, scale):
        self.label.SetTextFontSize(scale)
        self.size = 10. * scale
        self.last = self.metrics = None

    def _mask(self, active):
        if self.masked != active:
            self.label.SetAlpha(0. if active else self.alpha)
            self.masked = active

    def _layout(self, w, h):
        # A default-size anchor follows the native text's advance. Let the
        # atlas use the full parent width for natural one-line captions.
        size = self.size or (min(15., max(8., h)) if h <= 17 else 10.)
        face = _Face(size, self.family)
        step = max(size * 1.2, size + self.padding)
        width = float('inf') if h < 2 * size else w
        lines = list(_lines(face, self.value, width, self.color[:3]))
        top = max(0., (h - size - (len(lines) - 1) * step) * .5)
        groups = []
        for line, length in lines:
            if top >= h:
                break
            left = (w-length)*.5 if self.align == 'center' else w-length if self.align == 'right' else 0.
            group = last = None
            for ch, x, style in line:
                if not group or last != style or not group.append(ch, left + x):
                    rgb, bold, italic = style
                    face.style = {'font-weight': 'bold' if bold else 'normal',
                                  'font-style': 'italic' if italic else 'normal'}
                    group = TextGroup(face, top, rgb, self.alpha)
                    group.append(ch, left + x)
                    groups.append(group)
                    last = style
            top += step
        self.groups = [(group, group.bounds()) for group in groups]
        self.metrics = w, h

    def _hide(self, start=0):
        dirty = False
        for item in self.runs[start:]:
            if item.slot:
                item.slot.dispose()
                item.slot = None
            if item.visible:
                item.visible = False
                item.native.SetVisible(False, False)
                dirty = True
        return dirty

    def suspend(self):
        self.last = None
        return self._hide() if self.runs and self.runs[0].visible else False

    def paint(self, layer, view):
        if self.size == 0 or not self.value or not self.base.GetVisible() or not self.parent.GetVisible():
            return self.suspend()
        pos = tuple(self.base.GetGlobalPosition())
        w, h = self.base.GetSize()
        if min(w, h) <= 0 or pos[0] >= view[0] or pos[1] >= view[1] or pos[0]+w <= 0 or pos[1]+h <= 0:
            return self.suspend()
        origin = tuple(self.parent.GetGlobalPosition())
        key = view, pos, w, h, origin
        if self.last == key:
            return False
        if self.retry:
            self.retry -= 1
            return False
        if self.metrics != (w, h):
            self._layout(w, h)
        dirty = False
        while len(self.runs) < len(self.groups) and layer.budget:
            item = _Control(self.screen, self.parent, 'run', 'fui_caption_%s' % next(_names))
            item.slot = None
            item.native.SetVisible(False, False)
            item.visible = False
            self.runs.append(item)
            layer.budget -= 1
            dirty = True
        if len(self.runs) < len(self.groups):
            return self._hide() or dirty
        for i, (group, bounds) in enumerate(self.groups):
            item = self.runs[i]
            if not item.slot:
                item.slot = Label.create(component=layer.actor)
            if item.slot:
                layer.actor = item.slot.component
            x, y, width, height = bounds
            rect = (pos[0]+x, pos[1]+y, width, height, 0.)
            dirty |= item.update(rect, None, self.layer, origin)
            if not item.slot or not item.slot.bind(item) or not item.slot.update(group, view, pos):
                # Never display half a caption when a device lacks shader support.
                self._mask(False)
                self.retry = 15
                self.last = None
                return self._hide() or dirty
            if not item.visible:
                item.native.SetVisible(True, False)
                item.visible = dirty = True
        self._mask(True)
        self.last = key
        return self._hide(len(self.groups)) or dirty

    def dispose(self):
        for item in self.runs:
            if item.slot:
                item.slot.dispose()
        self.runs = self.groups = ()
