# -*- coding: utf-8 -*-
"""客户端 UiInitFinished 后调用 show()，不会替换原有的攻击示例。"""
from .FormUI import react as React


h = React.createElement

STYLE = """
.page {
    display: flex;
    align-items: center;
    justify-content: center;
    height: 100%;
    color: white;
    font-size: 10px;
}
.card {
    width: 230px;
    padding: 14px;
    border-radius: 9px;
    background: rgba(19, 30, 48, .83);
    backdrop-filter: blur(5px);
}
.row {
    display: flex;
    align-items: center;
    justify-content: space-between;
}
.title {
    font-size: 14px;
    font-weight: bold;
    transform: rotate(-4deg);
}
.badge {
    width: 12px;
    height: 12px;
    background-color: #6ee5c4;
    transform: rotate(30deg);
}
.track {
    margin: 12px 0;
    height: 5px;
    overflow: hidden;
    background: #39516a;
}
.fill {
    height: 100%;
    background: #6ee5c4;
}
button {
    height: 24px;
    width: 62px;
    color: white;
    background-color: #344963;
    border-radius: 4px;
    padding: 6px;
}
button:hover { background-color: #485f80; }
button:active { background-color: #243449; }
#add { width: 94px; color: #10273a; background: #6ee5c4; }
#add:active { background: #40bc9f; }
"""


def Counter(props):
    value, setValue = React.useState(0)

    def add(event):
        setValue(lambda old: min(old + 1, 10))

    def reset(event):
        setValue(0)

    def close(event):
        event.root.close()

    return h('div', {'className': 'page'},
        h('div', {'className': 'card'},
            h('div', {'className': 'row'},
                React.html(u'<span class="title">采集进度</span>'),
                h('span', {'id': 'value'}, u'%s / 10' % value),
                h('div', {'className': 'badge'})),
            h('div', {'className': 'track'},
                h('div', {'className': 'fill', 'style': {'width': '%s%%' % (value * 10)}})),
            h('div', {'className': 'row'},
                h('button', {'id': 'add', 'onClick': add}, u'采集 +1'),
                h('button', {'onClick': reset}, u'重置'),
                h('button', {'onClick': close}, u'关闭'))))


def show():
    return React.show(Counter, STYLE)
