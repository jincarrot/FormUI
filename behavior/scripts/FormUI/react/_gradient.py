# -*- coding: utf-8 -*-
"""按实际绘制区域计算渐变色标。纯色段直接用贴图，斜向和径向色段交给纸娃娃。"""
import math

from ._values import angle, color, splitValues, clamp
from ._visual import position
from ._filter import filtered
from ._blend import blend
from ._label import Surface, _rgb, _plane


def _stops(node, parts, length, conic=False):
    values = []
    for part in parts:
        words = splitValues(part)
        tint = color(words[0], None)
        if tint is not None:
            for token in words[1:3] or [None]:
                if conic and token and not token.endswith('%'):
                    value = angle(token) / 360.
                else:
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

    def __init__(self, node, alpha, rect, axis, mode, first, second, period=1.):
        Surface.__init__(self, node, alpha, filtered(node, first[1]), filtered(node, second[1]), mode)
        self.rect, self.axis = rect, axis
        self.start, self.span = first[0], second[0] - first[0]
        self.period = period
        self.pad = 0.
        if mode != 8 and rect == (0., 0., node.width, node.height):
            self.pad = 3. * min(node.filterBlur, 255.)

    def bounds(self):
        x, y, w, h = self.rect
        m = self.node.matrix.translate(x - self.pad, y - self.pad)
        return m.bounds(w + self.pad * 2., h + self.pad * 2.)

    def uniforms(self, viewport, origin):
        x, y, w, h = self.rect
        matrix = self.node.matrix.translate(x - self.pad, y - self.pad)
        first, edge = _plane(matrix, w + self.pad * 2., h + self.pad * 2., viewport, origin)
        opacity = self.fill[3] * self.alpha
        if self.pad:
            px, py = (clamp(round(512 * self.pad / (size + 2 * self.pad)), 1, 255) for size in (w, h))
            opacity = -1. - (round(opacity * 255) + 256 * px + 65536 * py)
        elif self.direction == 8:
            # 重复锥形渐变的周期与起点无关，额外用高 16 位记录一圈的比例。
            opacity = round(opacity * 255) + 256 * clamp(round(self.period * 32768), 1, 65535)
        alpha = self.edge[3] * self.alpha
        code = 2. * self.direction + alpha
        radius = min(self.node.radii)
        if radius and self.rect == (0., 0., self.node.width, self.node.height):
            # 完整背景的圆角以两个方向的半径比例传入，避免按行拆出大量纸娃娃。
            rx, ry = (clamp(round(radius * 254 / size), 1, 127) for size in (w, h))
            code = ((self.direction - 2) * 2097152. + rx * 16384. + ry * 128. + round(alpha * 127))
        return (first, edge + (-self.span, self.start),
                self.axis, (_rgb(self.fill), opacity, _rgb(self.edge), -code))

    def sample(self, x, y):
        local = self.node.matrix.inverse(x, y)
        if local is None:
            return None
        left, top, w, h = self.rect
        return self._color((local[0] - left) / w, (local[1] - top) / h)

    def _color(self, x, y):
        if not 0 <= x <= 1 or not 0 <= y <= 1:
            return None
        a, b, dx, dy = self.axis
        if self.direction >= 7:
            turn = math.atan2((x - a) * dx, b - y) / (2 * math.pi)
            t = ((turn - dy) % 1.) / self.period
        else:
            u, v = a + dx * x, b + dy * y
            t = math.hypot(u, v) if self.direction in (4, 6) else u + v
        if self.direction in (5, 6, 8):
            t %= 1.
        f = (t - self.start) / self.span
        if 0 <= f < 1:
            p, q = self.fill[3] * (1 - f), self.edge[3] * f
            rgb = tuple((u * p + v * q) / max(p + q, .000001) for u, v in zip(self.fill[:3], self.edge[:3]))
            return rgb + ((p + q) * self.alpha,)

    def fallback(self, frame):
        x, y, w, h = self.rect
        a, b, dx, dy = self.axis
        nx = 10 if self.direction >= 7 else 1 if abs(dx) < .0001 else 32 if abs(dy) < .0001 else 10
        ny = 10 if self.direction >= 7 else 1 if abs(dy) < .0001 else 32 if abs(dx) < .0001 else 10
        for i in range(nx):
            for j in range(ny):
                tint = self._color((i + .5) / nx, (j + .5) / ny)
                if tint:
                    rect = (x + i * w / nx, y + j * h / ny, w / nx, h / ny)
                    frame._image(self.node, None, rect, tint, 1., raw=True)


def gradient(frame, node, parent, alpha, image, rect, visible, mask=None, mode='normal', base=None):
    radial = 'radial-' in image
    conic = 'conic-' in image
    repeat = image.startswith('repeating-')
    parts = splitValues(image[image.index('(') + 1:-1], ',')
    if not parts:
        return
    header = parts.pop(0) if color(splitValues(parts[0])[0], None) is None else ''
    x, y, w, h = rect
    if conic:
        prefix, sep, at = (' ' + header).partition(' at ')
        start = angle(prefix.partition('from ')[2].strip()) / 360.
        cx, cy = position(node, at or 'center', w, h)
        length = 1.
    else:
        (a, b, dx, dy), length = _axis(node, radial, header, w, h)
    stops = _stops(node, parts, length, conic)
    if not stops:
        return
    if mask:
        stops = [(t, mask[:3] + (mask[3] * tint[3],)) for t, tint in stops]
    elif base and mode != 'normal':
        stops = [(t, blend(mode, base, tint)) for t, tint in stops]
    simple = not any(node.radii) and not node.filterBlur
    if len(set(tint for t, tint in stops)) == 1 and simple:
        frame._image(node, parent, visible, stops[0][1], alpha, reserve=node.pointerStyle)
        return
    left, top, width, height = visible
    period = 1.
    if conic:
        a, b = (x + cx - left) / width, (y + cy - top) / height
        dx, dy = width / height, start
    else:
        a, b = a + dx * (left - x) / w, b + dy * (top - y) / h
        dx, dy = dx * width / w, dy * height / h
    if repeat:
        start = stops[0][0]
        period = stops[-1][0] - start
        if period <= .000001:
            frame._image(node, parent, visible, stops[-1][1], alpha)
            return
        if conic:
            dy += start
        else:
            a, b, dx, dy = (a - start) / period, b / period, dx / period, dy / period
        stops = [((t - start) / period, tint) for t, tint in stops]
    else:
        if stops[0][0] > 0:
            stops.insert(0, (0., stops[0][1]))
        end = math.hypot(max(abs(a), abs(a + dx)), max(abs(b), abs(b + dy))) if radial else 1.
        if stops[-1][0] < end:
            stops.append((end, stops[-1][1]))
    mode = (8 if repeat else 7) if conic else (4 if radial else 3) + (2 if repeat else 0)
    for first, second in zip(stops, stops[1:]):
        if second[0] <= first[0] or not first[1][3] and not second[1][3]:
            continue
        if mode == 3 and first[1] == second[1] and min(abs(dx), abs(dy)) < .00001 and simple:
            p, q = sorted([clamp((v[0] - a - b) / (dx + dy)) for v in (first, second)])
            area = ((left + p * width, top, (q - p) * width, height) if abs(dx) > abs(dy)
                    else (left, top + p * height, width, (q - p) * height))
            frame._image(node, parent, area, first[1], alpha)
        else:
            data = Segment(node, alpha, visible, (a, b, dx, dy), mode, first, second, period)
            frame._add(node, 'surface', parent, data.bounds() + (0,), data)
