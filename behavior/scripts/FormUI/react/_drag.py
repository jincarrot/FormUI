# -*- coding: utf-8 -*-
"""整块面板拖动。只改变绘制矩阵，不参与父级的 Flex、Grid 和滚动尺寸计算。"""
from ._matrix import Matrix
from ._values import clamp


def draggable(node):
    return node.props.get('draggable') in (True, 'true', 'True', '', 'draggable')


def _limit(node, x, y, w, h):
    boundary = node.props.get('dragBoundary')
    if boundary == 'screen':
        left, top = 0., 0.
        width, height = node.root._size
    elif boundary == 'parent' and node.parent:
        left, top, width, height = node.parent.bounds
    else:
        return x, y
    # 过大的面板允许在两端之间拖动，以便够到两侧的内容。
    return (left + clamp(x - left, min(0., width - w), max(0., width - w)),
            top + clamp(y - top, min(0., height - h), max(0., height - h)))


def _anchor(node):
    style = node.style
    return tuple(style.get(name) for name in ('left', 'top', 'right', 'bottom'))


def place(node):
    positions = node.root._positions
    saved = positions.get(node.key)
    if not saved and node.props.get('dragBoundary') not in ('screen', 'parent'):
        return
    x, y, w, h = node.bounds
    dx, dy = 0., 0.
    anchor = _anchor(node)
    if saved:
        dx, dy, previous = saved
        # 保存位置的回调可能把新坐标写回 left/top，不能重复叠加手势偏移。
        if previous[::2] != anchor[::2]:
            dx = 0.
        if previous[1::2] != anchor[1::2]:
            dy = 0.
    left, top = _limit(node, x + dx, y + dy, w, h)
    dx, dy = left - x, top - y
    if saved or dx or dy:
        positions[node.key] = dx, dy, anchor
    if dx or dy:
        matrix = node.matrix
        if hasattr(matrix, 'rows'):
            from ._space import Space
            rows = list(matrix.rows)
            for i, offset in enumerate((dx, dy)):
                rows[i] = tuple(a + offset * b for a, b in zip(rows[i], rows[3]))
            node.matrix = Space(tuple(rows))
        else:
            node.matrix = Matrix(matrix.a, matrix.b, matrix.c, matrix.d, matrix.x + dx, matrix.y + dy)


class PanelDrag(object):

    def __init__(self, node, point):
        self.key = node.key
        self.start = self.last = point
        self.origin = self.position = node.bounds[:2]
        self.saved = node.root._positions.get(node.key, (0., 0., _anchor(node)))
        self.started = False

    def move(self, root, point, data):
        node = root._nodes.get(self.key)
        if not node or self.last == point:
            return
        self.last = point
        dx, dy = point[0] - self.start[0], point[1] - self.start[1]
        if not self.started:
            if dx * dx + dy * dy <= 9:
                return
            event = root._emit(node, 'onDragStart', self.start, data, self.origin)
            if root.closed or event.defaultPrevented:
                root._panelDrag = None
                return
            self.started = root._dragged = True
            node.setPointerCapture(root._pointerId)
            if root.closed:
                return
        x, y = self.origin
        pos = _limit(node, x + dx, y + dy, *node.bounds[2:])
        if pos == self.position:
            return
        self.position = pos
        root._positions[self.key] = (self.saved[0] + pos[0] - x, self.saved[1] + pos[1] - y, _anchor(node))
        root._requestPaint(node)
        root._emit(node, 'onDrag', point, data, pos)

    def finish(self, root, point, data, cancel):
        node = root._nodes.get(self.key)
        if not node:
            return
        # 网易有时把按下点作为 Up 的坐标，保留最后一次有效 Move。
        if not cancel and not (self.started and point == self.start and data and 'TouchPosX' in data):
            self.move(root, point, data)
        if not self.started or root.closed:
            return
        if cancel:
            root._positions[self.key] = self.saved
            root._requestPaint()
            root._emit(node, 'onDragCancel', point, data, self.origin)
        else:
            root._emit(node, 'onDragEnd', point, data, self.position)
