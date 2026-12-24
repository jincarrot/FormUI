# -*- coding: utf-8 -*-
"""预编译界面只提供原生控件。组件、样式、事件和动画仍由同一个 Root 处理。"""
import json

from ..core.utils.ui import STRING_TYPES
from ._element import createElement, textValue


PREFIX = 'FUIRP1|'
MAX_SOURCE = 8 * 1024 * 1024
SHADERS = ('run', 'surface', 'shader')
TEMPLATES = ('image', 'run', 'button', 'item', 'input', 'multiline_input', 'doll')
# 保留动态渲染器的分组宽度。裁剪面板从头计数。
GROUP_SIZE = 72


class UI(object):
    """可选的 Python 控制器。每次打开界面创建一个实例，render 中可以直接使用 Hooks。"""
    css = u''
    options = None

    def render(self, props):
        raise NotImplementedError('请实现界面组件的 render(props)。')


def template(kind):
    return 'run' if kind in SHADERS else kind


def _validate(slots):
    if not isinstance(slots, list):
        raise ValueError('React 预编译控件列表无效。')
    for entry in slots:
        if isinstance(entry, list):
            _validate(entry)
        elif entry not in TEMPLATES:
            raise ValueError('无法识别预编译控件 %r。' % entry)


def read(source, namespace):
    source = textValue(source)
    if not source.startswith(PREFIX):
        raise ValueError('请用 compile_react.py 重新编译并核对注册的 controller。')
    payload = source[len(PREFIX):]
    if payload.startswith('z:'):
        import base64
        import zlib
        try:
            reader = zlib.decompressobj()
            payload = reader.decompress(base64.b64decode(payload[2:].encode('ascii')), MAX_SOURCE + 1)
        except (zlib.error, TypeError, ValueError):
            raise ValueError('React 界面数据损坏，请重新编译。')
    if len(payload) > MAX_SOURCE:
        raise ValueError('React 界面数据超过 8 MiB，请拆分样式表。')
    data = json.loads(payload)
    if (not isinstance(data, dict) or data.get('namespace') != namespace or
            not isinstance(data.get('css', ''), STRING_TYPES) or not isinstance(data.get('options', {}), dict)):
        raise ValueError('React 预编译数据与注册信息不匹配。')
    _validate(data.get('slots'))
    for key in ('assets', 'stylesheets'):
        if not isinstance(data.get('options', {}).get(key, {}), dict):
            raise ValueError('React 资源映射无效。')
    return data


def view(controller, props, data, options=None):
    """编译采样和实际挂载都从这里生成同一个元素、样式表与选项。"""
    css = textValue(data.get('css', u''))
    settings = dict(data.get('options', {}))
    if isinstance(controller, type) and issubclass(controller, UI):
        page = controller()
        controller = page.render
        if page.css:
            css = (css + u'\n' if css else u'') + textValue(page.css)
        defaults = page.options
    else:
        defaults = None
    for values in (defaults, options):
        for name, value in (values or {}).items():
            if name in ('stylesheets', 'assets', 'fonts', 'events') and isinstance(value, dict):
                merged = dict(settings.get(name) or {})
                merged.update(value)
                value = merged
            settings[name] = value
    return createElement(controller, props), css, settings


class Slots(object):
    """按原生父控件和模板取用。只在第一次用到控件时查路径、绑定事件。"""

    def __init__(self, parent, slots):
        self.free = {}
        self.widths = {}
        self._index(parent, slots)

    def _index(self, parent, slots):
        buckets = {}
        for index in reversed(range(len(slots))):
            child = slots[index]
            kind = 'clip' if isinstance(child, list) else child
            buckets.setdefault(kind, []).append((index, child))
        self.free[id(parent)] = buckets
        self.widths[id(parent)] = min(GROUP_SIZE, len(slots))

    def count(self, parent, kind):
        return len(self.free.get(id(parent), {}).get(kind, ()))

    def take(self, parent, kind):
        bucket = self.free.get(id(parent), {}).get(template(kind))
        if not bucket:
            return None
        index, child = bucket.pop()
        group = index // GROUP_SIZE
        path = ('/group%d' % group if group else '') + '/p%d' % index
        native = parent.GetChildByPath(path)
        if not native:
            raise RuntimeError('缺少预编译控件 %s%s，请重新导出界面。' % (parent.GetPath(), path))
        if kind == 'clip':
            self._index(native, child)
        return native
