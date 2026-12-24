# -*- coding: utf-8 -*-
"""Physical key repeat shared by FormUI inputs and the source editor."""

_DELETE = ('Backspace', 'Delete')
_PAGE = ('PageUp', 'PageDown')
_ARROWS = ('ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown')


def arm_repeat(renderer, code, key):
    """Only the native key-down path arms repeat, never synthetic IME edits."""
    if key not in _ARROWS and key not in _PAGE and key not in _DELETE:
        return
    root = renderer.root
    focus = root._focus
    node = root._nodes.get(focus)
    if not node or not node.editable() or '18' in root._keysDown:
        return
    if key in _DELETE and root._editor(node).readonly:
        return
    # Keep the native driver's cancellation slot. Key-up, blur, pointer-down
    # and teardown all cancel it, and repeated hardware Down is coalesced.
    delay = .32 if key in _ARROWS else .36
    renderer._repeatDelete = (code, focus, key, root._timeline._now() + delay)


def repeat_key(renderer):
    """Issue at most one step per frame, even after a long frame."""
    if not renderer._repeatDelete:
        return
    code, focus, key, due = renderer._repeatDelete
    root = renderer.root
    pressed = root._keysDown
    node = root._nodes.get(focus)
    if (root.closed or not renderer._visible or code not in pressed or '18' in pressed
            or root._focus != focus or not node or not node.editable()
            or not renderer._selected or renderer.inputs.get(focus) is not renderer._selected):
        renderer._repeatDelete = None
        return
    now = root._timeline._now()
    if now < due:
        return
    if key in _DELETE:
        editor = root._editor(node)
        start, end = editor.bounds()
        edge = 0 if key == 'Backspace' else len(editor.value)
        if editor.readonly or start == end == edge:
            renderer._repeatDelete = None
            return
        interval = .055
    else:
        interval = .14 if key in _PAGE else .045
    # Schedule before dispatch: a key handler may close or refocus the UI.
    renderer._repeatDelete = (code, focus, key, now + interval)
    shift = '16' in pressed
    root.keyDown(key, shift, {'key': code, 'isDown': '1', 'repeat': True,
                             'shiftKey': shift, 'ctrlKey': '17' in pressed})
