# -*- coding: utf-8 -*-
"""星图上的航点可以直接点击，飞船沿新航线移动。"""
import math

from ..FormUI import react as React
from .controls import h, box, circle, button, actions


_STATIONS = ((31, 111, u'晨星'), (64, 53, u'天琴'), (117, 87, u'北辰'),
             (153, 132, u'天鹅'), (202, 56, u'织女'))


def _line(start, end):
    x, y = _STATIONS[start][:2]
    dx, dy = _STATIONS[end][0] - x, _STATIONS[end][1] - y
    length = math.sqrt(dx * dx + dy * dy)
    return box('', x + (dx - length) * .5, y + (dy - 1.5) * .5, length, 1.5,
               background='#8aefd4', transform='rotate(%sdeg)' % math.degrees(math.atan2(dy, dx)))


def _chart(route, visit):
    stops = []
    for index, (x, y, name) in enumerate(_STATIONS):
        def select(event, index=index):
            visit(index)
        color = '#8aefd4' if index in route else '#889dd2'
        stops.append(button('stop%d' % index, [
            circle(13, 13, 19, color + '30'), circle(13, 13, 8, color)
        ], select, 'station', left=x - 13, top=y - 13))
        stops.append(box('', x - 21, y + 14, 42, 13, name, textAlign='center', color=color))
    x, y = _STATIONS[route[-1]][:2]
    return h('div', {'className': 'stage'},
        [box('', i, 29, 1, 123, background='#99bafa16') for i in range(15, 225, 21)],
        [box('', 15, i, 210, 1, background='#99bafa16') for i in range(29, 153, 21)],
        box('caption', 12, 10, 165, 12, '04   /   ROUTE'),
        [_line(start, end) for start, end in zip(route, route[1:])], stops,
        box('ship', -13, -13, 26, 26,
            box('halo', 0, 0, 26, 26, border='1px solid #f9d995', borderRadius='50%', boxSizing='border-box'),
            circle(13, 13, 9, '#ffe9af'), transform='translate(%dpx, %dpx)' % (x, y)))


def Route(props):
    route, setRoute = React.useState([0])
    count = len(route)

    def visit(index):
        if index in route:
            setRoute(route[:route.index(index) + 1])
        else:
            setRoute(route + [index])

    def advance(event):
        for index in range(len(_STATIONS)):
            if index not in route:
                visit(index)
                return
        setRoute([0])

    return h(React.Fragment, None,
        _chart(route, visit),
        h('div', {'className': 'side'},
            box('title', 0, 0, 153, 22, u'星际航线'),
            box('muted', 0, 29, 153, 13, u'当前航点     %d / 5' % count),
            box('', 0, 46, 153, 21, _STATIONS[route[-1]][2], fontSize=15, fontWeight='bold', color='#ffe3a9'),
            box('track', 0, 74, 153, 6, h('div', {'className': 'fill', 'style': {'width': '%d%%' % (count * 20)}})),
            box('muted', 0, 93, 153, 35, u'点击星图规划航线。点击曾经到过的航点可以回退。', lineHeight='15px'),
            actions(button('advance', u'重新出发' if count == 5 else u'下一站', advance, 'primary'),
                    button('home', u'返航', lambda event: setRoute([0])))))
