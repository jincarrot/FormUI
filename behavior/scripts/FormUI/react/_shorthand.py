# -*- coding: utf-8 -*-
"""按层展开背景和遮罩。逻辑方向以当前元素的书写模式为准。"""
import re

from ..core.utils.ui import STRING_TYPES
from ._values import color, splitValues


def layers(name, value):
    if not isinstance(value, STRING_TYPES):
        yield name + '-image', 'none'
        yield 'background-color', value
        return
    output = {}
    fill = 'transparent'
    for layer in splitValues(value, ','):
        image = 'none'
        position, size, repeat, boxes = [], [], [], []
        for index, group in enumerate(splitValues(layer, '/')):
            for part in splitValues(group):
                if part.startswith(('url(', 'linear-gradient(', 'radial-gradient(', 'repeating-linear-gradient(',
                                    'repeating-radial-gradient(', 'conic-gradient(', 'repeating-conic-gradient(')) or part == 'none':
                    image = part
                elif part in ('repeat', 'no-repeat', 'space', 'round', 'repeat-x', 'repeat-y'):
                    repeat.append(part)
                elif part in ('border-box', 'padding-box', 'content-box', 'text', 'no-clip'):
                    boxes.append(part)
                elif part in ('scroll', 'local', 'fixed', 'alpha', 'luminance', 'match-source'):
                    continue
                elif part.lower() == 'currentcolor' or color(part, None) is not None:
                    fill = part
                else:
                    (size if index else position).append(part)
        origin = boxes[0] if boxes else ('padding-box' if name == 'background' else 'border-box')
        for prop, item in (('image', image), ('position', ' '.join(position) or '0% 0%'),
                           ('size', ' '.join(size) or 'auto'), ('repeat', ' '.join(repeat) or 'repeat'),
                           ('origin', origin), ('clip', boxes[-1] if boxes else 'border-box')):
            output.setdefault(name + '-' + prop, []).append(item)
    for key, values in output.items():
        yield key, ', '.join(values)
    if name == 'background':
        yield 'background-color', fill


def logical(key, value, vertical, rtl, rl):
    inline = ('top', 'bottom') if vertical else ('left', 'right')
    block = (('right', 'left') if rl else ('left', 'right')) if vertical else ('top', 'bottom')
    if rtl:
        inline = inline[::-1]
    for axis, pair in (('inline', inline), ('block', block)):
        if key.endswith(axis + '-size'):
            dimension = 'width' if (axis == 'inline') != vertical else 'height'
            return [(key.replace(axis + '-size', dimension), value)]
        for prop in ('margin', 'padding', 'inset', 'border'):
            prefix = prop + '-' + axis
            if not key.startswith(prefix):
                continue
            prop = '' if prop == 'inset' else prop + '-'
            suffix = key[len(prefix):]
            for index, edge in enumerate(('-start', '-end')):
                if suffix.startswith(edge):
                    return [(prop + pair[index] + suffix[len(edge):], value)]
            parts = splitValues(value) if isinstance(value, STRING_TYPES) and (prop != 'border-' or suffix) else [value]
            return [(prop + side + suffix, part) for side, part in zip(pair, [parts[0], parts[-1]])] if parts else []
    return [(key, value)]
