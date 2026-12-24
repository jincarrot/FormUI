# -*- coding: utf-8 -*-
"""接收普通数值或 Observable 的数学函数。函数结果会随输入更新。"""
from __future__ import absolute_import

import math as _math
from functools import wraps as _wraps

try:
    import __builtin__ as _builtins
except ImportError:
    import builtins as _builtins

from .core.general.observable import Observable as _Observable, _derive


def _lift(operation):
    @_wraps(operation, assigned=('__name__', '__doc__'))
    def calculate(*operands):
        return _derive(operation, *operands)
    return calculate


_STANDARD_FUNCTIONS = (
    'ceil', 'copysign', 'fabs', 'factorial', 'floor', 'fmod', 'frexp', 'isinf',
    'isnan', 'ldexp', 'modf', 'trunc', 'exp', 'expm1', 'log', 'log10', 'log1p',
    'pow', 'sqrt', 'acos', 'asin', 'atan', 'atan2', 'cos', 'hypot', 'sin', 'tan',
    'degrees', 'radians', 'acosh', 'asinh', 'atanh', 'cosh', 'sinh', 'tanh',
    'erf', 'erfc', 'gamma', 'lgamma',
)
__all__ = list(_STANDARD_FUNCTIONS) + [
    'e', 'pi', 'tau', 'abs', 'round', 'log2', 'isfinite', 'sum', 'fsum', 'min',
    'max', 'clamp', 'lerp',
]

for _name in _STANDARD_FUNCTIONS:
    globals()[_name] = _lift(getattr(_math, _name))
del _name

e = _math.e
pi = _math.pi
tau = 2.0 * pi
abs = _lift(_builtins.abs)
round = _lift(_builtins.round)


def _log2(value):
    return _math.log(value, 2.0)


def _isfinite(value):
    return not (_math.isinf(value) or _math.isnan(value))


log2 = _lift(getattr(_math, 'log2', _log2))
isfinite = _lift(getattr(_math, 'isfinite', _isfinite))


def _aggregate(operation, items, *operands):
    if isinstance(items, _Observable):
        return _derive(operation, items, *operands)

    items = tuple(items)
    itemCount = len(items)

    def calculate(*values):
        return operation(values[:itemCount], *values[itemCount:])

    return _derive(calculate, *(items + operands))


def sum(items, start=0):
    """求和。序列中的元素和起始值均可绑定 Observable。"""
    return _aggregate(_builtins.sum, items, start)


def fsum(items):
    """按标准库的浮点求和算法计算序列的和。"""
    return _aggregate(_math.fsum, items)


def min(*values):
    """求一个序列或多个数值参数中的最小值。"""
    if len(values) == 1:
        return _aggregate(_builtins.min, values[0])
    return _derive(_builtins.min, *values)


def max(*values):
    """求一个序列或多个数值参数中的最大值。"""
    if len(values) == 1:
        return _aggregate(_builtins.max, values[0])
    return _derive(_builtins.max, *values)


def clamp(value, minimum, maximum):
    """将数值限制在给定的闭区间内。"""
    def calculate(current, lower, upper):
        if lower > upper:
            raise ValueError("clamp 的下界不能大于上界。")
        return _builtins.min(_builtins.max(current, lower), upper)

    return _derive(calculate, value, minimum, maximum)


def lerp(start, end, t):
    """按比例 t 计算线性插值，t 为 0 和 1 时对应起点和终点。"""
    def calculate(left, right, fraction):
        return left * (1 - fraction) + right * fraction

    return _derive(calculate, start, end, t)
