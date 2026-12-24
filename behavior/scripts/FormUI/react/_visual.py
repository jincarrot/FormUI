# -*- coding: utf-8 -*-
"""背景、图像、遮罩共用定位和裁剪计算。所有长度都是局部坐标。"""
import math
import re

from ..core.utils.ui import STRING_TYPES
from ._matrix import intersect
from ._values import color, clamp, splitValues, number


def box(node, kind):
    top, right, bottom, left = (node.inset if kind == 'content-box' else
                                node.border if kind == 'padding-box' else (0, 0, 0, 0))
    return left, top, node.width - left - right, node.height - top - bottom


def position(node, value, width, height):
    parts = splitValues(value)
    if not parts:
        return 0, 0
    if len(parts) == 1:
        parts.append('center')
    if parts[0] in ('top', 'bottom') or parts[1] in ('left', 'right'):
        if len(parts) == 2:
            parts.reverse()
    length = node.units.length
    if len(parts) > 2:
        values = [0, 0]
        at = 0
        while at < len(parts):
            part = parts[at]
            i = int(part in ('top', 'bottom') or part == 'center' and at > 0)
            base = (width, height)[i]
            at += 1
            offset = length(parts[at], base, None) if at < len(parts) else None
            if offset is not None:
                at += 1
            values[i] = (base * .5 if part == 'center' else base - (offset or 0)
                         if part in ('bottom', 'right') else offset or 0)
        return values
    keywords = {'center': '50%', 'top': '0%', 'left': '0%', 'bottom': '100%', 'right': '100%'}
    return [length(keywords.get(part, part), base) for part, base in zip(parts, (width, height))]


def asset(node, path):
    item = node.assets.get(path, path)
    if isinstance(item, STRING_TYPES):
        return item, 0, 0
    return item.get('texture', path), number(item.get('width')), number(item.get('height'))


def pixels(node, name, iw, ih):
    info = node.assets.get(name)
    if isinstance(info, dict) and info.get('pixels'):
        return info['pixels']
    return iw, ih


def imageSize(node, size, width, height, iw, ih):
    if not iw or not ih:
        iw, ih = width, height
    if size in ('cover', 'contain', 'scale-down') and min(iw, ih) > 0:
        scale = (max if size == 'cover' else min)(width / iw, height / ih)
        if size == 'scale-down':
            scale = min(1., scale)
        return iw * scale, ih * scale
    if size == 'fill':
        return width, height
    parts = splitValues(size) + ['auto', 'auto']
    w = node.units.length(parts[0], width, None)
    h = node.units.length(parts[1], height, None)
    if w is None:
        w = iw * h / ih if ih and h is not None else iw
    if h is None:
        h = ih * w / iw if iw else ih
    return w, h


def _tiles(offset, size, length, repeat):
    if repeat == 'no-repeat' or size <= 0:
        return [(offset, size)]
    if repeat == 'round':
        size = length / max(1, round(length / size))
        offset = 0
    if repeat == 'space':
        count = int(length / size)
        if count < 2:
            return [(offset, size)]
        return [(i * (length - size) / (count - 1), size) for i in range(min(count, 512))]
    offset %= size
    if offset > .00001:
        offset -= size
    count = int(math.ceil((length - offset) / size))
    return [(offset + i * size, size) for i in range(min(count, 512))]


def layers(node, name='background'):
    style = node.style
    values = {}
    for prop, default in (('image', 'none'), ('size', 'auto'), ('position', '0% 0%'), ('repeat', 'repeat'),
                          ('origin', 'padding-box' if name == 'background' else 'border-box'), ('clip', 'border-box')):
        values[prop] = splitValues(style.get(name + '-' + prop, default), ',') or [default]
    for i in reversed(range(len(values['image']))):
        image = values['image'][i]
        if image == 'none':
            continue
        def get(key):
            group = values[key]
            return group[i % len(group)]
        clip = box(node, get('clip'))
        x, y, w, h = box(node, get('origin'))
        if min(w, h) <= 0:
            continue
        src = image[4:-1].strip(' "\'') if image.startswith('url(') else None
        path, iw, ih = asset(node, src) if src else (None, 0, 0)
        a, b = imageSize(node, get('size'), w, h, iw, ih)
        if min(a, b) <= 0:
            continue
        iw, ih = pixels(node, src, iw, ih)
        px, py = position(node, get('position'), w - a, h - b)
        repeat = get('repeat')
        modes = {'repeat-x': ['repeat', 'no-repeat'], 'repeat-y': ['no-repeat', 'repeat']}.get(repeat, splitValues(repeat))
        cols = _tiles(x + px - clip[0], a, clip[2], modes[0])
        rows = _tiles(y + py - clip[1], b, clip[3], modes[-1])
        for j, (ty, th) in enumerate(rows):
            for k, (tx, tw) in enumerate(cols):
                if j * len(cols) + k >= 512:
                    break
                rect = tx + clip[0], ty + clip[1], tw, th
                visible = intersect(clip, rect)
                if min(visible[2:]) > 0:
                    yield image, path, rect, visible, iw, ih


def crop(rect, visible, iw, ih, force=False):
    if not iw or not ih or visible == rect and not force:
        return None
    x, y, w, h = rect
    return ((visible[0] - x) * iw / w, (visible[1] - y) * ih / h), (visible[2] * iw / w, visible[3] * ih / h)


def shadows(node, name):
    for value in reversed(splitValues(node.style.get(name, 'none'), ',')):
        tint = color(node.style.get('color', 'black'))
        lengths = []
        parts = splitValues(value)
        for token in parts:
            size = node.units.length(token, 0, None)
            if size is None:
                tint = color(token, tint)
            else:
                lengths.append(size)
        if len(lengths) >= 2 and tint[3]:
            dx, dy, blur, spread = (lengths + [0, 0])[:4]
            yield 'inset' in parts, dx, dy, max(0, blur), spread, tint


def ring(outer, inner):
    """矩形差集。零模糊的多重描边没有重叠像素。"""
    x, y, w, h = outer
    a, b, c, d = intersect(outer, inner)
    if min(c, d) <= 0:
        yield outer
        return
    for rect in ((x, y, w, b - y), (x, b + d, w, y + h - b - d),
                 (x, b, a - x, d), (a + c, b, x + w - a - c, d)):
        if min(rect[2:]) > 0:
            yield rect


def grow(rect, amount, dx=0, dy=0):
    x, y, w, h = rect
    return x + dx - amount, y + dy - amount, w + 2 * amount, h + 2 * amount


def filters(node):
    scale = 1.
    bias = 0.
    alpha = 1.
    for name, value in re.findall(r'(brightness|contrast|opacity)\(([^()]*)\)', node.style.get('filter', '')):
        factor = max(0, node.units.length(value, 1., 1.))
        if name == 'opacity':
            alpha *= clamp(factor)
        else:
            scale *= factor
            bias = bias * factor + (.5 * (1. - factor) if name == 'contrast' else 0)
    if node.parent and not node.topLayer:
        a, b = getattr(node.parent, 'filterColor', (1., 0.))
        scale, bias = scale * a, bias * a + b
    node.filterColor = scale, bias
    return alpha


def filtered(node, tint):
    a, b = getattr(node, 'filterColor', (1., 0.))
    if a == 1. and b == 0.:
        return tint
    return tuple(clamp(channel * a + b) for channel in tint[:3]) + (tint[3],)
