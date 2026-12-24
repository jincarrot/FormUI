# -*- coding: utf-8 -*-
"""浏览器语义用例。只检查元素树、绘制指令和事件，不依赖网易客户端。"""
import unittest

from behavior.scripts.FormUI import react as React
from behavior.scripts.FormUI.react._paint import Frame
from behavior.scripts.FormUI.react._interpolate import easing
from behavior.scripts.FormUI.react._values import color, Units
from behavior.scripts.FormUI.react._matrix import inside


class WebTests(unittest.TestCase):

    def setUp(self):
        self.root = React.Root((400, 240))
        self.addCleanup(self.root.unmount)
        self.now = 0.
        self.root._timeline.clock = lambda: self.now

    def get(self, node):
        return self.root.getElementById(node)

    def click(self, selector):
        node = self.root.querySelector(selector)
        point = node.matrix.point(node.width * .5, node.height * .5)
        self.root.dispatch('down', *point)
        self.root.dispatch('up', *point)

    def commands(self, node):
        return [(item[1], item[3], item[4]) for item in Frame(self.root._tree.document).commands if item[0][0] == node.key]

    def test_cascade_import_media_cycle_and_specificity(self):
        options = {'media': {'hover': 'none', 'pointer': 'coarse', 'prefers-reduced-motion': 'reduce'},
                   'baseUrl': 'base/app.css', 'stylesheets': {
                       'theme/a.css': '#a{background:url(./ok.png) no-repeat; color:orange!important;}'}}
        self.root.render('<div id="a" class="one"><span></span></div>', '''
            @layer first, second;
            @import "../theme/a.css" layer(first);
            @layer second {#a{color:black!important; height:20px;}}
            @layer first {#a{height:9px;}}
            .one { --a:var(--b,3px); --b:var(--a); --nested:clamp(10px,min(3em,30px),50px) }
            @supports (display:grid) and (color:color-mix(in srgb,red,blue)) {
                @media (hover:none) and (pointer:coarse) and (prefers-reduced-motion:reduce) {
                    .one { & > span {width:calc(var(--a, var(--nested)) + max(1px, 2px))} }
                }
            }
            span {color:green}
            :where(#a.one) :where(span) {color:pink}
        ''', options)
        node = self.get('a')
        self.assertEqual(node.style['background-image'], 'url("theme/ok.png")')
        self.assertEqual(node.style['color'], 'orange')
        self.assertEqual(node.height, 20)
        self.assertEqual(node.children[0].width, 32)
        self.assertEqual(node.children[0].style['color'], 'green')
        sheet = self.root._sheet.data
        self.root.refresh()
        self.assertIs(sheet, self.root._sheet.data)

    def test_raw_tree_pseudo_and_relative_selector(self):
        seen = []
        tree = {'tag': 'x-box', 'attributes': {'id': 'p', 'data-label': 'Hello'}, 'children': [
            {'type': 'span', 'props': {'id': 's', 'className': 'inner', 'onClick': 'run', 'children': 'go'}}]}
        self.root.render(tree, '''
            x-box::before {content:attr(data-label);display:block;height:20px}
            :where(x-box):has(> :is(.inner, .alt):not(:is(button, [hidden])):hover)::before {
                color: blue; transform: translateX(calc(2px + max(3px,5px)));
            }
        ''', {'events': {'run': lambda e: seen.append(e.target.id)}})
        self.assertEqual(self.get('p').parts['before'].children[0].text, 'Hello')
        self.assertEqual(self.get('s').y, 20)
        self.root.dispatch('move', 2, 25)
        self.assertEqual(self.root.getComputedStyle('#p', '::before')['color'], 'blue')
        self.assertAlmostEqual(self.get('p').parts['before'].matrix.x, 7.)
        self.click('#s')
        self.assertEqual(seen, ['s'])
        self.assertIs(self.root.querySelector('x-box > :first-child'), self.get('s'))

    def test_paint_layers_shadows_and_mask(self):
        self.root.render('<div id="p"></div>', '''
            #p {position:relative;width:80px;height:30px; color:blue;
                background:linear-gradient(red,red) right bottom/20px 4px no-repeat,
                           linear-gradient(to right, black 0 25%, green 25% 100%) center/100% 100% no-repeat;
                box-shadow: inset 0 0 0 2px black,0 2px 0 1px gray; outline:1px solid blue; outline-offset:2px}
            #p::after {position:absolute;content:"";width:10px;height:8px;background:currentColor;
                       mask:url(mark.svg) center/contain no-repeat}
        ''', {'assets': {'mark.svg': {'texture': 'icons/mark', 'width': 5, 'height': 5}}})
        host = self.get('p')
        images = [(geo[:4], data[1]) for kind, geo, data in self.commands(host) if kind == 'image']
        self.assertIn(((60, 26, 20, 4), (1, 0, 0)), images)
        self.assertIn(((0, 0, 20, 30), (0, 0, 0)), images)
        self.assertIn(((0, 0, 80, 2), (0, 0, 0)), images)
        self.assertIn(((-3, -3, 86, 1), (0, 0, 1)), images)
        kind, geo, data = self.commands(host.parts['after'])[0]
        self.assertEqual(geo[:4], (1, 0, 8, 8))
        self.assertEqual(data, ('icons/mark', (0, 0, 1), 1))
        self.assertEqual(color('color-mix(in srgb, red 25%, transparent)'), (1, 0, 0, .25))

    def test_radial_repeat_and_filter(self):
        self.root.render('<div id="x"></div>', '''
            div {width:100px;height:40px;background:radial-gradient(circle at 20% 50%,red,blue 50%,green),
                 repeating-linear-gradient(45deg,red 0 2px,blue 2px 4px);
                 filter:brightness(50%) opacity(50%)}
        ''')
        segments = [data for kind, geo, data in self.commands(self.get('x')) if kind == 'surface']
        self.assertEqual([data.direction for data in segments], [5, 5, 4, 4])
        for data in segments:
            uniforms = data.uniforms((400., 240.), (0., 0.))
            self.assertEqual(len(uniforms), 4)
            self.assertLessEqual(max(data.fill[:3]), .5)
            self.assertEqual(data.alpha, .5)

    def test_focus_label_and_form(self):
        events = []
        self.root.render('''<form id=f><label for=c id=l>Go</label><input id=c required type=checkbox name=ok>
            <input type=radio id=a name=x checked><input type=radio id=b name=x>
            <button id=u>submit</button><button type=reset id=r>reset</button></form>''', '''
            form:focus-within {color:green} input:focus-visible {outline:1px solid red}
            input {appearance:none} input:checked::before {content:"";display:block;width:8px;height:8px}
        ''', {'events': {'f': {'onSubmit': lambda e: events.append(e.value)}, 'c': {
            'onInvalid': lambda e: events.append('invalid'), 'onChange': lambda e: events.append(e.target.checked)}}})
        self.click('#u')
        self.assertEqual(events, ['invalid'])
        self.click('#l')
        self.assertTrue(self.get('c').checked)
        self.assertEqual(self.get('f').style['color'], 'green')
        self.assertIn('before', self.get('c').parts)
        self.assertNotIn('background-color', self.get('c').style)
        self.root.keyDown('Tab')
        self.assertIn('focus-visible', self.get('a').states)
        self.root.keyDown('ArrowRight')
        self.assertTrue(self.get('b').checked)
        self.assertFalse(self.get('a').checked)
        self.click('#u')
        self.assertEqual(events[-1], {'ok': 'on', 'x': 'on'})
        self.click('#r')
        self.assertTrue(self.get('a').checked)
        self.assertFalse(self.get('c').checked)

    def test_event_phases_and_controlled_fields(self):
        calls = []
        def record(event):
            calls.append((event.type, event.eventPhase, event.currentTarget.id))
        def cancel(event):
            record(event)
            event.preventDefault()
            event.stopPropagation()
        self.root.render(React.h('div', {'id': 'p', 'onClickCapture': record, 'onClick': record},
            React.h('input', {'id': 'x', 'type': 'checkbox', 'checked': False, 'onClick': cancel})))
        self.click('#x')
        self.assertEqual(calls, [('click', 1, 'p'), ('click', 2, 'x')])
        self.assertFalse(self.get('x').checked)
        self.root.render(React.h('input', {'id': 'x', 'type': 'checkbox', 'checked': False,
                                            'onChange': lambda e: calls.append(e.target.checked)}))
        self.click('#x')
        self.assertTrue(calls[-1])
        self.assertFalse(self.get('x').checked)

    def test_select_details_modal_popover(self):
        self.root.render('''<div style="height:30px;overflow:hidden"><select id=s><option>A</option>
            <optgroup label=more><option disabled>B</option><option id=c>C</option></optgroup></select>
            <div id=p popover><button id=q>inside</button></div><dialog id=d><input id=a></dialog></div>
            <details id=t><summary id=u>toggle</summary><div id=b>body</div></details>
            <button id=show popovertarget=p>open</button>''', ':popover-open{color:red}dialog::backdrop{opacity:.2}')
        self.click('#s')
        self.assertGreater(self.get('c').bounds[1], 30)
        self.click('#c')
        self.assertEqual(self.get('s').value, 'C')
        self.assertFalse(self.get('b').isVisible())
        self.click('#u')
        self.assertTrue(self.get('b').isVisible())
        self.click('#show')
        self.assertEqual(self.get('p').style['color'], 'red')
        self.root.dispatch('click', 390, 210)
        self.assertFalse(self.get('p').isVisible())
        self.get('d').showModal()
        self.assertEqual(self.root._focus, self.get('a').key)
        self.assertEqual(self.get('d').parts['backdrop'].size, (400, 240))
        self.assertIsNone(self.root.hitTest(5, 5))
        self.root.keyDown('Escape')
        self.assertFalse(self.get('d').isVisible())

    def test_range_capture_vertical_commit(self):
        calls = []
        self.root.render('<input id=a type=range min=2 max=12 step=2 value=2><progress id=p value=3 max=4></progress>',
            '''input {appearance:none;writing-mode:vertical-lr;direction:rtl;width:18px;height:110px}
               input::-moz-range-thumb {width:10px;height:10px;background:green}
               progress {width:100px} progress::-moz-progress-bar{background:green}''',
            {'events': {'a': {'onInput': lambda e: calls.append(('input', e.value)),
                               'onChange': lambda e: calls.append(('change', e.value))}}})
        self.root.dispatch('down', 6, 105)
        self.root.dispatch('move', 100, 45)
        self.assertTrue(self.get('a').hasPointerCapture(1))
        self.assertEqual(self.get('a').value, 8)
        self.root.dispatch('move', 300, -100)
        self.root.dispatch('up', 6, 105)
        self.assertEqual(calls, [('input', 8), ('input', 12), ('change', 12)])
        self.assertEqual(self.get('a').value, 12)
        self.assertEqual(self.get('p').parts['-webkit-progress-value'].width, 75)

    def test_layout_grid_table_and_clip(self):
        self.root.render('''<div id=grid><i></i><i></i><i></i></div>
            <table><thead><tr><th>X</th><th>ABCD</th></tr></thead><tbody><tr><td>abc</td><td>Y</td></tr></tbody></table>
            <div id=x><div><div id=y></div></div></div>''', '''
            #grid {display:grid;width:140px;grid-template-columns:minmax(60px,1fr) repeat(2,1fr);gap:10px}
            i {height:12px} table {table-layout:fixed;border-collapse:collapse;width:160px}
            #x {position:relative;width:100px;height:50px;clip-path:polygon(0 0,100% 0,0 100%)}
            #y {position:absolute;right:0;bottom:0;width:50%;height:50%}
        ''')
        self.assertEqual([n.width for n in self.root.querySelectorAll('i')], [60, 30, 30])
        self.assertEqual([n.width for n in self.root.querySelectorAll('td, th')], [80] * 4)
        node = self.get('x')
        self.assertEqual(self.get('y').bounds, (50, node.bounds[1] + 25, 50, 25))
        self.assertTrue(inside(node, *node.matrix.point(10, 10)))
        self.assertFalse(inside(node, *node.matrix.point(85, 25)))

    def test_typography_placeholder_and_atlas(self):
        self.root.render(u'<div>未知 Text123</div><input id=a placeholder="Please type" value="">', '''
            @font-face {font-family:Title; src:local("MinecraftTen")}
            div {white-space:nowrap; width:40px; text-overflow:ellipsis;overflow:hidden;font:12px/1.5 Title,sans-serif}
            input::placeholder {color:blue} input {caret-color:red}
        ''')
        text = self.root.querySelector('div').children[0]
        self.assertTrue(text.fonts)
        self.assertTrue(text.lines[0][0].endswith(u'…'))
        self.assertLessEqual(text.lines[0][1], 40)
        self.assertEqual(text.lineHeight, 18)
        self.assertEqual(self.root.getComputedStyle('#a', '::placeholder')['color'], 'blue')
        self.assertEqual(next(geo for kind, geo, data in self.commands(self.get('a')) if kind == 'input')[2:4], (1, 1))

    def test_animation_parts_and_paint_only(self):
        self.assertAlmostEqual(easing('steps(3,jump-none)')(.5), .5)
        self.assertAlmostEqual(easing('steps(3,jump-both)')(.5), .5)
        self.root.render('<div id=x></div>', '''
            div{height:20px;background-position:0% 0%;transition:background-position 1s linear,box-shadow 1s linear}
            div:hover{background-position:100% 50%;box-shadow:0 2px 4px red}
            div::after{content:"";display:block;width:12px;height:10px;animation:run 1s linear both}
            @keyframes run{0%{opacity:0}100%{opacity:1}}
        ''')
        self.root.dispatch('move', 2, 2)
        self.now = .5
        self.root.tick()
        style = self.get('x').style
        self.assertEqual(Units((100, 100)).length(style['background-position'].split()[0], 100), 50)
        self.assertIn('rgba(', style['box-shadow'])
        self.assertAlmostEqual(self.get('x').parts['after'].style['opacity'], .5)
        self.root.unmount()
        self.assertFalse(self.root._timeline.active)

    def test_seven_aliases_fallback_and_uniforms(self):
        from behavior.scripts.FormUI.react._font import glyphIndex, fontFamily
        fonts = fontFamily('Minecraft Seven v2, Noto Sans')
        self.assertEqual(len(fonts), 1)
        self.assertEqual(len(fonts[0]), 554)
        self.assertIs(fontFamily('MinecraftSeven')[0], fonts[0])
        self.assertEqual(glyphIndex(u'A', fonts), glyphIndex(u'Α', fonts))
        self.assertNotEqual(glyphIndex(u'A', fonts), glyphIndex(u'A'))
        self.assertEqual(glyphIndex(u'云', fonts), glyphIndex(u'云'))
        self.assertFalse(fontFamily('Noto Sans, MinecraftTen'))
        self.root.render(u'<span>A云</span>', 'span{font:16px MinecraftSeven;text-shadow:1px 1px 2px black}')
        node = self.root.querySelector('span').children[0]
        runs = [data for kind, geo, data in self.commands(node) if kind == 'run']
        self.assertEqual(len(runs), 2)
        self.assertGreater(runs[0].blur, 0)
        self.assertEqual(len(runs[1].codes), 2)
        self.assertEqual(int(runs[1].codes[0]) % 32768, glyphIndex(u'A', fonts))
        self.assertEqual(int(runs[1].codes[1]) % 32768, glyphIndex(u'云'))

    def test_vertical_columns_share_glyph_runs(self):
        self.root.render(u'<div>汉字中文</div>', '''
            div { writing-mode:vertical-rl; block-size:100px; inline-size:40px; font-size:16px }
        ''')
        node = self.root.querySelector('div').children[0]
        self.assertEqual(node.lines, [(u'汉字', 32), (u'中文', 32)])
        runs = [data for kind, geo, data in self.commands(node) if kind == 'run']
        self.assertEqual([len(run.codes) for run in runs], [2, 2])
        self.assertTrue(all(run.upright for run in runs))
        self.assertGreater(runs[0].bounds()[0], runs[1].bounds()[0])
        self.assertGreaterEqual(runs[0].uniforms((400, 240), (0, 0))[1][3], 256)

    def test_form_pointer_capture_and_cleanup(self):
        events = []
        def grab(event):
            event.currentTarget.setPointerCapture(event.pointerId)
        self.root.render(React.h('div', {
            'id': 'target', 'style': {'width': 32, 'height': 32, 'touchAction': 'none'},
            'onPointerDown': grab, 'onPointerMove': lambda e: events.append(e.localX),
            'onLostPointerCapture': lambda e: events.append(e.type)
        }))
        self.root.dispatch('down', 3, 3, {'pointerId': 4})
        self.root.dispatch('move', 90, 3, {'pointerId': 4})
        self.root.dispatch('cancel', 90, 3, {'pointerId': 4})
        self.assertEqual(events, [90, 'lostpointercapture'])
        self.assertFalse(self.get('target').hasPointerCapture(4))

    def test_named_grid_and_flex_limits(self):
        self.root.render('<div id=g><div id=b></div><div id=a></div></div><div id=f><div id=m></div><div id=n></div></div>', '''
            #g{display:grid;width:100px;grid-template-areas:"a b";grid-template-columns:40px 60px}
            #a{grid-area:a;height:20px}#b{grid-area:b}
            #f{display:flex;width:100px}#f>div{width:100px}#m{min-width:75px}
        ''')
        self.assertEqual(self.get('b').bounds, (40, 0, 60, 20))
        self.assertEqual(self.get('m').width, 75)
        self.assertEqual(self.get('n').width, 25)

    def test_scroll_chain_sticky_and_selection(self):
        self.root.render('<div id=s><div id=a>head</div><div id=b><div id=c>long</div></div></div>', '''
            #s{width:160px;height:60px;overflow:auto} #a{height:20px;position:sticky;top:0}
            #b{height:80px;overflow:auto} #c{height:200px} ::-webkit-scrollbar{width:6px}
        ''')
        for _ in range(4):
            self.root.dispatch('wheel', 12, 39, {'deltaY': 50})
        self.assertEqual(self.get('s').scrollTop, 40)
        self.assertEqual(self.get('b').scrollTop, 120)
        self.assertEqual(self.get('a').bounds[1], 0)
        self.assertEqual(self.get('s').parts['-webkit-scrollbar-thumbvertical'].bounds, (154, 24, 6, 36))
        self.root.render('<div style="user-select:text">ABC</div><div style="user-select:none">DEF</div>', '')
        self.root.dispatch('down', 0, 8)
        self.root.dispatch('move', 110, 8)
        self.root.dispatch('up', 110, 8)
        self.assertEqual(self.root.getSelection(), 'ABC')
        self.root.dispatch('down', 2, 24)
        self.assertEqual(self.root.getSelection(), '')

    def test_isolation_and_object_fit(self):
        markup = '<div id=g><button id=a>A</button></div><button id=b>B</button>'
        css = 'button{position:absolute;top:0;left:0;width:60px;height:40px}#a{z-index:10}#b{z-index:2}'
        self.root.render(markup, css)
        self.assertIs(self.root.hitTest(5, 5), self.get('a'))
        self.root.render(markup, css + '#g{isolation:isolate}')
        self.assertIs(self.root.hitTest(5, 5), self.get('b'))
        self.root.render('<img src="a" id=x>', '#x{width:80px;height:80px;object-fit:cover;object-position:right top}',
                         {'assets': {'a': {'texture': 't', 'width': 160, 'height': 80}}})
        kind, geo, data = self.commands(self.get('x'))[0]
        self.assertEqual(data[3], ((80, 0), (80, 80)))

    def test_visual_change_keeps_other_branch_and_layout(self):
        self.root.render('<button id=a>Hello</button><button id=b>World</button>',
                         'button:hover{background:blue}button:has(span:hover){color:green}')
        layout = self.root._tree.document.layout
        seen = []
        def record(*args):
            seen.append(True)
            return layout(*args)
        self.root._tree.document.layout = record
        previous = self.get('b').decorations
        self.root.dispatch('move', 3, 3)
        self.assertNotIn(self.get('b').key, self.root._sheet.updated)
        self.assertIs(self.get('b').decorations, previous)
        self.assertEqual(self.get('a').style['background-color'], 'blue')
        self.assertFalse(seen)

    def test_native_keyboard_focus_lifecycle(self):
        from behavior.scripts.FormUI.react._native import Renderer
        calls = []
        class Screen(object):
            def SetSelectControl(self, path, enabled):
                calls.append((path, enabled))
            def GetPath(self):
                return '/hidden'
        view = Renderer.__new__(Renderer)
        view.screen = view.native = Screen()
        view._prefix = view._buffer = u''
        view._selected = None
        view._select(view)
        view._select(view)
        view._select(None)
        self.assertEqual(calls, [('/hidden', True), ('/hidden', False)])


if __name__ == '__main__':
    unittest.main()
