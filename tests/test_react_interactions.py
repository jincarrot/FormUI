# -*- coding: utf-8 -*-
"""交互状态、文本编辑和布局回归，不需要启动网易客户端。"""
import unittest

from behavior.scripts.FormUI import react as React
from behavior.scripts.FormUI.react._native import Renderer
from behavior.scripts.FormUI.react._paint import Frame


class InteractionTests(unittest.TestCase):
    def setUp(self):
        self.root = React.Root((400, 240))
        self.addCleanup(self.root.unmount)
        self.now = 0.
        self.root._timeline.clock = lambda: self.now
        self.changes = []

    def field(self, value=u'', tag='textarea', **props):
        props.setdefault('style', {'width': 105, 'height': 43, 'fontSize': 10, 'padding': 0})
        props.update(defaultValue=value, onChange=lambda event: self.changes.append(event.value))
        self.root.render(React.h(tag, props))
        self.node = self.root.querySelector(tag)
        self.node.focus()
        return self.node

    def key(self, key, shift=False, ctrl=False):
        self.root.keyDown(key, shift, {'ctrlKey': ctrl})

    def click(self, node, x, y):
        point = node.matrix.point(x, y)
        self.root.dispatch('down', *point)
        self.root.dispatch('up', *point)

    def test_edit_insert_select_cut_paste_and_history(self):
        n = self.field(u'始末')
        self.key('ArrowLeft')
        self.root.insertText(u'中')
        self.key('Enter')
        self.assertEqual(n.value, u'始中\n末')
        self.key('End')
        self.key('Home', True)
        self.assertEqual(self.root.getSelection(), u'末')
        self.key('x', ctrl=True)
        self.assertEqual(n.value, u'始中\n')
        self.key('Home', ctrl=True)
        self.key('v', ctrl=True)
        self.assertEqual(n.value, u'末始中\n')
        self.key('z', ctrl=True)
        self.assertEqual(n.value, u'始中\n')
        self.key('y', ctrl=True)
        self.assertEqual(n.value, u'末始中\n')
        self.assertEqual(len(self.changes), 6)
        self.key('a', ctrl=True)
        self.assertEqual(self.root.getSelection(), n.value)
        self.root.insertText(u'ab\r\ncd')
        self.assertEqual(n.value, u'ab\ncd')

    def test_lines_keep_screen_column_and_scroll(self):
        n = self.field(u'123456\n1\n123456\n\n5\n6')
        n.setSelectionRange(5, 5)
        self.key('ArrowDown')
        self.assertEqual(n.selectionEnd, 8)
        self.key('ArrowDown')
        self.assertEqual(n.selectionEnd, 14)
        self.key('End', ctrl=True)
        e = self.root._editor(n)
        self.assertGreater(e.top, 0)
        self.click(n, 70, n.inset[0] + (e.rows - .5)*e.step)
        self.assertEqual(n.selectionStart, len(n.value))
        self.assertGreater(e.top, 0)
        self.root.dispatch('wheel', *n.matrix.point(15, 10), data={'deltaY': -100})
        self.assertEqual(e.top, 0)
        self.key('ArrowUp')
        self.assertGreater(e.top, 0)
        self.assertFalse(self.changes)

    def test_soft_wrap_uses_visual_lines_without_changing_value(self):
        n = self.field(u'一二三四五六七八', style={'width': 35, 'height': 44, 'padding': 0, 'fontSize': 10})
        ed = self.root._editor(n)
        self.assertGreater(len(ed.lines), 1)
        n.setSelectionRange(0, 0)
        self.key('End')
        self.assertEqual(n.selectionEnd, ed.lines[0].indices[-1])
        self.assertEqual(ed.lineIndex(), 0)
        self.key('Home')
        self.assertEqual(n.selectionEnd, 0)
        self.key('ArrowDown')
        self.assertEqual(n.selectionEnd, ed.lines[1].start)
        self.assertNotIn(u'\n', n.value)

    def test_input_drag_and_shift(self):
        n = self.field(u'一二三四', 'input')
        x, y = n.inset[3], n.height * .5
        self.root.dispatch('down', *n.matrix.point(x, y))
        self.assertTrue(self.root._needsMove())
        self.root.dispatch('move', *n.matrix.point(x + 20, y))
        self.root.dispatch('up', *n.matrix.point(x + 20, y))
        self.assertEqual(self.root.getSelection(), u'一二')
        self.assertFalse(n.hasPointerCapture())
        self.key('c', ctrl=True)
        self.key('End')
        self.key('v', ctrl=True)
        self.assertEqual(n.value, u'一二三四一二')
        self.key('ArrowLeft', True)
        self.key('Backspace')
        self.key('Enter')
        self.assertEqual(n.value, u'一二三四一')
        self.assertFalse(self.root.getSelection())

    def test_unicode_maxlength_and_readonly(self):
        n = self.field(u'ae\u0301', 'input', maxLength=4)
        self.key('Backspace')
        self.assertEqual(n.value, u'a')
        self.root.insertText(u'乙丙丁戊\n')
        self.assertEqual(n.value, u'a乙丙丁')
        n.setSelectionRange(1, 3, 'backward')
        self.root.insertText(u'中')
        self.assertEqual(n.value, u'a中丁')
        self.root.render(React.h('input', {'key': 'new', 'readOnly': True, 'defaultValue': 'read'}))
        n = self.root.querySelector('input')
        n.focus()
        n.select()
        self.key('x', ctrl=True)
        self.key('Delete')
        self.root.insertText('write')
        self.assertEqual(n.value, 'read')
        self.assertEqual(self.root.getSelection(), 'read')
        self.assertEqual(len(self.root._editors), 1)

    def test_password_has_no_copy_or_cut(self):
        n = self.field('secret', 'input', type='password')
        n.select()
        self.key('x', ctrl=True)
        self.assertEqual(n.value, 'secret')
        self.assertEqual(self.root.getSelection(), '')
        self.assertEqual(self.root._clipboard, '')

    def test_caret_does_not_create_a_control_per_character(self):
        n = self.field('abc', 'input')
        before = [c[1] for c in Frame(self.root._tree.document).commands]
        for i in range(20):
            self.key('Home')
            self.key('End')
        after = [c[1] for c in Frame(self.root._tree.document).commands]
        self.assertEqual(before, after)
        self.assertFalse(self.changes)
        self.root.insertText('abcdefg'*7)
        self.assertGreater(self.root._editor(n).left, 0)
        self.key('Home')
        self.assertEqual(self.root._editor(n).left, 0)

    def test_native_preedit_and_shortcuts(self):
        n = self.field('abc')
        class Input(object):
            raw = 'Z'
            def SetEditText(self, value):
                self.raw = value
            def GetEditText(self):
                return self.raw
        class Fake(object):
            pass
        v = Renderer.__new__(Renderer)
        v.root, v._visible, v._prefix, v._echoTicks = self.root, True, u'', 0
        v._buffer = u''
        c = Fake()
        c.control = Input()
        v._selected, v.inputs = c, {n.key: c}
        v._key({'key': '37', 'isDown': '1'})
        self.assertEqual(n.value, 'abcZ')
        self.assertEqual(n.selectionStart, 3)
        v._key({'key': '8', 'isDown': '1'})
        self.assertEqual(n.value, 'abZ')
        v._key({'key': '13', 'isDown': '1'})
        self.assertEqual(n.value, 'ab\nZ')
        v._echo, v._echoTicks = 'XYZ', 3
        c.control.raw = 'XYZ'
        v._readInput()
        self.assertEqual(n.value, 'ab\nZ')
        v._buffer = v._prefix = u' '
        c.control.raw = ''
        v._readInput()
        self.assertEqual(n.value, 'abZ')

    def test_incremental_ime_and_no_hover_select(self):
        from behavior.scripts.FormUI.react._native import _inserted
        self.assertEqual(_inserted(u'请问', u'请问你好'), u'你好')
        self.assertEqual(_inserted(u'请问', u'你好请问'), u'你好')
        self.assertEqual(_inserted(u'你好', u'你好你好'), u'你好')
        self.assertEqual(_inserted(u'前后', u'前你好后'), u'你好')
        self.assertFalse(_inserted(u'你好', u'你'))
        n = self.field()
        class Box(object):
            def GetEditText(self):
                return self.raw
        view = Renderer.__new__(Renderer)
        view.root, view._prefix, view._buffer, view._echoTicks = self.root, u'', u'', 0
        proxy = Box()
        proxy.control = Box()
        view._selected, view.inputs = proxy, {n.key: proxy}
        self.root.dispatch('down', *n.matrix.point(4, 6))
        for value in (u'请问', u'请问', u'请问你好', u'请问你好'):
            proxy.control.raw = value
            view._readInput()
        self.assertEqual(n.value, u'请问你好')
        self.assertEqual(self.changes, [u'请问', u'请问你好'])
        self.assertIsNone(self.root._editDrag)
        self.assertIsNone(self.root._capture)
        self.root.dispatch('move', *n.matrix.point(1, 5))
        self.assertFalse(self.root.getSelection())

    def test_positioned_flex_and_implicit_grid(self):
        self.root.render('<div id="box"><i></i></div><div id="grid"><b></b></div>',
                         '#box {position:relative;display:flex;align-items:center;width:120px;height:24px}'
                         'i {position:absolute;right:6px;width:8px;height:8px}'
                         '#grid {display:inline-grid;place-content:center;width:12px;height:12px}'
                         'b {width:8px;height:8px}')
        self.assertEqual(self.root.querySelector('i').y, 8)
        self.assertEqual(self.root.querySelector('b').x, 2)
        self.assertEqual(self.root.querySelector('b').y, 2)

    def test_table_actual_content_alignment(self):
        self.root.render('<table><tr><td>甲</td><td style="vertical-align:bottom">乙</td></tr></table>',
                         'td {height:30px; font-size:10px; padding:0; border:0;}')
        a, b = self.root.querySelectorAll('td')
        self.assertAlmostEqual(a.children[0].y + a.children[0].height / 2., a.height / 2.)
        self.assertAlmostEqual(b.children[0].y + b.children[0].height, b.height)


if __name__ == '__main__':
    unittest.main()
