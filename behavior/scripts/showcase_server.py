# -*- coding: utf-8 -*-
import mod.server.extraServerApi as serverApi


ServerSystem = serverApi.GetServerSystemCls()


class ShowcaseServer(ServerSystem):
    def __init__(self, namespace, systemName):
        ServerSystem.__init__(self, namespace, systemName)
        self.ListenForEvent(serverApi.GetEngineNamespace(), serverApi.GetEngineSystemName(),
                            'ServerChatEvent', self, self.onChat)

    def onChat(self, args):
        if args.get('cancel') or args.get('message', '').strip() != 'test':
            return
        args['cancel'] = True
        self.NotifyToClient(args['playerId'], 'showShowcase', {})
