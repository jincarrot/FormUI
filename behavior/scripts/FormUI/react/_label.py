# -*- coding: utf-8 -*-
"""纸娃娃文字。每组占用一个实体标识，最多绘制同一行的八个字形。"""
from ._font import glyph
from ._fontData import FONT_SIZE, CELL
from ._values import number


# SetEntityUIExtraUniforms 按 identifier 共享，不能让两个挂载点重复使用同一编号。
_slots = set()
_SLOT_COUNT = 192
_GROUP_SIZE = 8
_INDEX_SIZE = 32768


def capacity(renderer):
    """其它挂载点占用的普通实体不能用来拆分当前页面的字形组。"""
    if not _slots:
        return _SLOT_COUNT
    own = sum(isinstance(item.index, int) for item in getattr(renderer, 'labels', {}).values())
    return _SLOT_COUNT - sum(isinstance(index, int) for index in _slots) + own


def _rgb(color):
    red, green, blue = (int(round(channel * 255.0)) for channel in color[:3])
    return float(red * 65536 + green * 256 + blue)


def _plane(matrix, w, h, viewport, origin):
    """二维布局沿用原精度。透视布局用两条边的低字节携带齐次增量，不占用字形组。"""
    sx, sy = 2. / viewport[0], -2. / viewport[1]
    if not matrix.projected:
        return (((origin[0] + matrix.x) * sx - 1., (origin[1] + matrix.y) * sy + 1.,
                 matrix.a * w * sx, matrix.b * w * sy), (matrix.c * h * sx, matrix.d * h * sy))
    z = max(.00001, matrix.w)
    ox, oy = origin[0] * sx - 1., origin[1] * sy + 1.

    def edge(a, b, p, size):
        delta = int(max(0., min(65535., round(p * size / z * 16384.) + 32768.)))
        def pack(value, bits):
            return float(max(0., min(65535., round(value * 4096.) + 32768.)) * 256 + bits)
        return (pack((a * sx + p * ox) * size / z, delta // 256),
                pack((b * sy + p * oy) * size / z, delta % 256))
    return ((128. + matrix.x * sx / z + ox, matrix.y * sy / z + oy) +
            edge(matrix.a, matrix.b, matrix.p, w), edge(matrix.c, matrix.d, matrix.q, h))


class TextGroup(object):

    def __init__(self, node, y, tint, alpha, blur=0.):
        self.node = node
        self.y = y
        self.tint = tint
        self.alpha = alpha
        weight = node.style.get('font-weight')
        self.bold = weight in ('bold', 'bolder') or number(weight) >= 600
        self.italic = node.style.get('font-style') in ('italic', 'oblique')
        self.font = node.units.font
        self.blur = min(6., max(0., blur * FONT_SIZE / self.font)) if self.font else 0.
        self.codes = []
        self.start = None
        self.upright = None

    def append(self, char, x):
        if len(self.codes) >= _GROUP_SIZE:
            return False
        upright = self.node.upright(char)
        if self.upright is not None and self.upright != upright:
            return False
        self.upright = upright
        index, width = glyph(char, self.node.fonts)
        if upright:
            width = FONT_SIZE
        center = x + width * self.font * .5 / FONT_SIZE
        if self.start is None:
            self.start = center
        offset = int(round((center - self.start) * 64.0 / self.font))
        if not 0 <= offset < 512:
            return False
        # 15 位全局字形索引和 9 位水平偏移，共 24 位，单精度仍可精确表示。
        self.codes.append(float(offset * _INDEX_SIZE + index))
        return True

    def bounds(self):
        half = self.font * CELL / (2.0 * FONT_SIZE)
        width = (int(self.codes[-1]) // _INDEX_SIZE) * self.font / 64.0 + 2 * half
        matrix = self._matrix().translate(self.start - half, self.y + self.font * .5 - half)
        return matrix.bounds(width, 2 * half)

    def _matrix(self):
        matrix = self.node.textMatrix()
        if self.italic:
            from ._matrix import Matrix
            center = self.y + self.font * .5
            matrix = matrix.multiply(Matrix(c=-.2, x=.2 * center))
        return matrix

    def uniforms(self, viewport, origin):
        matrix = self._matrix().translate(self.start, self.y + self.font * .5)
        first, edge = _plane(matrix, self.font, self.font, viewport, origin)
        rgb = _rgb(self.tint)
        alpha = self.alpha + round(self.blur * 16.) * 2. + (256. if self.upright else 0.)
        codes = tuple(self.codes + [0.0] * (_GROUP_SIZE - len(self.codes)))
        return (
            first, edge + (rgb, -alpha if self.bold else alpha),
            codes[:4], codes[4:]
        )


class Surface(object):
    """同一个材质的面板分支。第二组的 z 为负时只画一个矩形面。"""

    def __init__(self, node, alpha, fill, edge, direction=0):
        self.node = node
        self.alpha = alpha
        self.fill = fill
        self.edge = edge
        self.direction = direction

    def uniforms(self, viewport, origin):
        matrix = self.node.matrix
        width, height = self.node.size
        first, edge = _plane(matrix, width, height, viewport, origin)
        if self.direction:
            value = -self.direction * 2.0 - self.edge[3] * self.alpha
        else:
            thickness = min(self.node.border[0], 1023.0)
            value = round(thickness * 64.0) * 256.0 + round(self.edge[3] * self.alpha * 255.0)
        return (
            first, edge + (-float(width), float(height)),
            self.node.radii,
            (_rgb(self.fill), self.fill[3] * self.alpha, _rgb(self.edge), float(value))
        )


class SoftBox(Surface):
    """以局部边界外扩三倍标准差。阴影和元素模糊不需要重复创建同心矩形。"""

    def __init__(self, node, alpha, fill, rect, sigma, radii):
        Surface.__init__(self, node, alpha, fill, fill, 9)
        self.rect, self.radii = rect, radii
        self.sigma = min(255., sigma)
        self.pad = 3. * self.sigma

    def bounds(self):
        x, y, w, h = self.rect
        return self.node.matrix.translate(x - self.pad, y - self.pad).bounds(w + self.pad * 2, h + self.pad * 2)

    def uniforms(self, viewport, origin):
        x, y, w, h = self.rect
        matrix = self.node.matrix.translate(x - self.pad, y - self.pad)
        first, edge = _plane(matrix, w + self.pad * 2, h + self.pad * 2, viewport, origin)
        return (
            first, edge + (-w, h),
            self.radii, (_rgb(self.fill), self.fill[3] * self.alpha, self.sigma, -18.)
        )

    def fallback(self, frame):
        frame._image(self.node, None, self.rect, self.fill, self.alpha, raw=True)


class ShaderPanel(object):
    """带自定义着色器的纸娃娃。前两组为控件的屏幕坐标和两条边，后两组由组件传入。"""

    def __init__(self, node, alpha):
        self.node = node
        self.alpha = alpha
        self.identifier = node.props['src']
        self.values = node.props['uniforms']
        if len(self.values) != 2 or any(len(value) != 4 for value in self.values):
            raise ValueError('uniforms 需要两个四维向量。')

    def uniforms(self, viewport, origin):
        matrix = self.node.matrix
        width, height = self.node.size
        sx, sy = 2.0 / viewport[0], -2.0 / viewport[1]
        return (
            ((origin[0] + matrix.x) * sx - 1.0, (origin[1] + matrix.y) * sy + 1.0,
             matrix.a * width * sx, matrix.b * width * sy),
            (matrix.c * height * sx, matrix.d * height * sy, width / height, self.alpha),
            tuple(self.values[0]), tuple(self.values[1])
        )


class Label(object):

    @classmethod
    def create(cls, identifier=None, component=None):
        if identifier is None:
            index = next((i for i in range(_SLOT_COUNT) if i not in _slots), None)
        else:
            index = identifier
        if index is None or index in _slots:
            return None
        if component is None:
            import mod.client.extraClientApi as c
            factory = c.GetEngineCompFactory()
            if not hasattr(factory, 'CreateActorRender'):
                return None
            component = factory.CreateActorRender(None)
            if not hasattr(component, 'SetEntityUIExtraUniforms'):
                return None
        _slots.add(index)
        return cls(index, component)

    def __init__(self, index, component):
        self.index = index
        self.identifier = 'formui:fui_label_%02d' % index if isinstance(index, int) else index
        self.component = component
        self.previous = None
        self.group = None
        self.control = None

    def bind(self, item):
        if item.identifier != self.identifier:
            if not item.control.RenderEntity({'entity_identifier': self.identifier, 'scale': 1.0}):
                return False
            item.identifier = self.identifier
        if self.control is not item.control:
            self.control = item.control
            self.previous = None
        return True

    def update(self, group, viewport, origin):
        if min(viewport) <= 0:
            return False
        self.group = group
        values = group.uniforms(viewport, origin)
        for index, value in enumerate(values):
            if self.previous is None or self.previous[index] != value:
                if not self.component.SetEntityUIExtraUniforms(self.identifier, index + 1, value):
                    self.previous = None
                    return False
        self.previous = values
        return True

    def dispose(self):
        self.control = self.group = self.previous = None
        _slots.discard(self.index)
