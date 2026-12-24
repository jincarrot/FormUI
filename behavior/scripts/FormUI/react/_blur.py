# -*- coding: utf-8 -*-
"""场景毛玻璃。参考 FBProbe 的参数约定，第四组向量保留给引擎。"""
from ._matrix import intersect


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


def parameters(node, blur, alpha, viewport, origin, clip):
    """后处理 UV 的原点在左下角，控件坐标的原点在左上角。"""
    width, height = viewport
    matrix = node.matrix
    ox, oy = origin
    x, y = matrix.inverse(-ox, height - oy)
    right = matrix.inverse(width - ox, height - oy)
    top = matrix.inverse(-ox, -oy)
    w, h = node.size
    radius = min(node.radii)
    if clip and not matrix.b and not matrix.c and matrix.a > 0 and matrix.d > 0:
        left, upper, cw, ch = intersect(node.bounds, clip)
        x -= (left - matrix.x) / matrix.a
        y -= (upper - matrix.y) / matrix.d
        w, h = cw / matrix.a, ch / matrix.d
    base = matrix.inverse(-ox, height - oy)
    return ((right[0] - base[0], top[0] - base[0], x, blur / width),
            (right[1] - base[1], top[1] - base[1], y, blur / height),
            (w, h, min(radius, w * .5, h * .5), alpha))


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
