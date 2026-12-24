# -*- coding: utf-8 -*-
import mod.client.extraClientApi as clientApi


ClientSystem = clientApi.GetClientSystemCls()


class ShowcaseClient(ClientSystem):
    def __init__(self, namespace, systemName):
        ClientSystem.__init__(self, namespace, systemName)
        self.showcase = None
        self.timer = None
        self.game = clientApi.GetEngineCompFactory().CreateGame(clientApi.GetLevelId())
        self.ListenForEvent(namespace, 'ShowcaseServer', 'showShowcase', self, self.onShow)

    def onShow(self, args):
        if self.timer is not None or (self.showcase and not self.showcase.closed):
            return
        # 等聊天界面处理完回车并退出，再压入展示页。
        self.timer = self.game.AddTimer(.1, self.show)

    def show(self):
        from . import react_showcase
        self.timer = None
        self.showcase = react_showcase.show()

    def Destroy(self):
        if self.timer is not None:
            self.game.CancelTimer(self.timer)
            self.timer = None
        self.UnListenForEvent('FormUIExample', 'ShowcaseServer', 'showShowcase', self, self.onShow)
        self.showcase = None
