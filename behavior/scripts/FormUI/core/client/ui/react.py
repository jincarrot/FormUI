# -*- coding: utf-8 -*-
import mod.client.extraClientApi as c

from ...utils.ui import getTopScreenNode


ScreenNode = c.GetScreenNodeCls()


def _readMarker(marker):
    # 网易 3.10 首次读取隐藏的 label 时可能得到空串。标签在屏外，同帧取完后恢复隐藏。
    label = marker.asLabel()
    source = label.GetText()
    if source or marker.GetVisible():
        return source
    marker.SetVisible(True, False)
    try:
        return label.GetText()
    finally:
        marker.SetVisible(False, False)


class Screen(ScreenNode):
    """独立界面和导出界面共用生命周期，HUD 不操作界面栈。"""

    def __init__(self, namespace, name, params):
        ScreenNode.__init__(self, namespace, name, params)
        self.root = params['reactRoot']
        self.root._owner = self
        self._interface = params.get('reactUI')
        self._props = params.get('reactProps')
        self._hud = bool(self._interface and self._interface.isHud)
        self._closing = self.root.closed

    def Create(self):
        if self.root.closed:
            return
        panel = self.GetBaseUIControl('/panel')
        if self._interface:
            marker = self.GetBaseUIControl('/panel/react_data')
            if not panel or not marker:
                self.root._warn('找不到 /panel/react_data，请检查导出的 JSON UI。')
                self.root.close()
                return
            try:
                source = _readMarker(marker)
                controller = self._interface.controller
                if controller is not None:
                    from ....react._compiled import read, view
                    data = read(source, self._interface.namespace)
                    self.root.render(*view(controller, self._props, data, self.root.options))
                    self.root._mount(self, panel, data['slots'])
                else:
                    from ....react._program import Program
                    from ....react import createElement
                    program = Program(source)
                    self.root.render(createElement(program.view, self._props), program.css)
                    self.root._mount(self, panel)
            except (ValueError, KeyError, IndexError, TypeError, RuntimeError, OverflowError) as error:
                self.root._warn('React 界面数据无法加载：%s' % error)
                self.root.close()
            return
        self.root._mount(self, panel)

    def requestClose(self):
        self._closing = True

    def Update(self):
        visible = self._hud or getTopScreenNode() is self
        if self._closing and visible:
            self._closing = False
            if self._hud:
                self.SetRemove()
            else:
                c.PopScreen()
        else:
            self.root.tick(visible)

    def Destroy(self):
        if self._interface and self._interface.root is self.root:
            self._interface.root = None
        self._interface = self._props = None
        self.root._dispose(True)
        destroy = getattr(ScreenNode, 'Destroy', None)
        if destroy is not None:
            destroy(self)
