# -*- coding: utf-8 -*-
"""Shared text layer for forms rendered from JSON UI templates."""
from ._caption import Caption
from ._element import createElement, nativeText, textValue
from ._native import Renderer, _names
from ._root import Root
from ..core.utils.ui import getTopScreenNode


class _InputRoot(Root):
    def _scrollBy(self, node, dx, dy):
        if node.tag == 'textarea' and dy and self._editor(node).scroll(dy):
            self._requestEditor(node)
            return
        if dy and self.scrollParent:
            self.scrollParent(dy)


class Field(object):
    """A single React editor in a native layout slot. Only the IME is native."""
    def __init__(self, layer, parent, options, scroll=None):
        self.layer, self.parent = layer, parent
        self.parked = False
        self.value = None
        self.focused = self.dirty = False
        self.options = options
        self.background = parent.GetChildByPath('/field_background')
        self.highlight = parent.GetChildByPath('/field_focus') if self.background else None
        self.root = _InputRoot(options={'deferControlled': True})
        self.root.scrollParent = scroll
        self.driver = Renderer(self.root, layer.host, parent)
        self.root._renderer = self.driver
        self.driver._prefix = layer.prefix
        self.driver.panel.SetLayer(3, False)
        self.root._size = tuple(parent.GetSize())

    def _change(self, event):
        self.value = textValue(event.value)
        self.dirty = True
        if self.options.get('onInput'):
            self.options['onInput'](self.value)

    def _focus(self, event):
        if self.layer.active is not self:
            self.layer.blur()
            self.layer.active = self
        self._highlight(True)
        if self.options.get('onFocus'):
            self.options['onFocus']()

    def _blur(self, event):
        if self.layer.active is self:
            self.layer.active = None
        self._highlight(False)
        self.root._keysDown.clear()
        self.driver._repeatDelete = self.driver._resume = None
        if self.options.get('onBlur'):
            self.options['onBlur']()

    def _highlight(self, active):
        self.focused = active
        if self.highlight:
            self.background.SetVisible(not active, False)
            self.highlight.SetVisible(active, False)

    def focus(self):
        node = self.root.getElementById('field')
        if node:
            node.focus()

    def blur(self):
        self.driver._readInput()
        if not self.root.closed:
            self.root._endEditDrag()
            self.root._focusNode(None, (0, 0), None)
            self.driver._select(None)

    def GetEditText(self):
        if self.focused:
            self.driver._readInput()
        return nativeText(self.value or u'')

    def SetEditText(self, value):
        value = textValue(value) if value is not None else u''
        if self.value == value:
            return
        self.value, self.dirty = value, False
        opts = self.options
        multi = opts.get('multiline', False)
        style = {'width': '100%', 'height': '100%', 'box-sizing': 'border-box',
                 'background': 'transparent', 'border': 'none', 'outline': 'none',
                 'padding': '4px 6px' if multi else '0 6px', 'color': '#ffffff',
                 'font-size': '10px', 'line-height': '1.35', 'font-family': 'Noto Sans'}
        style.update(opts.get('style', {}))
        props = {'id': 'field', 'style': style, 'value': value, 'maxLength': opts.get('maxLength', 512),
                 'placeholder': opts.get('placeholder', ''), 'onFocus': self._focus,
                 'onBlur': self._blur, 'onInput': self._change}
        if opts.get('password') and not multi:
            props['type'] = 'password'
        if opts.get('wrap') == 'off':
            props['wrap'] = 'off'
        self.root.render(createElement('textarea' if multi else 'input', props))
        if multi and not self.focused:
            node = self.root.getElementById('field')
            if node:
                editor = self.root._editor(node)
                if editor.caret or editor.top or editor.left:
                    editor.move(0)
                    self.root._requestEditor(node)

    def tick(self, enabled, shown):
        if self.root.closed:
            return
        if not enabled and self.layer.active is self:
            self.blur()
        if not shown:
            if self.driver._visible:
                self.driver.tick(False)
            # Hidden editors retain their selection and native control pool,
            # but release glyph identifiers for other pages.
            if self.driver.labels:
                for label in self.driver.labels.values():
                    label.dispose()
                self.driver.labels.clear()
                self.driver._keys = self.driver._pending = None
                self.parked = True
            return
        if self.parked and self.root._tree:
            self.parked = False
            self.root._requestPaint()
        self.root.tick(enabled)

    def dispose(self):
        if self.layer.active is self:
            self.layer.active = None
            screen = self.layer.screen
            if hasattr(screen, '_destroyed') and not screen._destroyed:
                self.driver._select(None)
        self.root._dispose(True)


class TextLayer(object):
    """One pair of hardware listeners per screen, regardless of field count."""
    def __init__(self, screen):
        self.screen = screen
        self.host = screen._hostNode if hasattr(screen, '_hostNode') else screen
        from collections import OrderedDict
        self.fields, self.captions, self.hidden = OrderedDict(), {}, set()
        self.actor = self.active = self.canvas = None
        self.listeners = []
        self.prefix = u''

    def _listen(self):
        import mod.client.extraClientApi as c
        from ..core.utils.environment import getClientSystem
        self.prefix = u'' if c.GetPlatform() == 0 else u' '
        system = getClientSystem()
        for name, callback in (('OnKeyPressInGame', self._key), ('MouseWheelClientEvent', self._wheel)):
            args = (c.GetEngineNamespace(), c.GetEngineSystemName(), name, self, callback)
            system.ListenForEvent(*args)
            self.listeners.append((system, args))

    def _key(self, data):
        if not self.active:
            return
        if str(data.get('key')) == '9' and str(data.get('isDown')) == '1':
            candidates = [field for field in self.fields.values()
                          if field.driver._visible and not field.root.closed]
            if len(candidates) > 1 and self.active in candidates:
                step = -1 if '16' in self.active.root._keysDown else 1
                candidates[(candidates.index(self.active)+step) % len(candidates)].focus()
                return
        self.active.driver._key(data)

    def _wheel(self, data):
        for field in list(self.fields.values()):
            if field.driver._visible and not field.root.closed:
                field.driver._wheel(data)

    def _scroll(self, formId, dy):
        screen = self.screen
        if formId not in screen.forms or not screen.forms[formId].get('_scrolling'):
            return
        viewport, content = screen._formContent(formId)
        view = viewport.asScrollView() if viewport and content else None
        if view:
            limit = max(0., content.GetSize()[1] - viewport.GetSize()[1])
            view.SetScrollViewPos(max(0., min(limit, view.GetScrollViewPos() + dy)))

    def field(self, formId, index, slot, value, options, scroll=None):
        if not self.listeners:
            self._listen()
        key = formId, index
        if key not in self.fields:
            self.fields[key] = Field(self, slot, options, scroll)
        field = self.fields[key]
        field.SetEditText(value)
        return field

    def formField(self, formId, index, control, cls, data):
        path = cls.options.get('textfieldPath')
        slot = control.GetChildByPath(path) if path else control
        if not slot:
            return None
        raw = data.get('style', {})
        opts = dict((name, raw[name]['value']) for name in
                    ('maxLength', 'multiline', 'wrap', 'placeholder', 'password') if name in raw)
        if 'fui_flutter' in cls.path or 'fui_fluent' in cls.path:
            opts['style'] = {'color': '#f6f6f6' if '.dark_' in cls.path else '#202124'}
        # A third-party template can still expose a native edit_box. Use its
        # rectangle for layout only and keep the editor independent of it.
        if not slot.GetChildByPath('/field_background') and slot.asTextEditBox():
            if not path:
                control = self.host.GetBaseUIControl(slot.GetPath().rsplit('/', 1)[0])
                if not control:
                    return None
            panel = self.host.CreateChildControl('fui.embedded_root', 'field_%s' % next(_names), control)
            if not panel:
                return None
            x, y = slot.GetGlobalPosition()
            px, py = control.GetGlobalPosition()
            panel.SetPosition((x-px, y-py))
            panel.SetSize(tuple(slot.GetSize()))
            slot.SetVisible(False, False)
            slot = panel
            opts['style'] = {'background': '#303133'}
        return self.field(formId, index, slot, data['value']['value'], opts,
                          lambda dy: self._scroll(formId, dy))

    def caption(self, formId, index, base, value, align=None):
        if not base or not base.asLabel():
            return
        path = base.GetPath()
        key = formId, index, path
        label = self.captions.get(key)
        if label is None:
            parent = self.host.GetBaseUIControl(path.rsplit('/', 1)[0])
            if not parent:
                return
            label = Caption(self.host, base, parent, align, index == -1)
            self.captions[key] = label
        label.set(value)
        return label

    def scale(self, formId, index, base, value):
        label = self.captions.get((formId, index, base.GetPath()))
        if label:
            label.scale(value)

    def blur(self):
        if self.active:
            self.active.blur()

    def show(self, formId, visible):
        if visible:
            self.hidden.discard(formId)
        else:
            if formId not in self.hidden:
                self.hidden.add(formId)
                if self.active and any(k[0] == formId and field is self.active
                                       for k, field in self.fields.items()):
                    self.blur()

    def _shown(self, formId, index):
        if formId in self.hidden:
            return False
        if index == -1 or not hasattr(self.screen, 'forms') or formId not in self.screen.forms:
            return True
        keys = ([index[0]] + [index[:n] for n in range(2, len(index)+1)]
                if isinstance(index, tuple) else (index,))
        for key in keys:
            flag = self.screen._getControlData(formId, key)['style'].get('visible')
            if flag is not None and not flag['value']:
                return False
        return True

    def tick(self, visible=None):
        if not self.fields and not self.captions:
            return
        if visible is None:
            visible = getTopScreenNode() is self.host
        for (formId, index), field in list(self.fields.items()):
            shown = self._shown(formId, index) and field.parent.GetVisible()
            field.tick(visible and shown, shown)
        if self.captions:
            if self.canvas is None:
                self.canvas = (self.host.GetBaseUIControl('/variables_button_mappings_and_controls')
                               or self.host.GetBaseUIControl('/panel') or self.screen._formParent())
            view = tuple(self.canvas.GetSize())
            changed, shown = False, {}
            self.budget = 12
            for (formId, index, path), label in self.captions.items():
                key = formId, index
                if key not in shown:
                    shown[key] = min(view) > 0 and self._shown(*key)
                if not shown[key]:
                    changed |= label.suspend()
                else:
                    changed |= label.paint(self, view)
            if changed:
                self.host.UpdateScreen()

    def release(self, formId, matches=None, path=None):
        if matches is None and path is None:
            self.hidden.discard(formId)
        for records in (self.captions, self.fields):
            for key in list(records):
                if key[0] != formId or matches and not matches(key[1]):
                    continue
                if path and (len(key) < 3 or not key[2].startswith(path + '/')):
                    continue
                records.pop(key).dispose()
        if not self.fields and self.listeners:
            for system, args in self.listeners:
                system.UnListenForEvent(*args)
            self.listeners = []
        if not self.captions:
            self.canvas = self.actor = None
