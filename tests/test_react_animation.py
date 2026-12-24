# -*- coding: utf-8 -*-
"""使用手动时钟检查 CSS 动画，不依赖游戏或 sleep。"""
import math
import unittest

from behavior.scripts.FormUI import react as React
from behavior.scripts.FormUI.react._paint import Frame
from behavior.scripts import react_showcase


h = React.createElement


class AnimationTests(unittest.TestCase):

    def setUp(self):
        self.now = 0.0
        self.root = React.Root((520, 256))
        self.root._timeline.clock = lambda: self.now
        self.addCleanup(self.root.unmount)

    def tick(self, now, visible=True):
        self.now = now
        self.root.tick(visible)

    def click(self, name):
        node = self.root.getElementById(name)
        x, y = node.matrix.point(node.width * .5, node.height * .5)
        self.assertIs(self.root.hitTest(x, y), node)
        self.root.dispatch('down', x, y)
        self.root.dispatch('up', x, y)

    def test_keyframes_hit_test_and_state(self):
        calls = []

        def App(props):
            count, setCount = React.useState(0)
            calls.append(count)
            return h('button', {'id': 'test', 'onClick': lambda event: setCount(count + 1)}, str(count))

        self.root.render(App, """
            button { margin: 45px; width: 90px; animation: move 2s linear infinite alternate; }
            @keyframes move {
                from { transform: translateX(0) rotate(0deg); }
                to { transform: translateX(160px) rotate(30deg); }
            }
        """)
        self.tick(1)
        node = self.root.getElementById('test')
        self.assertAlmostEqual(node.matrix.b, math.sin(math.radians(15)))
        self.assertIsNone(self.root.hitTest(*node.bounds[:2]))
        self.assertIsNone(self.root.hitTest(50, 50))
        self.assertEqual(calls, [0])
        self.click('test')
        self.assertEqual(calls, [0, 1])
        self.tick(3)
        self.assertEqual(node.bounds, self.root.getElementById('test').bounds)

    def test_transition_reversal_and_inheritance(self):
        def update(width, tint):
            self.root.render(h('div', {'style': {'width': width, 'color': tint,
                             'transition': 'width 1s linear, color 1s linear'}}, 'text'))
            return self.root.querySelector('div')

        update(80, '#000')
        node = update(160, '#fff')
        self.tick(.5)
        self.assertEqual(node.width, 120)
        self.assertEqual(node.children[0].style['color'], (.5, .5, .5, 1.0))
        node = update(60, '#000')
        self.assertEqual(node.width, 120)
        self.tick(1)
        self.assertEqual(node.width, 90)
        self.tick(2)
        self.assertEqual(node.width, 60)
        self.assertFalse(self.root._timeline.active)

    def test_delay_pause_fill_and_removal(self):
        css = """
            @media (min-width: 400px) {
                @keyframes fade { 0% { opacity: 0; } 100% { opacity: 1; } }
            }
            div { animation: fade 1s steps(4, end) .25s 2 alternate both; }
        """
        def update(mode):
            self.root.render(h('div', {'style': {'animationPlayState': mode}}), css)
            return self.root.querySelector('div')

        node = update('running')
        self.assertEqual(node.style['opacity'], 0)
        self.tick(.9)
        self.assertEqual(node.style['opacity'], .5)
        node = update('paused')
        self.tick(6)
        self.assertEqual(node.style['opacity'], .5)
        node = update('running')
        self.tick(6.2, False)
        self.tick(8)
        self.assertEqual(node.style['opacity'], .75)
        self.tick(10)
        self.assertEqual(node.style['opacity'], 0)
        self.assertFalse(self.root._timeline.active)
        self.root.render(None)
        self.assertFalse(self.root._timeline.motions)

    def test_showcase(self):
        self.root.render(react_showcase.Showcase, react_showcase.STYLE)
        for index, name in enumerate(('tab0', 'pause', 'tone2', 'speed2', 'replay', 'tab1', 'counter',
                                      'angle0', 'reset', 'tab2', 'columns', 'planet3', 'next', 'tab0')):
            self.tick(index + 1)
            commands = Frame(self.root._tree.document).commands
            self.assertLessEqual(sum(cmd[1] in ('run', 'surface') for cmd in commands), 64)
            self.click(name)
        self.tick(16)
        self.click('close')
        self.assertTrue(self.root.closed)
        self.assertFalse(self.root._timeline.active)

    def test_rotating_counter_and_reused_controls(self):
        from behavior.scripts.FormUI.react._native import _Control

        class Image(object):
            def SetPosition(self, position):
                pass

            def Rotate(self, angle):
                self.angle = angle

        self.root.render(react_showcase.Showcase, react_showcase.STYLE)
        self.click('tab0')
        self.tick(.5)
        self.assertTrue(self.root._static)
        orbit = self.root.querySelector('.motion')
        self.click('speed2')
        self.assertAlmostEqual(orbit.matrix.a, self.root.querySelector('.motion').matrix.a)
        self.click('tab1')
        self.tick(1)
        button = self.root.getElementById('counter')
        frame = Frame(self.root._tree.document)
        command = next(item for item in frame.commands if item[0][0] == button.key and item[1] == 'image')
        geometry, data = command[3:]
        control = _Control.__new__(_Control)
        control.native = control.control = Image()
        control.kind, control.data, control.layer = 'image', data, 1
        control.geometry = (None, geometry[2:4], 0)
        control.update(geometry, data, 1, (0, 0))
        self.assertAlmostEqual(control.native.angle, -15)
        self.assertAlmostEqual(button.children[0].matrix.b, math.sin(math.radians(15)))
        self.click('angle0')
        self.tick(1.4)
        self.assertAlmostEqual(self.root.getElementById('counter').matrix.b, -button.matrix.b)

    def test_pause_all_orbits_and_keep_button_background(self):
        self.root.render(react_showcase.Showcase, react_showcase.STYLE)
        self.click('tab0')
        self.tick(1)
        self.click('pause')
        self.tick(2)
        self.assertFalse(self.root._timeline.active)
        positions = [node.bounds for node in self.root.querySelectorAll('.motion')]
        self.tick(8)
        self.assertEqual(positions, [node.bounds for node in self.root.querySelectorAll('.motion')])
        self.click('pause')
        self.tick(9)
        self.assertNotEqual(positions, [node.bounds for node in self.root.querySelectorAll('.motion')])
        tab = self.root.getElementById('tab1')
        point = tab.matrix.point(25, 10)

        def controls():
            return [item[0] for item in Frame(self.root._tree.document).commands if item[0][0] == tab.key]

        before = controls()
        self.root.dispatch('down', *point)
        self.tick(9.2)
        self.assertEqual(before, controls())
        self.root.dispatch('up', *point)
        self.assertIsNotNone(self.root.getElementById('counter'))
