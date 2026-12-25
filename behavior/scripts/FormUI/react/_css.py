# -*- coding: utf-8 -*-
"""CSS 分隔、函数、相对资源与条件。游戏只读取调用方提供的样式表和资源映射。"""
import re

from ..core.utils.ui import STRING_TYPES
from ._element import textValue
from ._values import Units, splitValues


def endOf(value, start):
    """跳过成对括号、引号和转义字符，返回右括号的后一位。"""
    pairs = {'(': ')', '{': '}', '[': ']', '"': '"', "'": "'"}
    stack = [pairs[value[start]]]
    pos = start + 1
    while pos < len(value):
        char = value[pos]
        pos += 1
        if char == '\\':
            pos += 1
        elif char == stack[-1]:
            stack.pop()
            if not stack:
                return pos
        elif stack[-1] not in ('"', "'") and char in pairs:
            stack.append(pairs[char])
    return len(value)


def blocks(css):
    """顺序返回声明、无块指令和规则。支持同一规则中交错的声明与嵌套选择器。"""
    pos = start = 0
    while pos < len(css):
        char = css[pos]
        if char == '\\':
            pos += 2
        elif char in '(["\'':
            pos = endOf(css, pos)
        elif char == '{':
            end = endOf(css, pos)
            yield css[start:pos].strip(), css[pos + 1:end - 1]
            start = pos = end
        elif char == ';':
            yield css[start:pos].strip(), None
            start = pos = pos + 1
        else:
            pos += 1
    if css[start:].strip():
        yield css[start:].strip(), None


def pathFor(base, path):
    if not base or not path or path.startswith(('/', '#', 'data:')) or '://' in path:
        return path
    prefix, sep, local = base.partition('://')
    if not sep:
        local, prefix = base, ''
    parts = []
    for part in (local.split('/')[:-1] + path.split('/')):
        if part in ('', '.'):
            continue
        if part == '..' and parts and parts[-1] != '..':
            parts.pop()
        else:
            parts.append(part)
    return prefix + sep + ('/' if local.startswith('/') else '') + '/'.join(parts)


_FUNCTIONS = {}


def _functions(value, name):
    # 只保留静态片段和参数；同一条声明的变量值在不同节点可能完全不同。
    key = name, value
    if key in _FUNCTIONS:
        return _FUNCTIONS[key]
    result = []
    start = pos = 0
    while pos < len(value):
        if value[pos] in ('"', "'"):
            pos = endOf(value, pos)
        elif value.startswith(name + '(', pos):
            left = pos + len(name)
            end = endOf(value, left)
            result.append((value[start:pos], value[left + 1:end - 1].strip()))
            pos = start = end
        else:
            pos += 1
    parts = result, value[start:]
    if len(value) <= 4096:
        if len(_FUNCTIONS) >= 512:
            _FUNCTIONS.clear()
        _FUNCTIONS[key] = parts
    return parts


def substitute(value, name, replace):
    if not isinstance(value, STRING_TYPES) or name + '(' not in value:
        return value
    parts, tail = _functions(value, name)
    result = []
    length = len(tail)
    for prefix, args in parts:
        part = replace(args)
        if part is None:
            return None
        part = textValue(part)
        length += len(prefix) + len(part)
        if length > 262144:
            return None
        result.extend((prefix, part))
    result.append(tail)
    return u''.join(result)


def urls(value, base):
    return substitute(value, 'url', lambda path: u'url("%s")' % pathFor(base, path.strip('"\' ')))


def resolve(value, variables):
    def replace(args):
        name, comma, default = args.partition(',')
        result = variables.get(name.strip())
        if result is None and comma:
            return resolve(default.strip(), variables)
        return result
    return substitute(value, 'var', replace)


def variables(parent, entries):
    """继承父级计算值。当前元素内先找引用环，包含备用值中的引用。"""
    local = dict((name, value) for name, value, important in entries if name.startswith('--'))
    if not local:
        return parent
    result = dict(parent)
    pending = []
    done = set()

    def visit(key):
        if key in done or key not in local:
            return
        if key in pending:
            for name in pending[pending.index(key):]:
                result[name] = None
                done.add(name)
            return
        pending.append(key)
        value = local[key]
        if isinstance(value, STRING_TYPES):
            for ref in re.findall(r'var\(\s*(--[\w-]+)', value):
                visit(ref)
        pending.pop()
        if key not in done:
            if value in ('inherit', 'unset'):
                value = parent.get(key)
            elif value in ('initial', 'revert'):
                value = None
            result[key] = resolve(value, result)
            done.add(key)
    for name in local:
        visit(name)
    return result


def _condition(value, feature):
    value = value.strip()
    parts = splitValues(value)
    for operator in ('or', 'and'):
        if operator in parts:
            groups = [[]]
            for part in parts:
                if part == operator:
                    groups.append([])
                else:
                    groups[-1].append(part)
            return (any if operator == 'or' else all)(_condition(' '.join(group), feature) for group in groups)
    if value.startswith('not '):
        return not _condition(value[4:], feature)
    if value.startswith('(') and endOf(value, 0) == len(value):
        value = value[1:-1].strip()
        if value.startswith(('(', 'not ', 'selector(')):
            return _condition(value, feature)
    return bool(feature(value))


def media(value, viewport, env):
    def feature(text):
        text = text.lower()
        if text in ('screen', 'all', 'only screen'):
            return True
        key, sep, arg = text.partition(':')
        key, arg = key.strip(), arg.strip()
        if key == 'orientation':
            return ('landscape' if viewport[0] > viewport[1] else 'portrait') == arg
        if re.match(r'^(min-|max-)?(width|height)$', key):
            size = viewport[int(key.endswith('height'))]
            limit = Units(viewport).length(arg)
            if not sep:
                return size > 0
            if key.startswith('min-'):
                return size >= limit
            return size <= limit if key.startswith('max-') else size == limit
        match = re.match(r'^(width|height)\s*(<=|>=|<|>)\s*(.+)$', text)
        if match:
            size = viewport[int(match.group(1) == 'height')]
            target = Units(viewport).length(match.group(3))
            return {'<': size < target, '>': size > target, '<=': size <= target, '>=': size >= target}[match.group(2)]
        actual = env.get(key, env.get(key[4:]) if key.startswith('any-') else None)
        return actual == arg if sep else actual not in (None, False, 'none', 'no-preference')
    return any(_condition(query, feature) for query in splitValues(value, ','))


_PROPERTIES = set(('display position color appearance visibility isolation direction writing-mode inset '
                   'opacity filter backdrop-filter clip-path transform transform-origin pointer-events touch-action user-select '
                   'perspective perspective-origin backface-visibility transform-style mix-blend-mode '
                   'width height aspect-ratio gap overflow float content object-fit object-position box-sizing '
                   'line-height vertical-align white-space word-break accent-color caret-color animation '
                   'transition place-items place-content place-self order z-index').split())


def supports(value):
    def feature(text):
        if text.startswith('selector('):
            return not re.search(r'::?(-moz-|unknown|unsupported|invalid)', text)
        name, sep, arg = text.partition(':')
        name = name.strip().replace('-webkit-', '')
        if not sep or not arg.strip() or arg.strip() in ('invalid', 'unsupported'):
            return False
        if name == 'display':
            return arg.strip() in ('block', 'flex', 'grid', 'inline', 'inline-flex', 'inline-grid', 'inline-block',
                                   'none', 'table', 'flow-root', 'contents')
        if name == 'color':
            from ._values import color
            return color(arg, None) is not None or arg.strip().startswith(('var(', 'currentColor'))
        return name in _PROPERTIES or name.startswith(('--', 'grid', 'flex', 'background', 'mask', 'font',
                    'padding', 'margin', 'border', 'text-', 'min-', 'max-', 'outline', 'box-', 'align-', 'justify-'))
    return _condition(value, feature)
