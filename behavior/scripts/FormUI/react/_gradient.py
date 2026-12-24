# -*- coding: utf-8 -*-
"""按实际绘制区域计算渐变色标。纯色段直接用贴图，斜向和径向色段交给纸娃娃。"""
import math

from ._values import angle, color, splitValues, clamp
from ._visual import position, filtered
from ._label import Surface, _rgb


def _stops(node, parts, length):
    values = []
    for part in parts:
        words = splitValues(part)
        tint = color(words[0], None)
        if tint is not None:
            for token in words[1:3] or [None]:
                value = node.units.length(token, length, None)
                values.append([None if value is None else value / length, tint])
    if len(values) < 2:
        return []
    if values[0][0] is None:
        values[0][0] = 0.
    if values[-1][0] is None:
        values[-1][0] = 1.
    start = 0
    for i in range(1, len(values)):
        if values[i][0] is None:
            continue
        low = values[start][0]
        high = values[i][0] = max(low, values[i][0])
        for j in range(start + 1, i):
            values[j][0] = low + (high - low) * (j - start) / (i - start)
        start = i
    return values


def _axis(node, radial, header, w, h):
    if radial:
        shape, sep, at = (' ' + header).partition(' at ')
        cx, cy = position(node, at or 'center', w, h)
        choose = min if 'closest' in shape else max
        rx, ry = choose(cx, w - cx), choose(cy, h - cy)
        if 'circle' in shape:
            rx = ry = choose(rx, ry) if 'side' in shape else math.hypot(rx, ry)
        elif 'side' not in shape:
            rx, ry = rx * math.sqrt(2.), ry * math.sqrt(2.)
        sizes = [v for v in splitValues(shape) if node.units.length(v, 1, None) is not None]
        if sizes:
            rx = node.units.length(sizes[0], w)
            ry = node.units.length(sizes[-1], h)
        rx, ry = max(.001, rx), max(.001, ry)
        return (-cx / rx, -cy / ry, w / rx, h / ry), rx
    if header.startswith('to '):
        x = 1 if 'right' in header else -1 if 'left' in header else 0
        y = 1 if 'bottom' in header else -1 if 'top' in header else 0
        rad = math.atan2(x * h, -y * w)
    else:
        rad = math.radians(angle(header) if header else 180.)
    dx, dy = math.sin(rad), -math.cos(rad)
    dx = 0. if abs(dx) < 1.e-10 else dx
    dy = 0. if abs(dy) < 1.e-10 else dy
    length = max(.001, abs(w * dx) + abs(h * dy))
    a, b = w * dx / length, h * dy / length
    return (max(0, -a), max(0, -b), a, b), length


class Segment(Surface):

    def __init__(self, node, alpha, rect, axis, mode, first, second):
        Surface.__init__(self, node, alpha, filtered(node, first[1]), filtered(node, second[1]), mode)
        self.rect, self.axis = rect, axis
        self.start, self.span = first[0], second[0] - first[0]

    def uniforms(self, viewport, origin):
        x, y, w, h = self.rect
        matrix = self.node.matrix.translate(x, y)
        sx, sy = 2. / viewport[0], -2. / viewport[1]
        return (
            ((origin[0] + matrix.x) * sx - 1., (origin[1] + matrix.y) * sy + 1.,
             matrix.a * w * sx, matrix.b * w * sy),
            (matrix.c * h * sx, matrix.d * h * sy, -self.span, self.start),
            self.axis, (_rgb(self.fill), self.fill[3] * self.alpha, _rgb(self.edge),
                        -2. * self.direction - self.edge[3] * self.alpha)
        )

    def fallback(self, frame):
        x, y, w, h = self.rect
        a, b, dx, dy = self.axis
        radial = self.direction in (4, 6)
        nx = 1 if abs(dx) < .0001 else 32 if abs(dy) < .0001 else 10
        ny = 1 if abs(dy) < .0001 else 32 if abs(dx) < .0001 else 10
        for i in range(nx):
            for j in range(ny):
                u, v = a + dx * (i + .5) / nx, b + dy * (j + .5) / ny
                t = math.hypot(u, v) if radial else u + v
                if self.direction >= 5:
                    t %= 1.
                f = (t - self.start) / self.span
                if 0 <= f < 1:
                    tint = tuple(p + (q - p) * f for p, q in zip(self.fill, self.edge))
                    rect = (x + i * w / nx, y + j * h / ny, w / nx, h / ny)
                    frame._image(self.node, None, rect, tint, self.alpha, raw=True)


def gradient(frame, node, parent, alpha, image, rect, visible, mask=None):
    radial = 'radial-' in image
    repeat = image.startswith('repeating-')
    parts = splitValues(image[image.index('(') + 1:-1], ',')
    if not parts:
        return
    header = parts.pop(0) if color(splitValues(parts[0])[0], None) is None else ''
    x, y, w, h = rect
    (a, b, dx, dy), length = _axis(node, radial, header, w, h)
    stops = _stops(node, parts, length)
    if not stops:
        return
    if mask:
        stops = [(t, mask[:3] + (mask[3] * tint[3],)) for t, tint in stops]
    if len(set(tint for t, tint in stops)) == 1:
        frame._image(node, parent, visible, stops[0][1], alpha, reserve=node.pointerStyle)
        return
    left, top, width, height = visible
    a, b = a + dx * (left - x) / w, b + dy * (top - y) / h
    dx, dy = dx * width / w, dy * height / h
    if repeat:
        start = stops[0][0]
        period = stops[-1][0] - start
        if period <= .000001:
            frame._image(node, parent, visible, stops[-1][1], alpha)
            return
        a, b, dx, dy = (a - start) / period, b / period, dx / period, dy / period
        stops = [((t - start) / period, tint) for t, tint in stops]
    else:
        if stops[0][0] > 0:
            stops.insert(0, (0., stops[0][1]))
        end = math.hypot(max(abs(a), abs(a + dx)), max(abs(b), abs(b + dy))) if radial else 1.
        if stops[-1][0] < end:
            stops.append((end, stops[-1][1]))
    mode = (4 if radial else 3) + (2 if repeat else 0)
    for first, second in zip(stops, stops[1:]):
        if second[0] <= first[0] or not first[1][3] and not second[1][3]:
            continue
        if not radial and not repeat and first[1] == second[1] and min(abs(dx), abs(dy)) < .00001:
            p, q = sorted([clamp((v[0] - a - b) / (dx + dy)) for v in (first, second)])
            area = ((left + p * width, top, (q - p) * width, height) if abs(dx) > abs(dy)
                    else (left, top + p * height, width, (q - p) * height))
            frame._image(node, parent, area, first[1], alpha)
        else:
            data = Segment(node, alpha, visible, (a, b, dx, dy), mode, first, second)
            bounds = node.matrix.translate(left, top).bounds(width, height)
            frame._add(node, 'surface', parent, bounds + (0,), data)
