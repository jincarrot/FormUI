# -*- coding: utf-8 -*-
"""把布局结果转换成有序的原生绘制操作。"""
import math

from ._element import textValue
from ._edit_touch import handles
from ._editor import _floor
from ._events import interactive
from ._drag import draggable
from ._font import characters
from ._layout import Node, _align, _SIDES
from ._label import TextGroup, Surface, SoftBox, ShaderPanel
from ._matrix import Matrix, intersect
from ._values import Units, clamp, color, number, splitValues
from ._gradient import gradient
from ._visual import asset, box, crop, grow, layers, ring, shadows, imageSize, position, pixels, slices
from ._filter import filters, filtered, picture
from ._blur import backdrop
from ._refract import Lens, apply as refract
from ._blend import blend, over
from ._shape import strips


_WHITE = 'textures/ui/white_bg'


def _tint(node, value):
    if value in ('currentColor', 'currentcolor'):
        value = node.style.get('color', 'black')
    return color(value)


def _indent(radius, distance):
    if radius <= distance:
        return 0.0
    return radius - math.sqrt(max(0.0, radius * radius - (radius - distance) ** 2))


def _strips(width, height, radii, steps=0):
    """只有圆角需要逐行绘制，中间的直边合并为一个控件。"""
    top = max(radii[:2])
    bottom = max(radii[2:])
    breaks = {0.0, height, top, height - bottom}
    for edge in (top, bottom):
        count = int(min(32, math.ceil(edge)))
        for index in range(1, count):
            y = edge * index / count
            breaks.add(y if edge == top else height - y)
            if top == bottom:
                breaks.add(height - y)
    for index in range(1, steps):
        breaks.add(height * index / steps)
    start = 0.0
    for end in sorted(breaks):
        if end - start < .001:
            continue
        y = (start + end) * .5
        left = max(_indent(radii[0], y), _indent(radii[3], height - y))
        right = max(_indent(radii[1], y), _indent(radii[2], height - y))
        yield left, start, width - left - right, end - start
        start = end


def _context(node):
    style = node.style
    return (node.parent is None or node.topLayer or node.clip or node.path or draggable(node) or style.get('isolation') == 'isolate' or
            style.get('position') in ('fixed', 'sticky') or style.get('z-index', 'auto') != 'auto' or
            style.get('mix-blend-mode', 'normal') != 'normal' or style.get('perspective', 'none') != 'none' or
            number(style.get('opacity'), 1.) < 1. or any(style.get(name, 'none') != 'none'
                for name in ('transform', 'filter', 'backdrop-filter', 'mask-image')))


def _stack(node):
    """未建立层叠上下文的父节点不能截住后代的 z-index。裁剪面板保留其原生父子关系。"""
    result = {}
    def visit(parent, group):
        items = result[parent] = []
        for child in sorted(parent.children, key=lambda item: number(item.style.get('order'))):
            if child.topLayer or child.pseudo == 'backdrop' or child.style.get('display') == 'none':
                continue
            if child.style.get('z-index', 'auto') != 'auto':
                result[group].append(child)
            else:
                items.append(child)
            if child.children:
                visit(child, child if _context(child) else group)
        items.sort(key=lambda item: (int(item.pseudo.startswith('-webkit-scrollbar')),
                                     number(item.style.get('z-index'))))
    visit(node, node)
    return result


def staticBranches(document, motions, panel=None):
    """只缓存没有动画的整棵子树。父元素有动画时，它的子元素也要参与重绘。"""
    if not motions and not panel:
        return {}
    moving = set(motion.node for motion in motions)
    if panel:
        moving.add(panel)
    # 有混合模式的前景依赖先绘制的背景。仅将这些分支加入重绘范围。
    if document.root:
        moving.update(n for n in document.root._nodes.values() if n.style.get('mix-blend-mode', 'normal') != 'normal')
    paths = set(moving)
    for node in moving:
        parent = node.parent
        while parent and parent not in paths:
            paths.add(parent)
            parent = parent.parent
    result = {}
    pending = [document]
    while pending:
        node = pending.pop()
        if node not in paths:
            result[node] = None
        elif node not in moving:
            pending.extend(node.children)
    return result


class Frame(object):

    def __init__(self, document, cache=None):
        self.cache = cache
        self.commands = []
        self.edit = None
        self.overlays = set()
        self.targets = []
        self.glass = []
        self.lenses = []
        self.lensImages = {}
        self.reserves = []
        self._counts = {}
        self._order = {}
        self._isolate = 0
        self._layerStart = 0
        self._flat = document is None
        self.variants = [] if document and getattr(document.root, '_compiling', False) else None
        if document is not None:
            viewport = (0.0, 0.0, document.width, document.height)
            self._order = _stack(document)
            self._paint(document, None, viewport, 1.0)
            root = document.root
            if root and (root._top or root._select):
                entries = [root._nodes[key] for key in root._top]
                if root._select:
                    entries.append(root._layer())
                for item in entries:
                    self._order.update(_stack(item))
                    start = len(self.commands)
                    if item.key not in root._notices:
                        self._add(item, 'button', None, viewport + (0,))
                    if 'backdrop' in item.parts:
                        self._paint(item.parts['backdrop'], None, viewport, 1.)
                    self._paint(item, None, viewport, 1.)
                    if len(self.commands) > start:
                        self.overlays.add(self.commands[start][0])
            if self.lenses:
                refract(self, _WHITE, root)

    def _add(self, node, kind, parent, geometry, data=None):
        index = self._counts.get((node.key, kind), 0)
        self._counts[node.key, kind] = index + 1
        key = (node.key, kind, index)
        self.commands.append((key, kind, parent, geometry, data))
        return key

    def _base(self, node, start=0):
        """只合成覆盖取样点的已知颜色，隔离组从自己的背景开始。"""
        px, py = node.matrix.point(node.width * .5, node.height * .5)
        result = (0., 0., 0., 0.)
        for i in range(len(self.commands) - 1, max(self._isolate, start) - 1, -1):
            key, kind, parent, rect, data = self.commands[i]
            x, y, w, h, rotation = rect
            if not (x <= px < x + w and y <= py < y + h):
                continue
            if kind == 'image' and data[0] == _WHITE:
                tint = data[1] + (data[2],)
            elif kind == 'surface' and hasattr(data, 'sample'):
                tint = data.sample(px, py)
                if tint is None:
                    continue
            elif kind == 'surface' and not data.direction:
                tint = data.fill[:3] + (data.fill[3] * data.alpha,)
            else:
                continue
            result = over(tint, result)
            if result[3] >= 1.:
                break
        return result

    def _soft(self, node, parent, rect, tint, alpha, blur, radii):
        if tint[3] and min(rect[2:]) > 0:
            data = SoftBox(node, alpha, tint, rect, blur, radii)
            self._add(node, 'surface', parent, data.bounds() + (0,), data)

    def _image(self, node, parent, rect, tint, alpha, texture=_WHITE, reserve=False, uv=None, raw=False,
               src=None, gray=False):
        if rect[2] <= 0 or rect[3] <= 0 or (not reserve and tint[3] * alpha <= 0):
            return
        if not raw and (texture == _WHITE or not src):
            tint = filtered(node, tint)
        path = getattr(node, 'path', None)
        if not raw and texture != _WHITE and src:
            texture, tint, gray, silhouette = picture(node, src, texture, tint, self.variants)
            if getattr(node, 'filterShadows', ()):
                for dx, dy, blur, shade in node.filterShadows:
                    self._picture(node, parent, grow(rect, 0, dx, dy), shade, alpha * tint[3], silhouette, uv, blur)
            if getattr(node, 'filterBlur', 0):
                self._picture(node, parent, rect, tint, alpha, texture, uv, node.filterBlur, gray)
                return
        areas = (rect,)
        if path:
            areas = strips(rect, path)
        elif uv and node.matrix.projected and not raw:
            areas = slices(node.matrix, rect)
        for area in areas:
            data = (texture, tint[:3], tint[3] * alpha)
            if uv:
                if area != rect:
                    (u, v), (iw, ih) = uv
                    (du, dv), size = crop(rect, area, iw, ih, True)
                    data += (((u + du, v + dv), size),)
                else:
                    data += (uv,)
            if gray:
                data = data[:3] + (data[3] if uv else None, True)
            if not self._flat and not raw and texture == _WHITE and node.matrix.projected:
                self._soft(node, parent, area, tint, alpha, 0., (0.,) * 4)
            else:
                self._add(node, 'image', parent, node.matrix.geometry(*area), data)

    def _picture(self, node, parent, rect, tint, alpha, texture, uv, blur, gray=False):
        # 原生图片没有邻域采样器，九个平移副本共用同一张纹理。
        if blur <= 0:
            self._image(node, parent, rect, tint, alpha, texture, uv=uv, raw=True, gray=gray)
            return
        total = 1. - alpha * tint[3]
        for x, y, k in ((-1, -1, 1), (1, -1, 1), (-1, 1, 1), (1, 1, 1),
                        (0, -1, 2), (0, 1, 2), (-1, 0, 2), (1, 0, 2), (0, 0, 4)):
            weight = alpha * k / 16.
            total += weight * tint[3]
            self._image(node, parent, grow(rect, 0, x * blur, y * blur), tint,
                        weight / max(.000001, total), texture, uv=uv, raw=True, gray=gray)

    def _shadows(self, node, parent, alpha, inset):
        for inner, dx, dy, blur, spread, tint in shadows(node, 'box-shadow'):
            if inner != inset:
                continue
            rect = box(node, 'padding-box' if inset else 'border-box')
            steps = int(clamp(math.ceil(blur), 1, 8))
            for i in range(steps):
                pad = spread + blur * (1. - 2. * (i + .5) / steps)
                other = grow(rect, -pad if inset else pad, dx, dy)
                outer, hole = (rect, other) if inset else (other, rect)
                if min(outer[2:]) > 0:
                    for area in ring(outer, hole):
                        self._image(node, parent, area, tint, alpha / steps)

    def _layers(self, node, parent, alpha, mask=None):
        name = 'mask' if mask else 'background'
        modes = splitValues(node.style.get('background-blend-mode', 'normal'), ',') or ['normal']
        start = self._layerStart
        for index, image, path, rect, visible, iw, ih in layers(node, name, True):
            mode = 'normal' if mask else modes[index % len(modes)]
            base = self._base(node, start) if mode != 'normal' else None
            if path:
                self._image(node, parent, visible, blend(mode, base, mask or (1, 1, 1, 1)), alpha, path,
                            uv=crop(rect, visible, iw, ih, bool(node.path) or node.matrix.projected),
                            src=image[4:-1].strip(' "\''))
            elif 'gradient(' in image:
                gradient(self, node, parent, alpha, image, rect, visible, mask, mode, base)

    def _decorate(self, node, parent, alpha):
        m = node.matrix
        state = (parent, node.size, m.a, m.b, m.c, m.d, m.x, m.y, getattr(m, 'rows', None), alpha, node.filterColor,
                 node.border, node.radii, node.units.rootFont, node.pointerStyle, node.filterBlur, node.filterShadows)
        if node.decorations and node.decorations[0] == state:
            for command in node.decorations[1]:
                key = command[0]
                self._counts[node.key, key[1]] = key[2] + 1
                self.commands.append(command)
            return
        start = len(self.commands)
        self._background(node, parent, alpha)
        node.decorations = state, self.commands[start:]

    def _background(self, node, parent, alpha, shader=True):
        style = node.style
        width, height = node.size
        fill = _tint(node, style.get('background-color'))
        background = style.get('background-image', 'none')
        mask = style.get('mask-image', 'none') != 'none'
        top, right, bottom, left = node.border
        colors = [_tint(node, style.get('border-' + side + '-color', 'currentColor')) for side in _SIDES]
        reserve = node.pointerStyle and background in ('none', '') and not mask
        if shader and 'box-shadow' in style:
            self._shadows(node, parent, alpha, False)
        if shader and not mask and (fill[3] or any(node.border) or 'gradient(' in background):
            for dx, dy, sigma, tint in node.filterShadows:
                self._soft(node, parent, (dx, dy, width, height), tint, alpha, sigma, node.radii)
        self._layerStart = len(self.commands)
        clip = box(node, splitValues(style.get('background-clip', 'border-box'), ',')[-1])
        simple = (shader and not mask and not node.path and background in ('none', '') and
                  style.get('box-shadow', 'none') == 'none' and clip == (0, 0, width, height) and
                  (any(node.radii) or any(node.border)) and (fill[3] or any(node.border) or reserve)
                  and len(set(node.border)) == 1 and len(set(colors)) == 1)
        if shader and not mask and node.filterBlur and fill[3] and not node.path:
            self._soft(node, parent, clip, filtered(node, fill), alpha, node.filterBlur, node.radii)
            if background != 'none':
                self._layers(node, parent, alpha)
            for size, tint, rect in zip(node.border, colors, ((0, 0, width, top), (width - right, 0, right, height),
                                       (0, height - bottom, width, bottom), (0, 0, left, height))):
                if size:
                    self._soft(node, parent, rect, filtered(node, tint), alpha, node.filterBlur, (0.,) * 4)
        elif simple:
            panel = Surface(node, alpha, filtered(node, fill), filtered(node, colors[0]))
            self._add(node, 'surface', parent, node.bounds + (0,), panel)
        else:
            if mask:
                self._layers(node, parent, alpha, fill)
            elif fill[3] or reserve:
                for area in _strips(width, height, node.radii):
                    self._image(node, parent, intersect(clip, area), fill, alpha, reserve=reserve)
            if background != 'none':
                self._layers(node, parent, alpha)
            if shader and 'box-shadow' in style:
                self._shadows(node, parent, alpha, True)
            if any(node.border):
                for x, y, w, h in _strips(width, height, node.radii):
                    if y < top:
                        self._image(node, parent, (x, y, w, min(h, top - y)), colors[0], alpha)
                    if y + h > height - bottom:
                        size = min(h, y + h - height + bottom)
                        self._image(node, parent, (x, y + h - size, w, size), colors[2], alpha)
                    start, end = max(y, top), min(y + h, height - bottom)
                    if end > start:
                        self._image(node, parent, (x, start, min(w, left), end - start), colors[3], alpha)
                        self._image(node, parent, (x + w - min(w, right), start, min(w, right), end - start), colors[1], alpha)
        if shader and style.get('outline-style', 'none') not in ('none', 'hidden'):
            thickness = node.units.length(style.get('outline-width'), 0, 1)
            rect = grow((0, 0, width, height), node.units.length(style.get('outline-offset')))
            tint = _tint(node, style.get('outline-color', 'currentColor'))
            for area in ring(grow(rect, thickness), rect):
                self._image(node, parent, area, tint, alpha)

    def _group(self, node, parent, group, clip):
        bounds = group.bounds()
        if not clip or min(intersect(bounds, clip)[2:]) > 0:
            self._add(node, 'run', parent, bounds + (0,), group)

    def _line(self, node, parent, alpha, line, x, y, clip, tint=None, blur=0.):
        if tint is None:
            for dx, dy, sigma, shade in getattr(node, 'filterShadows', ()):
                self._line(node, parent, alpha, line, x + dx, y + dy, clip, shade, sigma)
            if 'text-shadow' in node.style:
                for _, dx, dy, radius, spread, shade in shadows(node, 'text-shadow'):
                    self._line(node, parent, alpha, line, x + dx, y + dy, clip, filtered(node, shade), radius)
            tint = filtered(node, color(node.style.get('color', 'black')))
        blur = math.hypot(blur, getattr(node, 'filterBlur', 0.))
        font = node.units.font
        if font <= 0 or not tint[3]:
            return
        start = x
        group = None
        for char in characters(line):
            if not char.isspace() and char != u'\u2800':
                if group is None:
                    group = TextGroup(node, y, tint[:3], alpha * tint[3], blur)
                if not group.append(char, x):
                    self._group(node, parent, group, clip)
                    group = TextGroup(node, y, tint[:3], alpha * tint[3], blur)
                    group.append(char, x)
            x += node.charWidth(char)
        if group is not None:
            self._group(node, parent, group, clip)
        decoration = node.style.get('text-decoration', '')
        for name, offset in (('underline', .98), ('line-through', .5)):
            if name in decoration:
                self._image(node, parent, (start, y + offset * font, x - start, max(.75, font / 16)),
                            tint, alpha, raw=True)

    def _text(self, node, parent, alpha, clip):
        for index, (line, width) in enumerate(node.lines):
            if not line:
                continue
            align = node.style.get('text-align', 'start')
            if node.style.get('direction') == 'rtl':
                align = {'start': 'right', 'end': 'left'}.get(align, align)
            x = _align(align, (node.height if node.verticalText else node.width) - width)
            y = index * node.lineHeight + (node.lineHeight - node.units.font) * .5
            if node.style.get('writing-mode') == 'vertical-lr':
                y = node.width - y - node.units.font
            if clip:
                bounds = node.textMatrix().translate(x, y).bounds(width, node.units.font)
                if min(intersect(bounds, clip)[2:]) <= 0:
                    continue
            selection = node.root and node.root._selection
            if selection and selection[0] == node.key:
                start = sum(len(item[0]) + 1 for item in node.lines[:index])
                a, b = sorted(selection[1:])
                left = node.textWidth(line[:max(0, a - start)])
                right = node.textWidth(line[:max(0, b - start)])
                rect = (x + left, index * node.lineHeight, right - left, node.lineHeight)
                if node.verticalText:
                    rect = (node.width - y - node.units.font, x + left, node.lineHeight, right - left)
                self._image(node, parent, rect, (.15, .46, .97, .4), alpha)
            self._line(node, parent, alpha, line, x, y, clip)

    def _item(self, node, parent, rect, alpha, clip):
        item = node.item
        if not item.params or min(rect[2:]) <= 0:
            return
        x, y, width, height, _ = node.matrix.geometry(*rect)
        side = min(width, height)
        if side <= 0:
            return
        x += (width - side) * .5
        y += (height - side) * .5
        self._add(node, 'item', parent, (x, y, side, side, 0), item.params)
        if item.count == 1 and item.durability is None:
            return

        # 原生物品始终正向显示，数量和耐久条跟随图标的实际范围。
        size = min(rect[2:])
        scale = side / size
        overlay = Node('#text', {}, None, node.key)
        overlay.matrix = Matrix(a=scale, d=scale, x=x, y=y)
        bottom = size * .97
        if item.durability is not None:
            ratio = item.durability
            bar = size * .06
            bottom -= bar * 2
            self._image(overlay, parent, (size * .07, bottom, size * .86, bar * 2), (0, 0, 0, .9), alpha)
            tint = (min(1., 2 - 2 * ratio), min(1., 2 * ratio), .16, 1.)
            self._image(overlay, parent, (size * .10, bottom + bar * .5, size * .8 * ratio, bar), tint, alpha)
        if item.count <= 1:
            return
        text = textValue(item.count)
        overlay.style = node.style
        overlay.fonts = node.fonts
        overlay.units = Units((size, size), 1.)
        overlay.spacing = 0
        width = overlay.textWidth(text)
        font = min(node.units.font, size * .38, size * .85 / width)
        if font <= 0 or not color(node.style.get('color', 'white'))[3]:
            return
        overlay.units.font = font
        left = size * .94 - width * font
        top = bottom - font * 1.1
        self._image(overlay, parent, (left - size * .04, top - font * .1, width * font + size * .08, font * 1.2),
                    (0, 0, 0, .65), alpha)
        self._line(overlay, parent, alpha, text, left, top, clip)

    def _content(self, node, parent, alpha, clip):
        width, height = node.size
        rect = (node.inset[3], node.inset[0], width - node.horizontal, height - node.vertical)
        if node.tag == '#text':
            self._text(node, parent, alpha, clip)
        elif node.tag in ('img', 'svg') and node.props.get('src'):
            path, iw, ih = asset(node, node.props['src'])
            w, h = imageSize(node, node.style.get('object-fit', 'fill'), rect[2], rect[3], iw, ih)
            dx, dy = position(node, node.style.get('object-position', 'center'), rect[2] - w, rect[3] - h)
            image = (rect[0] + dx, rect[1] + dy, w, h)
            visible = intersect(rect, image)
            iw, ih = pixels(node, node.props['src'], iw, ih)
            if min(visible[2:]) > 0:
                self._image(node, parent, visible, _tint(node, node.props.get('tint', 'white')), alpha, path,
                            uv=crop(image, visible, iw, ih, bool(node.path) or node.matrix.projected),
                            src=node.props['src'])
        elif node.tag == 'item':
            self._item(node, parent, rect, alpha, clip)
        elif node.tag == 'paper-doll':
            if 'uniforms' in node.props:
                self._add(node, 'shader', parent, node.bounds + (0,), ShaderPanel(node, alpha))
                return
            params = dict(node.props.get('params', {}))
            if 'src' in node.props:
                params['entity_identifier'] = node.props['src']
            self._add(node, 'doll', parent, node.matrix.geometry(*rect), params)
        elif node.tag in ('textarea', 'input'):
            kind = node.props.get('type', 'text')
            if kind in ('checkbox', 'radio'):
                if node.checked and node.style.get('appearance') != 'none':
                    self._image(node, parent, grow(rect, -2), color(node.style.get('accent-color', '#2980ff')), alpha)
            elif kind != 'range':
                if node.editable() and not node.props.get('disabled') and not node.props.get('readonly'):
                    limit = node.props.get('maxLength', node.props.get('maxlength', 512))
                    data = (u'', max(0, int(number(limit, 512))))
                    receiver = 'multiline_input' if node.tag == 'textarea' else 'input'
                    self._add(node, receiver, None, (-10000., -10000., 1., 1., 0.), data)
                self._value(node, parent, alpha, node.value, clip)
        elif node.tag == 'select':
            label = dict(node.options).get(node.value, '')
            arrow = u'' if node.style.get('appearance') == 'none' else u' ▼'
            self._value(node, parent, alpha, textValue(label) + arrow, clip)

    def _editField(self, node, parent, alpha, clip):
        editor = node.root._editor(node)
        focused = 'focus' in node.states
        font = node.units.font
        start, end = editor.bounds()
        first = editor.top if focused or editor.multiline else 0
        left = editor.left if focused or editor.multiline or editor.touchPan else 0
        x = node.inset[3]
        y = node.inset[0] if editor.multiline else (node.height - font) * .5
        y += max(0., min(editor.step, editor.height) - font) * .5 if editor.multiline else 0.
        width = editor.width
        cursor = editor.lineIndex()
        for i in range(first, min(first + editor.rows, len(editor.lines))):
            line = editor.lines[i]
            if focused and end > start and end > line.start and start <= line.indices[-1]:
                a = max(0., line.offset(max(start, line.start)) - left)
                b = line.offset(end) - left
                if end > line.indices[-1] and i + 1 < len(editor.lines) and editor.lines[i+1].start > line.indices[-1]:
                    b += max(1., font * .3)
                b = min(width, b)
                if b > a:
                    self._image(node, parent, (x + a, y, b - a, font), (.16, .45, .92, .65), alpha)
            # 只提交可见字形，不为每个字符创建原生控件。
            a = _floor(line.widths, left - line.x)
            if a < len(line.glyphs) and line.x + line.widths[a] < left - .001:
                a += 1
            b = _floor(line.widths, left + width - line.x + .001)
            if b > a:
                self._line(node, parent, alpha, u''.join(line.glyphs[a:b]),
                           x + line.x + line.widths[a] - left, y, clip)
            if focused and not editor.readonly and i == cursor and start == end:
                dx = line.offset(editor.caret) - left
                lit = node.root._caretLit and 0 <= dx <= width
                tint = _tint(node, node.style.get('caret-color', 'currentColor'))
                self._image(node, parent, (x + clamp(dx, 0., max(0., width-1)), y, 1, font), tint,
                            alpha if lit else 0., reserve=True)
            y += editor.step

        if focused and start != end:
            for _, stem, grip in handles(node, editor):
                self._image(node, parent, stem, (.3, .72, 1., 1.), alpha)
                self._image(node, parent, grip, (.3, .72, 1., 1.), alpha)

    def _value(self, node, parent, alpha, value, clip):
        if node.editable():
            self._editField(node, parent, alpha, clip)
            return
        node.spacing = node.units.length(node.style.get('letter-spacing'))
        width = node.width - node.horizontal
        y = (node.height - node.units.font) * .5
        for line in textValue(value).split('\n'):
            x = node.inset[3] + _align(node.style.get('text-align'), width - node.textWidth(line))
            self._line(node, parent, alpha, line, x, y, clip)
            y += node.units.font * 1.2

    def repaintEditor(self, field):
        # 包含输入框本身的背景、按钮、占位符在正常的样式更新中重建。
        if self.edit is None or self.edit[0] is not field:
            return False
        node, parent, alpha, clip, first, last, counts = self.edit
        part = Frame(None)
        part._counts = counts.copy()
        part._content(node, parent, alpha, clip)
        self.commands[first:last] = part.commands
        self.edit = (node, parent, alpha, clip, first, first + len(part.commands), counts)
        return True

    def _paint(self, node, parent, clip, alpha):
        style = node.style
        if (style['display'] == 'none' or getattr(node, 'autoHidden', False) or
                getattr(node, 'culled', False) or node.matrix.inverse(0, 0) is None):
            return
        base = self._base(node) if style.get('mix-blend-mode', 'normal') != 'normal' else None
        alpha *= clamp(number(style.get('opacity'), 1.0)) * filters(node, base)
        bounds = node.bounds
        visible = node.visible and min(node.size) > 0
        region = intersect(bounds, clip) if clip else bounds
        if min(region[2:]) <= 0:
            if node.clip:
                return
            visible = False
        isolate = self._isolate
        if node.topLayer or style.get('isolation') == 'isolate':
            self._isolate = len(self.commands)
        hit = visible and style.get('pointer-events') != 'none' and interactive(node)
        # 文本框的命中层放在光标和选区之前，跨行增减高亮时保持按钮层级稳定。
        if hit and node.editable():
            self.targets.append(node)
            self._add(node, 'button', parent, region + (0,), None)
            hit = False
        if visible and alpha > 0:
            if any(prop in style for prop in ('backdrop-filter', 'glass', '-fui-refraction', '-fui-highlight')):
                for effect in backdrop(node):
                    self.glass.append((node, effect, alpha, clip))
                    if (isinstance(effect, tuple) and len(effect) == 8 and effect[1] and
                            not effect[5] and not node.matrix.projected):
                        lens = Lens(node, effect, alpha, clip)
                        if lens.pad:
                            self.lenses.append((len(self.commands), lens))
            if node.tag != '#text':
                self._decorate(node, parent, alpha)
            if node.editable() and node.root._focus == node.key:
                first = len(self.commands)
                counts = dict(((node.key, k), self._counts.get((node.key, k), 0)) for k in ('run', 'image', 'input', 'multiline_input'))
                self._content(node, parent, alpha, clip)
                self.edit = (node, parent, alpha, clip, first, len(self.commands), counts)
            else:
                self._content(node, parent, alpha, clip)
        if hit:
            self.targets.append(node)
            self._add(node, 'button', parent, region + (0,), None)
        if node.clip and node.children:
            parent = self._add(node, 'clip', parent, region + (0,), None)
            clip = region
        for child in self._order.get(node, ()):
            if child.topLayer or child.pseudo == 'backdrop' or child.style['display'] == 'none':
                continue
            if not self.cache or child not in self.cache:
                self._paint(child, parent, clip, alpha)
                continue
            cached = self.cache[child]
            if cached is None:
                start, targets, glass = len(self.commands), len(self.targets), len(self.glass)
                first = len(self.lenses)
                self._paint(child, parent, clip, alpha)
                lenses = [(stop - start, lens) for stop, lens in self.lenses[first:]]
                self.cache[child] = self.commands[start:], self.targets[targets:], self.glass[glass:], lenses
            else:
                start = len(self.commands)
                self.lenses.extend((start + stop, lens) for stop, lens in cached[3])
                self.commands.extend(cached[0])
                self.targets.extend(cached[1])
                self.glass.extend(cached[2])
        self._isolate = isolate
