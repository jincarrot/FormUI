# -*- coding: utf-8 -*-
"""Python 预编译界面与 JSX 导出界面共用当前客户端的注册表。"""
import re

from ..core.config import Namespace
from ..core.utils.environment import getClientSystem
from ..core.utils.ui import STRING_TYPES
from ._element import nativeText, textValue
from ._root import Root


def _name(value):
    if not isinstance(value, STRING_TYPES) or not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]{0,63}\Z', value):
        raise ValueError('界面名称和命名空间只能使用字母、数字、下划线，且不能以数字开头。')
    return nativeText(textValue(value))


class _Interface(object):

    def __init__(self, name, namespace, controller=None):
        self.name = name
        self.namespace = namespace
        self.controller = controller
        self.keys = ('react_screen_' + name, 'react_hud_' + name)
        self.registered = set()
        self.root = None
        self.isHud = False

    def register(self, path):
        import mod.client.extraClientApi as c
        for key, suffix in zip(self.keys, ('.screen', '.hud')):
            if key in self.registered:
                continue
            if c.RegisterUI(Namespace, key, path, self.namespace + suffix) is False:
                raise RuntimeError('无法注册导出的 React 界面 %s%s。' % (self.namespace, suffix))
            self.registered.add(key)

    def show(self, isHud, props, options):
        import mod.client.extraClientApi as c
        if self.root is not None:
            if self.root.closed:
                raise RuntimeError('界面 %s 正在关闭，请在销毁后重新打开。' % self.name)
            if self.isHud != isHud:
                raise RuntimeError('请关闭 %s 后再切换 HUD 模式。' % self.name)
            return self.root
        root = self.root = Root(options=options)
        self.isHud = isHud
        params = {'reactRoot': root, 'reactUI': self, 'reactProps': props, 'isHud': int(isHud)}
        try:
            if isHud:
                screen = c.CreateUI(Namespace, self.keys[1], params)
            else:
                screen = c.PushScreen(Namespace, self.keys[0], params)
            if not screen:
                raise RuntimeError('无法打开界面 %s，请检查 ui/_ui_defs.json。' % self.name)
        except Exception:
            self.root = None
            root.close()
            raise
        return root


def _registry(system):
    if not hasattr(system, '_reactInterfaces'):
        system._reactInterfaces = {}
    return system._reactInterfaces


def registerUI(name, namespace=None, controller=None):
    """传入函数组件或 UI 子类绑定预编译界面。省略 controller 时读取旧版 JSX 指令。"""
    name = _name(name)
    namespace = _name(name if namespace is None else namespace)
    if controller is not None and not callable(controller):
        raise TypeError('controller 需要传入函数组件或 React.UI 子类。')
    system = getClientSystem()
    registry = _registry(system)
    item = registry.get(name)
    if item is None:
        registry[name] = item = _Interface(name, namespace, controller)
    elif item.namespace != namespace or item.controller != controller:
        raise ValueError('界面 %s 已绑定到 %s，请检查命名空间和控制器。' % (name, item.namespace))
    path = system.__class__.__module__.rsplit('.', 1)[0] + '.ui.react.Screen'
    item.register(path)


def showUI(name, isHud=False, props=None, options=None):
    """打开已注册的界面。第二个参数也可以传 {'isHud': True, 'props': {...}}。"""
    if isinstance(isHud, dict):
        params = isHud
        isHud = params.get('isHud', False)
        props = params.get('props', props)
        options = params.get('options', options)
    if isHud not in (0, 1) or (props is not None and not isinstance(props, dict)):
        raise ValueError('isHud 应为布尔值，props 应为字典。')
    item = _registry(getClientSystem()).get(_name(name))
    if item is None or len(item.registered) != 2:
        raise ValueError('请先用 React.registerUI 注册界面 %s。' % name)
    return item.show(bool(isHud), dict(props or {}), options)


def closeUI(name):
    """仅关闭指定界面。不存在或已经关闭时返回 False。"""
    item = _registry(getClientSystem()).get(_name(name))
    if item is None or item.root is None or item.root.closed:
        return False
    item.root.close()
    return True
