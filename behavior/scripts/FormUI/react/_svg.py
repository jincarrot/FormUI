# -*- coding: utf-8 -*-
"""将 SVG 滤镜的常用线性处理链展开成与 CSS 相同的绘制参数。只读 DOM 和已打包的资源。"""
import re

from ._element import textValue
from ._values import number, clamp, color


def _steps(node, ref):
    if ref.startswith('#'):
        element = node.root.getElementById(ref[1:]) if node.root else None
        if element and element.tag == 'filter':
            for child in element.children:
                yield child.tag, child.props
    elif '#' in ref:
        path, name = ref.rsplit('#', 1)
        asset = node.assets.get(path)
        if isinstance(asset, dict):
            for step in asset.get('filters', {}).get(name, ()):
                yield step


def _first(value, default=0.):
    return number(re.split(r'[,\s]+', textValue(value).strip())[0], default)


def primitives(node, ref):
    frequency = {}
    last = None
    for tag, props in _steps(node, ref):
        p = dict((k.lower(), v) for k, v in props.items())
        if tag == 'fegaussianblur':
            sigma = _first(p.get('stddeviation', 0))
            if sigma > 0:
                yield 'blur', sigma
        elif tag == 'fecolormatrix':
            kind = p.get('type', 'matrix').lower()
            raw = textValue(p.get('values', '')).strip()
            if kind == 'saturate':
                yield 'saturate', max(0., number(raw, 1.))
            elif kind == 'huerotate':
                yield 'hue-rotate', number(raw) % 360.
            elif kind == 'matrix':
                matrix = tuple(number(token, None) for token in re.split(r'[\s,]+', raw))
                if len(matrix) == 20 and None not in matrix:
                    yield 'matrix', matrix
            elif kind == 'luminancetoalpha':
                yield 'matrix', (0.,) * 15 + (.2125, .7154, .0721, 0., 0.)
        elif tag == 'fedropshadow':
            tint = color(p.get('flood-color', p.get('floodcolor', 'black')))
            opacity = node.units.length(p.get('flood-opacity', p.get('floodopacity', 1.)), 1., 1.)
            yield 'drop-shadow', (number(p.get('dx'), 2.), number(p.get('dy'), 2.),
                                  max(0., _first(p.get('stddeviation', 2))), tint[:3] + (tint[3] * clamp(opacity),))
        elif tag == 'feturbulence':
            last = max(0., _first(p.get('basefrequency', 0)))
            if 'result' in p:
                frequency[p['result']] = last
        elif tag == 'fedisplacementmap':
            scale = number(p.get('scale'))
            freq = frequency.get(p['in2']) if 'in2' in p else last
            if scale and freq:
                yield 'displace', (scale / 64., 1. / freq, 0.)
        elif tag == 'fespecularlighting':
            yield 'light', clamp(number(p.get('specularconstant'), 1.))
