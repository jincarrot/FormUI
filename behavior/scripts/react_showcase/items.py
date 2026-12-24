# -*- coding: utf-8 -*-
"""用背包物品字典显示图标，数量和耐久可以单独更新。"""
from ..FormUI import react as React
from .controls import h, box, circle, button, options, actions


_ITEMS = (
    (u'钻石', 'minecraft:diamond', '#7eefe1'),
    (u'钻石镐', 'minecraft:diamond_pickaxe', '#b9a6ff'),
    (u'金苹果', 'minecraft:golden_apple', '#ffda83'),
)


def Items(props):
    index, setIndex = React.useState(0)
    level, setLevel = React.useState(1)
    enchanted, setEnchanted = React.useState(True)
    name, identifier, tint = _ITEMS[index]
    tool = index == 1
    stack = {'newItemName': identifier, 'newAuxValue': 0, 'count': 1 if tool else (1, 16, 64)[level]}
    if tool:
        stack['durability'] = (10, 55, 100)[level]

    def nextItem(event):
        setIndex((index + 1) % len(_ITEMS))

    return h(React.Fragment, None,
        h('div', {'className': 'stage'},
            box('caption', 12, 10, 160, 12, '07   /   ITEMS'),
            circle(120, 81, 118, tint + '0c'),
            circle(120, 81, 96, tint + '18'),
            h('item', {'id': 'previewItem', 'item': stack, 'maxDurability': 100,
                       'isEnchanted': enchanted, 'onClick': nextItem,
                       'style': {'position': 'absolute', 'left': 84, 'top': 45,
                                 'width': 72, 'height': 72, 'fontSize': 15}}),
            box('', 0, 143, 239, 17, name, textAlign='center', color=tint, fontSize=12)),
        h('div', {'className': 'side'},
            box('title', 0, 0, 153, 22, u'物品渲染'),
            box('muted', 0, 30, 153, 12, u'物品类型'),
            options('itemType', [item[0] for item in _ITEMS], index, setIndex, 45),
            box('muted', 0, 80, 153, 12, u'剩余耐久' if tool else u'堆叠数量'),
            options('itemLevel', ('10%', '55%', '100%') if tool else ('1', '16', '64'), level, setLevel, 95),
            actions(button('glint', u'关闭附魔效果' if enchanted else u'开启附魔效果',
                           lambda event: setEnchanted(not enchanted), 'primary'),
                    button('nextItem', u'下一个', nextItem))))
