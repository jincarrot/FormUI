# -*- coding: utf-8 -*-
from __future__ import division
from collections import deque
from copy import deepcopy
from ..utils.environment import *

ObId = 0 if isServer() else -1


def _derive(operation, *operands):
    values = []
    sources = {}
    for index, operand in enumerate(operands):
        if isinstance(operand, Observable):
            values.append(operand.getValue())
            key = id(operand)
            if key not in sources:
                sources[key] = (operand, [])
            sources[key][1].append(index)
        else:
            values.append(operand)
    system = getServerSystem() if isServer() else getClientSystem()
    result = system.observableManager.create(operation(*values))

    def subscribeSource(source, indices):
        def onChange(newValue):
            # 回调期间源对象仍保留旧值，计算时使用回调传入的新值。
            for index in indices:
                values[index] = newValue
            result.setValue(operation(*values))
        source.subscribe(onChange)

    for source, indices in sources.values():
        subscribeSource(source, indices)
    return result


class Observable(object):
    """
    可观测变量。运算返回已注册的Observable，并随参与运算的变量更新。
    bool转换读取当前值；获取运算结果的原始值请使用getValue()。
    """
    
    def __init__(self, value, _prepare=None):
        global ObId
        self.__callbacks = []
        self.__pendingValues = deque()
        self.__updating = False
        self.__prepare = _prepare
        self.__id = ObId
        if isServer():
            ObId += 1
        else:
            ObId -= 1
        self.__v1 = value
        self.identifier = ""
        """变量标识符，可以用于区分变量。"""

    def getData(self):
        return self.__v1

    def setData(self, v):
        self.setValue(v)

    @property
    def _id(self):
        return self.__id
    
    def getValue(self):
        return self.__v1
    
    def setValue(self, v):
        self.__enqueue('value', v)

    def update(self, updater):
        """用当前值的独立副本计算新值；重入时按队列顺序执行。"""
        if not callable(updater):
            raise TypeError('updater must be callable')
        self.__enqueue('update', updater)

    def __enqueue(self, kind, value):
        self.__pendingValues.append((kind, value))
        if self.__updating:
            return
        self.__updating = True
        try:
            while self.__pendingValues:
                kind, pending = self.__pendingValues.popleft()
                new = pending(deepcopy(self.__v1)) if kind == 'update' else pending
                if self.__prepare is not None:
                    # 在通知订阅者前，让控件适配层转换并应用新值。
                    new = self.__prepare(new, self.__v1)
                if self.__v1 != new:
                    try:
                        for callback in tuple(self.__callbacks):
                            callback(new)
                    finally:
                        self.__v1 = new
                        if isServer():
                            getServerSystem().observableManager.update(self._id, new)
                        else:
                            getClientSystem().observableManager.update(self._id, new)
        finally:
            self.__updating = False
            self.__pendingValues.clear()

    def _onUpdate(self, v):
        self.setValue(v)

    def subscribe(self, callback):
        """
        当变量更新时触发。

        触发回调时，变量还未应用更新，可以通过getValue获取更新前的旧值。
        回调内再次调用setValue时，会在本次更新完成后依次处理。
        """
        if not callable(callback):
            raise TypeError('subscriber must be callable')
        self.__callbacks.append(callback)

    def watch(self, callback, immediate=True):
        """订阅并返回幂等的取消函数；默认立即接收当前值。"""
        if not callable(callback):
            raise TypeError('watch callback must be callable')
        def listener(value):
            callback(value)
        self.subscribe(listener)
        def stop():
            self.unsubscribe(listener)
        if immediate:
            try:
                callback(self.getValue())
            except:
                stop()
                raise
        return stop

    def map(self, transform):
        """创建随本变量变化的派生值；转换器不应产生副作用。"""
        if not callable(transform):
            raise TypeError('transform must be callable')
        return self.__derive(lambda value: transform(deepcopy(value)))

    def unsubscribe(self, callback):
        """
        取消触发函数。
        """
        if callback in self.__callbacks:
            self.__callbacks.remove(callback)

    def __bool__(self):
        return bool(self.getValue())

    __nonzero__ = __bool__

    def __derive(self, operation, *operands):
        return _derive(operation, self, *operands)

    def __lt__(self, value):
        return self.__derive(lambda left, right: left < right, value)

    def __le__(self, value):
        return self.__derive(lambda left, right: left <= right, value)

    def __gt__(self, value):
        return self.__derive(lambda left, right: left > right, value)

    def __ge__(self, value):
        return self.__derive(lambda left, right: left >= right, value)

    def __eq__(self, value):
        return self.__derive(lambda left, right: left == right, value)

    def __ne__(self, value):
        return self.__derive(lambda left, right: left != right, value)

    # ---------- 算术运算符 ----------
    def __add__(self, value):
        return self.__derive(lambda left, right: left + right, value)

    def __radd__(self, value):
        return self.__derive(lambda left, right: right + left, value)

    def __sub__(self, value):
        return self.__derive(lambda left, right: left - right, value)

    def __rsub__(self, value):
        return self.__derive(lambda left, right: right - left, value)

    def __mul__(self, value):
        return self.__derive(lambda left, right: left * right, value)

    def __rmul__(self, value):
        return self.__derive(lambda left, right: right * left, value)

    def __truediv__(self, value):
        return self.__derive(lambda left, right: left / right, value)

    def __rtruediv__(self, value):
        return self.__derive(lambda left, right: right / left, value)

    __div__ = __truediv__
    __rdiv__ = __rtruediv__

    def __floordiv__(self, value):
        return self.__derive(lambda left, right: left // right, value)

    def __rfloordiv__(self, value):
        return self.__derive(lambda left, right: right // left, value)

    def __mod__(self, value):
        return self.__derive(lambda left, right: left % right, value)

    def __rmod__(self, value):
        return self.__derive(lambda left, right: right % left, value)

    def __pow__(self, value, mod=None):
        if mod is None:
            return self.__derive(pow, value)
        return self.__derive(pow, value, mod)

    def __rpow__(self, value, mod=None):
        if mod is None:
            return self.__derive(lambda left, right: pow(right, left), value)
        return self.__derive(lambda left, right, modulus: pow(right, left, modulus), value, mod)

    # ---------- 位运算符 ----------
    def __and__(self, value):
        return self.__derive(lambda left, right: left & right, value)

    def __rand__(self, value):
        return self.__derive(lambda left, right: right & left, value)

    def __or__(self, value):
        return self.__derive(lambda left, right: left | right, value)

    def __ror__(self, value):
        return self.__derive(lambda left, right: right | left, value)

    def __xor__(self, value):
        return self.__derive(lambda left, right: left ^ right, value)

    def __rxor__(self, value):
        return self.__derive(lambda left, right: right ^ left, value)

    def __lshift__(self, value):
        return self.__derive(lambda left, right: left << right, value)

    def __rlshift__(self, value):
        return self.__derive(lambda left, right: right << left, value)

    def __rshift__(self, value):
        return self.__derive(lambda left, right: left >> right, value)

    def __rrshift__(self, value):
        return self.__derive(lambda left, right: right >> left, value)
