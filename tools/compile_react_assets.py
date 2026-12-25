# -*- coding: utf-8 -*-
"""构建机使用 Python 3 和 PyQt5。将样式表、元素树和本地图片打包给 React.show。"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

_IMPORT = re.compile(r'''@import\s+(?:url\(\s*)?["']?([^"'\s;)]+)''', re.I)
_URL = re.compile(r'''url\(\s*["']?([^"')]+)["']?\s*\)''', re.I)
_IMAGES = {'.svg', '.png', '.webp', '.jpeg', '.jpg', '.bmp'}


def svgTree(data):
    if re.search(br'<!DOCTYPE|<!ENTITY', data, re.I):
        raise ValueError('SVG 不允许文档类型或外部实体。')
    root = ElementTree.fromstring(data)
    for node in root.iter():
        if node.tag.split('}')[-1].lower() in ('script', 'foreignobject', 'image', 'style'):
            raise ValueError('请先将外部样式和图片转为本地矢量路径。')
        for key, value in node.attrib.items():
            if key.split('}')[-1] == 'href' and not value.startswith('#'):
                raise ValueError('不允许 SVG 引用外部文件。')
            if re.search(r'url\(\s*[^#]', value, re.I):
                raise ValueError('不允许 SVG 引用外部资源。')
    return root


def raster(data, scale):
    from PyQt5.QtCore import QByteArray, Qt
    from PyQt5.QtGui import QImage, QPainter
    from PyQt5.QtSvg import QSvgRenderer
    svgTree(data)
    data = re.sub(br'currentcolor', b'#ffffff', data, flags=re.I)
    svg = QSvgRenderer(QByteArray(data))
    size = svg.defaultSize()
    if not svg.isValid() or size.isEmpty() or max(size.width(), size.height()) * scale > 4096:
        raise ValueError('SVG 无效或栅格化后超过 4096 像素。')
    image = QImage(size * scale, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    try:
        svg.render(painter)
    finally:
        painter.end()
    return image, size


class Assets:

    def __init__(self, root, output, scale):
        self.root = root.resolve()
        self.output = output
        self.scale = scale
        self.styles = {}
        self.images = {}
        self.svgCount = 0

    def name(self, path):
        return path.resolve().relative_to(self.root).as_posix()

    def local(self, parent, src):
        url = urlsplit(src)
        if url.netloc or url.scheme or not url.path:
            return
        path = (parent / unquote(url.path)).resolve()
        path.relative_to(self.root)
        return path

    def image(self, name, path=None, data=None):
        if name in self.images and 'texture' in self.images[name]:
            return
        if data is not None or path.suffix.lower() == '.svg':
            image, size = raster(data if data is not None else path.read_bytes(), self.scale)
        else:
            from PyQt5.QtGui import QImage
            image = QImage(str(path))
            size = image.size()
        if image.isNull():
            raise ValueError('不能读取图片 %s' % name)
        texture = 'textures/formui_web/image_%04d' % len(self.images)
        target = self.output / (texture + '.png')
        target.parent.mkdir(parents=True, exist_ok=True)
        if not image.save(str(target)):
            raise OSError('不能写入 %s' % target)
        self.images.setdefault(name, {}).update(texture=texture, width=size.width(), height=size.height(),
                                                pixels=[image.width(), image.height()])

    def filters(self, name, path):
        item = self.images.get(name, {})
        if 'filters' in item:
            return item['filters']
        result = {}
        for element in svgTree(path.read_bytes()).iter():
            if element.tag.split('}')[-1] == 'filter' and element.get('id'):
                result[element.get('id')] = [[child.tag.split('}')[-1].lower(), dict(child.attrib)]
                                             for child in element if child.tag.split('}')[-1].startswith('fe')]
        if result:
            self.images.setdefault(name, {})['filters'] = result
        return result

    def style(self, path):
        name = self.name(path)
        if name in self.styles:
            return
        source = path.read_text(encoding='utf-8-sig')
        self.styles[name] = source
        self.scan(source, path.parent)

    def scan(self, source, parent):
        scan = re.sub(r'/\*.*?\*/', '', source, flags=re.S)
        for src in _IMPORT.findall(scan):
            child = self.local(parent, src)
            if child:
                self.style(child)
        for src in _URL.findall(scan):
            child = self.local(parent, src)
            if child and child.suffix.lower() in _IMAGES:
                fragment = urlsplit(src).fragment
                if fragment and child.suffix.lower() == '.svg' and fragment in self.filters(self.name(child), child):
                    continue
                self.image(self.name(child), child)

    def visit(self, tree):
        if isinstance(tree, list):
            for child in tree:
                self.visit(child)
        if not isinstance(tree, dict):
            return
        tag = tree.get('tag', tree.get('type'))
        props = tree.setdefault('attributes', {}) if 'props' not in tree else tree['props']
        if tag == 'svg' and 'svg' in tree:
            data = tree.pop('svg').encode('utf8')
            src = 'inline/%d.svg' % self.svgCount
            self.svgCount += 1
            self.image(src, data=data)
            props['src'] = src
            if b'currentcolor' in data.lower():
                props['tint'] = 'currentColor'
        if tag == 'img' and props.get('src'):
            child = self.local(self.root, props['src'])
            if child and child.is_file():
                self.image(props['src'], child)
        self.visit(tree.get('children', props.get('children')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('css', type=Path)
    parser.add_argument('--root', type=Path, help='允许读取的本地网页资源根目录，默认为 CSS 所在目录')
    parser.add_argument('--tree', type=Path, help='FormUIReact.capture 导出的 JSON')
    parser.add_argument('--resource', type=Path, required=True, help='资源包根目录')
    parser.add_argument('--module', type=Path, required=True, help='行为包内的输出模块路径')
    parser.add_argument('--scale', type=int, default=4, choices=range(1, 9))
    args = parser.parse_args()
    assets = Assets(args.root or args.css.parent, args.resource, args.scale)
    assets.style(args.css.resolve())
    tree = json.loads(args.tree.read_text(encoding='utf8')) if args.tree else None
    assets.visit(tree)
    base = assets.name(args.css)
    css = assets.styles.pop(base)
    options = dict(baseUrl=base, stylesheets=assets.styles, assets=assets.images)
    payload = json.dumps([tree, css, options], ensure_ascii=True, separators=(',', ':'))
    args.module.parent.mkdir(parents=True, exist_ok=True)
    args.module.write_text("# -*- coding: utf-8 -*-\nimport json\n\ntree, css, options = json.loads(%r)\n" % payload,
                           encoding='utf8')
    print('stylesheets=%d images=%d' % (len(assets.styles) + 1, len(assets.images)))


if __name__ == '__main__':
    main()
