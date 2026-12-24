# -*- coding: utf-8 -*-
"""在同一行混排标题字体、中文及不同图集上的符号。"""
from ..FormUI import react as React
from .controls import h, box, button, actions


_FONTS = ('MinecraftTen', 'Pixelify Sans', 'Silkscreen', 'Noto Sans SC')


def Fonts(props):
    index, setIndex = React.useState(0)
    bold, setBold = React.useState(False)
    rotated, setRotated = React.useState(False)
    choices = []
    for i, name in enumerate(_FONTS):
        def choose(event, i=i):
            setIndex(i)
        choices.append(button('font%d' % i, name, choose, 'selected' if index == i else 'normal',
                              position='absolute', top=26 + i * 27, width=153, fontFamily=name))

    return h(React.Fragment, None,
        h('div', {'className': 'stage'},
            box('caption', 12, 10, 160, 12, '08   /   TYPE'),
            box('typePreview', 0, 40, 239, 84,
                box('', 0, 0, 239, 33, 'FormUI 42', fontSize=24, color='#8aefd4'),
                box('', 0, 39, 239, 21, u'Lv. 12  ✦  冒险者', fontSize=14),
                box('', 0, 68, 239, 20, u'⚔  ⛏  ⚡  ❤  \U0001f680  ☀  ♫', fontSize=13, color='#ffdc98'),
                fontFamily=_FONTS[index], fontWeight='bold' if bold else 'normal',
                textAlign='center', transform='rotate(-7deg)' if rotated else 'rotate(0deg)'),
            box('muted', 0, 145, 239, 14, u'英文、中文与符号自动混排', textAlign='center')),
        h('div', {'className': 'side'},
            box('title', 0, 0, 153, 22, u'字体样式'),
            choices,
            actions(button('fontWeight', u'取消加粗' if bold else u'加粗文字',
                           lambda event: setBold(not bold), 'primary'),
                    button('fontTilt', u'摆正' if rotated else u'旋转',
                           lambda event: setRotated(not rotated)))))
