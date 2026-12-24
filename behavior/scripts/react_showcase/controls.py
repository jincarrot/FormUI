# -*- coding: utf-8 -*-
"""展示页共用的小组件。"""
from ..FormUI import react as React


h = React.createElement


def box(kind, left, top, width, height, *children, **styles):
    style = {'position': 'absolute', 'left': left, 'top': top, 'width': width, 'height': height}
    style.update(styles)
    return h('div', {'className': kind, 'style': style}, *children)


def circle(x, y, size, fill, **styles):
    styles.update({'background': fill, 'borderRadius': '50%'})
    return box('', x - size * .5, y - size * .5, size, size, **styles)


def button(name, title, click, kind='normal', **style):
    return h('button', {'id': name, 'className': kind, 'onClick': click, 'style': style}, title)


def options(name, items, index, change, top):
    buttons = []
    for i, title in enumerate(items):
        def choose(event, i=i):
            change(i)
        buttons.append(button(name + str(i), title, choose, 'selected' if index == i else ''))
    return box('controls options', 0, top, 149, 21, buttons)


def actions(main, other):
    return h('div', {'className': 'controls actions'}, main, other)
