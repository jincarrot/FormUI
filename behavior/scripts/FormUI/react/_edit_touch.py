# -*- coding: utf-8 -*-
"""Touch gestures shared by single-line and multiline editors."""

def touch_input(root, data):
    # TouchPosX/Y are also present on mouse clicks. Explicit pointer types
    # win, then sample F11 on each press, not the IME buffer prefix.
    if isinstance(data, dict) and data.get('pointerType') in ('touch', 'mouse', 'pen'):
        return data['pointerType'] != 'mouse'
    driver = root._renderer
    if not driver or not hasattr(driver, 'screen'):
        return False
    import mod.client.extraClientApi as c
    return c.GetPlatform() != 0 or (hasattr(c, 'IsTouchWithMouse') and c.IsTouchWithMouse())


def reset_blink(root):
    root._blinkState = None
    if not hasattr(root, '_caretLit'):
        root._caretLit = True


def update_blink(root):
    """Use the existing renderer clock. Never schedule a timer per field."""
    key = root._focus
    editor = root._editors.get(key)
    if not editor or editor.readonly or editor.caret != editor.anchor:
        reset_blink(root)
        return
    now = root._timeline._now()
    state = (key, editor.caret, editor.value, editor.top, editor.left)
    previous = root._caretLit
    if state != root._blinkState or root._editDrag == key:
        root._blinkState = state
        root._blinkAt = now + .58
        root._caretLit = True
    elif now >= root._blinkAt:
        root._blinkAt = now + .52
        root._caretLit = not previous
    if previous != root._caretLit:
        node = root._nodes.get(key)
        if node:
            if hasattr(root, '_requestCaret'):
                root._requestCaret(node)
            else:
                root._requestEditor(node)


def _kind(char):
    if char in u'_$' or char.isalnum():
        return 'word'
    if char in u' \t':
        return 'space'
    return None


def _word(editor, row, x):
    from ._editor import _floor
    # Use glyph bounds rather than the nearest caret: the right half of
    # the last letter still belongs to this identifier.
    line = editor.lines[row]
    if not line.glyphs:
        return line.start, line.start
    i = min(len(line.glyphs)-1, _floor(line.widths, x-line.x))
    boundaries = editor.breaks
    a = _floor(boundaries, line.indices[i])
    b = a + 1
    value = editor.value
    kind = _kind(value[boundaries[a]])
    if kind and not editor.secret:
        while a and _kind(value[boundaries[a-1]]) == kind:
            a -= 1
        while b < len(boundaries)-1 and _kind(value[boundaries[b]]) == kind:
            b += 1
    return boundaries[a], boundaries[b]


def _tap(node, x, y, device):
    root = node.root
    now = root._timeline._now()
    previous = root._lastEditTap
    if (root._focus == node.key and previous and previous[0] == node.key
            and previous[4] == device and 0 <= now-previous[1] <= .36
            and (x-previous[2])**2 + (y-previous[3])**2 <= 100):
        return None
    return node.key, now, x, y, device


def _hit(node, editor, x, y):
    row = int((y-node.inset[0]) // editor.step) if editor.multiline else 0
    row = min(len(editor.lines)-1, editor.top + max(0, min(row, editor.rows-1)))
    return row, x + editor.left - node.inset[3]


def _select_word(editor, row, x):
    start, end = _word(editor, row, x)
    editor.anchor = start
    editor.move(end, True)


def mouse_tap(node, action, start, point, data):
    """Complete a click pair without changing ordinary mouse drag selection."""
    root = node.root
    if (action != 'up' or root._dragged or root._focus != node.key or
            (point[0]-start[0])**2 + (point[1]-start[1])**2 > 4 or
            '16' in root._keysDown or '17' in root._keysDown or
            isinstance(data, dict) and (data.get('shiftKey') or data.get('ctrlKey'))):
        root._lastEditTap = None
        return
    x, y = node.matrix.inverse(*start) or start
    root._lastEditTap = _tap(node, x, y, 'mouse')
    if root._lastEditTap is None:
        editor = root._editor(node)
        editor.touchSelection = False
        _select_word(editor, *_hit(node, editor, x, y))
        reset_blink(root)
        root._requestEditor(node)


def _center(node, editor):
    if not editor.multiline:
        return node.height * .5
    return node.inset[0] + min(editor.step, editor.height)*.5


def handles(node, editor):
    """Return local stem and grip rectangles. Painting and hit testing share them."""
    a, b = editor.bounds()
    if a == b or node.root._focus != node.key or not editor.touchSelection:
        return
    from ._editor import _floor
    for side, index in enumerate((a, b)):
        row = _floor(editor.starts, index)
        if side and row and editor.starts[row] == index and editor.lines[row-1].indices[-1] == index:
            row -= 1
        if not editor.top <= row < editor.top+editor.rows:
            continue
        x = editor.lines[row].offset(index) - editor.left
        if x < 0 or x > editor.width:
            continue
        x += node.inset[3]
        y = _center(node, editor)+(row-editor.top)*editor.step
        h = min(node.height, editor.step)
        top = max(0., min(node.height-h, y-h*.5))
        size = min(6., node.width, h)
        gx = max(0., min(node.width-size, x-1 if side else x-size+1))
        gy = top+h-size if side else top
        yield side, (max(0., min(node.width-1.5, x-.75)), top, 1.5, h), (gx, gy, size, size)


class EditTouch(object):
    """Wait for release to focus. A pan never changes the current selection."""
    def __init__(self, node, point):
        self.start = self.previous = node.matrix.inverse(*point) or point
        self.moved = False
        self.axis = None
        self.remainder = 0.
        self.handle = None
        self.sample = None
        self.lastNative = None
        self.nativeMove = False
        editor = node.root._editor(node)
        if not editor.multiline and node.root._focus != node.key and not editor.touchPan:
            editor.left = 0.
        distance = 100.
        for side, stem, grip in handles(node, editor):
            dx = self.start[0] - grip[0] - grip[2]*.5
            dy = self.start[1] - grip[1] - grip[3]*.5
            if dx*dx + dy*dy <= distance:
                distance = dx*dx + dy*dy
                self.handle = editor.bounds()[1-side]
                self.offset = (self.start[0]-stem[0]-stem[2]*.5,
                               self.start[1]-stem[1]-stem[3]*.5)

    def _pan(self, node, editor, dx, dy):
        root = node.root
        action = node.style.get('touch-action')
        if action == 'none':
            return
        if self.axis == 'y':
            if action == 'pan-x':
                return
            dx = 0.
            limit = len(editor.lines) - editor.rows
            if editor.multiline and (dy > 0 and editor.top < limit or dy < 0 and editor.top > 0):
                self.remainder += dy
                rows = int(self.remainder / editor.step)
                if rows:
                    self.remainder -= rows * editor.step
                    editor.top = max(0, min(limit, editor.top + rows))
                    root._requestEditor(node)
                return
            self.remainder = 0.
        else:
            if action == 'pan-y':
                return
            dy = 0.
            if not editor.wrap:
                widest = editor.widest
                left = max(0., min(widest+1.-editor.width, editor.left+dx))
                if left != editor.left:
                    editor.left = left
                    editor.touchPan = True
                    root._requestEditor(node)
                    return
        # A short input (or a field at its edge) must not trap the page.
        if node.parent and node.style.get('overscroll-behavior') not in ('contain', 'none'):
            root._scrollBy(node.parent, dx, dy)

    def move(self, node, point, release=False):
        pos = node.matrix.inverse(*point) or point
        if pos == self.previous or (release and self.moved and pos == self.start):
            return
        dx, dy = self.previous[0]-pos[0], self.previous[1]-pos[1]
        if not self.moved:
            if dx*dx+dy*dy < (4 if self.handle is not None else 16):
                return
            self.axis = 'x' if abs(dx) > abs(dy) else 'y'
            self.moved = True
        self.previous = pos
        root = node.root
        root._dragged = True
        root._lastEditTap = None
        editor = root._editor(node)
        if self.handle is None:
            self._pan(node, editor, dx, dy)
            return
        # Keep the opposite end fixed, including when the two ends cross.
        previous = editor.bounds(), editor.top, editor.left
        editor.anchor = editor.boundary(self.handle)
        target = node.matrix.point(pos[0]-self.offset[0], pos[1]-self.offset[1])
        editor.point(node, target, True)
        if previous != (editor.bounds(), editor.top, editor.left):
            root._requestSelection(node)

    def finish(self, node, action, point, data):
        root = node.root
        if action != 'up':
            root._lastEditTap = None
            return
        # Some native releases report (0, 0) instead of the last touch.
        if not data or (data.get('TouchPosX'), data.get('TouchPosY')) != (0, 0):
            self.move(node, point, True)
        if self.moved or self.handle is not None:
            root._dragged = True
            root._lastEditTap = None
            return
        editor = root._editor(node)
        reset_blink(root)
        focused = root._focus == node.key
        x, y = self.start
        next_tap = _tap(node, x, y, 'touch')
        double = next_tap is None
        row, x = _hit(node, editor, x, y)
        editor.touchSelection = double
        if double:
            _select_word(editor, row, x)
        else:
            editor.move(editor.lines[row].target(x), False, row)
        root._focusNode(node, point, data)
        if root.closed or root._focus != node.key:
            return
        root._lastEditTap = next_tap
        root._requestEditor(node)
        driver = root._renderer
        if focused and not double and not editor.readonly and driver and driver._prefix:
            # Dismissing the IME can leave the hidden native receiver focused.
            # Release it here and reuse the renderer's next-tick focus path.
            receiver = driver.inputs.get(node.key)
            if receiver and driver._selected is receiver:
                driver.screen.SetSelectControl(receiver.native.GetPath(), False)
                driver._resume = receiver
