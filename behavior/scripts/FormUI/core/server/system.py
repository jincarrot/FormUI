# -*- coding: utf-8 -*-
import mod.server.extraServerApi as s
from ..config import Namespace, SystemNameClient
from ..utils.request import RequestProcesser

ServerSystem = s.GetServerSystemCls()

class Server(ServerSystem):

    def __init__(self, namespace, systemName):
        ServerSystem.__init__(self, namespace, systemName)
        from ..general.managers.observable import ObservableManager
        from ..general.managers.form import FormManager
        from ..general.managers.control import ControlManager
        from ..general.screen import Screen
        self.observableManager = ObservableManager()
        self.formManager = FormManager()
        self.controlManager = ControlManager()
        self.screen = Screen()
        self.listenEvents()
        self.__nextTaskId = 0
        self.__requestFunctions = {}

    def request(self, dataId, target):
        self.NotifyToClient(target, "requestData", {
            "taskId": self.__nextTaskId,
            "dataId": dataId
        })
        processer = RequestProcesser(self.__nextTaskId)
        self.__nextTaskId += 1
        return processer.getReturn()

    def registerRequest(self, requestId, callback):
        self.__requestFunctions[requestId] = callback

    def onRequest(self, data):
        self.NotifyToClient(data['playerId'], "returnData%s" % data['taskId'], {"value": self.__requestFunctions.get(data['dataId'])(data['playerId'])})

    def listenEvents(self):
        self.ListenForEvent(Namespace, SystemNameClient, "requestData", self, self.onRequest)
        self.ListenForEvent(Namespace, SystemNameClient, "buttonTriggerCallback", self, self.onButtonTrigger)
        self.ListenForEvent(Namespace, SystemNameClient, "applyObservableUpdate", self, self.applyObservableUpdate)
        self.ListenForEvent(Namespace, SystemNameClient, "setDefaultStyle", self, self.setDefaultStyle)
        self.ListenForEvent(Namespace, SystemNameClient, 'requestControls', self, self.onRequestControls)

    def onRequestControls(self, data):
        for registration in self.controlManager.getRegisteredData():
            self.NotifyToClient(data['playerId'], 'registerControl', registration)

    def onButtonTrigger(self, data):
        form = self.formManager.get(data['formId'])
        if form:
            callback = form._btnCallbacks.get(data['callbackId'])
            if callback:
                callback(data['playerId'])

    def applyObservableUpdate(self, data):
        observable = self.observableManager.get(data['obId'])
        if observable is not None:
            observable._onUpdate(data['value'])

    def setDefaultStyle(self, data):
        self.screen.setDefaultStyle(data['controlType'], data['style'])
