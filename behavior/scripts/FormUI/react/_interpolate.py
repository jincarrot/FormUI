# -*- coding: utf-8 -*-
"""动画开始时解析两端的值。每帧只根据进度求值。"""
import math
import re

from ._matrix import functions
from ._element import textValue
from ._values import angle, clamp, color, number, splitValues, _NUMBER


_CURVES = {
    'ease': (.25, .1, .25, 1.0),
    'ease-in': (.42, 0, 1, 1),
    'ease-out': (0, 0, .58, 1),
    'ease-in-out': (.42, 0, .58, 1),
}
_UNITS = ('', 'px', '%', 'em', 'rem', 'pt', 'vw', 'vh', 'vmin', 'vmax')


def _bezier(t, a, b):
    u = 1.0 - t
    return t * (3.0 * u * (u * a + t * b) + t * t)


def easing(name):
    if name == 'linear':
        return lambda t: t
    if name in ('step-start', 'step-end'):
        name = 'steps(1, %s)' % name[5:]
    if name.startswith('steps('):
        parts = splitValues(name[6:-1], ',')
        count = max(1, int(number(parts[0], 1))) if parts else 1
        mode = parts[1] if len(parts) > 1 else 'end'
        offset = int(mode in ('start', 'jump-start', 'jump-both'))
        jumps = max(1, count + int(mode == 'jump-both') - int(mode == 'jump-none'))
        return lambda t: clamp((math.floor(t * count) + offset) / jumps)
    curve = _CURVES.get(name, _CURVES['ease'])
    if name.startswith('cubic-bezier('):
        values = [number(item, None) for item in splitValues(name[13:-1], ',')]
        if len(values) == 4 and None not in values and 0 <= values[0] <= 1 and 0 <= values[2] <= 1:
            curve = values
    x1, y1, x2, y2 = curve

    def solve(x):
        if x <= 0 or x >= 1:
            return x
        left, right = 0.0, 1.0
        for index in range(14):
            t = (left + right) * .5
            if _bezier(t, x1, x2) < x:
                left = t
            else:
                right = t
        return _bezier(t, y1, y2)

    return solve


def _length(start, end):
    a, b = _NUMBER.match(textValue(start)), _NUMBER.match(textValue(end))
    if not a or not b or a.group(2) not in _UNITS or b.group(2) not in _UNITS:
        return None
    x, y = float(a.group(1)), float(b.group(1))
    u, v = a.group(2), b.group(2)
    if u == v or not x or not y or set((u, v)) <= set(('', 'px')):
        unit = u if x else v
        if unit in ('', 'px'):
            return lambda t: x + (y - x) * t
        return lambda t: '%.6f%s' % (x + (y - x) * t, unit)
    return lambda t: 'calc(%.6f%s + %.6f%s)' % (x * (1 - t), u or 'px', y * t, v or 'px')


def _transform(value):
    if value == 'none':
        return []
    parts = []
    for name, args in functions(value):
        values = splitValues(args, ',')
        if len(values) < 2:
            values = splitValues(args)
        if name in ('translate', 'scale', 'skew') and len(values) == 1:
            values.append(values[0] if name == 'scale' else '0')
        parts.append((name, values))
    return parts


def _identity(name, size):
    if name == 'matrix':
        return ['1', '0', '0', '1', '0', '0']
    if name == 'matrix3d':
        return ['1' if i % 5 == 0 else '0' for i in range(16)]
    return ['1' if name.startswith('scale') else '0'] * size


def _rotate(start, end):
    a, b = angle(start), angle(end)
    return lambda t: '%.6fdeg' % (a + (b - a) * t)


def _transforms(start, end):
    left, right = _transform(start), _transform(end)
    groups = []
    for index in range(max(len(left), len(right))):
        name, values = (left if index < len(left) else right)[index]
        blank = (name, _identity(name, len(values)))
        first, a = left[index] if index < len(left) else blank
        last, b = right[index] if index < len(right) else blank
        if first != last or len(a) != len(b):
            return None
        if name == 'rotate3d':
            if index >= len(left):
                a = b[:3] + ['0']
            elif index >= len(right):
                b = a[:3] + ['0']
            args = [_length(x, y) for x, y in zip(a[:3], b[:3])] + [_rotate(a[-1], b[-1])]
        elif name == 'perspective' and (index >= len(left) or index >= len(right)):
            distance = (a if index < len(left) else b)[0]
            def depth(t, reverse=index >= len(right), distance=distance):
                return 'calc(%s / %.8f)' % (distance, max(.00000001, 1 - t if reverse else t))
            args = [depth]
        else:
            create = _rotate if name.startswith(('rotate', 'skew')) else _length
            args = [create(x, y) for x, y in zip(a, b)]
        if not args or None in args:
            return None
        groups.append((name, args))

    def sample(t):
        return ' '.join('%s(%s)' % (name, ','.join(textValue(part(t)) for part in args))
                        for name, args in groups)

    return sample if groups else None


def _colors(start, end):
    a, b = color(start, None), color(end, None)
    if a is None or b is None:
        return None

    def sample(t):
        left, right = a[3] * (1 - t), b[3] * t
        alpha = left + right
        if alpha <= 0:
            return 0, 0, 0, 0
        return tuple(clamp((x * left + y * right) / alpha) for x, y in zip(a[:3], b[:3])) + (clamp(alpha),)

    return sample


def _pair(start, end):
    if start == end:
        return lambda t: start
    tint = _colors(start, end)
    if tint:
        def rgba(t):
            r, g, b, a = tint(t)
            return 'rgba(%.4f,%.4f,%.4f,%.5f)' % (r * 255, g * 255, b * 255, a)
        return rgba
    length = _length(start, end)
    if length:
        def sample(t):
            result = length(t)
            return '%.6fpx' % result if isinstance(result, (float, int)) else result
        return sample
    return None


def _list(name, start, end):
    shadow = name.endswith('shadow')
    position = name.endswith(('position', 'origin'))
    def group(value):
        if value == 'none':
            return []
        result = []
        for part in splitValues(value, ','):
            items = splitValues(part)
            if shadow:
                tint = next((s for s in items if color(s, None) is not None), 'black')
                lengths = [s for s in items if s not in (tint, 'inset')]
                size = 4 if name == 'box-shadow' else 3
                items = (lengths + ['0'] * size)[:size] + [tint] + (['inset'] if 'inset' in items else [])
            elif position:
                if len(items) == 1:
                    items.append('center')
                if items[0] in ('top', 'bottom'):
                    items.reverse()
                parts = {'center': '50%', 'left': '0%', 'right': '100%', 'top': '0%', 'bottom': '100%'}
                items = [parts.get(item, item) for item in items]
            result.append(items)
        return result
    left, right = group(start), group(end)
    if shadow:
        for source, target in ((left, right), (right, left)):
            for item in source[len(target):]:
                target.append([v if v == 'inset' else 'transparent' if color(v, None) is not None else '0' for v in item])
    if not left or not right:
        return None
    samples = []
    for i in range(max(len(left), len(right))):
        a, b = left[i % len(left)], right[i % len(right)]
        pairs = [_pair(x, y) for x, y in zip(a, b)]
        if len(a) != len(b) or None in pairs:
            return None
        samples.append(pairs)
    return lambda t: ', '.join(' '.join(value(t) for value in items) for items in samples)


def _factor(value):
    return number(value[:-1], 0.) / 100. if value.endswith('%') else number(value, 1.)


def _filters(start, end):
    left, right = list(functions(start)), list(functions(end))
    samples = []
    for i in range(max(len(left), len(right))):
        name = (left if i < len(left) else right)[i][0]
        empty = '1' if name in ('brightness', 'contrast', 'saturate', 'opacity') else '0'
        if name == 'drop-shadow':
            empty = '0 0 0 transparent'
        a, b = left[i] if i < len(left) else (name, empty)
        c, d = right[i] if i < len(right) else (name, empty)
        if a != c:
            return None
        if name == 'url':
            if b != d:
                return None
            sample = lambda t, value=b: value
        elif name == 'drop-shadow':
            sample = _list('text-shadow', b, d)
        elif name == 'hue-rotate':
            sample = _rotate(b, d)
        elif name == 'blur':
            sample = _length(b or '0', d or '0')
        else:
            sample = _length(_factor(b.strip()), _factor(d.strip()))
        if sample is None:
            return None
        samples.append((name, sample))
    if samples:
        return lambda t: ' '.join('%s(%s)' % (name, sample(t)) for name, sample in samples)


def interpolate(name, start, end):
    if start is None or end is None:
        return None
    if name in ('background-position', 'background-size', 'box-shadow', 'text-shadow', 'mask-position',
                'mask-size', 'object-position', 'transform-origin', 'perspective-origin'):
        return _list(name, start, end)
    if name == 'transform':
        return _transforms(start, end)
    if name == 'color' or name.endswith('-color'):
        return _colors(start, end)
    if name in ('filter', 'backdrop-filter', '-webkit-backdrop-filter'):
        return _filters(textValue(start), textValue(end))
    return _length(start, end)
