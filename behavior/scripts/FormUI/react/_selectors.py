# -*- coding: utf-8 -*-
"""复合选择器。普通选择器从右往左匹配，:has 从锚点顺着关系查找。"""
import re

from ..core.utils.ui import STRING_TYPES
from ._css import endOf
from ._element import textValue
from ._values import splitValues


_NAME = re.compile(r'(?:[\w-]|\\.)+')
_ATTR = re.compile(r'''^\s*([\w:-]+)\s*(?:([~|^$*]?=)\s*("[^"]*"|'[^']*'|[^\s]+)\s*([is])?)?\s*$''')
_DYNAMIC = set('active hover focus focus-within focus-visible checked disabled enabled required invalid valid '
               'placeholder-shown popover-open open modal target read-only read-write'.split())
_ALIASES = {'-moz-range-thumb': '-webkit-slider-thumb', '-moz-range-track': '-webkit-slider-runnable-track',
            '-moz-progress-bar': '-webkit-progress-value'}
_ZERO = (0, 0, 0)


def _elements(node):
    return [c for c in node.children if not c.tag.startswith('#') and not c.pseudo]


def _next(node, relation):
    if relation in ('+', '~'):
        if node.parent:
            siblings = _elements(node.parent)
            if node in siblings:
                start = siblings.index(node) + 1
                for item in siblings[start:start + 1 if relation == '+' else None]:
                    yield item
    else:
        for child in _elements(node):
            yield child
            if relation != '>':
                for item in _next(child, ' '):
                    yield item


def _attribute(node, match):
    if not match:
        return False
    name, op, expected, flag = match
    actual = node.props.get(name, node.props.get(name.lower()))
    if actual is None or actual is False:
        return False
    if not op:
        return True
    actual = u'' if actual is True else textValue(actual)
    expected = expected.strip('\'"')
    if flag == 'i':
        actual, expected = actual.lower(), expected.lower()
    if op == '=':
        return actual == expected
    if op == '|=':
        return actual == expected or actual.startswith(expected + '-')
    if not expected:
        return False
    if op == '~=':
        return expected in actual.split()
    if op == '^=':
        return actual.startswith(expected)
    if op == '$=':
        return actual.endswith(expected)
    return expected in actual


def _nth(index, expr):
    expr = expr.replace(' ', '').lower()
    if expr in ('odd', 'even'):
        return index % 2 == int(expr == 'odd')
    match = re.match(r'^([+-]?\d*)n([+-]\d+)?$', expr)
    if match:
        a, b = match.groups()
        step = int(a + '1' if a in ('', '-', '+') else a)
        delta = index - int(b or 0)
        return (delta % step == 0 and delta * step >= 0) if step else delta == 0
    return str(index) == expr


def _pseudo(node, name, arg, scope, potential):
    if name in ('is', 'where', 'not', 'has'):
        if name == 'has':
            return any(selector.relative(node, 0, potential) for selector in arg)
        if name == 'not' and potential and any(s.dynamic for s in arg):
            return True
        found = any(s.match(node, scope=scope, potential=potential) for s in arg)
        return not found if name == 'not' else found
    if potential and name in _DYNAMIC:
        return True
    props = node.props
    if name == 'scope':
        return node is scope
    if name == 'root':
        return not node.parent or node.parent.tag == '#root'
    if name == 'empty':
        return not any(not child.pseudo for child in node.children)
    if name == 'checked':
        return bool(props.get('checked') or props.get('selected'))
    if name in ('disabled', 'required', 'selected', 'open'):
        return bool(props.get(name))
    if name in ('enabled', 'optional', 'read-only', 'read-write'):
        if name.startswith('read-'):
            return (node.tag not in ('input', 'textarea') or bool(props.get('readonly') or props.get('disabled'))) == (name == 'read-only')
        return node.tag in ('input', 'button', 'select', 'option', 'textarea', 'fieldset', 'optgroup') and not props.get('disabled' if name == 'enabled' else 'required')
    if name in ('valid', 'invalid'):
        return node.tag in ('input', 'textarea', 'select') and node.valid() == (name == 'valid')
    if name == 'placeholder-shown':
        return bool(props.get('placeholder') and not props.get('value'))
    if name == 'link':
        return node.tag == 'a' and 'href' in props
    if name.endswith(('-child', '-of-type')) and node.parent:
        siblings = _elements(node.parent)
        if name.endswith('-of-type'):
            siblings = [other for other in siblings if other.tag == node.tag]
        expr, sep, where = arg.partition(' of ')
        if sep:
            siblings = [other for other in siblings if matches(other, where)]
        if node not in siblings:
            return False
        index = siblings.index(node) + 1
        if 'last' in name:
            index = len(siblings) + 1 - index
        if name.startswith('only-'):
            return len(siblings) == 1
        return _nth(index, expr) if name.startswith('nth-') else index == 1
    return name in node.states


def _simple(node, tokens, scope, potential):
    if not node or node.tag.startswith('#') or node.pseudo:
        return False
    for kind, name, arg in tokens:
        if kind == '.':
            if name not in node.props.get('class', '').split():
                return False
        elif kind == '#':
            if name != node.id:
                return False
        elif kind == '[':
            if not _attribute(node, arg):
                return False
        elif kind == ':':
            if not _pseudo(node, name, arg, scope, potential):
                return False
        elif name != '*' and name != node.tag:
            return False
    return True


class Selector(object):

    def __init__(self, value):
        self.parts = []
        self.pseudo = ''
        self.conditions = []
        self.dynamic = False
        self.related = False
        self.triggers = set()
        self.dependencies = set()
        self.keys = set(['*'])
        self.weight = _ZERO
        tokens = []
        relation = ' '
        pos = 0
        while pos < len(value):
            char = value[pos]
            if char.isspace() or char in '>+~':
                if tokens:
                    self.parts.append((relation, tokens))
                    tokens, relation = [], ' '
                if not char.isspace():
                    relation = char
                pos += 1
                continue
            arg = ''
            if char == '[':
                end = endOf(value, pos)
                match = _ATTR.match(value[pos + 1:end - 1])
                kind, name, arg, pos = '[', '', match.groups() if match else None, end
                weight = (0, 1, 0)
            elif char == '*':
                kind, name, weight, pos = '', '*', _ZERO, pos + 1
            else:
                kind = '::' if value.startswith('::', pos) else (char if char in '.#:' else '')
                pos += len(kind)
                match = _NAME.match(value, pos)
                if not match:
                    self.parts = [(' ', [('', '#invalid', '')])]
                    return
                name, pos = match.group().replace('\\', ''), match.end()
                if kind not in ('.', '#'):
                    name = name.lower()
                if pos < len(value) and value[pos] == '(':
                    end = endOf(value, pos)
                    arg, pos = value[pos + 1:end - 1].strip(), end
                weight = (1, 0, 0) if kind == '#' else ((0, 1, 0) if kind else (0, 0, 1))
                if kind == '::' or (kind == ':' and name in ('before', 'after', 'first-letter', 'first-line')):
                    self.pseudo = _ALIASES.get(name, name)
                    kind, name, weight = '', '*', (0, 0, 1)
                elif kind == ':':
                    if name in ('where', 'is', 'not', 'has'):
                        arg = [Selector(s) for s in splitValues(arg, ',')]
                        weight = _ZERO if name == 'where' else max([s.weight for s in arg] or [_ZERO])
                        self.dynamic |= any(s.dynamic for s in arg)
                        self.related |= name == 'has' or any(s.related or len(s.parts) > 1 for s in arg)
                        for selector in arg:
                            self.dependencies.update(selector.dependencies)
                            self.triggers.update(selector.triggers)
                            if name == 'has' and selector.dependencies.intersection(('active', 'hover')):
                                self.triggers.update(selector.keys)
                    elif name in _DYNAMIC:
                        self.dynamic = True
                        self.dependencies.add(name)
            self.weight = tuple(a + b for a, b in zip(self.weight, weight))
            if self.pseudo and kind == ':':
                self.conditions.append((kind, name, arg))
            else:
                tokens.append((kind, name, arg))
        if tokens:
            self.parts.append((relation, tokens))
        self.related |= len(self.parts) > 1
        if self.dynamic and len(self.parts) > 1:
            for relation, group in self.parts[:-1]:
                if any(kind == ':' and name in ('active', 'hover') for kind, name, arg in group):
                    self.triggers.add(next((kind + name for kind, name, arg in group if kind in ('', '#', '.')), '*'))
        self.keys = self._keys()

    def _keys(self):
        if self.parts:
            for kind, name, arg in self.parts[-1][1]:
                if kind in ('', '.', '#') and name != '*':
                    return set([kind + name])
                if kind == ':' and name in ('where', 'is') and arg:
                    keys = set.union(*(s.keys for s in arg))
                    if '*' not in keys:
                        return keys
        return set(['*'])

    def relative(self, node, index, potential):
        if index >= len(self.parts):
            return False
        relation, tokens = self.parts[index]
        for child in _next(node, relation):
            if _simple(child, tokens, node, potential):
                if index + 1 == len(self.parts) or self.relative(child, index + 1, potential):
                    return True
        return False

    def match(self, node, scope=None, potential=False):
        if self.pseudo:
            if node.pseudo != self.pseudo:
                return False
            for kind, name, arg in self.conditions:
                if not _pseudo(node, name, arg, scope, potential):
                    return False
            node = node.parent
        elif node.pseudo:
            return False

        def visit(current, index):
            if index < 0:
                return False
            relation, tokens = self.parts[index]
            if not _simple(current, tokens, scope, potential):
                return False
            if not index:
                return True
            parent = current.parent
            if relation == '>':
                return visit(parent, index - 1)
            if relation in ('+', '~'):
                if parent:
                    siblings = _elements(parent)
                    for sibling in reversed(siblings[:siblings.index(current)]):
                        if visit(sibling, index - 1):
                            return True
                        if relation == '+':
                            break
                return False
            while parent:
                if visit(parent, index - 1):
                    return True
                parent = parent.parent
            return False
        return visit(node, len(self.parts) - 1)


def matches(node, selector):
    if isinstance(selector, STRING_TYPES):
        return any(Selector(part).match(node) for part in splitValues(selector, ','))
    return selector.match(node)
