# -*- coding: utf-8 -*-
"""用 Python 3 和 PyQt5 将两倍分辨率的字形写入 FormUI 字库。游戏端不需要 Qt。"""
import argparse
import ast
import io
import re
from pathlib import Path

from PyQt5.QtCore import QByteArray, Qt
from PyQt5.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath, QRawFont, QTransform

ROOT = Path(__file__).resolve().parents[1]
TEXTURES = ROOT / 'resource/textures/ui/fui_fonts'
DATA = ROOT / 'behavior/scripts/FormUI/react/_fontData.py'
SIZE = 26
CELL = 32
COLUMNS = 128
ROWS = 64
PAGES = (COLUMNS, COLUMNS, 32)
SCALE = 2


def characters(files):
    yield from (chr(code) for code in range(32, 127))
    yield from ' ·©®°±×÷—–‘’“”…•￥€→←↑↓↔●○★☆✓✔✕▾□'
    for file in files:
        yield from file.read_text(encoding='utf-8-sig')
    if not files:
        # 常用汉字排在前几页，避免短文本同时引用大量纹理。
        for first in range(0xa1, 0xf8):
            for last in range(0xa1, 0xff):
                yield from bytes((first, last)).decode('gb2312', errors='ignore')


def saveAtlas(image, page, keep=0):
    """把 2×2 个覆盖率打包为一个像素。A 保留平均值，缩小时可以直接采样。"""
    width, height = image.width() // 2, image.height() // 2
    pixels = bytearray(width * height * 4)
    for y in range(height):
        top = image.constScanLine(y * 2).asstring(image.width())
        bottom = image.constScanLine(y * 2 + 1).asstring(image.width())
        left, right = top[::2], top[1::2]
        lower, last = bottom[::2], bottom[1::2]
        start = y * width * 4
        end = start + width * 4
        pixels[start:end:4] = left
        pixels[start + 1:end:4] = right
        pixels[start + 2:end:4] = lower
        pixels[start + 3:end:4] = bytes((a + b + c + d + 2) // 4
                                       for a, b, c, d in zip(left, right, lower, last))

    target = TEXTURES / ('sans_%02d.png' % page)
    if keep:
        previous = QImage(str(target)).convertToFormat(QImage.Format_RGBA8888)
        if previous.width() != width or previous.height() != height:
            raise ValueError('旧图集尺寸不匹配，请重新生成完整字库。')
        for y in range(height):
            count = min(width, max(0, keep - y // CELL * PAGES[page]) * CELL) * 4
            if count:
                at = y * width * 4
                pixels[at:at + count] = previous.constScanLine(y).asstring(count)
    sheet = QImage(pixels, width, height, width * 4, QImage.Format_RGBA8888)
    if not sheet.save(str(target)):
        raise OSError('无法写入 %s' % target)


class Font:

    def __init__(self, path):
        if path.suffix.lower() == '.woff2':
            from fontTools.ttLib import TTFont
            data = io.BytesIO()
            font = TTFont(path)
            font.flavor = None
            font.save(data)
            font.close()
            self.font = QRawFont(QByteArray(data.getvalue()), SIZE * SCALE, QFont.PreferNoHinting)
        else:
            self.font = QRawFont(str(path), SIZE * SCALE, QFont.PreferNoHinting)
        if not self.font.isValid():
            raise ValueError('无法读取字体 %s' % path)
        self.name = path.name

    def read(self, char):
        if not self.font.supportsCharacter(ord(char)):
            return
        glyphs = self.font.glyphIndexesForString(char)
        if not glyphs or not glyphs[0]:
            return
        glyph = glyphs[0]
        shape = self.font.pathForGlyph(glyph)
        if shape.isEmpty() and not char.isspace():
            return
        width = self.font.advancesForGlyphIndexes([glyph])[0].x() / SCALE
        return shape, round(width, 2)

    def original(self, chars):
        # 旧图集用 26 像素字号测宽，再用 52 像素画轮廓。保持原来的排版和索引。
        chars = ''.join(c for c in chars if 32 <= ord(c) <= 0xffff
                        and ord(c) not in (0xfe0e, 0xfe0f) and self.font.supportsCharacter(ord(c)))
        self.font.setPixelSize(SIZE)
        glyphs = self.font.glyphIndexesForString(chars)
        widths = self.font.advancesForGlyphIndexes(glyphs)
        self.font.setPixelSize(SIZE * SCALE)
        entries = []
        for char, glyph, width in zip(chars, glyphs, widths):
            shape = self.font.pathForGlyph(glyph)
            if glyph and (char.isspace() or not shape.isEmpty()):
                entries.append((char, (shape, round(width.x(), 2))))
        return entries


def fit(shape, width):
    """符号和标题字体的笔画可能超出字宽，缩放后为粗体采样留出边距。"""
    rect = shape.boundingRect()
    limit = CELL * SCALE - 2 * SCALE
    scale = min(1., limit / max(1., rect.width(), rect.height(), width * SCALE))
    if scale < 1.:
        shape = QTransform.fromScale(scale, scale).map(shape)
        width *= scale
    return shape, round(max(width, shape.boundingRect().width() / SCALE), 2)


def drawPage(entries, columns, original):
    cell = CELL * SCALE
    if not entries:
        sheet = QImage(SCALE, SCALE, QImage.Format_Grayscale8)
        sheet.fill(0)
        return sheet
    sheet = QImage(cell * columns, cell * ROWS, QImage.Format_Grayscale8)
    sheet.fill(0)
    painter = QPainter(sheet)
    painter.setRenderHint(QPainter.Antialiasing)
    try:
        for index, (char, (shape, width)) in enumerate(entries):
            if shape.isEmpty():
                continue
            x, y = index % columns * cell, index // columns * cell
            painter.setClipRect(x + SCALE, y + SCALE, cell - SCALE * 2, cell - SCALE * 2)
            dx = (cell - width * SCALE) * .5
            dy = cell * .5 + SIZE * SCALE * .375
            if index >= original:
                rect = shape.boundingRect()
                dx = max(SCALE - rect.left(), min(dx, cell - SCALE - rect.right()))
                dy = max(SCALE - rect.top(), min(dy, cell - SCALE - rect.bottom()))
            painter.fillPath(shape.translated(x + dx, y + dy), QColor(Qt.white))
    finally:
        painter.end()
    return sheet


def literal(text):
    # Python 2.7 在窄 Unicode 环境中会将 \U 转义还原成一对代理项。
    return 'u' + re.sub(r'[\U00010000-\U0010ffff]', lambda m: '\\U%08x' % ord(m.group()), repr(text))


def fontData(entries, indent=''):
    chars = ''.join(char for char, data in entries)
    lines = [indent + '    ' + literal(chars[i:i + 64]) for i in range(0, len(chars), 64)]
    widths = [indent + '    %s: %s,' % (literal(char), width)
              for char, (shape, width) in entries if width != SIZE]
    return lines, widths


def familyGlyphs(paths, chars):
    # 可用多个分区字体组成一个字体族。除了基础字库用字，也收录该字体自己的 BMP 字符。
    fonts = [Font(path) for path in paths]
    for char in sorted(set(chars).union(chr(i) for i in range(32, 0x10000))):
        code = ord(char)
        if 0xd800 <= code <= 0xdfff or code in (0xfe0e, 0xfe0f):
            continue
        for font in fonts:
            glyph = font.read(char)
            if glyph:
                yield char, fit(*glyph)
                break


def compact(glyphs):
    """仅复用字宽和全部采样点都一致的字形。不同码位仍可逐字回退。"""
    entries, aliases, seen = [], {}, {}
    size = CELL * SCALE
    for start in range(0, len(glyphs), 32 * ROWS):
        group = glyphs[start:start + 32 * ROWS]
        image = drawPage(group, 32, 0)
        for i, (char, data) in enumerate(group):
            tile = image.copy(i % 32 * size, i // 32 * size, size, size)
            key = data[1], tile.constBits().asstring(size * size)
            if key in seen:
                aliases[char] = seen[key]
            else:
                entries.append((char, data))
                seen[key] = char
    return entries, aliases


def addFamilies(lines, entries, base, families, aliases):
    capacity = sum(PAGES) * ROWS
    for name, paths in families.items():
        glyphs = list(familyGlyphs(paths, base))
        if not glyphs:
            raise ValueError('%s 没有可用的字形' % name)
        if len(entries) + len(glyphs) > capacity:
            glyphs, aliases[name] = compact(glyphs)
        chars, widths = fontData(glyphs, '    ')
        lines.append('    %s: (%d, (' % (literal(name), len(entries)))
        lines.extend(chars + ['    ), {'] + widths + ['    }),'])
        entries.extend(glyphs)
        print('%s  +%d  shared=%d' % (name, len(glyphs), len(aliases.get(name, {}))))
    lines.append('}')
    if aliases:
        lines.append('FAMILY_ALIASES = {')
        for name, pairs in aliases.items():
            lines.append('    %s: {' % literal(name))
            for char, target in sorted(pairs.items()):
                lines.append('        %s: %s,' % (literal(char), literal(target)))
            lines.append('    },')
        lines.append('}')
    if len(entries) > capacity:
        raise ValueError('共 %d 个字形，图集最多容纳 %d 个。' % (len(entries), capacity))


def appendFamilies(families):
    source = DATA.read_text(encoding='utf8')
    values = {item.targets[0].id: ast.literal_eval(item.value) for item in ast.parse(source).body
              if isinstance(item, ast.Assign)}
    if set(families).intersection(values['FAMILIES']):
        raise ValueError('字体族已存在，更换字体请完整生成。')
    count = len(values['GLYPHS']) + sum(len(chars) for start, chars, widths in values['FAMILIES'].values())
    lines = source.split('FAMILY_ALIASES =')[0].rstrip().splitlines()
    if lines.pop() != '}':
        raise ValueError('无法识别已有的字库索引。')
    entries = [None] * count
    addFamilies(lines, entries, values['GLYPHS'], families, values.get('FAMILY_ALIASES', {}))
    start = 0
    for page, columns in enumerate(PAGES):
        end = start + columns * ROWS
        if count < end and len(entries) > start:
            keep = max(0, count - start)
            blank = [(' ', (QPainterPath(), 0.))] * keep
            image = drawPage(blank + entries[start + keep:end], columns, 0)
            saveAtlas(image, page, keep)
        start = end
    DATA.write_text('\n'.join(lines) + '\n', encoding='utf8')
    print('%d / %d glyphs' % (len(entries), sum(PAGES) * ROWS))


def generate(path, files, folder, families):
    font = Font(path)
    requested = list(dict.fromkeys(characters(files)))
    entries = font.original(requested)
    if not entries or entries[0][0] != ' ' or not any(c == '?' for c, glyph in entries):
        raise ValueError('基础字体需要包含空格和问号，以保留空白位置和缺字标记。')
    original = len(entries)
    # --text 可指定补充平面的字符。逐个读取以免 UTF-16 代理项改变后续的字形顺序。
    for char in requested:
        if ord(char) > 0xffff:
            glyph = font.read(char)
            if glyph:
                entries.append((char, fit(*glyph)))
    if folder:
        from react_symbols import symbols
        extra = symbols(folder, (char for char, data in entries), font, Font)
        entries.extend((char, fit(*glyph)) for char, glyph in extra)
        print('Unicode 18.0  +%d' % len(extra))
    chars, widths = fontData(entries)
    lines = [
        '# -*- coding: utf-8 -*-',
        '# 由 tools/generate_react_font.py 生成，请在工具中调整字符集。',
        'FONT_SIZE = %s' % SIZE,
        'CELL = %s' % CELL,
        'COLUMNS = %s' % COLUMNS,
        'ROWS = %s' % ROWS,
        'GLYPHS = ('
    ]
    lines.extend(chars)
    lines.extend([')', 'ADVANCES = {'] + widths + ['}', 'FAMILIES = {'])
    base = [char for char, data in entries]
    addFamilies(lines, entries, base, families, {})
    capacity = sum(PAGES) * ROWS
    TEXTURES.mkdir(parents=True, exist_ok=True)
    start = 0
    for page, columns in enumerate(PAGES):
        end = start + columns * ROWS
        sheet = drawPage(entries[start:end], columns, original - start)
        saveAtlas(sheet, page)
        start = end
    content = '\n'.join(lines) + '\n'
    if not DATA.exists() or DATA.read_text(encoding='utf-8') != content:
        DATA.write_text(content, encoding='utf-8')
    print('%d / %d glyphs' % (len(entries), capacity))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--append', action='store_true', help='在现有图集末尾增加新的字体族')
    parser.add_argument('font', type=Path, nargs='?', help='有使用授权的 TTF 或 OTF 文件')
    parser.add_argument('--text', type=Path, action='append', default=[], help='仅生成指定 UTF-8 文件用字和基础字符，可重复')
    parser.add_argument('--symbols', type=Path, help='Unicode 18.0 分类表和补充字体所在目录')
    parser.add_argument('--family', action='append', default=[], help='附加字体，格式为名称=字体文件，可重复')
    args = parser.parse_args()
    families = {}
    for value in args.family:
        name, sep, file = value.partition('=')
        if not name.strip() or not file:
            parser.error('--family 需要 名称=字体文件')
        families.setdefault(name.strip(), []).append(Path(file))
    application = QGuiApplication(['FormUI', '-platform', 'offscreen'])
    if args.append and families and not args.font and not args.text and not args.symbols:
        appendFamilies(families)
    elif args.font and not args.append:
        generate(args.font.resolve(), args.text, args.symbols, families)
    else:
        parser.error('请提供基础字体或使用 --append --family 名称=文件')
