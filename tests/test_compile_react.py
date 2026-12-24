# -*- coding: utf-8 -*-
"""Desktop compiler integration. Run the CLI in a clean Python process."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from behavior.scripts.FormUI import react as React
from behavior.scripts.FormUI.react import _compiled


ROOT = Path(__file__).resolve().parents[1]
SOURCE = """# -*- coding: utf-8 -*-
from FormUI import react as React


class Editor(React.UI):
    css = '#counter { color: #abcdef; }'

    def render(self, props):
        def effect():
            raise RuntimeError('effect ran on build host')
        React.useEffect(effect, [])
        opened, change = React.useState(False)
        return React.h('div', None,
            React.h('button', {'id': 'counter', 'onClick': lambda e: change(True)}, u'编辑'),
            React.h('textarea', {'defaultValue': u'你好'}) if opened else None)
"""


class CompilerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / 'sample.py'
        self.source.write_text(SOURCE, encoding='utf8')
        web = self.root / 'web'
        web.mkdir()
        self.style = web / 'site.css'
        self.style.write_text('@import "./shared/base.css";', encoding='utf8')
        (web / 'shared').mkdir()
        self.base = web / 'shared/base.css'
        self.base.write_text('#counter { width: 90px; height: 24px; }', encoding='utf8')
        self.defs = self.root / 'ui/_ui_defs.json'
        self.defs.parent.mkdir()
        self.defs.write_text('{"ui_defs":["ui/custom.json"],"keep":true}', encoding='utf8')
        self.file = self.root / 'ui/formui_generated/react/demo.json'

    def build(self, *options, success=True):
        command = [sys.executable, '-E', '-s', '-B', 'tools/compile_react.py', str(self.source),
                   'Editor', 'demo', '--css', str(self.style), '--resource-pack', str(self.root),
                   '--click', '#counter', '--size', '400x280', '--size', '640x360']
        result = subprocess.run(command + list(options), cwd=str(ROOT), capture_output=True)
        self.assertEqual(result.returncode == 0, success, result.stderr)

    def data(self):
        doc = json.loads(self.file.read_text(encoding='utf8'))
        children = doc['content@fui.embedded_root']['controls']
        marker = children[0]['react_data']
        self.assertFalse(marker['visible'])
        self.assertLess(marker['offset'][0], -1000)
        self.assertNotIn('"label"', json.dumps(children[1]))
        return _compiled.read(marker['text'], 'demo')

    def test_css_editor_manifest_and_repeatable_output(self):
        self.build()
        original = self.file.read_bytes()
        self.build()
        self.assertEqual(original, self.file.read_bytes())
        self.assertEqual(self.source.read_text(encoding='utf8'), SOURCE)
        self.assertEqual(json.loads(self.defs.read_text(encoding='utf8')), {
            'ui_defs': ['ui/custom.json', 'ui/formui_generated/react/demo.json'], 'keep': True})
        data = self.data()
        self.assertIn('multiline_input', data['slots'])
        self.assertIn('run', data['slots'])
        self.assertIn('shared/base.css', data['options']['stylesheets'])
        root = React.Root((400, 280), data['options']).render('<button id="counter">OK</button>', data['css'])
        self.addCleanup(root.unmount)
        self.assertEqual(root.getElementById('counter').width, 90.)
        self.build('--check')
        self.base.write_text('button { width: 45px; }', encoding='utf8')
        self.build('--check', success=False)
        self.assertEqual(original, self.file.read_bytes())
        self.style.write_text('@import "../../escape.css";', encoding='utf8')
        self.build(success=False)
        self.assertEqual(original, self.file.read_bytes())

    @unittest.skipUnless(importlib.util.find_spec('PyQt5'), 'SVG export requires PyQt5')
    def test_relative_svg_and_large_stylesheet(self):
        (self.base.parent / 'icon.svg').write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="8" height="6"><rect width="8" height="6"/></svg>',
            encoding='utf8')
        self.base.write_text('/*' + 'a' * 17000 + '*/ button { background-image: url(./icon.svg); }',
                             encoding='utf8')
        self.build()
        self.assertIn('FUIRP1|z:', self.file.read_text(encoding='utf8'))
        entry = self.data()['options']['assets']['shared/icon.svg']
        self.assertEqual(entry['pixels'], [32, 24])
        png = self.root / (entry['texture'] + '.png')
        self.assertEqual(png.read_bytes()[:8], b'\x89PNG\r\n\x1a\n')
        self.build('--check')
        png.write_bytes(b'conflict')
        self.build(success=False)
        self.assertEqual(png.read_bytes(), b'conflict')
