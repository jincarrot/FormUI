# -*- coding: utf-8 -*-
"""客户端声明式 UI。使用时可写 from .FormUI import react as React。"""
from ._element import Element, Fragment, createElement, html, fromTree
from ._component import Ref, useState, useEffect, useRef, useObservable
from ._layout import Node
from ._events import Event
from ._root import Root
from ._compiled import UI
from ._registry import registerUI, showUI, closeUI

h = createElement


def createRoot(parent, screenNode=None, options=None):
    """挂到 UIStructure 控件、Custom 创建参数，或指定 ScreenNode 的原生控件。"""
    if screenNode is None:
        if hasattr(parent, 'screenNode'):
            screenNode, parent = parent.screenNode, parent.control
        elif hasattr(parent, '_base'):
            screenNode, parent = parent._root, parent._base
    if screenNode is None or parent is None:
        raise ValueError("需要传入 UIStructure 控件、Custom 创建参数或原生控件和 screenNode。")
    root = Root(options=options)
    root._mount(screenNode, parent)
    return root


def render(element, parent, css='', screenNode=None, options=None):
    """直接挂载组件或 HTML，后续使用返回值的 render 更新。"""
    root = createRoot(parent, screenNode, options)
    try:
        return root.render(element, css)
    except Exception:
        root.unmount()
        raise


def show(element, css='', options=None):
    """UiInitFinished 后在客户端打开独立界面。"""
    import mod.client.extraClientApi as c
    from ..core.utils.environment import getClientSystem
    from ..core.config import Namespace
    system = getClientSystem()
    if not getattr(system, '_reactRegistered', False):
        path = system.__class__.__module__.rsplit('.', 1)[0] + '.ui.react.Screen'
        c.RegisterUI(Namespace, 'react', path, 'fui_react.screen')
        system._reactRegistered = True
    if isinstance(element, type) and issubclass(element, UI):
        from ._compiled import view
        element, css, options = view(element, {}, {'css': css}, options)
    root = Root(options=options).render(element, css)
    screen = c.PushScreen(Namespace, 'react', {'reactRoot': root})
    if not screen:
        root.unmount()
        raise RuntimeError("无法打开 FormUI React 界面。")
    return root
