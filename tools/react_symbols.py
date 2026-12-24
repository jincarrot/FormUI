# -*- coding: utf-8 -*-
"""开发机用的 Unicode 标点和符号数据。读取本地字体，不依赖 Python 自带的 Unicode 版本。"""
import gzip
import re

from PyQt5.QtGui import QPainterPath


def symbolCodes(folder):
    path = folder / 'DerivedGeneralCategory.txt'
    codes = set()
    with path.open(encoding='utf-8') as source:
        if 'DerivedGeneralCategory-18.0.0.txt' not in next(source):
            raise ValueError('请使用 Unicode 18.0.0 的 DerivedGeneralCategory.txt')
        for line in source:
            match = re.match(r'^([0-9A-F]+)(?:\.\.([0-9A-F]+))?\s*;\s*[PS][a-z]\b', line)
            if match:
                first, last = match.groups()
                codes.update(range(int(first, 16), int(last or first, 16) + 1))
    if len(codes) != 9620:
        raise ValueError('Unicode 18.0 标点和符号数据不完整')
    return codes


def bitmapGlyphs(folder, missing):
    """Unifont Upper 每行一个码位和 16 行位图。只取轮廓字体没有的字符。"""
    with gzip.open(folder / 'unifont_upper-18.0.02.hex.gz', 'rt', encoding='ascii') as source:
        for line in source:
            code, data = line.strip().split(':')
            code = int(code, 16)
            if code not in missing:
                continue
            width = len(data) // 4
            if width not in (8, 16) or not int(data, 16):
                continue
            bits = bin(int(data, 16))[2:].zfill(width * 16)
            shape = QPainterPath()
            for row in range(16):
                value = bits[row * width:(row + 1) * width]
                for run in re.finditer('1+', value):
                    shape.addRect(run.start() * 3, (row - 14) * 3, len(run.group()) * 3, 3)
            yield chr(code), (shape, width * 1.5)


def symbols(folder, existing, primary, loadFont):
    """保持原字形位置。按字符选择第一个有实际轮廓的字体。"""
    missing = symbolCodes(folder) - set(map(ord, existing))
    glyphs = {}
    for path in [None] + sorted(folder.glob('*.ttf')) + sorted(folder.glob('*.otf')):
        font = loadFont(path) if path else primary
        before = len(missing)
        for code in sorted(missing):
            char = chr(code)
            if code == 0x2800:
                # 盲文空格只占位，没有笔画。
                glyph = QPainterPath(), 26
            else:
                glyph = font.read(char)
            if glyph is not None:
                glyphs[char] = glyph
                missing.remove(code)
        print('%s  +%d' % (font.name, before - len(missing)))
        if not missing:
            break
    if missing:
        for char, glyph in bitmapGlyphs(folder, missing):
            glyphs[char] = glyph
            missing.remove(ord(char))
    if missing:
        raise ValueError('仍缺少 %d 个符号，前 16 个为 %s' % (
            len(missing), ', '.join('U+%04X' % i for i in sorted(missing)[:16])))
    return sorted(glyphs.items())
