# -*- coding: utf-8 -*-
"""字形排版和着色器使用完全相同的索引及字宽。"""
import re

from . import _fontData
from ._fontData import FONT_SIZE, ADVANCES, GLYPHS, FAMILIES
from ._values import splitValues


_special = re.compile(u'[\ud800-\udbff\ufe0e\ufe0f]')
_character = re.compile(u'[\ud800-\udbff][\udc00-\udfff]|[^\ufe0e\ufe0f]')


def characters(text):
    """窄 Unicode 版 Python 2 把补充平面字符存成一对代理项。单色字库忽略显示变体。"""
    if _special.search(text):
        return _character.findall(text)
    return text


def _name(value):
    return value.strip('"\' ').lower().replace(' ', '').replace('-', '').replace('_', '')


def _typeface(start, chars, widths):
    return dict((char, (index, widths.get(char, FONT_SIZE)))
                for index, char in enumerate(characters(chars), start))


_default = _typeface(0, GLYPHS, ADVANCES)
_missing = _default.get(u'□', _default[u'?'])
_families = dict((_name(name), _typeface(*data)) for name, data in FAMILIES.items())
for _family, _pairs in getattr(_fontData, 'FAMILY_ALIASES', {}).items():
    _table = _families[_name(_family)]
    _table.update((char, _table[target]) for char, target in _pairs.items())


def fontFamily(value, aliases=None):
    """按 CSS 声明顺序选择字体，最后使用包含中文和符号的基础字库。"""
    fonts = []
    for name in splitValues(value, ','):
        if aliases:
            name = aliases.get(name.strip('"\' ').lower(), name)
        key = _name(name)
        if key in ('notosans', 'notosanssc', 'sansserif', 'systemui', 'default'):
            break
        if key == 'mcten':
            key = 'minecraftten'
        elif key in ('mcseven', 'minecraftsevenv2', 'minecraftsevenv2regular'):
            key = 'minecraftseven'
        if key in _families:
            fonts.append(_families[key])
    return tuple(fonts)


def glyph(char, fonts=()):
    for font in fonts:
        if char in font:
            return font[char]
    return _default.get(char, _missing)


def glyphIndex(char, fonts=()):
    return glyph(char, fonts)[0]


def advance(char, fontSize, fonts=()):
    if char == u'\t':
        return advance(u' ', fontSize, fonts) * 4
    return glyph(char, fonts)[1] * fontSize / FONT_SIZE
