# -*- coding: utf-8 -*-
from .environment import getSystem, isServer
from ..config import *

class RequestProcesser:

    def __init__(self, taskId):
        self.taskId = taskId
        self.data = None
        getSystem().ListenForEvent(Namespace, SystemNameClient if isServer() else SystemNameServer, "returnData%s" % self.taskId, self, self.receive)

    def receive(self, data):
        self.data = data['value']

    def getReturn(self):
        while self.data is None:
            pass
        return self.data
