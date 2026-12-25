# -*- coding: utf-8 -*-
"""二维仿射变换。绘制用正变换，命中检测用同一矩阵的逆变换。"""
import math
import re

from ._css import endOf
from ._values import angle, number, splitValues


class Matrix(object):

    projected = False

    def __init__(self, a=1.0, b=0.0, c=0.0, d=1.0, x=0.0, y=0.0):
        self.a, self.b, self.c, self.d = a, b, c, d
        self.x, self.y = x, y

    def point(self, x, y):
        return self.a * x + self.c * y + self.x, self.b * x + self.d * y + self.y

    def inverse(self, x, y):
        det = self.a * self.d - self.b * self.c
        if abs(det) < 1e-9:
            return None
        x, y = x - self.x, y - self.y
        return (self.d * x - self.c * y) / det, (self.a * y - self.b * x) / det

    def translate(self, x, y):
        left, top = self.point(x, y)
        return Matrix(self.a, self.b, self.c, self.d, left, top)

    def multiply(self, other):
        left, top = self.point(other.x, other.y)
        return Matrix(self.a * other.a + self.c * other.b, self.b * other.a + self.d * other.b,
                      self.a * other.c + self.c * other.d, self.b * other.c + self.d * other.d,
                      left, top)

    def bounds(self, width, height):
        xs, ys = zip(self.point(0, 0), self.point(width, 0), self.point(0, height), self.point(width, height))
        return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)

    def geometry(self, x, y, width, height):
        """原生图片默认以中心旋转，先变换中心再反推左上角。"""
        cx, cy = self.point(x + width * .5, y + height * .5)
        width *= math.hypot(self.a, self.b)
        height *= math.hypot(self.c, self.d)
        return cx - width * .5, cy - height * .5, width, height, math.degrees(math.atan2(self.b, self.a))


def _origin(node):
    parts = splitValues(node.style.get('transform-origin', '50% 50%'))
    if len(parts) < 2:
        parts.append('center')
    if parts[0] in ('top', 'bottom') or parts[1] in ('left', 'right'):
        parts[0], parts[1] = parts[1], parts[0]
    keywords = {'left': '0%', 'top': '0%', 'center': '50%', 'right': '100%', 'bottom': '100%'}
    return [node.units.length(keywords.get(value, value), size) for value, size in zip(parts, node.size)]


def functions(value):
    pos = 0
    while pos < len(value):
        start = value.find('(', pos)
        if start < 0:
            break
        end = endOf(value, start)
        yield value[pos:start].strip().lower(), value[start + 1:end - 1]
        pos = end


def transform(node, parent):
    matrix = parent.translate(node.x, node.y)
    style = node.style
    value = style.get('transform', 'none')
    if value == 'none':
        return matrix
    x, y = _origin(node)
    if re.search(r'(?:3d|perspective|rotate[xy]|translatez|scalez)\(', value, re.I):
        from ._space import transform3d
        return transform3d(node, matrix, value, (x, y))
    matrix = transform2d(node, matrix.translate(x, y), functions(value))
    return matrix.translate(-x, -y)


def transform2d(node, matrix, steps):
    for name, args in steps:
        parts = splitValues(args, ',')
        if len(parts) < 2:
            parts = splitValues(args)
        if not parts:
            continue
        if name in ('translate', 'translatex', 'translatey', 'translate3d'):
            dx = node.units.length(parts[0], node.width) if name != 'translatey' else 0
            dy = parts[0] if name == 'translatey' else parts[1] if len(parts) > 1 else 0
            matrix = matrix.translate(dx, node.units.length(dy, node.height))
        elif name in ('scale', 'scalex', 'scaley'):
            sx = 1.0 if name == 'scaley' else number(parts[0], 1.0)
            sy = 1.0 if name == 'scalex' else number(parts[-1], 1.0)
            matrix = matrix.multiply(Matrix(sx, 0, 0, sy))
        elif name in ('rotate', 'rotatez'):
            rad = math.radians(angle(parts[0]))
            sine, cosine = math.sin(rad), math.cos(rad)
            matrix = matrix.multiply(Matrix(cosine, sine, -sine, cosine))
        elif name in ('skew', 'skewx', 'skewy'):
            kx = 0 if name == 'skewy' else math.tan(math.radians(angle(parts[0])))
            ky = math.tan(math.radians(angle(parts[-1]))) if name == 'skewy' or len(parts) > 1 else 0
            matrix = matrix.multiply(Matrix(1, ky, kx, 1))
        elif name == 'matrix' and len(parts) == 6:
            matrix = matrix.multiply(Matrix(*[number(part) for part in parts]))
    return matrix


def inside(node, x, y):
    point = node.matrix.inverse(x, y)
    if point is None:
        return False
    left, top = point
    if node.matrix.projected and node.matrix.w + left * node.matrix.p + top * node.matrix.q <= 0:
        return False
    right, bottom = node.width - left, node.height - top
    if min(left, right, top, bottom) < 0:
        return False
    if getattr(node, 'path', None) and not any(a <= left <= b for a, b in node.path(top)):
        return False
    corners = ((left, top), (right, top), (right, bottom), (left, bottom))
    for radius, (dx, dy) in zip(node.radii, corners):
        if dx < radius and dy < radius and (radius - dx) ** 2 + (radius - dy) ** 2 > radius ** 2:
            return False
    return True


def intersect(rect, other):
    x, y, w, h = rect
    left, top, width, height = other
    right, bottom = min(x + w, left + width), min(y + h, top + height)
    x, y = max(x, left), max(y, top)
    return x, y, max(0, right - x), max(0, bottom - y)
