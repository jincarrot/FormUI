# -*- coding: utf-8 -*-
"""物品控件。显式属性优先于背包物品字典，HTML 属性名会转为小写。"""
import json

from ..core.utils.ui import STRING_TYPES
from ._element import nativeText, textValue
from ._values import clamp, number


def _nativeData(value):
    if isinstance(value, STRING_TYPES):
        return nativeText(textValue(value))
    if isinstance(value, dict):
        return dict((_nativeData(key), _nativeData(item)) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return type(value)(_nativeData(item) for item in value)
    return value


class Item(object):

    def __init__(self, props):
        stack = props.get('item')
        if isinstance(stack, STRING_TYPES):
            stack = {'newItemName': stack}
        if stack is None:
            stack = {}
        if not isinstance(stack, dict):
            raise TypeError('item 应为物品标识或物品信息字典。')

        def read(*names):
            for data in (props, stack):
                for key in names:
                    if key in data:
                        return data[key]
                    if key.lower() in data:
                        return data[key.lower()]

        self.params = None
        self.count = int(number(read('count'), 1))
        self.durability = None
        name = read('newItemName', 'itemName', 'src')
        if self.count <= 0 or not name or name in ('air', 'minecraft:air'):
            return
        if not isinstance(name, STRING_TYPES):
            raise TypeError('itemName 应为物品标识字符串。')

        aux = int(number(read('newAuxValue', 'auxValue')))
        enchanted = read('isEnchanted')
        if enchanted is None:
            enchanted = read('enchantData') or read('modEnchantData')
        elif isinstance(enchanted, STRING_TYPES):
            enchanted = enchanted.lower() not in ('false', '0', 'no', 'off')
        self.params = (nativeText(textValue(name)), aux, bool(enchanted))
        userData = read('userData')
        if isinstance(userData, STRING_TYPES):
            userData = json.loads(userData)
        if userData is not None:
            if not isinstance(userData, dict):
                raise TypeError('物品 userData 应为字典。')
            self.params += (_nativeData(userData),)

        remaining = number(read('durability'), None)
        maximum = number(read('maxDurability'))
        if remaining is not None and maximum > 0:
            self.durability = clamp(remaining / maximum)
