# -*- coding: utf-8 -*-
"""Share one classic FormUI caption across the three native button faces."""
from ....react._caption import Caption
from ....react._classic import TextLayer as BaseTextLayer
from ....react._element import nativeText, textValue

_STATES = ('pressed', 'hover', 'default')
_PATHS = set('/'+name+'/label' for name in _STATES)


class ButtonCaption(Caption):
    """Native labels retain their own anchors, bindings and fallback colors.
    Draw into the button so a face change cannot unmount the visible runs."""
    def __init__(self, host, button, faces, align):
        Caption.__init__(self, host, faces[-1][1], button, align)
        self.faces = []
        for panel, base in faces:
            label = base.asLabel()
            ink = tuple(label.GetTextColor())
            self.faces.append((panel, base, label, ink, ink[3] if len(ink) > 3 else 1.))
        self.layer = max(4, self.layer)

    def _mask(self, active):
        if self.masked == active:
            return
        for panel, base, label, ink, alpha in self.faces:
            label.SetAlpha(0. if active else alpha)
        self.masked = active

    def set(self, value):
        value = textValue(value) if value is not None else u''
        if self.value == value:
            return
        native = nativeText(value)
        for panel, base, label, ink, alpha in self.faces:
            label.SetText(native)
        self.value, self.last, self.metrics = value, None, None
        self.retry = 0
        self._mask(True)

    def scale(self, value):
        for panel, base, label, ink, alpha in self.faces:
            label.SetTextFontSize(value)
        self.size = 10. * value
        self.last = self.metrics = None

    def paint(self, layer, view):
        if not self.value or not self.parent.GetVisible():
            return self.suspend()
        for panel, base, label, ink, alpha in self.faces:
            if not panel.GetVisible():
                continue
            if not base.GetVisible():
                return self.suspend()
            if self.color != ink:
                self.color, self.alpha = ink, alpha
                self.last = self.metrics = None
            self.base, self.label = base, label
            return Caption.paint(self, layer, view)
        # The engine can report neither face during one transition frame.
        # Leave the last valid run mounted until the new face is available.
        return False


class TextLayer(BaseTextLayer):
    def state_labels(self, formId, index, control, paths, value, button=False):
        if not control or not paths:
            return
        if len(paths) == 3 and set(paths) == _PATHS:
            key = formId, index, control.GetPath()+'/default/label'
            caption = self.captions.get(key)
            if caption is None:
                faces = [(control.GetChildByPath('/'+state),
                          control.GetChildByPath('/'+state+'/label')) for state in _STATES]
                if all(panel and base and base.asLabel() for panel, base in faces):
                    caption = ButtonCaption(self.host, control, faces, 'center' if button else None)
                    self.captions[key] = caption
            if isinstance(caption, ButtonCaption):
                caption.set(value)
                return
        # Single-state controls and third-party layouts keep their own paths.
        for path in paths:
            align = 'center' if button and any('/'+state+'/' in path for state in _STATES) else None
            self.caption(formId, index, control.GetChildByPath(path), value, align)
