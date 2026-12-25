# -*- coding: utf-8 -*-
"""CSS 混合函数。输入为未预乘的 sRGB，返回前景色，透明度由原生控件合成。"""
import math

from ._values import clamp


def _channel(mode, b, s):
    if mode == 'multiply':
        return b * s
    if mode == 'screen':
        return b + s - b * s
    if mode in ('overlay', 'hard-light'):
        return 2 * b * s if (b if mode == 'overlay' else s) <= .5 else 1 - 2 * (1 - b) * (1 - s)
    if mode == 'soft-light':
        if s <= .5:
            return b - (1 - 2 * s) * b * (1 - b)
        d = ((16 * b - 12) * b + 4) * b if b <= .25 else math.sqrt(b)
        return b + (2 * s - 1) * (d - b)
    if mode == 'darken':
        return min(b, s)
    if mode == 'lighten':
        return max(b, s)
    if mode == 'color-dodge':
        return 0. if not b else 1. if s >= 1 else min(1., b / (1 - s))
    if mode == 'color-burn':
        return 1. if b >= 1 else 0. if not s else 1 - min(1., (1 - b) / s)
    if mode == 'difference':
        return abs(b - s)
    if mode == 'exclusion':
        return b + s - 2 * b * s
    if mode == 'plus-lighter':
        return min(1., b + s)
    return s


def _lum(rgb):
    return .3 * rgb[0] + .59 * rgb[1] + .11 * rgb[2]


def _setLum(rgb, lum):
    delta = lum - _lum(rgb)
    result = [v + delta for v in rgb]
    low, high = min(result), max(result)
    if low < 0:
        result = [lum + (v - lum) * lum / (lum - low) for v in result]
    if high > 1:
        result = [lum + (v - lum) * (1 - lum) / (high - lum) for v in result]
    return result


def _setSat(rgb, other):
    low = min(rgb)
    scale = (max(other) - min(other)) / max(.000001, max(rgb) - low)
    return [(v - low) * scale for v in rgb]


def blend(mode, base, tint):
    if not base or not base[3] or not mode or mode == 'normal':
        return tint
    b, s = base[:3], tint[:3]
    if mode == 'hue':
        rgb = _setLum(_setSat(s, b), _lum(b))
    elif mode == 'saturation':
        rgb = _setLum(_setSat(b, s), _lum(b))
    elif mode == 'luminosity':
        rgb = _setLum(b, _lum(s))
    elif mode == 'color':
        rgb = _setLum(s, _lum(b))
    else:
        rgb = [_channel(mode, x, y) for x, y in zip(b, s)]
    return tuple(clamp(x + (y - x) * base[3]) for x, y in zip(s, rgb)) + (tint[3],)


def over(base, tint):
    weight = base[3] * (1 - tint[3])
    alpha = tint[3] + weight
    if not alpha:
        return tint
    return tuple((x * weight + y * tint[3]) / alpha for x, y in zip(base[:3], tint[:3])) + (alpha,)
