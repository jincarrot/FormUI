# -*- coding: utf-8 -*-
"""在下层图元自己的着色器里反查折射后的坐标。保持原顺序、透明度和裁剪关系。"""
import math

from ._label import _plane, _rgb, _SLOT_COUNT, capacity
from ._matrix import Matrix, intersect
from ._values import clamp
from ._drag import draggable


def _pair(x, y):
    return float(clamp(round(x), 0, 4095) * 4096 + clamp(round(y), 0, 4095))


def _axis(value):
    # 渐变坐标通常在正负 2 以内，重复渐变的跨度可能大得多。
    n = abs(value)
    if n <= 2.:
        part = round(n * 512.)
    else:
        power = min(8, int(math.floor(math.log(n, 2))))
        part = min(2047, 1024 + (power - 1) * 128 + round((n / 2 ** power - 1.) * 128))
    return part + (2048 if value < 0 else 0)


def _basis(first, second, width, height, unit, text):
    """原点和两条边各用两个 16 位分量，合并到四个单精度数。"""
    x, y, a, b = first
    c, d = second[:2]
    scale = (128. if text else 16.) / unit
    def component(value):
        return clamp(round(value) + 32768, 0, 65535)
    vx, vy = component(c * width * scale), component(-d * height * scale)
    return (component((x + 1.) * width * 16. / unit) * 256. + vx // 256,
            component((1. - y) * height * 16. / unit) * 256. + vy // 256,
            component(a * width * scale) * 256. + vx % 256,
            component(-b * height * scale) * 256. + vy % 256)


class Lens(object):

    def __init__(self, node, effect, alpha, clip):
        parent = node
        while parent and not draggable(parent):
            parent = parent.parent
        self.moving = bool(parent)
        matrix = node.matrix
        width, height = node.size
        sx, sy = math.hypot(matrix.a, matrix.b), math.hypot(matrix.c, matrix.d)
        scale = min(sx, sy)
        self.center = matrix.point(width * .5, height * .5)
        self.size = width * sx, height * sy
        self.bounds = node.bounds
        if clip and not matrix.b and not matrix.c and matrix.a > 0 and matrix.d > 0:
            self.bounds = intersect(self.bounds, clip)
            x, y, w, h = self.bounds
            self.center = x + w * .5, y + h * .5
            self.size = w, h
        radius = min(min(node.radii) * scale, min(self.size) * .5)
        bend = clamp(round(effect[1] * 32.), -64, 63)
        fringe = clamp(round(effect[2] * 63.), 0, 63)
        depth = clamp(round(effect[3] * scale), 1, 255)
        self.pad = abs(bend) / 32. * depth * (1. + fringe / 63.)
        angle = round(math.atan2(matrix.b, matrix.a) * 512. / math.pi) % 1024
        self.shape = float(clamp(round(radius * 4), 0, 511) + depth * 512 + (bend + 64) * 131072)
        self.flags = float(angle + fringe * 1024 + clamp(round(alpha * 255), 0, 255) * 65536)
        self.inner = None
        if not matrix.b and not matrix.c:
            x, y, w, h = self.bounds
            inset = max(depth, radius) + self.pad + 1.
            self.inner = x + inset, y + inset, w - inset * 2, h - inset * 2

    def affects(self, bounds, clip):
        x, y, w, h = bounds
        p = self.pad + 1.
        area = (x - p, y - p, w + 2 * p, h + 2 * p)
        if clip:
            area = intersect(area, clip)
        if min(intersect(self.bounds, area)[2:]) <= 0:
            return False
        if self.inner:
            a, b, width, height = self.inner
            if x >= a and y >= b and x + w <= a + width and y + h <= b + height:
                return False
        return True


class Refracted(object):

    def __init__(self, source, lens, start=0):
        self.source = source
        self.node = source.node
        self.lens = lens
        self.start = start
        if hasattr(source, 'identifier'):
            self.identifier = source.identifier

    def fallback(self, frame):
        if hasattr(self.source, 'fallback'):
            self.source.fallback(frame)
        else:
            frame._background(self.node, None, self.source.alpha, shader=False)

    def uniforms(self, viewport, origin):
        first, second, third, fourth = self.source.uniforms(viewport, origin)
        lens = self.lens
        w, h = viewport
        unit = max(1., math.ceil(max(w, h) / 1024.))
        center = _pair(*[(a + b) * 2. / unit + 1024 for a, b in zip(lens.center, origin)])
        size = _pair(lens.size[0] * 2. / unit, lens.size[1] * 2. / unit)
        meta = 0.
        # 两个向量装变换和视口，另外八个分量装透镜形状、颜色和图元参数。
        if second[2] >= 0:
            mode = 0
            values = second[2:]
            payload = fourth if self.start else third
        elif hasattr(self.source, 'identifier'):
            mode = 2
            values, payload = third[:2], fourth
        elif 3 <= self.source.direction <= 8:
            mode = self.source.direction
            # 两段相邻渐变共用量化后的同一端点，避免分别舍入跨度产生细缝。
            values = (_pair(_axis(second[3] - second[2]), _axis(second[3])),
                      _pair(_axis(third[0]), _axis(third[1])))
            opacity = fourth[1]
            code = -fourth[3]
            end = code - mode * 2. if code < 2097152 else (code % 128) / 127.
            if opacity < 0:
                meta, opacity = (-opacity - 1.) // 256, (-opacity - 1.) % 256
            elif mode == 8:
                meta, opacity = opacity // 256, opacity % 256
            else:
                opacity = round(opacity * 255.)
            radius = (code // 16384) % 128 if code >= 2097152 else 0
            if mode != 8 and meta:
                radius += 128
            payload = (_pair(_axis(third[2]), _axis(third[3])), fourth[0], fourth[2],
                       float(opacity + round(end * 255.) * 256 + radius * 65536))
        else:
            mode = 1
            values = _pair(max(1., -second[2] * 2), max(1., second[3] * 2)), _pair(third[0] * 4, third[1] * 4)
            meta = clamp(round(third[2] * 2), 0, 255) + clamp(round(third[3] * 2), 0, 255) * 256
            payload = fourth
        basis = _basis(first, second, w * .5, h * .5, unit, not mode)
        return ((-float((mode + 1 + 16 * (meta // 1024)) * 16384 + w), float(h + (meta % 1024) * 16384)) + basis[:2],
                basis[2:] + (center, size), (lens.shape, lens.flags) + values, payload)


class Rectangle(object):
    """纯色图片沿用原生控件的中心旋转，缺少可用实体时仍可按原样绘制。"""
    node = None
    direction = 0

    def __init__(self, command):
        self.command = command
        x, y, w, h, angle = command[3]
        angle = math.radians(angle)
        c, s = math.cos(angle), math.sin(angle)
        self.matrix = Matrix(c, s, -s, c, x + w * .5, y + h * .5).translate(-w * .5, -h * .5)
        self.bounds = self.matrix.bounds(w, h)

    def uniforms(self, viewport, origin):
        w, h = self.command[3][2:4]
        tint, alpha = self.command[4][1:3]
        first, edge = _plane(self.matrix, w, h, viewport, origin)
        return first, edge + (-w, h), (0.,) * 4, (_rgb(tint), alpha, 0., 0.)

    def fallback(self, frame):
        frame.commands.append(self.command)


class Picture(Rectangle):
    """已编译图片以独立实体标识绑定原贴图，裁剪区域沿用原生图片的像素 UV。"""

    def bind(self, identifier, size):
        self.identifier = identifier
        self.size = size

    def uniforms(self, viewport, origin):
        first, second, third, fourth = Rectangle.uniforms(self, viewport, origin)
        data = self.command[4]
        w, h = self.size
        uv = data[3] if len(data) > 3 else None
        (u, v), (cw, ch) = uv or ((0., 0.), (w, h))
        gray = len(data) > 4 and data[4]
        return first, second, (float(u) / w, float(v) / h), (
            fourth[0], fourth[1], (-1. if gray else 1.) * cw / w, float(ch) / h)


def _textures(assets):
    textures = {}
    for item in (assets or {}).values():
        if isinstance(item, dict) and item.get('refraction') and item.get('pixels'):
            for path, names in item['refraction'].items():
                textures[path] = names, item['pixels']
    return textures


def apply(frame, white, root):
    """只改最终命令表，缓存的静态子树可在下一帧重新与移动的玻璃求交。"""
    clips = {}
    commands = []
    textures = _textures(root.options.get('assets') if root else None)
    compiling = frame.variants is not None
    moving = compiling and any(lens.moving for _, lens in frame.lenses)
    slots = _SLOT_COUNT if compiling else capacity(root._renderer if root else None)
    spare = slots - sum(1 for item in frame.commands if item[1] in ('run', 'surface'))
    for index, command in enumerate(frame.commands):
        key, kind, parent, geometry, data = command
        if kind == 'clip':
            clips[key] = geometry[:4]
        if index >= frame.lenses[-1][0] or kind not in ('run', 'surface', 'image'):
            commands.append(command)
            continue
        bounds = geometry[:4]
        picture = False
        if kind == 'image':
            picture = data[0] != white
            if not data[2] or (not picture and spare <= 0):
                commands.append(command)
                continue
            if picture:
                path = data[0]
                position = frame.lensImages.get(path, 0)
                frame.lensImages[path] = position + 1
                names, size = textures.get(path, ((), (0, 0)))
                if position >= len(names) or min(size) <= 0:
                    commands.append(command)
                    continue
            if geometry[4]:
                bounds = Rectangle(command).bounds
        elif data.node.matrix.projected:
            commands.append(command)
            continue
        lens = None
        for stop, candidate in reversed(frame.lenses):
            if stop <= index:
                break
            if candidate.affects(bounds, clips.get(parent)):
                lens = candidate
                break
        if not lens:
            if moving and (kind == 'image' or kind == 'run' and len(data.codes) > 4):
                frame.reserves.append((parent, 'run'))
            commands.append(command)
            continue
        if kind == 'image':
            x, y, w, h = bounds
            a, b, cw, ch = lens.bounds
            p = lens.pad + 1.
            if not picture and not geometry[4] and x < a - p and y < b - p and x + w > a + cw + p and y + h > b + ch + p:
                if moving:
                    frame.reserves.append((parent, 'run'))
                commands.append(command)
                continue
            if picture:
                data = Picture(command)
                data.bind(names[position], size)
            else:
                data = Rectangle(command)
                spare -= 1
            if compiling:
                frame.reserves.append((parent, 'image'))
            kind = 'surface'
            key = (key[0], kind, -1 - key[2])
            if command[0] in frame.overlays:
                frame.overlays.add(key)
        split = kind == 'run' and len(data.codes) > 4
        if split and spare <= 0:
            commands.append(command)
            continue
        commands.append((key, kind, parent, geometry, Refracted(data, lens)))
        if split:
            spare -= 1
            extra = (key[0], kind, -1 - key[2])
            commands.append((extra, kind, parent, geometry, Refracted(data, lens, 4)))
    frame.commands = commands
