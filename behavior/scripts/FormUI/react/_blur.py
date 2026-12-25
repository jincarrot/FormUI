# -*- coding: utf-8 -*-
"""场景毛玻璃。参考 FBProbe 的参数约定，第四组向量保留给引擎。"""
import math

from ._filter import CHANNELS, operations
from ._matrix import intersect
from ._values import clamp


_slots = set()
_PARAMETERS = ('local_x', 'local_y', 'box')


def _config(name):
    return {
        'name': name,
        'enable': False,
        'paras': [{'name': key, 'value': [0.0] * 4, 'range': [-16777216.0, 16777216.0]}
                  for key in _PARAMETERS],
        'pass_array': [{'material': 'fui_react_blur', 'render_target': {'width': 1.0, 'height': 1.0}}]
    }


def _code(name, amount):
    # 每项 12 位。前三种滤镜可以超过 100%，0 保留为空操作。
    i = CHANNELS.index(name)
    scale = 64. if i < 3 else 511. / 360. if name == 'hue-rotate' else 510. if i == 7 else 511.
    return 1 + i * 512 + int(clamp(round(amount * scale), 0, 510 if i == 7 else 511))


def backdrop(node):
    """简单模糊沿用原参数。复合效果共用一趟采样，每趟最多四次颜色转换。"""
    style = node.style
    value = style.get('backdrop-filter', style.get('-webkit-backdrop-filter', 'none'))
    glass = style.get('glass') or {}
    if not isinstance(glass, dict):
        glass = {}
    def option(key, default):
        return style.get('-fui-' + key, glass.get(key, default))
    length = node.units.length
    bend = length(option('refraction', 0), 1.)
    fringe = length(option('dispersion', 0), 1.)
    light = length(option('highlight', 0), 1.)
    depth = length(option('thickness', 16), min(node.size))
    blur = 0.
    result = []
    noise = None
    ops = []
    for name, data in operations(node, value):
        if name == 'blur':
            blur = math.hypot(blur, data)
        elif name == 'displace':
            noise = data
        elif name == 'light':
            light = data
        elif name == 'matrix':
            if blur or ops:
                result.extend(_passes(blur, 0., 0., 0., 0., None, ops))
                ops, blur = [], 0.
            result.append(('matrix', data))
        elif name in CHANNELS:
            ops.append(_code(name, data))
    if not (bend or fringe or light or ops or noise):
        if blur:
            result.append(blur)
        return result
    result.extend(_passes(blur, bend, fringe, depth, light, noise, ops))
    return result


def _passes(blur, bend, fringe, depth, light, noise, ops):
    if noise:
        bend, depth, fringe = noise
    for i in range(0, max(1, len(ops)), 4):
        codes = ops[i:i + 4] + [0] * 4
        yield (blur, bend, fringe, depth, light, bool(noise),
               codes[0] + codes[1] * 4096, codes[2] + codes[3] * 4096)
        blur = bend = fringe = light = 0.
        noise = None


def _pack(low, high, size):
    return float(clamp(round(low), 0, size - 1) + size * clamp(round(high), 0, 16777216 // size - 1))


def parameters(node, blur, alpha, viewport, origin, clip):
    """后处理 UV 的原点在左下角，控件坐标的原点在左上角。"""
    width, height = viewport
    matrix = node.matrix
    ox, oy = origin
    base = matrix.inverse(-ox, height - oy)
    right = matrix.inverse(width - ox, height - oy)
    top = matrix.inverse(-ox, -oy)
    if base is None or right is None or top is None:
        return ((0.,) * 4,) * 3
    x, y = base
    w, h = node.size
    radius = min(node.radii)
    if clip and not matrix.projected and not matrix.b and not matrix.c and matrix.a > 0 and matrix.d > 0:
        left, upper, cw, ch = intersect(node.bounds, clip)
        x -= (left - matrix.x) / matrix.a
        y -= (upper - matrix.y) / matrix.d
        w, h = cw / matrix.a, ch / matrix.d
    radius = min(radius, w * .5, h * .5)
    if isinstance(blur, tuple) and blur[0] == 'matrix':
        # 场景输入不透明，颜色矩阵的 Alpha 系数与常量项合并。每个字节一个有符号系数。
        values = blur[1]
        def column(i):
            def channel(j):
                offset = values[j + 4] if i == 3 else 0.
                return clamp(round((values[j + i] + offset) * 64.) + 128., 0, 255)
            return channel(0) * 65536. + channel(5) * 256. + channel(10)
        return ((right[0] - base[0], top[0] - base[0], x, column(0)),
                (right[1] - base[1], top[1] - base[1], y, column(1)),
                (_pack(w * 16, radius, 65536), -1. - _pack(h * 16, alpha * 255, 65536),
                 column(2), column(3)))
    if isinstance(blur, tuple):
        sigma, bend, fringe, depth, light, noise, first, last = blur
        # 以可精确表示的 24 位整数传递尺寸和强度。第四组向量始终由引擎保留。
        strength = clamp(round(abs(bend) * 64.), 0, 127) + (128 if bend < 0 else 0)
        box = (_pack(w * 16, strength, 65536) * (-1 if noise else 1),
               _pack(h * 16, fringe * 255, 65536), _pack(radius * 4, sigma * 16, 4096),
               -1. - _pack(alpha * 255, _pack(depth, light * 255, 256), 256))
        return ((right[0] - base[0], top[0] - base[0], x, float(first)),
                (right[1] - base[1], top[1] - base[1], y, float(last)), box)
    return ((right[0] - base[0], top[0] - base[0], x, blur / width),
            (right[1] - base[1], top[1] - base[1], y, blur / height),
            (w, h, radius, alpha))


class Blur(object):

    def __init__(self):
        import mod.client.extraClientApi as c
        self.component = c.GetEngineCompFactory().CreatePostProcess(c.GetLevelId())
        self.index = 0
        while self.index in _slots:
            self.index += 1
        _slots.add(self.index)
        self.name = 'fui_react_glass_%s' % self.index
        self.enabled = False
        self.values = None

    def update(self, values):
        component = self.component
        if not component:
            return False
        if self.values == values and self.enabled:
            return True
        if not self.enabled:
            order = component.GetPostProcessOrder() or []
            if self.name not in order and not component.AddPostProcess(_config(self.name), -1):
                return False
            if not component.SetEnableByName(self.name, True):
                return False
            self.enabled = True
        for index, (key, value) in enumerate(zip(_PARAMETERS, values)):
            if self.values is not None and self.values[index] == value:
                continue
            if not component.SetParameter(self.name, key, [float(item) for item in value]):
                self.hide()
                return False
        self.values = values
        return True

    def hide(self):
        if self.enabled:
            self.component.SetEnableByName(self.name, False)
            self.enabled = False
            self.values = None

    def dispose(self):
        self.hide()
        _slots.discard(self.index)
