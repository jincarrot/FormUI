# -*- coding: utf-8 -*-
"""从 Python FormUI React 组件预生成原生 JSON UI 控件，保留运行时绘制与交互。"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import zlib

if __package__:
    from .compile_form import ROOT, install_build_system, load_entry, pack_lock, write_json
    from .compile_react_assets import Assets, _IMAGES
else:
    from compile_form import ROOT, install_build_system, load_entry, pack_lock, write_json
    from compile_react_assets import Assets, _IMAGES


class Resources(Assets):
    """复用本地 CSS、SVG 和图片处理。按 PNG 内容命名，增量构建不改变其他贴图的路径。"""

    def __init__(self, root, output, name, scale):
        super().__init__(root, output, scale)
        self.namePrefix = 'textures/formui_react/%s/' % name
        self.files = {}
        self.identifiers = {}

    def image(self, name, path=None, data=None):
        if name in self.images and 'texture' in self.images[name]:
            return
        super().image(name, path, data)
        item = self.images[name]
        png = (self.output / (item['texture'] + '.png')).read_bytes()
        item['texture'] = self.namePrefix + hashlib.sha256(png).hexdigest()[:24]
        self.files[item['texture'] + '.png'] = png

    def include(self, src):
        if src and isinstance(src, str) and src not in self.images:
            path = self.local(self.root, src)
            if path and path.suffix.lower() in _IMAGES:
                self.image(src, path)

    def refract(self, counts):
        """同一张图片可能绘制多次，只有玻璃下方的实例需要独立的材质参数。"""
        if not counts:
            return
        template = ROOT / 'resource/entity/fui_label_00.entity.json'
        entity = json.loads(template.read_text(encoding='utf8'))
        desc = entity['minecraft:client_entity']['description']
        for item in self.images.values():
            for path in [item.get('texture')] + list(item.get('variants', {}).values()):
                if path not in counts:
                    continue
                names = self.identifiers.setdefault(path, [])
                item.setdefault('refraction', {})[path] = names
                prefix = hashlib.sha256(path.encode('utf8')).hexdigest()[:24]
                while len(names) < counts[path]:
                    key = 'fui_image_%s_%d' % (prefix, len(names))
                    desc['identifier'] = 'formui:' + key
                    desc['textures'] = dict.fromkeys(desc['textures'], path)
                    names.append(desc['identifier'])
                    self.files['entity/' + key + '.entity.json'] = json.dumps(entity, sort_keys=True).encode('utf8')

    def variant(self, src, key, effects, tint):
        """只处理本地 PNG 的已采样状态。复用原像素尺寸，保留 object-fit 和 UV。"""
        from FormUI.react._filter import adjust
        from PyQt5.QtCore import QBuffer, QIODevice
        from PyQt5.QtGui import QImage, qRgba
        item = self.images.get(src)
        if not item or 'texture' not in item or key in item.get('variants', {}):
            return
        source = self.files[item['texture'] + '.png']
        image = QImage.fromData(source).convertToFormat(QImage.Format_ARGB32)
        pixels = image.bits()
        pixels.setsize(image.byteCount())
        cache = {}
        data = memoryview(pixels).cast('I')
        for i, pixel in enumerate(data):
            if pixel not in cache:
                if key == 'alpha':
                    result = pixel | 0xffffff
                else:
                    rgba = tuple(((pixel >> shift) & 255) / 255. for shift in (16, 8, 0, 24))
                    rgba = tuple(v * k for v, k in zip(rgba[:3], tint)) + rgba[3:]
                    result = qRgba(*(round(v * 255) for v in adjust(rgba, effects)))
                if len(cache) >= 65536:
                    cache.clear()
                cache[pixel] = result
            data[i] = cache[pixel]
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        if not image.save(buf, 'PNG'):
            raise OSError('不能写入滤镜贴图 %s' % src)
        png = bytes(buf.data())
        path = self.namePrefix + hashlib.sha256(png).hexdigest()[:24]
        self.files[path + '.png'] = png
        item.setdefault('variants', {})[key] = path


class Panel:
    """每个父级分别统计各模板的峰值。裁剪子树按出现顺序合并，保持首个样本的顺序。"""

    def __init__(self):
        self.slots = []
        self.counts = {}
        self.children = []

    def reserve(self, kind, index):
        if self.counts.get(kind, 0) <= index:
            self.counts[kind] = index + 1
            if kind == 'clip':
                child = Panel()
                self.children.append(child)
                self.slots.append(child.slots)
            else:
                self.slots.append(kind)
        if kind == 'clip':
            return self.children[index]


class Sample:
    """采集真实 Frame，无需创建客户端、纸娃娃实体或原生输入框。"""

    def __init__(self, panel, size):
        self.panel = panel
        self.parent = self
        self.size = size
        self.now = 0.
        self._pending = self._pointer = None
        self._prefix = ''

    def GetSize(self):
        return self.size

    def pollEditor(self):
        pass

    def tick(self, visible):
        pass

    def dispose(self, hostGone):
        pass

    def update(self, frame):
        for args in frame.variants or ():
            self.assets.variant(*args)
        self.assets.refract(frame.lensImages)
        from FormUI.react._compiled import template, TEMPLATES
        from FormUI.react._label import _SLOT_COUNT
        from FormUI.react._paint import Frame
        parents = {None: self.panel}
        counts = {}
        remaining = _SLOT_COUNT - sum(kind == 'run' for _, kind, _, _, _ in frame.commands)

        def add(parent, kind):
            index = counts.get((parent, kind), 0)
            counts[parent, kind] = index + 1
            return parent.reserve(kind, index)

        for key, kind, clip, geometry, data in frame.commands:
            parent = parents[clip]
            if kind == 'clip':
                parents[key] = add(parent, kind)
                continue
            native = template(kind)
            if native not in TEMPLATES:
                raise ValueError('没有对应的原生控件模板 %s' % kind)
            add(parent, native)
            if kind == 'surface':
                remaining -= 1
                if remaining < 0:
                    fallback = Frame(None)
                    if hasattr(data, 'fallback'):
                        data.fallback(fallback)
                    else:
                        fallback._background(data.node, None, data.alpha, shader=False)
                    for command in fallback.commands:
                        add(parent, 'image')
        for clip, kind in frame.reserves:
            add(parents[clip], kind)

    def render(self, controller, props, data, times, clicks, assets):
        self.assets = assets
        from FormUI import react as React
        from FormUI.react._compiled import view
        root = React.Root(self.size)
        root._timeline.clock = lambda: self.now
        root._compiling = True
        root._renderer = self
        try:
            root.render(*view(controller, props, data))
            for selector in [None] + clicks:
                if selector:
                    node = root.querySelector(selector)
                    if node is None:
                        raise ValueError('采样时找不到控件 %s。' % selector)
                    point = node.matrix.point(node.width * .5, node.height * .5)
                    if root.hitTest(*point) is not node:
                        raise ValueError('采样时控件中心无法点击 %s。' % selector)
                    for action in ('down', 'up'):
                        root.dispatch(action, *point)
                        root.tick()
                for node in root._nodes.values():
                    for prop in ('filter', 'backdrop-filter'):
                        value = node.style.get(prop, '')
                        if '.svg#' in value and 'url(' in value:
                            assets.scan(value, assets.root)
                    if node.tag in ('img', 'svg'):
                        src = node.props.get('src')
                        if src not in (root.options.get('assets') or {}):
                            assets.include(src)
                start = self.now
                for seconds in times:
                    self.now = start + seconds
                    root.tick()
            if root.warnings:
                raise ValueError('；'.join(root.warnings))
        finally:
            root.unmount()


def controls(slots):
    from FormUI.react._compiled import GROUP_SIZE
    output = group = []
    for index, value in enumerate(slots):
        if index and index % GROUP_SIZE == 0:
            group = []
            output.append({'group%d@fui_react.mount' % (index // GROUP_SIZE): {'layer': 0, 'controls': group}})
        kind = 'clip' if isinstance(value, list) else value
        config = {'visible': False}
        if kind == 'clip':
            config['controls'] = controls(value)
        group.append({'p%d@fui_react.%s' % (index, kind): config})
    return output


def document(data):
    from FormUI.react._compiled import PREFIX, read
    name = data['namespace']
    payload = json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(',', ':'))
    # 大样式表只在打开界面时解包一次。小界面保留可直接查看的 JSON。
    if len(payload) > 16384:
        payload = 'z:' + base64.b64encode(zlib.compress(payload.encode('ascii'), 9)).decode('ascii')
    source = PREFIX + payload
    # 在写入前先通过游戏端的解析器，校验控件类型与协议版本。
    if read(source, name) != data:
        raise ValueError('预编译数据校验失败。')
    marker = {'type': 'label', 'localize': False, 'visible': False, 'size': [1, 1],
              'anchor_from': 'top_left', 'anchor_to': 'top_left', 'offset': [-100000, -100000],
              'text': source}
    panel = [{'panel@%s.content' % name: {}}]
    return {
        'namespace': name,
        'content@fui.embedded_root': {'controls': [
            {'react_data': marker},
            {'react@fui.embedded_root': {'controls': controls(data['slots'])}}
        ]},
        'screen': {'type': 'screen', 'controls': panel},
        'hud': {'type': 'panel', 'size': ['100%', '100%'], 'controls': panel}
    }


def build(args, temporary):
    from FormUI.react._registry import _name
    from FormUI.react._compiled import UI
    name = _name(args.name or args.entry.split('.')[-1])
    controller = load_entry(args.source, args.entry)
    if not callable(controller) or (isinstance(controller, type) and not issubclass(controller, UI)):
        raise ValueError('入口需要是函数组件或 React.UI 子类。')
    root = args.root or (args.css[0].parent if args.css else args.source.parent)
    assets = Resources(root, temporary, name, args.scale)
    styles = []
    for path in args.css:
        assets.style(path.resolve())
        styles.append('@import "%s";' % assets.name(path))
    if args.style:
        style = getattr(sys.modules[controller.__module__], args.style)
        if not isinstance(style, str):
            raise TypeError('--style 需要指向 CSS 字符串。')
        styles.append(style)
        assets.scan(style, assets.root)
    if isinstance(controller, type) and controller.css:
        assets.scan(controller.css, assets.root)
    for src in args.asset:
        assets.include(src)
    options = {'assets': assets.images, 'stylesheets': assets.styles}
    if assets.styles or assets.images:
        options['baseUrl'] = 'index.css'
    data = {'namespace': name, 'css': '\n'.join(styles), 'options': options}
    times = sorted(set(args.at))
    # img 的自然尺寸可能影响换行。首次发现本地图片后，用完整资源表重新采样。
    for attempt in range(8):
        previous = len(assets.images), len(assets.files)
        panel = Panel()
        for size in args.size or [(520, 256)]:
            for props in args.props:
                Sample(panel, size).render(controller, props, data, times, args.click, assets)
        if previous == (len(assets.images), len(assets.files)):
            break
    else:
        raise ValueError('多次采样后图片列表仍在变化，请使用稳定的图片路径或 --asset。')
    data['slots'] = panel.slots
    return document(data), assets.files, panel.slots


def owns(previous, name):
    from FormUI.react._compiled import PREFIX
    body = previous.get('content@fui.embedded_root', {})
    return previous.get('namespace') == name and any(
        child.get('react_data', {}).get('text', '').startswith(PREFIX) for child in body.get('controls', []))


def save(pack, ui, files, check):
    pack = pack.resolve(strict=True)
    name = ui['namespace']
    resource = 'ui/formui_generated/react/%s.json' % name
    output = pack / resource
    definitions = pack / 'ui' / '_ui_defs.json'
    with pack_lock(pack):
        manifest = json.loads(definitions.read_text(encoding='utf-8-sig')) if definitions.exists() else {'ui_defs': []}
        if not isinstance(manifest, dict) or not isinstance(manifest.get('ui_defs'), list):
            raise ValueError('ui/_ui_defs.json 中需要 ui_defs 数组。')
        previous = json.loads(output.read_text(encoding='utf-8-sig')) if output.exists() else None
        if output.exists() and (not isinstance(previous, dict) or not owns(previous, name)):
            raise ValueError('目标文件不属于此预编译界面 %s' % output)
        missing = []
        for path, png in files.items():
            target = pack / path
            if not target.exists():
                missing.append((target, png))
            elif target.read_bytes() != png:
                raise ValueError('资源与内容标识不一致 %s' % target)
        if check:
            if previous != ui or resource not in manifest['ui_defs'] or missing:
                raise ValueError('资源缺失或已过期，请重新编译 %s。' % name)
            return output
        for target, png in missing:
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
                stream.write(png)
                temporary = Path(stream.name)
            temporary.replace(target)
        write_json(output, ui)
        if resource not in manifest['ui_defs']:
            manifest['ui_defs'].append(resource)
            write_json(definitions, manifest, indent=4)
    return output


def viewport(value):
    width, height = map(int, value.lower().split('x'))
    if min(width, height) < 1:
        raise argparse.ArgumentTypeError('视口尺寸应为正数，例如 520x256。')
    return width, height


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='组件所在 Python 文件')
    parser.add_argument('entry', nargs='?', default='App', help='函数组件或 React.UI 子类名，默认 App')
    parser.add_argument('name', nargs='?', help='JSON UI 命名空间，默认使用入口名')
    parser.add_argument('--resource-pack', type=Path, default=ROOT / 'resource')
    parser.add_argument('--style', help='入口所在模块的 CSS 字符串变量，例如 STYLE')
    parser.add_argument('--css', action='append', type=Path, default=[], help='本地样式表，可重复，按输入顺序加载')
    parser.add_argument('--root', type=Path, help='网页资源根目录，默认使用首份 CSS 或组件所在目录')
    parser.add_argument('--asset', action='append', default=[], help='额外打包的相对图片路径，可重复')
    parser.add_argument('--scale', type=int, default=4, choices=range(1, 9), help='SVG 栅格化倍率')
    parser.add_argument('--props', type=json.loads, default={}, help='采样 props 的 JSON 对象或对象数组')
    parser.add_argument('--size', type=viewport, action='append', help='采样宽高，例如 520x256，可重复')
    parser.add_argument('--at', type=float, action='append', default=[], help='额外采样的动画时间，单位秒，可重复')
    parser.add_argument('--click', nargs='+', default=[], help='按顺序点击控件并采样，例如 --click "#tab1" "#tab2"')
    parser.add_argument('--check', action='store_true', help='仅检查已生成的资源是否与本次构建一致')
    args = parser.parse_args()
    if isinstance(args.props, dict):
        args.props = [args.props]
    if not isinstance(args.props, list) or not args.props or not all(isinstance(p, dict) for p in args.props):
        parser.error('--props 应为对象或非空对象数组。')
    if any(not 0 <= value < float('inf') for value in args.at):
        parser.error('--at 应为非负有限秒数。')
    sys.dont_write_bytecode = True
    try:
        install_build_system()
        from FormUI import react
        for prefix in ('scripts.FormUI', 'behavior.scripts.FormUI'):
            sys.modules[prefix] = sys.modules['FormUI']
            sys.modules[prefix + '.react'] = react
        with tempfile.TemporaryDirectory() as stage:
            ui, files, slots = build(args, Path(stage))
            output = save(args.resource_pack, ui, files, args.check)
    except (OSError, ImportError, AttributeError, TypeError, ValueError, RuntimeError, KeyError) as error:
        parser.exit(1, 'FormUI React: %s\n' % error)
    def total(children):
        return len(children) + sum(total(c) for c in children if isinstance(c, list))
    textures = sum(path.endswith('.png') for path in files)
    extra = ', %d entities' % (len(files) - textures) if len(files) > textures else ''
    print('%s -> %s (%d controls, %d textures%s)' % (ui['namespace'], output, total(slots), textures, extra))


if __name__ == '__main__':
    main()
