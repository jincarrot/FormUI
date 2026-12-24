# -*- coding: utf-8 -*-
"""用关键帧和负延迟模拟频谱，每根柱子按自己的节拍缩放。"""
from ..FormUI import react as React
from .controls import h, box, button, options, actions


_COLORS = ('#8aefd4', '#61d9fb', '#71afff', '#958afa', '#c89bff', '#ffade0', '#ffbba9')
_HEIGHTS = (24, 42, 53, 70, 49, 63, 51, 33, 55, 38, 52, 72, 64, 47, 58, 40, 59, 45, 32, 38, 23)


def _bars(mode, speed, paused, cycle):
    bars = []
    for index, height in enumerate(_HEIGHTS):
        x = 16 + index * 10
        color = _COLORS[index // 3]
        duration = (1.6, 1., .58)[speed] * (1 + index % 4 * .12)
        delay = index * (.07, .23, .038)[mode]
        if mode == 1:
            duration = (1.6, 1., .58)[speed]
        if mode == 2:
            height = 70 - abs(index - 10) * 4
        timing = {'animationDuration': '%.3fs' % duration, 'animationDelay': '-%.3fs' % delay}
        bars.append(box('bar', x, 102 - height, 6, height, background=color, **timing))
        bars.append(box('bar reflection', x, 106, 6, height * .44, background=color, opacity=.27, **timing))

    return h('div', {'className': 'stage paused' if paused else 'stage', 'key': cycle},
        box('caption', 12, 10, 169, 12, '03   /   SPECTRUM'),
        [box('', 15, y, 208, 1, background='#adcdff18') for y in (38, 60, 82, 104, 126)],
        bars,
        box('caption', 15, 147, 65, 12, 'LOW'),
        box('caption', 80, 147, 79, 12, 'MID', textAlign='center'),
        box('caption', 158, 147, 65, 12, 'HIGH', textAlign='right'))


def Spectrum(props):
    mode, setMode = React.useState(0)
    speed, setSpeed = React.useState(1)
    paused, setPaused = React.useState(False)
    cycle, setCycle = React.useState(0)

    def restart(event):
        setCycle(cycle + 1)
        setPaused(False)

    return h(React.Fragment, None,
        _bars(mode, speed, paused, cycle),
        h('div', {'className': 'side'},
            box('title', 0, 0, 153, 22, u'模拟频谱'),
            box('muted', 0, 30, 150, 12, u'波形'),
            options('wave', (u'律动', u'波浪', u'脉冲'), mode, setMode, 45),
            box('muted', 0, 80, 150, 12, u'节奏'),
            options('tempo', (u'舒缓', u'标准', u'急速'), speed, setSpeed, 95),
            actions(button('freeze', u'继续播放' if paused else u'暂停动画',
                           lambda event: setPaused(not paused), 'primary'),
                    button('restart', u'重播', restart))))
