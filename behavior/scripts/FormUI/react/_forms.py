# -*- coding: utf-8 -*-
"""表单值由根持有。HTML 初始值、组件受控值、原生输入回调走同一条事件路径。"""
import math

from ..core.utils.ui import STRING_TYPES
from ._element import textValue
from ._editor import EditorMixin
from ._layout import Node
from ._values import clamp, number


def _ancestor(node, tag):
    while node and node.tag != tag:
        node = node.parent
    return node


def _inside(node, parent):
    while node:
        if node is parent:
            return True
        node = node.parent
    return False


def _label(node):
    return u''.join(textValue(child.props.get('value', '')) if child.tag == '#text' else _label(child)
                    for child in node.children if not child.pseudo)


def _range(node, value):
    props = node.props
    low = number(props.get('min'))
    high = max(low, number(props.get('max'), 100.))
    step = number(props.get('step'), 1.)
    value = number(value, (low + high) * .5)
    if step > 0 and props.get('step') != 'any':
        value = low + step * math.floor((value - low) / step + .5)
        if value > high:
            value -= step
    return round(clamp(value, low, high), 10)


def focusable(node):
    props = node.props
    if node.pseudo or props.get('disabled') or props.get('type') == 'hidden':
        return False
    if 'tabindex' in props:
        return number(props['tabindex']) >= 0
    return node.tag in ('input', 'button', 'select', 'textarea', 'summary') or node.tag == 'a' and 'href' in props


class FormMixin(EditorMixin):

    def _initForms(self):
        self._open = {}
        self._top = []
        self._returnFocus = {}
        self._sorting = {}
        self._notices = {}
        self._select = self._capture = self._sliding = None
        self._editors = {}
        self._editDrag = None
        self._clipboard = u''
        self._keysDown = set()
        self._keyboard = False
        self._scrollDrag = None
        self._highlight = 0
        self._selection = None

    def _fieldParents(self, node):
        node = node.parent
        while node:
            yield node
            node = node.parent

    def _disclosure(self, node):
        # 无浏览器脚本时，为带值的按钮列表和带方位的说明使用同一套弹层。
        trigger, panel = node.children
        if (trigger.tag != 'button' or 'onClick' in trigger.props or
                'popovertarget' in trigger.props or 'popover' in panel.props):
            return
        props = node.props
        if ('data-value' in props and panel.tag == 'div' and panel.children
                and all(c.tag == 'button' and 'data-value' in c.props and 'onClick' not in c.props
                        for c in panel.children)):
            role = 'listbox'
            trigger.props.setdefault('aria-haspopup', role)
            for item in panel.children:
                item.choiceOwner = node
                selected = item.props['data-value'] == props['data-value']
                item.props.setdefault('aria-selected', 'true' if selected else 'false')
                item.props.setdefault('role', 'option')
        elif ('data-side' in props and 'data-delay' in props and panel.tag == 'span'):
            role = 'tooltip'
        else:
            return
        panel.props.setdefault('role', role)
        panel.props['popover'] = 'auto'
        trigger.disclosure = panel
        trigger.props.setdefault('aria-expanded', 'true' if panel.key in self._top else 'false')

    def _prepareField(self, node, children):
        props, tag = node.props, node.tag
        for key, name in (('tabIndex', 'tabindex'), ('htmlFor', 'for'), ('readOnly', 'readonly'),
                          ('popoverTarget', 'popovertarget'), ('popoverTargetAction', 'popovertargetaction'),
                          ('dragboundary', 'dragBoundary'), ('drag-boundary', 'dragBoundary')):
            if key in props:
                props[name] = props.pop(key)
        if ((node.parent.props.get('disabled') and node.parent.tag in ('fieldset', 'optgroup')) or
                tag in ('button', 'select', 'input', 'textarea') and any(
                    parent.tag == 'fieldset' and parent.props.get('disabled') for parent in self._fieldParents(node))):
            props['disabled'] = True
        if ('data-position' in props and ('data-default-open' in props or 'data-open' in props)
                and ('data-duration' in props or 'onOpenChange' in props)):
            props.setdefault('popover', 'manual')
            props.setdefault('role', 'status')
            if node.key not in self._notices:
                delay = number(props.get('data-duration'), 3000.)
                self._notices[node.key] = self._timeline._now() + delay * .001 if delay > 0 else None
                self._top.append(node.key)
        if len(node.children) == 2 and ('data-side' in props or 'data-value' in props):
            self._disclosure(node)
        if tag in ('dialog', 'details'):
            props['open'] = self._open.get(node.key, props.get('open', False))
        if tag == 'th':
            table = _ancestor(node, 'table')
            if table and table.key in self._sorting:
                column, direction = self._sorting[table.key]
                props.setdefault('aria-sort', direction if column == node.key else 'none')
        if tag == 'option':
            props.setdefault('value', _label(node))
        if tag == 'select':
            options = []
            for item in node.children:
                for entry in item.children if item.tag == 'optgroup' else [item]:
                    if entry.tag == 'option':
                        options.append(entry)
            node.items = options
            node.options = [(item.value, item.props.get('label', _label(item))) for item in options]
            selected = next((item for item in options if item.props.get('selected')), None)
            if not selected:
                selected = next((item for item in options if not item.props.get('disabled')), None)
            props.setdefault('defaultValue', selected.value if selected else u'')
            if self._select == node.key:
                props['open'] = True
                popup = Node('div', {'role': 'listbox', 'style': {'position': 'fixed', 'overflowY': 'auto',
                    'background': 'white', 'color': 'black', 'display': 'block', 'maxHeight': '45vh',
                    'boxSizing': 'border-box', 'border': '1px solid #888'}}, None, node.key + (('listbox', False, 0),))
                popup.root, popup.parent, popup.topLayer = self, node, True
                popup.children, node.children = node.children, [popup]
                for child in popup.children:
                    child.parent = popup
                node.popup = popup
                for index, item in enumerate(options):
                    if index == self._highlight:
                        item.states.add('highlight')
                    item.props['role'] = 'option'
            else:
                for child in node.children:
                    child.props['hidden'] = True
        if tag == 'textarea' and children:
            props.setdefault('defaultValue', children[0])
        kind = props.get('type')
        check = tag == 'input' and kind in ('checkbox', 'radio') or props.get('role') in ('switch', 'checkbox', 'radio')
        if tag not in ('input', 'textarea', 'select') and not check:
            return
        node.field = 'checked' if check else 'value'
        node.controlled = node.field in props and not props.get('_html')
        default = props.get('defaultChecked', props.get('aria-checked') == 'true') if check else props.get('defaultValue', u'')
        if props.get('_html'):
            default = props.get(node.field, default)
        node.initial = default
        if not node.controlled:
            props[node.field] = self._inputs.get(node.key, default)
        if kind == 'range':
            props['value'] = _range(node, self._sliding[1] if self._sliding and node.key == self._active else props['value'])
        if check and props.get('role'):
            props['aria-checked'] = 'true' if props['checked'] else 'false'
        if tag == 'select':
            for option in node.items:
                option.props['selected'] = option.value == node.value

    def _syncForms(self):
        for mapping in (self._open, self._returnFocus, self._sorting, self._notices):
            for key in list(mapping):
                if key not in self._nodes:
                    del mapping[key]
        self._top = [key for key in self._top if key in self._nodes]
        for key in self._top:
            node = self._nodes[key]
            node.topLayer = True
            node.states.add('modal' if node.tag == 'dialog' else 'popover-open')
        for node in list(self._nodes.values()):
            if getattr(node, 'popup', None):
                self._nodes[node.popup.key] = node.popup
                self._tree.nodes[node.popup.key] = node.popup
        for key in list(self._editors):
            if key not in self._nodes or not self._nodes[key].editable():
                del self._editors[key]
                if self._editDrag == key:
                    self._touchEdit = None
                    self._editDrag = None
        if self._selection and self._selection[0] not in self._nodes:
            self._selection = None
            self._selecting = False
        for name in ('_capture', '_focus', '_active', '_hover', '_select'):
            if getattr(self, name) not in self._nodes:
                setattr(self, name, None)
        if self._active is None:
            self._drag = self._sliding = self._scrollDrag = None
        if self._positions or self._panelDrag:
            from ._drag import draggable
            for key in list(self._positions):
                if key not in self._nodes or not draggable(self._nodes[key]):
                    del self._positions[key]
            if self._panelDrag:
                node = self._nodes.get(self._panelDrag.key)
                if not node or not draggable(node) or self._active is None:
                    if self._capture == self._panelDrag.key:
                        self._capture = None
                    self._panelDrag = None

    def _expireNotices(self):
        now = self._timeline._now()
        for key, deadline in list(self._notices.items()):
            if deadline is None or now < deadline:
                continue
            self._notices[key] = None
            if key in self._top and key in self._nodes:
                node = self._nodes[key]
                self.hidePopover(node)
                self._emit(node, 'onOpenChange', (0, 0), value=False)
                if self.closed:
                    break

    def _layer(self):
        select = self._nodes.get(self._select)
        return getattr(select, 'popup', None) or next(
            (self._nodes[k] for k in reversed(self._top) if k not in self._notices), None)

    def _dismiss(self, target, point):
        layer = self._layer()
        if not layer or _inside(target, layer):
            return False
        if self._select:
            if target is not self._nodes.get(self._select):
                self._select = None
                self.refresh()
                return True
        elif layer.tag == 'dialog':
            return True
        elif layer.props.get('popover') != 'manual':
            if target and ((layer.id and target.props.get('popovertarget') == layer.id)
                           or (hasattr(target, 'disclosure') and target.disclosure is layer)):
                return False
            self.hidePopover(layer)
            return layer.props.get('role') not in ('tooltip', 'listbox')
        return False

    def _toggle(self, node, opened, top=False, modal=False):
        if isinstance(node, STRING_TYPES):
            node = self.getElementById(node)
        if not node:
            return
        old = node.key in self._top if top else bool(node.props.get('open'))
        if old == opened:
            return
        if self._emit(node, 'onBeforeToggle', (0, 0), value=opened).defaultPrevented:
            return
        if top:
            if opened:
                if not modal and node.props.get('popover') != 'manual':
                    for key in list(reversed(self._top)):
                        previous = self._nodes[key]
                        if previous.tag != 'dialog' and previous.props.get('popover') != 'manual' and not _inside(node, previous):
                            self.hidePopover(previous)
                self._returnFocus[node.key] = self._focus
                self._top.append(node.key)
            elif node.key in self._top:
                self._top.remove(node.key)
        if node.tag in ('dialog', 'details'):
            self._open[node.key] = opened
            node.props['open'] = opened
        if opened and modal:
            focus = next((c for c in self._nodes.values() if focusable(c) and _inside(c, node)), node)
            self._focusNode(focus, (0, 0), None)
        elif top and not opened:
            self._focusNode(self._nodes.get(self._returnFocus.pop(node.key, None)), (0, 0), None)
        self._emit(node, 'onToggle', (0, 0), value=opened)
        if node.tag == 'dialog' and not opened:
            self._emit(node, 'onClose', (0, 0), value=getattr(node, 'returnValue', ''))
        if (top and not self._dirty and node.tag != 'dialog' and node.parent and node.parent.children
                and hasattr(node.parent.children[0], 'disclosure') and node.parent.children[0].disclosure is node):
            # 轻量弹层只切换显示状态和触发按钮，保留页面其余控件。
            trigger = node.parent.children[0]
            trigger.props['aria-expanded'] = 'true' if opened else 'false'
            node.topLayer = opened
            if opened:
                node.states.add('popover-open')
            else:
                node.states.discard('popover-open')
            pending, keys = [node], [trigger.key]
            while pending:
                item = pending.pop()
                keys.append(item.key)
                pending.extend(item.children)
            self._updateStyle(keys)
        elif node.tag == 'details' and not self._dirty:
            # 展开只影响本段内容和有关的选择器。
            pending, keys = [node], []
            while pending:
                item = pending.pop()
                keys.append(item.key)
                pending.extend(item.children)
            self._updateStyle(keys)
        else:
            self.refresh()

    def showModal(self, node):
        self._toggle(node, True, True, True)

    def closeDialog(self, node, value=''):
        if isinstance(node, STRING_TYPES):
            node = self.getElementById(node)
        if node:
            node.returnValue = value
            self._toggle(node, False, node.key in self._top)

    def showPopover(self, node):
        self._toggle(node, True, True)

    def hidePopover(self, node):
        self._toggle(node, False, True)

    def togglePopover(self, node):
        if isinstance(node, STRING_TYPES):
            node = self.getElementById(node)
        if node:
            self._toggle(node, node.key not in self._top, True)

    def _submit(self, form, source, point, data):
        if not form:
            return
        fields = [n for n in self._nodes.values() if n.field and _ancestor(n, 'form') is form and not n.props.get('disabled')]
        if source.props.get('type') == 'reset':
            if not self._emit(form, 'onReset', point, data).defaultPrevented:
                for field in fields:
                    self._inputs.pop(field.key, None)
                self.refresh()
            return
        if not form.props.get('novalidate') and not source.props.get('formnovalidate'):
            invalid = [n for n in fields if not n.valid()]
            if invalid:
                for field in invalid:
                    self._emit(field, 'onInvalid', point, data, bubble=False)
                self._focusNode(invalid[0], point, data)
                return
        values = {}
        for field in fields + [source]:
            name = field.props.get('name')
            if name and (field.field != 'checked' or field.checked):
                values[name] = field.props.get('value', 'on')
        if not self._emit(form, 'onSubmit', point, data, values).defaultPrevented and form.props.get('method') == 'dialog':
            self.closeDialog(_ancestor(form, 'dialog'), source.value)

    def _activate(self, node, point, data):
        while node and not node.field and node.tag not in ('summary', 'label', 'button', 'option', 'input', 'select') and 'popovertarget' not in node.props:
            node = node.parent
        if not node or node.props.get('disabled'):
            return
        props, kind = node.props, node.props.get('type')
        if node.tag == 'button' and 'value' in props and 'onClick' not in props:
            header = _ancestor(node, 'th')
            table = _ancestor(header, 'table') if header else None
            if table and any('onSort' in n.props for n in self._fieldParents(node)):
                direction = {'ascending': 'descending', 'descending': 'none'}.get(
                    header.props.get('aria-sort', 'none'), 'ascending')
                self._sorting[table.key] = header.key, direction
                changed = [header.key]
                for item in self._nodes.values():
                    if (item.tag == 'th' and item is not header and 'aria-sort' in item.props
                            and _ancestor(item, 'table') is table):
                        item.props['aria-sort'] = 'none'
                        changed.append(item.key)
                header.props['aria-sort'] = direction
                self._emit(node, 'onSort', point, data, direction)
                self._updateStyle(changed)
                return
        if hasattr(node, 'disclosure'):
            self.togglePopover(node.disclosure)
            return
        if hasattr(node, 'choiceOwner'):
            owner = node.choiceOwner
            value = props['data-value']
            self.hidePopover(node.parent)
            if value != owner.props.get('data-value') and not self.closed:
                self._emit(owner, 'onChange', point, data, value)
            return
        if props.get('popovertarget'):
            action = {'hide': self.hidePopover, 'show': self.showPopover}.get(props.get('popovertargetaction'), self.togglePopover)
            action(props['popovertarget'])
            return
        if node.tag == 'label':
            target = self.getElementById(props['for']) if props.get('for') else next(
                (item for item in self._nodes.values() if item.field and _inside(item, node)), None)
            if target and target is not node and target.tag != 'label' and not target.props.get('disabled'):
                self._focusNode(target, point, data)
                self._click(target, point, data)
        elif node.tag == 'summary' and node.parent.tag == 'details':
            self._toggle(node.parent, not node.parent.props.get('open'))
        elif node.field == 'checked':
            radio = kind == 'radio' or props.get('role') == 'radio'
            if radio and node.checked:
                return
            if radio and props.get('name'):
                for sibling in self._nodes.values():
                    if (sibling.props.get('type', sibling.props.get('role')) == 'radio'
                            and sibling.props.get('name') == props['name'] and _ancestor(sibling, 'form') is _ancestor(node, 'form')):
                        self._inputs[sibling.key] = False
            self._change(node, radio or not node.checked, point, data)
        elif node.tag == 'option':
            select = _ancestor(node, 'select')
            if select:
                self._select = None
                self._focusNode(select, point, data)
                if node.value != select.value:
                    self._change(select, node.value, point, data)
                else:
                    self.refresh()
        elif node.tag == 'select':
            self._select = None if self._select == node.key else node.key
            self._highlight = next((i for i, item in enumerate(node.items) if item.value == node.value), 0)
            self.refresh()
        elif node.tag == 'button' and kind in (None, 'submit', 'reset') or node.tag == 'input' and kind in ('submit', 'reset'):
            self._submit(_ancestor(node, 'form'), node, point, data)

    def _slide(self, node, point, data):
        if node.props.get('disabled'):
            return
        thumb = node.parts.get('-webkit-slider-thumb')
        vertical = node.style.get('writing-mode', '').startswith('vertical') or node.props.get('orient') == 'vertical'
        x, y = node.matrix.inverse(*point) or (0, 0)
        offset = (thumb.height if vertical else thumb.width) if thumb else 0.
        pos = y - node.inset[0] if vertical else x - node.inset[3]
        size = node.height - node.vertical if vertical else node.width - node.horizontal
        t = clamp((pos - offset * .5) / max(1., size - offset))
        if node.style.get('direction') == 'rtl':
            t = 1. - t
        low = number(node.props.get('min'))
        value = _range(node, low + t * (number(node.props.get('max'), 100.) - low))
        if value != self._sliding[1]:
            self._sliding = self._sliding[0], value
            self._change(node, value, point, data, False)

    def keyDown(self, key, shift=False, data=None):
        self._keyboard = True
        self._batch += 1
        try:
            self._key(key, shift, data)
        finally:
            self._batch -= 1
            self._flush()

    def _key(self, key, shift, data):
        node = self._nodes.get(self._focus)
        layer = self._layer()
        if node and self._emit(node, 'onKeyDown', (0, 0), data, key).defaultPrevented:
            return
        if self._editKey(node, key, shift, data):
            return
        if key == 'Escape':
            if self._select:
                self._select = None
                self.refresh()
            elif layer and layer.tag == 'dialog':
                if not self._emit(layer, 'onCancel', (0, 0), data).defaultPrevented:
                    self.closeDialog(layer)
            elif layer and layer.props.get('popover') != 'manual':
                self.hidePopover(layer)
            return
        if key == 'Tab':
            if self._select:
                self._select = None
                self.refresh()
            items = [n for n in self._nodes.values() if focusable(n) and n.isVisible()
                     and (not layer or layer.tag != 'dialog' or _inside(n, layer))]
            items.sort(key=lambda n: number(n.props.get('tabindex')) or 1.e9)
            if items:
                i = items.index(node) if node in items else (0 if shift else -1)
                self._focusNode(items[(i + (-1 if shift else 1)) % len(items)], (0, 0), data)
            return
        if not node:
            return
        if not node.editable():
            self._updateStyle([node.key])
        delta = {'ArrowUp': 1, 'ArrowRight': 1, 'ArrowDown': -1, 'ArrowLeft': -1}.get(key, 0)
        if node.tag == 'select' and (delta or key in ('Home', 'End')):
            step = -1 if key in ('ArrowUp', 'ArrowLeft', 'End') else 1
            if not self._select:
                self._highlight = next((i for i, item in enumerate(node.items) if item.value == node.value), 0)
            i = 0 if key == 'Home' else len(node.items) - 1 if key == 'End' else self._highlight + step
            while 0 <= i < len(node.items):
                choice = node.items[i]
                if not choice.props.get('disabled'):
                    self._highlight = i
                    if self._select:
                        self.refresh()
                    else:
                        self._change(node, choice.value, (0, 0), data)
                    break
                i += step
        elif node.tag == 'input' and node.props.get('type') == 'range' and (delta or key in ('Home', 'End')):
            value = node.value + delta * number(node.props.get('step'), 1.)
            if key == 'Home':
                value = number(node.props.get('min'))
            if key == 'End':
                value = number(node.props.get('max'), 100.)
            self._change(node, _range(node, value), (0, 0), data)
        elif node.tag == 'input' and node.props.get('type') == 'radio' and delta:
            group = [item for item in self._nodes.values() if item.props.get('type') == 'radio'
                     and item.props.get('name') == node.props.get('name') and focusable(item)]
            if node in group:
                item = group[(group.index(node) + (1 if key in ('ArrowDown', 'ArrowRight') else -1)) % len(group)]
                self._focusNode(item, (0, 0), data)
                self._click(item, (0, 0), data)
        elif key in ('Enter', ' ', 'Space'):
            if self._select and node.items:
                self._activate(node.items[self._highlight], (0, 0), data)
            elif node.editable():
                if key == 'Enter' and node.tag == 'input':
                    self._submit(_ancestor(node, 'form'), node, (0, 0), data)
            else:
                self._click(node, (0, 0), data)

    def keyUp(self, key, data=None):
        node = self._nodes.get(self._focus)
        if node:
            self._emit(node, 'onKeyUp', (0, 0), data, key)
