# -*- coding: utf-8 -*-
from mod.common.mod import Mod

@Mod.Binding(name="FormUI", version="0.0.1")
class FormUI(object):
    @Mod.InitServer()
    def initServer(self):
        from .FormUI import lib

    @Mod.InitClient()
    def initClient(self):
        from .FormUI import lib
