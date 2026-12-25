# -*- coding: utf-8 -*-
"""元素和场景共用的 CSS 滤镜。每一步在 sRGB 下运算，按书写顺序裁切通道。"""
import math

from ._blend import blend
from ._matrix import functions
from ._values import angle, clamp, color, splitValues


# 顺序与 fui_react_blur.fragment 的编号对应。
CHANNELS = ('brightness', 'contrast', 'saturate', 'grayscale', 'invert', 'sepia', 'hue-rotate', 'opacity')
_SEPIA = ((.393, .769, .189), (.349, .686, .168), (.272, .534, .131))
_CACHE = {}


def shadow(node, args):
    sizes = []
    tint = color(node.style.get('color', 'black'))
    for token in splitValues(args):
        size = node.units.length(token, 0, None)
        if size is None:
            tint = color(token, tint)
        else:
            sizes.append(size)
    if 2 <= len(sizes) <= 3:
        return sizes[0], sizes[1], max(0., sizes[2]) if len(sizes) == 3 else 0., tint


def _parse(node, value):
    for name, arg in functions(value):
        arg = arg.strip()
        if name == 'url':
            from ._svg import primitives
            for item in primitives(node, arg.strip(' "\'')):
                yield item
        elif name == 'blur':
            size = node.units.length(arg)
            if size > 0:
                yield name, size
        elif name == 'drop-shadow':
            data = shadow(node, arg)
            if data:
                yield name, data
        elif name == 'hue-rotate':
            yield name, angle(arg) % 360.
        elif name in CHANNELS:
            amount = max(0., node.units.length(arg, 1., 1.))
            yield name, amount if name in ('brightness', 'contrast', 'saturate') else clamp(amount)


def operations(node, value):
    if not value or value == 'none':
        return ()
    if 'url(' in value or 'drop-shadow(' in value:
        return tuple(_parse(node, value))
    u = node.units
    key = value, u.font, u.rootFont, u.width, u.height
    if key not in _CACHE:
        if len(_CACHE) >= 384:
            _CACHE.clear()
        _CACHE[key] = tuple(_parse(node, value))
    return _CACHE[key]


def adjust(tint, effects):
    for name, value in effects:
        a = tint[3]
        rgb = tint[:3]
        if name == 'brightness':
            rgb = [v * value for v in rgb]
        elif name == 'contrast':
            rgb = [.5 + (v - .5) * value for v in rgb]
        elif name == 'opacity':
            a *= value
        elif name == 'invert':
            rgb = [v + (1 - v * 2) * value for v in rgb]
        elif name == 'sepia':
            rgb = [v + (sum(c * k for c, k in zip(rgb, row)) - v) * value for v, row in zip(rgb, _SEPIA)]
        elif name in ('grayscale', 'saturate'):
            r, g, b = rgb
            luma = .2126 * r + .7152 * g + .0722 * b
            amount = 1. - value if name == 'grayscale' else value
            rgb = [luma + (v - luma) * amount for v in rgb]
        elif name == 'hue-rotate':
            r, g, b = rgb
            luma = .213 * r + .715 * g + .072 * b
            u = math.cos(math.radians(value))
            v = math.sin(math.radians(value))
            shift = (b - luma, .143 * r + .140 * g - .283 * b, luma - r)
            rgb = [luma + (c - luma) * u + s * v for c, s in zip(rgb, shift)]
        elif name == 'matrix':
            source = tint + (1.,)
            out = [sum(k * c for k, c in zip(value[i:i + 5], source)) for i in range(0, 20, 5)]
            rgb, a = out[:3], out[3]
        elif name == 'blend':
            tint = blend(value[0], value[1], tint)
            continue
        else:
            continue
        tint = tuple(clamp(c) for c in rgb) + (clamp(a),)
    return tint


def filters(node, base=None):
    """后代先计算自身滤镜，再应用父级。父级透明度由绘制参数传递一次。"""
    parent = node.parent if not node.topLayer else None
    outer = getattr(parent, 'filterColor', ())
    effects = operations(node, node.style.get('filter'))
    mode = node.style.get('mix-blend-mode', 'normal')
    node.filterBlur = getattr(parent, 'filterBlur', 0.)
    node.filterShadows = getattr(parent, 'filterShadows', ())
    if not effects and mode == 'normal':
        node.filterColor = outer
        return 1.
    alpha = 1.
    colors = []
    shades = []
    for i, (name, value) in enumerate(effects):
        if name == 'opacity':
            alpha *= value
        elif name == 'blur':
            node.filterBlur = math.hypot(node.filterBlur, value)
        elif name == 'drop-shadow':
            dx, dy, blur, tint = value
            tail = tuple(op for op in effects[i + 1:] if op[0] != 'opacity')
            shades.append((dx, dy, blur, adjust(tint, tail + outer)))
        elif name in CHANNELS or name == 'matrix':
            colors.append((name, value))
    if base and mode != 'normal':
        colors.append(('blend', (mode, base)))
    node.filterShadows += tuple(reversed(shades))
    node.filterColor = tuple(colors) + outer
    return alpha


def filtered(node, tint):
    effects = getattr(node, 'filterColor', ())
    return adjust(tint, effects) if effects else tint


def _key(value):
    if isinstance(value, (tuple, list)):
        return '(' + ','.join(_key(item) for item in value) + ')'
    if isinstance(value, (float, int)):
        return '%.7g' % value
    return value


def picture(node, src, path, tint, variants):
    """本地彩色图片可在构建时逐像素调整。已有纹理走原生置灰、乘色和透明度。"""
    effects = getattr(node, 'filterColor', ())
    shadows = getattr(node, 'filterShadows', ())
    if not effects and not shadows:
        return path, tint, False, path
    item = node.assets.get(src)
    mapped = item.get('variants', {}) if isinstance(item, dict) else {}
    silhouette = mapped.get('alpha', path)
    if shadows and 'alpha' not in mapped and variants is not None:
        variants.append((src, 'alpha', (), (1.,) * 4))
    if effects and (mapped or variants is not None):
        key = _key((effects, tint[:3]))
        if key in mapped:
            return mapped[key], (1., 1., 1., tint[3]), False, silhouette
        if variants is not None:
            variants.append((src, key, effects, tint))
    gray = any((op == 'grayscale' and value >= 1.) or (op == 'saturate' and not value)
               for op, value in effects)
    # 乘色只能近似改变明暗，反色白色调制值会把有色图的所有像素清零。
    return path, adjust(tint, [op for op in effects if op[0] != 'invert']), gray, silhouette
