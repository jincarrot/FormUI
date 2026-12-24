# -*- coding: utf-8 -*-
"""样式表编译。缓存按原文、视口及宿主传入的资源版本区分。"""
import re
from collections import OrderedDict

from ._css import blocks, endOf, media, pathFor, supports, urls
from ._element import textValue
from ._selectors import Selector
from ._values import number, splitValues


_cache = OrderedDict()
_DEFAULTS = {'hover': 'hover', 'pointer': 'fine', 'prefers-reduced-motion': 'no-preference',
             'prefers-color-scheme': 'light'}
_IMPORT = re.compile(r'''^(?:url\(\s*)?(?:"([^"]+)"|'([^']+)'|([^\s)]+))\s*\)?(.*)$''', re.S)
_COMMENT = re.compile(r'''("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|/\*.*?\*/''', re.S)


def compileSheet(css, viewport, options, declarations):
    env = dict(_DEFAULTS)
    env.update(options.get('media') or {})
    sources = options.get('stylesheets') or {}
    base = options.get('baseUrl', '')
    key = (css, tuple(viewport), base, tuple(sorted(env.items())), tuple(sorted(sources.items())))
    if key not in _cache:
        _cache[key] = Rules(css, viewport, env, sources, base, declarations)
        if len(_cache) > 8:
            _cache.popitem(last=False)
    return _cache[key]


class Rules(object):

    def __init__(self, css, viewport, env, sources, base, declarations):
        self.viewport = viewport
        self.env = env
        self.sources = sources
        self.declarations = declarations
        self.layers = {}
        self.rules = {}
        self.keyframes = {}
        self.fonts = {}
        self.warnings = []
        self.pseudos = set()
        self.dynamic = set()
        self.triggers = set()
        self.related = False
        self.order = 0
        self._read(css, base, (), '', (base,))

    def _layer(self, parent, name):
        if not name:
            name = '@%d' % len(self.layers)
        for part in name.split('.'):
            path = parent + (part.strip(),)
            if path not in self.layers:
                self.layers[path] = len(self.layers)
            parent = path
        return parent

    def _import(self, body, base, layer, chain):
        match = _IMPORT.match(body)
        if not match:
            return
        name = pathFor(base, next(s for s in match.groups()[:3] if s))
        tail = match.group(4).strip()
        if tail.startswith('layer'):
            tail = tail[5:].lstrip()
            if tail.startswith('('):
                end = endOf(tail, 0)
                layer, tail = self._layer(layer, tail[1:end - 1]), tail[end:].strip()
            else:
                layer = self._layer(layer, '')
        if tail.startswith('supports('):
            end = endOf(tail, 8)
            if not supports(tail[8:end]):
                return
            tail = tail[end:].strip()
        if tail and not media(tail, self.viewport, self.env):
            return
        if name in chain or name not in self.sources:
            self.warnings.append(u'样式表循环引用或未提供 %s' % name)
            return
        self._read(textValue(self.sources[name]), name, layer, '', chain + (name,))

    def _read(self, css, base, layer, parent, chain):
        css = _COMMENT.sub(lambda m: m.group(1) or '', css)
        entries = []
        for header, body in blocks(css):
            if not header:
                continue
            if not header.startswith('@') and body is None:
                if parent:
                    entries.extend(self.declarations(urls(header, base)))
                continue
            if entries:
                self._add(parent, entries, layer)
                entries = []
            if header.startswith('@layer'):
                name = header[6:].strip()
                if body is None:
                    for item in splitValues(name, ','):
                        self._layer(layer, item)
                else:
                    self._read(body, base, self._layer(layer, name), parent, chain)
            elif header.startswith('@import '):
                self._import(header[8:].strip(), base, layer, chain)
            elif body is None:
                continue
            elif header.startswith('@media'):
                if media(header[6:].strip(), self.viewport, self.env):
                    self._read(body, base, layer, parent, chain)
            elif header.startswith('@supports'):
                if supports(header[9:].strip()):
                    self._read(body, base, layer, parent, chain)
            elif header.startswith(('@keyframes ', '@-webkit-keyframes ')):
                frames = {}
                for stops, props in blocks(body):
                    for part in splitValues(stops, ','):
                        part = {'from': '0%', 'to': '100%'}.get(part, part)
                        percent = number(part[:-1], -1) if part.endswith('%') else -1
                        if 0 <= percent <= 100:
                            frames.setdefault(percent * .01, []).extend(self.declarations(urls(props, base)))
                self.keyframes[header.split()[1]] = sorted(frames.items())
            elif header == '@font-face':
                values = dict((key, val) for key, val, flag in self.declarations(urls(body, base)))
                family = values.get('font-family', '').strip('\'" ').lower()
                self.fonts[family] = re.findall(r'''(?:url|local)\(["']?([^"')]+)''', values.get('src', ''))
            elif not header.startswith('@'):
                if parent:
                    scope = ':is(' + parent + ')'
                    header = ','.join(s.replace('&', scope) if '&' in s else scope + ' ' + s
                                      for s in splitValues(header, ','))
                self._read(body, base, layer, header, chain)
        if entries:
            self._add(parent, entries, layer)

    def _add(self, header, items, layer):
        rank = tuple(self.layers[layer[:i + 1]] for i in range(len(layer))) + (1000000,)
        for group in splitValues(header, ','):
            selector = Selector(group)
            self.order += 1
            if selector.pseudo:
                self.pseudos.add(selector.pseudo)
            self.dynamic.update(selector.dependencies)
            self.triggers.update(selector.triggers)
            self.related |= selector.dynamic and selector.related
            for important in (False, True):
                entries = [entry for entry in items if entry[2] == important]
                if not entries:
                    continue
                priority = (important, False, tuple(-i for i in rank) if important else rank,
                            selector.weight, self.order)
                for key in selector.keys:
                    self.rules.setdefault((selector.pseudo, key), []).append((priority, selector, entries))

    def candidates(self, node, pseudo=''):
        keys = ['*', node.tag]
        if node.id:
            keys.append('#' + textValue(node.id))
        keys.extend('.' + name for name in node.props.get('class', '').split())
        if not pseudo:
            node.triggerStyle = bool(self.triggers.intersection(keys))
        rules = {}
        for key in keys:
            for priority, selector, entries in self.rules.get((pseudo, key), ()):
                rules[priority] = (priority, selector, entries)
        return [rules[k] for k in sorted(rules)]
