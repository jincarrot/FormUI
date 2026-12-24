# -*- coding: utf-8 -*-
"""用同一组 CSS 矩阵变换轨道和环绕天体。"""
from ..FormUI import react as React
from .controls import h, box, button, circle, options, actions


_PALETTES = (
    ('#ffdf99', '#fc764a', '#ff8446', '#9ef0ff'),
    ('#c6ffe6', '#14a8ac', '#29daba', '#ffe591'),
    ('#e5d5ff', '#8662f8', '#9369ff', '#ffa6ce'),
)
_STARS = ((18, 39), (48, 61), (92, 20), (199, 21), (211, 69), (128, 154),
          (73, 140), (41, 124), (219, 113), (182, 145), (163, 36), (30, 87))


def _ring(size, seconds, delay, tint, diameter):
    half = size * .5
    timing = {'animationDuration': '%ss' % seconds, 'animationDelay': '-%ss' % (seconds * delay)}
    # 轨道被压成椭圆。卫星绕自身反转同样的角度、抵消纵向缩放，始终显示为圆形。
    satellite = box('motion', half - 12, -12, 24, 24,
        box('', 0, 0, 24, 24,
            circle(12, 12, diameter + 7, tint + '26'),
            circle(12, 12, diameter, tint), transform='scaleY(1.886792)'),
        animationDirection='reverse', **timing)
    return box('', 120 - half, 86 - half, size, size,
        box('motion', 0, 0, size, size, satellite, **timing),
        border='1px solid #9ebffc52', boxSizing='border-box', borderRadius='50%')


def _space(palette, speed, paused, restart):
    light, dark, glow, satellite = _PALETTES[palette]
    stars = []
    for index, (x, y) in enumerate(_STARS):
        size = 1.6 if index % 3 == 0 else 1
        stars.append(box('', x, y, size, size, background='#d4efff', opacity=.42 + .12 * (index % 5)))
    factor = (2.0, 1.0, .5)[speed]
    return h('div', {'className': 'stage paused' if paused else 'stage', 'key': restart},
        stars,
        box('caption', 12, 10, 110, 12, '02   /   ORBIT'),
        box('halo motion', 67, 33, 106, 106,
            circle(53, 53, 106, glow + '0b'), circle(53, 53, 84, glow + '13'),
            circle(53, 53, 67, glow + '20')),
        box('', 0, 0, 239, 171,
            _ring(205, 17 * factor, .76, light, 8),
            _ring(159, 10 * factor, .2, satellite, 13),
            _ring(111, 6 * factor, .61, '#ffffff', 7),
            transform='rotate(-24deg) scaleY(.53)'),
        circle(120, 86, 57, 'linear-gradient(180deg, %s, %s)' % (light, dark), transform='rotate(32deg)'),
        circle(110, 76, 18, '#ffffff23'),
        circle(116, 69, 6, '#ffffff37'),
        box('', 12, 149, 215, 12,
            circle(3, 5, 5, '#faca8b' if paused else '#8aefd4'),
            box('caption', 11, 0, 70, 12, 'PAUSED' if paused else 'LIVE'),
            box('caption', 168, 0, 48, 12, ('0.5x', '1.0x', '2.0x')[speed], textAlign='right')))


def Orbit(props):
    paused, setPaused = React.useState(False)
    speed, setSpeed = React.useState(1)
    palette, setPalette = React.useState(0)
    cycle, setCycle = React.useState(0)

    def replay(event):
        setCycle(cycle + 1)
        setPaused(False)

    return h(React.Fragment, None,
        _space(palette, speed, paused, cycle),
        h('div', {'className': 'side'},
            box('title', 0, 0, 150, 22, u'星轨模拟'),
            box('muted', 0, 30, 120, 12, u'播放速度'),
            options('speed', ('0.5x', '1x', '2x'), speed, setSpeed, 45),
            box('muted', 0, 80, 120, 12, u'星体配色'),
            options('tone', (u'日出', u'极光', u'暮光'), palette, setPalette, 95),
            actions(button('pause', u'继续播放' if paused else u'暂停动画',
                           lambda event: setPaused(not paused), 'primary'),
                    button('replay', u'重播', replay))))
