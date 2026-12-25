# -*- coding: utf-8 -*-
"""CSS 三维变换。保留齐次坐标，直到绘制平面或将指针反投影到平面。"""
import math

from ._matrix import Matrix, functions
from ._values import number, angle, splitValues
from ._visual import position


_IDENTITY = ((1., 0., 0., 0.), (0., 1., 0., 0.), (0., 0., 1., 0.), (0., 0., 0., 1.))


def _rows(matrix):
    if isinstance(matrix, Space):
        return matrix.rows
    return ((matrix.a, matrix.c, 0., matrix.x), (matrix.b, matrix.d, 0., matrix.y),
            _IDENTITY[2], _IDENTITY[3])


class Space(Matrix):

    def __init__(self, rows):
        self.rows = rows
        a, b, z, w = rows
        self.a, self.c, self.x = a[0], a[1], a[3]
        self.b, self.d, self.y = b[0], b[1], b[3]
        self.p, self.q, self.w = w[0], w[1], w[3]
        self.projected = bool(self.p or self.q or self.w != 1.)

    def point(self, x, y):
        a, b = Matrix.point(self, x, y)
        w = max(.00001, self.w + x * self.p + y * self.q)
        return a / w, b / w

    def inverse(self, x, y):
        a, c = self.a - x * self.p, self.c - x * self.q
        b, d = self.b - y * self.p, self.d - y * self.q
        det = a * d - b * c
        if abs(det) < 1.e-9:
            return None
        x, y = x * self.w - self.x, y * self.w - self.y
        return (d * x - c * y) / det, (a * y - b * x) / det

    def facing(self):
        return (self.w * (self.a * self.d - self.b * self.c) +
                self.p * (self.c * self.y - self.x * self.d) +
                self.q * (self.x * self.b - self.a * self.y)) > 0

    def translate(self, x, y, z=0.):
        return Space(tuple((a, b, c, a * x + b * y + c * z + d) for a, b, c, d in self.rows))

    def multiply(self, other):
        cols = tuple(zip(*_rows(other)))
        return Space(tuple(tuple(a * i + b * j + c * k + d * l for i, j, k, l in cols)
                           for a, b, c, d in self.rows))

    def geometry(self, x, y, width, height):
        # 原生图片只有长宽和角度，按中心处两条中线计算。
        u, v = x + width * .5, y + height * .5
        a, b = self.point(x, v)
        c, d = self.point(x + width, v)
        e, f = self.point(u, y)
        g, h = self.point(u, y + height)
        cx, cy = self.point(u, v)
        w, size = math.hypot(c - a, d - b), math.hypot(g - e, h - f)
        return cx - w * .5, cy - size * .5, w, size, math.degrees(math.atan2(d - b, c - a))


def _rotate(x, y, z, degrees):
    length = math.sqrt(x * x + y * y + z * z)
    if not length:
        return Space(_IDENTITY)
    x, y, z = x / length, y / length, z / length
    r = math.radians(degrees)
    c, s = math.cos(r), math.sin(r)
    t = 1 - c
    return Space(((x*x*t+c, x*y*t-z*s, x*z*t+y*s, 0.),
                  (x*y*t+z*s, y*y*t+c, y*z*t-x*s, 0.),
                  (x*z*t-y*s, y*z*t+x*s, z*z*t+c, 0.), _IDENTITY[3]))


def _perspective(distance):
    return Space(_IDENTITY[:3] + ((0., 0., -1. / max(1., distance), 1.),))


def transform3d(node, matrix, value, origin):
    from ._matrix import transform2d
    m = Space(_rows(matrix))
    z = splitValues(node.style.get('transform-origin', ''))[2:3]
    x, y = origin
    z = node.units.length(z[0]) if z else 0.
    m = m.translate(x, y, z)
    for name, args in functions(value):
        v = splitValues(args, ',')
        if len(v) < 2:
            v = splitValues(args)
        if not v:
            continue
        if name == 'matrix3d' and len(v) == 16:
            m = m.multiply(Space(tuple(tuple(number(n) for n in v[i::4]) for i in range(4))))
        elif name in ('rotatex', 'rotatey'):
            m = m.multiply(_rotate(float(name == 'rotatex'), float(name == 'rotatey'), 0., angle(v[0])))
        elif name == 'rotate3d' and len(v) == 4:
            m = m.multiply(_rotate(number(v[0]), number(v[1]), number(v[2]), angle(v[3])))
        elif name == 'perspective':
            distance = node.units.length(v[0], 0, None)
            if distance is not None and distance >= 0:
                m = m.multiply(_perspective(distance))
        elif name == 'translatez':
            m = m.translate(0., 0., node.units.length(v[0]))
        elif name == 'translate3d' and len(v) == 3:
            m = m.translate(node.units.length(v[0], node.width), node.units.length(v[1], node.height),
                            node.units.length(v[2]))
        elif name in ('scale3d', 'scalez'):
            factors = [number(n, 1.) for n in v] if name == 'scale3d' else [1., 1., number(v[0], 1.)]
            if len(factors) == 3:
                m = m.multiply(Space(tuple(tuple(f if i == j else 0. for j in range(4))
                                           for i, f in enumerate(factors + [1.]))))
        else:
            m = transform2d(node, m, ((name, args),))
    return m.translate(-x, -y, -z)


def children(node):
    m = node.matrix
    if isinstance(m, Space) and node.style.get('transform-style') != 'preserve-3d':
        r = m.rows
        m = Space(tuple((row[0], row[1], 0., row[3]) if i != 2 else _IDENTITY[2] for i, row in enumerate(r)))
    distance = node.units.length(node.style.get('perspective'), 0, None)
    if distance is None or distance < 0:
        return m
    x, y = position(node, node.style.get('perspective-origin', 'center'), node.width, node.height)
    return Space(_rows(m)).translate(x, y).multiply(_perspective(distance)).translate(-x, -y)
