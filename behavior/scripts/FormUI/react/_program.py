# -*- coding: utf-8 -*-
"""读取屏外标签中的 JSX 组件描述，只解释转换器约定的指令。"""
import json
import math

from ..core.utils.ui import STRING_TYPES
from ._component import useState
from ._element import createElement, Fragment, textValue


try:
    _NUMBERS = (int, long, float)
except NameError:
    _NUMBERS = (int, float)

_SIZE = 262144
_FORBIDDEN = ('__proto__', 'constructor', 'prototype')
_LENGTHS = {'read': 2, 'at': 3, 'text': 2, 'list': 2, 'dict': 2, 'node': 4,
            'cond': 4, 'op': 4, 'unary': 3, 'map': 5, 'handler': 3}
_ACTIONS = {'set': 3, 'update': 4, 'close': 1, 'preventDefault': 1, 'stopPropagation': 1,
            'if': 4, 'call': 3, 'callArgs': 3}
_INITIALIZERS = {'let': 3, 'state': 4}


def _check(item, lengths):
    if (not isinstance(item, list) or not item or not isinstance(item[0], STRING_TYPES) or
            len(item) != lengths.get(item[0])):
        raise ValueError('无法识别的 React 界面指令。')
    return item[0]


def _number(value):
    if not isinstance(value, _NUMBERS) or abs(value) > 1.e100 or math.isnan(value):
        raise ValueError('React 界面中的数值无效或超出范围。')
    return value


def _text(value):
    if value is None:
        return u'null'
    if isinstance(value, bool):
        return u'true' if value else u'false'
    if isinstance(value, float) and value.is_integer():
        return textValue(int(value))
    if isinstance(value, STRING_TYPES + _NUMBERS):
        return textValue(value)
    raise ValueError('只能将字符串、数字及布尔值拼接到文本中。')


def _truth(value):
    return isinstance(value, (list, tuple, dict)) or bool(value)


def _field(value, key):
    if isinstance(value, dict) and isinstance(key, STRING_TYPES) and key not in _FORBIDDEN:
        return value.get(key)
    if isinstance(value, (list, tuple) + STRING_TYPES):
        if key == 'length':
            return len(value)
        if isinstance(key, _NUMBERS) and 0 <= key < len(value) and key == int(key):
            return value[int(key)]
    return None


def _binary(op, left, right):
    if op in ('===', '!==', '==', '!='):
        equal = left == right
        if op in ('===', '!==') and isinstance(left, bool) != isinstance(right, bool):
            equal = False
        return equal if op in ('===', '==') else not equal
    if op == '+' and (isinstance(left, STRING_TYPES) or isinstance(right, STRING_TYPES)):
        return _text(left) + _text(right)
    if op in ('<', '>', '<=', '>='):
        if not (isinstance(left, STRING_TYPES) and isinstance(right, STRING_TYPES)):
            left, right = _number(left), _number(right)
        if op == '<':
            return left < right
        if op == '>':
            return left > right
        if op == '<=':
            return left <= right
        return left >= right
    left, right = _number(left), _number(right)
    if op == '+':
        return _number(left + right)
    if op == '-':
        return _number(left - right)
    if op == '*':
        return _number(left * right)
    if op in ('/', '%') and not right:
        raise ValueError('React 界面中的除数不能为零。')
    if op == '/':
        return _number(float(left) / right)
    if op == '%':
        return math.fmod(left, right)
    raise ValueError('不支持的 React 运算符。')


def _eventData(event):
    def target(node):
        return {'id': node.id, 'value': node.value, 'checked': node.checked, 'name': node.props.get('name'),
                'type': node.props.get('type')}
    return {'target': target(event.target), 'currentTarget': target(event.currentTarget),
            'value': event.value, 'type': event.type, 'key': event.key, 'pointerId': event.pointerId,
            'eventPhase': event.eventPhase, 'newState': event.newState, 'oldState': event.oldState,
            'x': event.x, 'y': event.y, 'deltaX': event.deltaX, 'deltaY': event.deltaY,
            'localX': event.localX, 'localY': event.localY, 'clientX': event.clientX, 'clientY': event.clientY}


class _Handler(object):

    def __init__(self, scope, name, actions):
        self.scope = scope
        self.name = name
        self.actions = actions

    def __call__(self, event):
        self.scope.program.reset()
        self.run(event, _eventData(event))

    def run(self, event, value, rest=()):
        scope = self.scope.child()
        if isinstance(self.name, list):
            args = (value,) + tuple(rest)
            for name, index, field in self.name:
                scope.program.spend()
                arg = _field(args, index)
                scope.values[name] = arg if field is None else _field(arg, field)
        elif self.name:
            scope.values[self.name] = value
        scope.actions(self.actions, event)


class _Scope(object):

    def __init__(self, program):
        self.program = program
        self.values = {}
        self.setters = {}

    def child(self):
        scope = _Scope(self.program)
        scope.values = self.values.copy()
        scope.setters = self.setters
        return scope

    def read(self, item):
        self.program.spend()
        if item is None or isinstance(item, STRING_TYPES):
            return item
        if isinstance(item, _NUMBERS):
            return _number(item)
        kind = _check(item, _LENGTHS)
        if kind == 'read':
            return self.values[item[1]]
        if kind == 'at':
            return _field(self.read(item[1]), self.read(item[2]))
        if kind == 'list':
            return [self.read(value) for value in item[1]]
        if kind == 'dict':
            return dict((key, self.read(value)) for key, value in item[1].items())
        if kind == 'text':
            return self.program.text(u''.join(_text(self.read(part)) for part in item[1]))
        if kind == 'cond':
            return self.read(item[2] if _truth(self.read(item[1])) else item[3])
        if kind == 'unary':
            value = self.read(item[2])
            if item[1] == '!':
                return not _truth(value)
            if item[1] == '+':
                return _number(value)
            if item[1] == '-':
                return _binary('*', -1, value)
            raise ValueError('不支持的 React 一元运算符。')
        if kind == 'op':
            op, left = item[1], self.read(item[2])
            if op == '&&':
                return self.read(item[3]) if _truth(left) else left
            if op == '||':
                return left if _truth(left) else self.read(item[3])
            if op == '??':
                return left if left is not None else self.read(item[3])
            value = _binary(op, left, self.read(item[3]))
            return self.program.text(value) if isinstance(value, STRING_TYPES) else value
        if kind == 'map':
            values = self.read(item[1])
            if not isinstance(values, (list, tuple)) or len(values) > 2048:
                raise ValueError('map 需要不超过 2048 项的数组。')
            result = []
            for index, value in enumerate(values):
                scope = self.child()
                scope.values[item[2]] = value
                scope.values[item[3]] = index
                result.append(scope.read(item[4]))
            return result
        if kind == 'handler':
            return _Handler(self, item[1], item[2])
        if kind == 'node':
            tag = item[1]
            if not isinstance(tag, STRING_TYPES):
                raise ValueError('React 元素名称无效。')
            component = self.program.components.get(tag, tag) if tag else Fragment
            props = dict((key, self.read(value)) for key, value in item[2].items())
            children = [self.read(value) for value in item[3]]
            return createElement(component, props, *children)

    def actions(self, actions, event):
        for item in actions:
            if event.root.closed:
                return
            self.program.spend()
            kind = _check(item, _ACTIONS)
            if kind == 'close':
                event.root.close()
            elif kind == 'preventDefault':
                event.preventDefault()
            elif kind == 'stopPropagation':
                event.stopPropagation()
            elif kind == 'if':
                self.actions(item[2] if _truth(self.read(item[1])) else item[3], event)
            elif kind in ('call', 'callArgs'):
                handler = self.read(item[1])
                if not isinstance(handler, _Handler):
                    raise ValueError('只能调用导出组件中定义的事件。')
                if kind == 'call':
                    handler.run(event, self.read(item[2]))
                else:
                    args = [self.read(arg) for arg in item[2]]
                    handler.run(event, args[0] if args else None, args[1:])
            else:
                setter = self.setters[item[1]]
                if kind == 'update':
                    def update(previous):
                        scope = self.child()
                        scope.values[item[2]] = previous
                        return scope.read(item[3])
                    setter(update)
                else:
                    value = self.read(item[2])
                    if callable(value):
                        raise ValueError('状态值不能是事件函数。')
                    setter(value)

    def render(self, definition, props):
        if definition['param']:
            self.values[definition['param']] = props
        for name, (key, fallback) in definition['props'].items():
            self.values[name] = props[key] if key in props else self.read(fallback)
        for item in definition['init']:
            kind = _check(item, _INITIALIZERS)
            if kind == 'let':
                self.values[item[1]] = self.read(item[2])
            else:
                value, setter = useState(lambda: self.read(item[3]))
                self.values[item[1]] = value
                self.setters[item[2]] = setter
        return self.read(definition['body'])


class Program(object):
    """一个界面持有一组稳定的组件函数。状态交给原有 Hook 管理。"""

    def __init__(self, text):
        source = textValue(text or '')
        if not source.startswith('FUIR1|') or len(source) > _SIZE + 6:
            raise ValueError('React 界面数据缺失、过长或版本不匹配。')
        data = json.loads(source[6:])
        if not isinstance(data, dict) or data.get('version') != 1:
            raise ValueError('不支持的 React 界面版本。')
        self.css = data.get('css', '')
        definitions = data.get('components')
        if (not isinstance(self.css, STRING_TYPES) or not isinstance(definitions, dict) or
                not isinstance(data.get('entry'), STRING_TYPES) or data['entry'] not in definitions):
            raise ValueError('React 界面缺少样式或入口组件。')
        for definition in definitions.values():
            if (not isinstance(definition, dict) or not isinstance(definition.get('param'), STRING_TYPES) or
                    not isinstance(definition.get('props'), dict) or not isinstance(definition.get('init'), list) or
                    'body' not in definition):
                raise ValueError('React 组件定义不完整。')
        self.components = dict((name, self._component(value)) for name, value in definitions.items())
        self.entry = self.components[data['entry']]

    def reset(self):
        self.steps = 32768
        self.remaining = _SIZE

    def spend(self):
        self.steps -= 1
        if self.steps < 0:
            raise ValueError('React 界面指令过多，请拆分组件。')

    def text(self, value):
        self.remaining -= len(value)
        if self.remaining < 0:
            raise ValueError('React 界面文本过长。')
        return value

    def _component(self, definition):
        def render(props):
            return _Scope(self).render(definition, props)
        return render

    def view(self, props):
        self.reset()
        return createElement(self.entry, props)
