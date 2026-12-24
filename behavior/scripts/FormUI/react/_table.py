# -*- coding: utf-8 -*-
"""表格的行组共用列宽。先收集跨行跨列关系，再根据单元格内容测量行高。"""
from ._values import splitValues, number


def _span(node, name):
    return max(1, min(1024, int(number(node.props.get(name), 1))))


def _size(node, x, y, width, height):
    node.x, node.y = x, y
    node.width, node.height = width, height
    node.scrollWidth, node.scrollHeight = width, height
    node._corners()
    node.path = None


def table(node, flow, width, height):
    groups = []
    rows = []
    for child in flow:
        if child.tag == 'tr' or child.style['display'] == 'table-row':
            rows.append(child)
        elif child.tag in ('tbody', 'tfoot', 'thead') or child.style['display'] == 'table-row-group':
            child._edges(width)
            start = len(rows)
            rows.extend(item for item in child.children if item.inFlow())
            groups.append((child, start, len(rows)))
        else:
            child.layout(width, height)
    spacing = splitValues(node.style.get('border-spacing', '2px')) or ['0']
    dx, dy = node.units.length(spacing[0]), node.units.length(spacing[-1])
    collapse = node.style.get('border-collapse') == 'collapse'
    fixed = node.style.get('table-layout') == 'fixed'
    cells, widths, locked, occupied = [], [], set(), set()
    edge = 0.
    for y, row in enumerate(rows):
        row._edges(width)
        x = 0
        for cell in row.children:
            if not cell.inFlow():
                continue
            colspan = _span(cell, 'colspan')
            rowspan = min(len(rows) - y, _span(cell, 'rowspan'))
            while (x, y) in occupied:
                x += 1
            cell._edges(width)
            edge = max(edge, max(cell.border))
            while len(widths) < x + colspan:
                widths.append(0.)
            size = cell._dimension('width', width, cell.horizontal)
            if not fixed or y == 0:
                if size is not None:
                    locked.update(range(x, x + colspan))
                elif not fixed:
                    size = cell.preferred(width)
                for i in range(x, x + colspan):
                    widths[i] = max(widths[i], (size or 0.) / colspan)
            occupied.update((i, j) for i in range(x, x + colspan) for j in range(y, y + rowspan))
            cells.append((cell, x, y, colspan, rowspan))
            x += colspan
    if collapse:
        dx = dy = -edge
    left = 0 if collapse else dx
    top = 0 if collapse else dy
    free = width - left * 2 - max(0, len(widths) - 1) * dx - sum(widths)
    flexible = [i for i in range(len(widths)) if i not in locked] or list(range(len(widths)))
    total = sum(widths[i] for i in flexible)
    for i in flexible:
        ratio = widths[i] / total if total and not fixed else 1. / len(flexible)
        widths[i] = max(0, widths[i] + free * ratio)
    heights = [row._dimension('height', height, row.vertical) or 0. for row in rows]
    for cell, x, y, span, down in sorted(cells, key=lambda entry: entry[4]):
        size = sum(widths[x:x + span]) + dx * (span - 1)
        cell.layout(size, height, size)
        extra = max(0, cell.height - sum(heights[y:y + down]) - dy * (down - 1)) / down
        for j in range(y, y + down):
            heights[j] += extra
    if height and rows:
        extra = max(0, height - sum(heights) - 2 * top - dy * (len(rows) - 1)) / len(rows)
        heights = [v + extra for v in heights]
    offsets = [top]
    for size in heights:
        offsets.append(offsets[-1] + size + dy)
    for group, start, end in groups:
        _size(group, node.inset[3], node.inset[0] + offsets[start], width,
              max(0, offsets[end] - offsets[start] - dy))
    for i, row in enumerate(rows):
        y = offsets[i] + node.inset[0]
        x = node.inset[3]
        if row.parent is not node:
            y -= row.parent.y
            x = 0
        _size(row, x, y, width, heights[i])
    for cell, x, y, span, down in cells:
        size = offsets[y + down] - offsets[y] - dy
        align = cell.style.get('vertical-align', 'middle')
        natural = cell.cellHeight if hasattr(cell, 'cellHeight') else cell.height
        shift = max(0, size - natural) * (1. if align == 'bottom' else .5 if align == 'middle' else 0)
        if shift:
            for child in cell.children:
                if child.inFlow():
                    child.y += shift
        _size(cell, left + sum(widths[:x]) + x * dx, 0, cell.width, size)
    return offsets[-1] - dy + top if rows else 0.
