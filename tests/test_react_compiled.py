# -*- coding: utf-8 -*-
"""用原生控件替身回放真实展示页，核对两条加载路径和 SDK 调用次数。"""
import io
import json
import os
import sys
import types
import unittest

from behavior.scripts import react_showcase as showcase
from behavior.scripts.FormUI import react as React
from behavior.scripts.FormUI.react import _compiled


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEPS = ('tab0', 'tab1', 'plus', 'tab2', 'columns', 'tab4', 'tab5', 'tab6', 'tab7', 'tab3')


def load(path):
    with io.open(os.path.join(ROOT, path), encoding='utf8') as stream:
        return json.load(stream)


class Native(object):
    def __init__(self, path, template, config=None):
        config = config or {}
        self.path = path
        self.template = template
        self.visible = config.get('visible', True)
        self.children = {}
        self.text = config.get('text', u'')
        self.values = {}
        self.callbacks = {}
        for child in config.get('controls', ()):
            key, settings = next(iter(child.items()))
            name, _, kind = key.partition('@')
            self.children[name] = Native(path + '/' + name, kind or settings.get('type'), settings)

    def GetChildByPath(self, path):
        child = self
        for name in path.strip('/').split('/'):
            child = child.children.get(name)
            if child is None:
                return None
        return child

    def GetPath(self):
        return self.path

    def GetGlobalPosition(self):
        return 0., 0.

    def GetSize(self):
        return self.values.get('SetSize', (520., 256.))

    def SetVisible(self, value, refresh=True):
        self.visible = value

    def SetEditText(self, value):
        self.text = value

    def GetText(self):
        return self.text

    GetEditText = GetText

    def RenderEntity(self, params):
        self.entity = params['entity_identifier']
        return True

    def __getattr__(self, attr):
        if attr.startswith('as'):
            return lambda: self
        if attr.startswith('SetButtonTouch'):
            def bind(callback):
                if attr in self.callbacks:
                    raise AssertionError('duplicate callback')
                self.callbacks[attr] = callback
            return bind
        if attr in ('SetSize', 'SetLayer', 'SetPosition', 'SetClipsChildren', 'Rotate', 'SetSprite',
                    'SetAlpha', 'SetSpriteUV', 'SetSpriteUVSize', 'SetSpriteColor', 'SetUiItem',
                    'SetEditTextMaxLength', 'AddTouchEventParams'):
            def update(value, *args):
                self.values[attr] = (value,) + args if attr == 'SetUiItem' else value
                return True
            return update
        raise AttributeError(attr)


class ScreenNode(object):
    def __init__(self, namespace, name, params):
        self.api = sys.modules['mod.client.extraClientApi']
        self.created = []
        self.uniforms = {}
        self.focus = None
        self.now = 0.
        params['reactRoot']._timeline.clock = lambda: self.now
        data = self.api.documents.get(name, {})
        body = data.get('content@fui.embedded_root', data.get('content'))
        self.panel = Native('/panel', 'panel', body)

    def GetBaseUIControl(self, path):
        if path == '/panel':
            return self.panel
        if path.startswith('/panel/'):
            return self.panel.GetChildByPath(path[6:])

    def CreateChildControl(self, template, name, parent, refresh=True):
        self.created.append(template)
        control = Native(parent.path + '/' + name, template)
        parent.children[name] = control
        return control

    def RemoveChildControl(self, native):
        path, name = native.path.rsplit('/', 1)
        del self.GetBaseUIControl(path).children[name]

    def UpdateScreen(self):
        pass

    def SetSelectControl(self, path, active):
        self.focus = path if active else None

    def SetRemove(self):
        self.api.PopScreen()

    def settle(self):
        for i in range(100):
            if self.root._renderer._pending is None:
                return i
            self.Update()
        raise AssertionError('pending frame')

    def snapshot(self):
        self.settle()
        view = self.root._renderer
        keys = dict((id(control.native), key) for key, control in view.controls.items())
        state = {}
        for key, control in view.controls.items():
            native = control.native
            if native.template != 'fui_react.' + _compiled.template(control.kind):
                raise AssertionError(native.template)
            if not native.visible:
                raise AssertionError('hidden active control')
            uniforms = None
            if key in view.labels:
                uniforms = tuple(self.uniforms[native.entity, i] for i in range(1, 5))
            state[key] = keys.get(id(control.parent)), dict(native.values), uniforms
        for pool in view._pool.values():
            if any(control.native.visible for control in pool):
                raise AssertionError('visible pooled control')
        return state, tuple(n.key for n in self.root._targets), tuple(effect.values for effect in view.glass)

    def click(self, name):
        node = self.root.getElementById(name)
        x, y = node.matrix.point(node.width / 2., node.height / 2.)
        button = self.root._renderer.controls[node.key, 'button', 0].native
        for suffix in ('Down', 'Up'):
            button.callbacks['SetButtonTouch' + suffix + 'Callback']({'TouchPosX': x, 'TouchPosY': y})
            self.Update()
            self.settle()


class CompiledTests(unittest.TestCase):
    def setUp(self):
        self.listeners = []
        self.screen = None
        self.saved = {}
        for name in ('mod', 'mod.client', 'mod.client.extraClientApi'):
            self.saved[name] = sys.modules.get(name)
            sys.modules[name] = types.ModuleType(name)
        api = sys.modules['mod.client.extraClientApi']
        self.api = api
        sys.modules['mod'].client = sys.modules['mod.client']
        sys.modules['mod.client'].extraClientApi = api
        api.documents = {}
        api.GetSystem = lambda *args: self
        api.GetScreenNodeCls = lambda: ScreenNode
        api.GetTopUINode = lambda: self.screen
        api.GetEngineCompFactory = lambda: self
        api.GetEngineNamespace = api.GetEngineSystemName = api.GetLevelId = lambda: 'test'
        api.GetPlatform = lambda: 0
        api.RegisterUI = lambda *args: True
        api.CreateUI = api.PushScreen = self.show
        api.PopScreen = self.close
        self.addCleanup(self.restore)

    def restore(self):
        if self.screen:
            self.close()
        for name, saved in self.saved.items():
            if saved is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = saved
        self.assertFalse(self.listeners)

    def show(self, namespace, name, params):
        from behavior.scripts.FormUI.core.client.ui.react import Screen
        self.screen = Screen(namespace, name, params)
        self.screen.Create()
        return self.screen

    def close(self):
        self.screen.Destroy()
        self.screen = None

    def ListenForEvent(self, *args):
        self.listeners.append(args)

    def UnListenForEvent(self, *args):
        self.listeners.remove(args)

    def CreateActorRender(self, target):
        return self

    CreatePostProcess = CreateActorRender

    def SetEntityUIExtraUniforms(self, name, index, value):
        self.screen.uniforms[name, index] = value
        return True

    def GetPostProcessOrder(self):
        return []

    def SetParameter(self, *args):
        return True

    AddPostProcess = SetEnableByName = SetParameter

    def register(self, name, ui, controller):
        self.api.documents['react_screen_' + name] = ui
        self.api.documents['react_hud_' + name] = ui
        React.registerUI(name, ui['namespace'], controller=controller)

    def play(self):
        screen = self.screen
        waits = screen.settle()
        initial = len(screen.created)
        snapshots = [screen.snapshot()]
        for name in (None,) + STEPS:
            if name:
                screen.click(name)
                snapshots.append(screen.snapshot())
            screen.now += .5
            screen.Update()
            snapshots.append(screen.snapshot())
        screen.panel.SetSize((600., 330.))
        screen.Update()
        snapshots.append(screen.snapshot())
        self.assertEqual(screen.root.warnings, [])
        self.close()
        return snapshots, (initial, waits, len(screen.created))

    def test_showcase(self):
        React.show(showcase.Showcase, showcase.STYLE)
        dynamic, cost = self.play()
        self.assertGreater(cost[1], 0)
        ui = load('resource/ui/formui_generated/react/fui_showcase.json')
        self.register('fui_showcase', ui, showcase.Showcase)
        showcase.show()
        compiled, after = self.play()
        self.assertEqual(len(dynamic), len(compiled))
        for first, second in zip(dynamic, compiled):
            self.assertEqual(first, second)
        self.assertEqual(after, (0, 0, 0))

    def test_previous_export_and_close(self):
        ui = load('tools/react_ui/example/fui_profile.json')
        self.register('profile', ui, None)
        root = React.showUI('profile', isHud=True)
        self.assertFalse(root.closed)
        self.assertTrue(React.closeUI('profile'))
        self.screen.Update()
        self.assertIsNone(self.screen)
        self.assertFalse(React.closeUI('profile'))

    def test_controller_editor_and_growth(self):
        starts = []
        class Editor(React.UI):
            css = 'textarea {width: 130px; height: 60px}'
            def render(self, props):
                React.useEffect(lambda: starts.append(self), [])
                return React.h('textarea', {'id': 'editor', 'defaultValue': props['text']})

        ui = load('resource/ui/formui_generated/react/fui_showcase.json')
        self.register('editor', ui, Editor)
        with self.assertRaises(ValueError):
            React.registerUI('editor', 'fui_showcase', controller=showcase.Showcase)
        for hud in (True, False):
            root = React.showUI('editor', isHud=hud, props={'text': u'初值'})
            self.screen.settle()
            self.assertIn('fui_react.multiline_input', self.screen.created)
            node = root.getElementById('editor')
            node.focus()
            self.screen.Update()
            self.assertTrue(self.screen.focus)
            node.select()
            root.insertText(u'新的文字\n第二行')
            self.screen.Update()
            self.assertEqual(node.value, u'新的文字\n第二行')
            self.assertTrue(root._renderer.labels)
            root.keyDown('z', False, {'ctrlKey': True})
            self.assertEqual(node.value, u'初值')
            self.assertTrue(React.closeUI('editor'))
            self.screen.Update()
            self.assertIsNone(self.screen)
        self.assertEqual(len(starts), 2)
        self.assertIsNot(starts[0], starts[1])
