# -*- coding: utf-8 -*-
"""裁剪路径的水平交线。绘制边界和命中判断共用同一组坐标。"""
import math

from ._values import splitValues, sides
from ._visual import position


def shape(node):
    value = node.style.get('clip-path', 'none')
    if '(' not in value:
        return None
    kind, args = value.split('(', 1)
    args = args.rsplit(')', 1)[0]
    w, h = node.size
    length = node.units.length
    if kind == 'polygon':
        points = []
        for item in splitValues(args, ','):
            pair = splitValues(item)
            if len(pair) == 2:
                points.append((length(pair[0], w), length(pair[1], h)))
        if len(points) < 3:
            return None
        def polygon(y):
            xs = []
            for i, (ax, ay) in enumerate(points):
                bx, by = points[i - 1]
                if (ay <= y < by) or (by <= y < ay):
                    xs.append(ax + (bx - ax) * (y - ay) / (by - ay))
            xs.sort()
            return list(zip(xs[::2], xs[1::2]))
        return polygon
    if kind == 'inset':
        edges, sep, radius = args.partition(' round ')
        items = sides(splitValues(edges) or ['0'])
        top, right, bottom, left = [length(t, base) for t, base in zip(items, (h, w, h, w))]
        r = max(0., min(length(radius, min(w, h)), (h - bottom - top) * .5, (w - left - right) * .5))
        def inset(y):
            if top <= y < h - bottom:
                dy = max(0., r - min(y - top, h - bottom - y))
                d = r - math.sqrt(max(0., r * r - dy * dy))
                return [(left + d, w - right - d)]
            return []
        return inset
    if kind in ('circle', 'ellipse'):
        radii, sep, at = (' ' + args).partition(' at ')
        cx, cy = position(node, at or 'center', w, h)
        parts = splitValues(radii) or ['closest-side']
        if kind == 'circle':
            default = (max if parts[0] == 'farthest-side' else min)(cx, cy, w - cx, h - cy)
            rx = ry = length(parts[0], math.hypot(w, h) / math.sqrt(2.), default)
        else:
            rx = length(parts[0], w, (max if parts[0] == 'farthest-side' else min)(cx, w - cx))
            ry = length(parts[-1], h, (max if parts[-1] == 'farthest-side' else min)(cy, h - cy))
        def ellipse(y):
            if ry > 0 and abs(y - cy) <= ry:
                dx = rx * math.sqrt(max(0., 1. - ((y - cy) / ry) ** 2))
                return [(cx - dx, cx + dx)]
            return []
        return ellipse


def strips(rect, path):
    x, y, w, h = rect
    count = int(max(1, min(math.ceil(h), 64)))
    step = h / count
    for i in range(count):
        for left, right in path(y + (i + .5) * step):
            a, b = max(x, left), min(x + w, right)
            if a < b:
                yield a, y + i * step, b - a, step
