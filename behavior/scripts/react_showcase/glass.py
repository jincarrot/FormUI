# -*- coding: utf-8 -*-
"""在真实场景上叠加流光，拖动滑块调整场景后处理。"""
from ..FormUI import react as React
from .controls import h, box, circle, button, options, actions


# 两组 RGB 分别附带形态参数和背景编号。
_LIGHTS = (
    ((.12, .98, .92, 3.), (.76, .34, 1., 0.)),
    ((1., .46, .28, 4.), (.47, .32, 1., 1.)),
    ((.19, .96, 1., 5.), (.08, .34, .93, 2.)),
    ((1., .72, .22, 0.), (1., .16, .57, 3.)),
    ((.55, .84, 1., 0.), (.84, .94, 1., 4.)),
    ((.26, .98, .76, 0.), (.18, .54, 1., 5.)),
)
_NAMES = ('AURORA', 'NEBULA', 'RIPPLE', 'SUNSET', 'SNOW', 'RADAR')


def _slider(radius, change):
    def slide(event):
        event.preventDefault()
        value = round((event.localX - 6) * 16 / 141.0, 1)
        change(max(0, min(16, value)))

    def finish(event):
        # 按下和移动已经提交过位置。抬起只结束拖动，不再使用按钮回传的旧坐标。
        event.preventDefault()

    length = 141 * radius / 16.0
    return h('div', {'id': 'blur', 'className': 'slider', 'onTouchStart': slide,
                     'onTouchMove': slide, 'onTouchEnd': finish, 'onClick': slide},
        box('', 6, 10, 141, 4, background='#40506d', borderRadius=2),
        box('', 6, 10, length, 4, background='#83f3d5', borderRadius=2),
        circle(6 + length, 12, 12, '#b0ffea'),
        circle(6 + length, 12, 5, '#1a4954'))


def Glass(props):
    index, setIndex = React.useState(0)
    clear = props['clear']
    radius = props['radius']

    def choose(value):
        setIndex(value)
        props['setClear'](False)

    def change(value):
        props['setRadius'](value)
        props['setClear'](False)

    def reset(event):
        setIndex(0)
        change(8)

    effect = h('paper-doll', {'src': 'formui:showcase_aurora', 'uniforms': _LIGHTS[index],
        'style': {'position': 'absolute', 'left': 4, 'top': 32, 'width': 254, 'height': 188}})
    return h(React.Fragment, None,
        None if clear else effect,
        None if clear else box('caption', 21, 45, 175, 12, '01   /   ' + _NAMES[index], color='#e0f7ff'),
        None if clear else box('', 21, 193, 120, 12,
            circle(3, 5, 5, '#8aefd4'), box('caption', 11, 0, 90, 12, 'LIVE  FX', color='#e0f7ff')),
        box('', 257, 37, 172, 181, background='rgba(9, 17, 36, .81)', borderRadius=9),
        h('div', {'className': 'side', 'key': 'settings'},
            box('title', 0, 0, 153, 22, u'流光玻璃'),
            options('scene', (u'极光', u'星云', u'水波'), -1 if clear else index, choose, 25),
            options('extra', (u'落日', u'飞雪', u'雷达'), -1 if clear else index - 3,
                    lambda value: choose(value + 3), 53),
            box('muted', 0, 85, 100, 12, u'背景模糊'),
            box('', 98, 84, 55, 14, '%g px' % (0 if clear else radius), textAlign='right', color='#8aefd4'),
            _slider(0 if clear else radius, change),
            actions(button('compare', u'恢复光影' if clear else u'查看原景',
                           lambda event: props['setClear'](not clear), 'primary'),
                    button('restore', u'重置', reset))))
