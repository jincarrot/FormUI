# -*- coding: utf-8 -*-
"""CSS 数值、单位、颜色和简写中的分隔符。"""
import math
import re

from ..core.utils.ui import STRING_TYPES


_SPLITS = {}
_LENGTHS = {}
_CALCS = {}


def splitValues(value, delimiter=None):
    # 动画和伪元素会反复解析相同的渐变与简写。调用方可以修改返回列表。
    if len(value) > 2048:
        return _splitValues(value, delimiter)
    key = value, delimiter
    cached = _SPLITS.get(key)
    if cached is not None:
        return list(cached)
    parts = _splitValues(value, delimiter)
    if len(_SPLITS) >= 1024:
        _SPLITS.clear()
    _SPLITS[key] = tuple(parts)
    return parts


def _splitValues(value, delimiter):
    """只在括号和引号外分隔，例如 rgba() 中的逗号属于颜色本身。"""
    parts = []
    start = depth = 0
    quote = None
    for index, char in enumerate(value):
        if quote:
            if char == quote and value[index - 1] != '\\':
                quote = None
        elif char in ('"', "'"):
            quote = char
        elif char in '([':
            depth += 1
        elif char in ')]':
            depth -= 1
        elif not depth and (char == delimiter if delimiter else char.isspace()):
            part = value[start:index].strip()
            if part:
                parts.append(part)
            start = index + 1
    part = value[start:].strip()
    if part:
        parts.append(part)
    return parts


def sides(values):
    if len(values) == 1:
        return values * 4
    if len(values) == 2:
        return values * 2
    if len(values) == 3:
        return values + values[1:2]
    return values[:4]


def clamp(value, low=0.0, high=1.0):
    return min(high, max(low, value))


_NUMBER = re.compile(r'^([+-]?(?:\d+(?:\.\d*)?|\.\d+))([a-z%]*)$')
_EXPRESSION = re.compile(r'\s*((?:\d*\.?\d+)(?:[a-z%]+)?|[a-z]+|[(),+*/-])')


def number(value, default=0.0):
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, STRING_TYPES):
        match = _NUMBER.match(value)
        if match and not match.group(2):
            return float(value)
    return default


class Units(object):

    def __init__(self, viewport, font=16.0, rootFont=16.0):
        self.width, self.height = viewport
        self.font = font
        self.rootFont = rootFont

    def length(self, value, base=0.0, default=0.0):
        if value is None:
            return default
        if not isinstance(value, STRING_TYPES):
            return number(value, default)
        parsed = _LENGTHS.get(value)
        if parsed is None:
            raw = value.strip().lower()
            match = _NUMBER.match(raw)
            if match:
                parsed = float(match.group(1)), match.group(2)
            elif raw.startswith(('calc(', 'min(', 'max(', 'clamp(')):
                # 同一个表达式会在测量、布局及最后绘制时重复使用。
                key = raw, (base if '%' in raw else 0.), self.font, self.rootFont, self.width, self.height
                result = _CALCS.get(key)
                if result is not None:
                    return result
                try:
                    result = self._calculate(raw, base)
                except (ValueError, ZeroDivisionError, IndexError, RuntimeError, OverflowError):
                    return default
                if len(_CALCS) >= 1024:
                    _CALCS.clear()
                if len(raw) <= 512:
                    _CALCS[key] = result
                return result
            else:
                return default
            if len(_LENGTHS) >= 1024:
                _LENGTHS.clear()
            if len(value) <= 128:
                _LENGTHS[value] = parsed
        amount, unit = parsed
        if unit in ('', 'px'):
            return amount
        if unit == '%':
            return amount * (base * .01)
        if unit == 'em':
            return amount * self.font
        if unit == 'rem':
            return amount * self.rootFont
        if unit == 'pt':
            return amount * (96. / 72.)
        if unit in ('vw', 'vh', 'vmin', 'vmax'):
            side = (self.width if unit == 'vw' else self.height if unit == 'vh' else
                    min(self.width, self.height) if unit == 'vmin' else max(self.width, self.height))
            return amount * (side * .01)
        return default

    def _calculate(self, value, base):
        tokens, pos = [], 0
        while pos < len(value):
            match = _EXPRESSION.match(value, pos)
            if not match:
                raise ValueError()
            tokens.append(match.group(1))
            pos = match.end()
        tokens.reverse()

        def read(priority=0):
            token = tokens.pop()
            if token in ('+', '-'):
                result = read(3) * (-1 if token == '-' else 1)
            elif token in ('calc', 'min', 'max', 'clamp', '('):
                if token != '(' and tokens.pop() != '(':
                    raise ValueError()
                args = [read()]
                while tokens[-1] == ',':
                    tokens.pop()
                    args.append(read())
                if tokens.pop() != ')':
                    raise ValueError()
                if token == 'min':
                    result = min(args)
                elif token == 'max':
                    result = max(args)
                elif token == 'clamp' and len(args) == 3:
                    result = max(args[0], min(args[1], args[2]))
                elif token in ('calc', '(') and len(args) == 1:
                    result = args[0]
                else:
                    raise ValueError()
            else:
                result = self.length(token, base, None)
                if result is None:
                    raise ValueError()
            while tokens:
                level = 2 if tokens[-1] in ('*', '/') else (1 if tokens[-1] in ('+', '-') else 0)
                if level <= priority:
                    break
                op = tokens.pop()
                right = read(level)
                if op == '+':
                    result += right
                elif op == '-':
                    result -= right
                elif op == '*':
                    result *= right
                else:
                    result /= right
            return result
        result = read()
        if tokens:
            raise ValueError()
        return result


def angle(value):
    match = _NUMBER.match(value)
    if not match:
        return 0.0
    amount, unit = match.groups()
    return float(amount) * {'turn': 360.0, 'rad': 180.0 / math.pi, 'grad': .9}.get(unit, 1.0)


_COLORS = {
    'canvastext': '000', 'canvas': 'fff', 'highlight': '1967d2', 'highlighttext': 'fff',
    'transparent': '00000000', 'black': '000', 'white': 'fff', 'red': 'f00', 'green': '008000',
    'blue': '00f', 'yellow': 'ff0', 'cyan': '0ff', 'aqua': '0ff', 'teal': '008080',
    'magenta': 'f0f', 'fuchsia': 'f0f', 'purple': '800080', 'navy': '000080', 'gray': '808080',
    'grey': '808080', 'lightgray': 'd3d3d3', 'darkgray': 'a9a9a9', 'silver': 'c0c0c0',
    'maroon': '800000', 'orange': 'ffa500', 'olive': '808000', 'lime': '0f0', 'pink': 'ffc0cb',
    'gold': 'ffd700', 'coral': 'ff7f50', 'brown': 'a52a2a', 'tomato': 'ff6347', 'violet': 'ee82ee',
    'rebeccapurple': '663399', 'whitesmoke': 'f5f5f5', 'dodgerblue': '1e90ff'
}


def _channel(value, scale=1.0):
    return clamp(number(value[:-1]) / 100.0 if value.endswith('%') else number(value) / scale)


_TINTS = {}


def color(value, default=(0.0, 0.0, 0.0, 0.0)):
    if not isinstance(value, STRING_TYPES) or len(value) > 512:
        return _color(value, default)
    if value in _TINTS:
        return _TINTS[value]
    tint = _color(value, None)
    if tint is None:
        return default
    if len(_TINTS) >= 512:
        _TINTS.clear()
    _TINTS[value] = tint
    return tint


def _color(value, default):
    """接受 CSS 颜色和 FormUI 常用的 0 到 1 的 RGB、RGBA 元组。"""
    if isinstance(value, (tuple, list)) and len(value) in (3, 4):
        return tuple(clamp(float(item)) for item in value) + (1.0,) * (4 - len(value))
    if not isinstance(value, STRING_TYPES):
        return default
    value = value.strip().lower()
    if value.startswith('color-mix(') and value.endswith(')'):
        args = splitValues(value[10:-1], ',')
        if len(args) != 3 or args[0].strip() != 'in srgb':
            return default
        colors, weights = [], []
        for arg in args[1:]:
            parts = splitValues(arg)
            weight = None
            for index in (-1, 0):
                if len(parts) > 1 and parts[index].endswith('%'):
                    weight = number(parts.pop(index)[:-1]) * .01
                    break
            tint = color(' '.join(parts), None)
            if tint is None:
                return default
            colors.append(tint)
            weights.append(weight)
        a, b = weights
        if a is None:
            a = .5 if b is None else 1. - b
        if b is None:
            b = 1. - a
        total = a + b
        if total <= 0 or min(a, b) < 0:
            return default
        x, y = colors
        a, b = a * x[3], b * y[3]
        if not a + b:
            return (0., 0., 0., 0.)
        return tuple((x[i] * a + y[i] * b) / (a + b) for i in range(3)) + ((a + b) / max(1., total),)
    if value.startswith('#') or value in _COLORS:
        digits = _COLORS.get(value, value[1:])
        if len(digits) in (3, 4):
            digits = ''.join(char * 2 for char in digits)
        if len(digits) in (6, 8) and re.match('^[0-9a-f]+$', digits):
            return tuple(int((digits + 'ff')[index:index + 2], 16) / 255.0 for index in range(0, 8, 2))
    if value.startswith(('rgb(', 'rgba(', 'hsl(', 'hsla(')) and value.endswith(')'):
        parts = re.split(r'[\s,/]+', value[value.index('(') + 1:-1].strip())
        if len(parts) in (3, 4):
            alpha = _channel(parts[3]) if len(parts) == 4 else 1.0
            if value.startswith('rgb'):
                return tuple(_channel(part, 255.0) for part in parts[:3]) + (alpha,)
            hue, saturation, light = angle(parts[0]) / 30.0, _channel(parts[1]), _channel(parts[2])
            chroma = saturation * min(light, 1.0 - light)
            def component(index):
                k = (index + hue) % 12
                return light - chroma * clamp(min(k - 3, 9 - k), -1.0, 1.0)
            return component(0), component(8), component(4), alpha
    return default
