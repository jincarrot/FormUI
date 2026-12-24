# -*- coding: utf-8 -*-
"""在客户端 UiInitFinished 后调用 react_showcase.show()。"""
from ..FormUI import react as React
from .controls import h, box, button, circle, actions, options
from .fonts import Fonts
from .glass import Glass
from .items import Items
from .orbit import Orbit
from .route import Route
from .spectrum import Spectrum
from .style import STYLE


def Counter(props):
    count, setCount = React.useState(0)
    tilt, setTilt = React.useState(2)

    def add(event):
        setCount(lambda previous: previous + 1)

    angle = (-15, 0, 15)[tilt]
    return h(React.Fragment, None,
        h('div', {'className': 'stage'},
            box('caption', 12, 10, 180, 12, '05   /   BUTTON'),
            box('', 63, 68, 112, 34,
                button('counter', u'点击次数 %d' % count, add, '', **{'--tilt': '%ddeg' % angle})),
            box('muted', 0, 146, 239, 14, u'点击旋转按钮，试试四角的空白区', textAlign='center')),
        h('div', {'className': 'side'},
            box('title', 0, 0, 150, 22, u'旋转与点击'),
            box('muted', 0, 30, 140, 12, u'旋转角度'),
            options('angle', ('-15°', '0°', '15°'), tilt, setTilt, 45),
            box('muted', 0, 86, 150, 13, u'本轮进度     %d / 10' % min(count, 10)),
            box('track', 0, 106, 153, 6,
                h('div', {'className': 'fill', 'style': {'width': '%d%%' % min(count * 10, 100)}})),
            actions(button('plus', u'增加一次', add, 'primary'),
                    button('reset', u'清零', lambda event: setCount(0)))))


def Gallery(props):
    wide, setWide = React.useState(False)
    item, setItem = React.useState(0)
    names = (u'水星', u'金星', u'地球', u'火星', u'木星', u'土星')
    colors = ('#a9bfd9', '#ffc595', '#70d3ed', '#ff927a', '#cd9cf2', '#ffdf91')
    cells = []
    for index, name in enumerate(names):
        def select(event, index=index):
            setItem(index)
        kind = 'tile selected' if item == index else 'tile'
        cells.append(h('div', {'key': name, 'id': 'planet%d' % index, 'className': kind,
                                'onClick': select, 'style': {'animationDelay': '%dms' % (index * 55)}},
            circle(23 if wide else 37, 26 if wide else 29, 18 if wide else 27,
                   'linear-gradient(180deg, #fff4de, %s)' % colors[index], transform='rotate(35deg)'),
            box('', 41 if wide else 0, 20 if wide else 54, 58 if wide else 74, 14, name, textAlign='center')))
    return h(React.Fragment, None,
        h('div', {'className': 'tiles wide' if wide else 'tiles', 'key': wide}, cells),
        h('div', {'className': 'side'},
            box('title', 0, 0, 150, 22, u'行星图鉴'),
            box('muted', 0, 31, 150, 12, u'当前选择'),
            box('', 0, 48, 150, 20, u'0%d   /   %s' % (item + 1, names[item]),
                fontSize=14, color=colors[item], fontWeight='bold'),
            box('muted', 0, 83, 153, 34, u'选择一颗行星，切换网格列数后仍会保留选择。', lineHeight='15px'),
            React.html(u"""
                <div class="controls actions">
                    <button id="columns" class="primary" onclick="toggle">切换为%s列</button>
                    <button id="next" class="normal" onclick="next">下一个</button>
                </div>""" % (u'三' if wide else u'两'), {
                    'toggle': lambda event: setWide(not wide),
                    'next': lambda event: setItem((item + 1) % len(names))
                })))


def Showcase(props):
    tab, setTab = React.useState(3)
    radius, setRadius = React.useState(8)
    clear, setClear = React.useState(False)
    tabs = []
    for index, title in ((3, u'光影'), (0, u'星轨'), (4, u'频谱'), (5, u'航线'),
                         (1, u'交互'), (2, u'图鉴'), (6, u'物品'), (7, u'字体')):
        def switch(event, index=index):
            setTab(index)
        tabs.append(button('tab%d' % index, title, switch, 'selected' if tab == index else ''))
    logo = [box('', i * 5, 6 + i * 2, 3.5, 13 - i * 2, background='#8aefd4',
                transform='rotate(24deg)') for i in range(3)]
    close = [box('', 5, 11, 13, 1.4, background='#b8c4d9', transform='rotate(%ddeg)' % angle)
             for angle in (-45, 45)]
    page = 'page'
    style = {}
    if tab == 3:
        page = 'page glass clear' if clear else 'page glass'
        style['backdropFilter'] = 'blur(%gpx)' % (0 if clear else radius)
        content = h(Glass, {'radius': radius, 'setRadius': setRadius, 'clear': clear, 'setClear': setClear})
    else:
        content = h((Orbit, Counter, Gallery, Glass, Spectrum, Route, Items, Fonts)[tab])
    return h('div', {'className': page},
        h('div', {'className': 'window', 'style': style},
            box('toolbar', 5, 4, 424, 31) if tab == 3 else None,
            h('div', {'className': 'header', 'key': 'header'},
                logo, h('div', {'className': 'brand'}, 'FormUI'),
                h('div', {'className': 'tabs'}, tabs),
                button('close', close, lambda event: event.root.close(), 'close')),
            h('div', {'key': tab, 'className': 'enter', 'style': {'height': '100%'}}, content)))


def show():
    React.registerUI('fui_showcase', controller=Showcase)
    return React.showUI('fui_showcase')
