# -*- coding: utf-8 -*-
"""CSS 过渡和关键帧。时间用秒，按元素的 key 保留进度。"""
import math
import re
import time

from ._element import textValue
from ._interpolate import easing, interpolate
from ._values import number, splitValues


_TIME = re.compile(r'^([+-]?(?:\d+\.?\d*|\.\d+))(ms|s)$')
_COMMON = {'duration': '0s', 'delay': '0s', 'timing-function': 'ease'}
_TRANSITION = dict(_COMMON, property='all')
_ANIMATION = dict(_COMMON, name='none', direction='normal')
_ANIMATION.update({'fill-mode': 'none', 'iteration-count': '1', 'play-state': 'running'})
_INITIAL = {'opacity': 1, 'transform': 'none', 'color': 'black', 'background-color': 'transparent',
            'background-position': '0% 0%', 'background-size': 'auto', 'box-shadow': 'none', 'text-shadow': 'none',
            'filter': 'none', 'backdrop-filter': 'none', 'letter-spacing': 0, 'flex-grow': 0, 'flex-shrink': 1}
_PAINT = ('opacity', 'transform', 'color', 'background-color', 'backdrop-filter', '-webkit-backdrop-filter',
          'transform-origin', 'background-position', 'background-size', 'box-shadow', 'text-shadow',
          'mask-position', 'mask-size', 'object-position', 'filter', 'outline-offset', 'outline-width',
          'perspective', 'perspective-origin', 'transform-style', 'backface-visibility', 'mix-blend-mode',
          'background-blend-mode', '-fui-refraction', '-fui-dispersion', '-fui-thickness', '-fui-highlight')


def shorthand(name, value):
    defaults = _ANIMATION if name == 'animation' else _TRANSITION
    result = dict((key, []) for key in defaults)
    for item in splitValues(textValue(value), ','):
        values = defaults.copy()
        duration = True
        for part in splitValues(item):
            if _TIME.match(part):
                key = 'duration' if duration else 'delay'
                duration = False
            elif (part in ('linear', 'ease', 'ease-in', 'ease-out', 'ease-in-out', 'step-start', 'step-end')
                  or part.startswith(('cubic-bezier(', 'steps('))):
                key = 'timing-function'
            elif name == 'transition':
                key = 'property'
            elif part in ('normal', 'alternate', 'reverse', 'alternate-reverse'):
                key = 'direction'
            elif part in ('forwards', 'backwards', 'both'):
                key = 'fill-mode'
            elif part in ('running', 'paused'):
                key = 'play-state'
            elif part == 'infinite' or number(part, None) is not None:
                key = 'iteration-count'
            elif part == 'none' and values['name'] != 'none':
                key = 'fill-mode'
            else:
                key = 'name'
            values[key] = part
        for key, value in values.items():
            result[key].append(value)
    for key, values in result.items():
        yield name + '-' + key, ','.join(values)


def _seconds(value):
    match = _TIME.match(value)
    if not match:
        return 0.0
    amount, unit = match.groups()
    return float(amount) * (.001 if unit == 'ms' else 1.0)


def _options(style, name):
    animation = name == 'animation'
    defaults = _ANIMATION if animation else _TRANSITION
    lists = {}
    for key, default in defaults.items():
        value = style.get(name + '-' + key, default)
        lists[key] = splitValues(textValue(value), ',') or [default]
    for index, item in enumerate(lists['name' if animation else 'property']):
        if item == 'none':
            continue
        values = dict((key, parts[index % len(parts)]) for key, parts in lists.items())
        values['duration'] = max(0.0, _seconds(values['duration']))
        values['delay'] = _seconds(values['delay'])
        yield index, item, values


def _value(style, name):
    if name in style:
        return style[name]
    if name.endswith('-radius') or name.startswith(('padding-', 'margin-')):
        return 0
    return _INITIAL.get(name)


def _inherits(node, value):
    for child in node.children:
        if child.inheritColor:
            child.style['color'] = value
            child.decorations = None
            _inherits(child, value)


class _Transition(object):

    def __init__(self, now, options, sample):
        self.start = now + options['delay']
        self.duration = options['duration']
        self.ease = easing(options['timing-function'])
        self.sample = sample

    def value(self, now):
        elapsed = now - self.start
        if elapsed >= self.duration:
            return None
        progress = 0.0 if elapsed < 0 else self.ease(elapsed / self.duration)
        return self.sample(progress)


class _Animation(object):

    def __init__(self, now, options, frames, style, previous):
        self.duration = options['duration']
        self.delay = options['delay']
        self.direction = options['direction']
        self.fill = options['fill-mode']
        count = options['iteration-count']
        self.count = None if count == 'infinite' else max(0.0, number(count, 1))
        self.start = previous.start if previous else now
        if previous and previous.paused is not None:
            self.start += now - previous.paused
        if previous and previous.duration > 0 and previous.duration != self.duration:
            # 切换播放速度时保留已经走过的圈数，包括负延时指定的初始相位。
            elapsed = now - self.start - previous.delay
            if elapsed >= 0:
                self.start = now - self.delay - elapsed * self.duration / previous.duration
        self.paused = now if options['play-state'] == 'paused' else None
        self.tracks = {}
        self.running = False
        timing = options['timing-function']
        points = {}
        for position, values in frames:
            curve = values.pop('animation-timing-function', timing)
            for name, value in values.items():
                if not name.startswith(('animation-', 'transition-')):
                    points.setdefault(name, {})[position] = value, curve
        # 每个属性单独找相邻的两个关键帧。缺少的端点取元素自身的样式。
        for name, values in points.items():
            base = _value(style, name)
            values.setdefault(0.0, (base, timing))
            values.setdefault(1.0, (base, timing))
            stops = sorted(values.items())
            parts = []
            for (left, (a, curve)), (right, (b, unused)) in zip(stops, stops[1:]):
                sample = interpolate(name, a, b)
                if sample is not None:
                    parts.append((left, right, easing(curve), sample))
            if parts:
                self.tracks[name] = parts

    def progress(self, now):
        elapsed = (self.paused if self.paused is not None else now) - self.start - self.delay
        self.running = False
        if elapsed < 0:
            self.running = self.paused is None
            if self.fill not in ('backwards', 'both'):
                return None
            index, fraction = 0, 0.0
        elif self.duration <= 0 or (self.count is not None and elapsed >= self.duration * self.count):
            if self.fill not in ('forwards', 'both'):
                return None
            count = 1.0 if self.count is None else self.count
            index = max(0, int(math.ceil(count)) - 1)
            fraction = count - index
        else:
            self.running = self.paused is None
            cycles = elapsed / self.duration
            index = int(cycles)
            fraction = cycles - index
        reverse = self.direction in ('reverse', 'alternate-reverse')
        if self.direction.startswith('alternate') and index % 2:
            reverse = not reverse
        return 1.0 - fraction if reverse else fraction

    def apply(self, now, values):
        progress = self.progress(now)
        if progress is not None:
            for name, parts in self.tracks.items():
                for left, right, ease, sample in parts:
                    if left <= progress <= right:
                        values[name] = sample(ease((progress - left) / (right - left)))
                        break


class _Motion(object):
    """目标样式和本帧显示的样式分开保存，避免重渲染时重新启动动画。"""

    def __init__(self, node, sheet, now, previous, oldStyle):
        self.node = node
        self.sheet = sheet
        self.variables = node.variables
        self.base = node.style.copy()
        self.animations = []
        self.transitions = {}
        self.names = set()
        self.running = False
        style = self.base
        if 'animation-name' in style:
            for index, name, options in _options(style, 'animation'):
                if name not in sheet.keyframes:
                    continue
                key = index, name
                old = previous and dict(previous.animations).get(key)
                frames = sheet.frames(name, node.variables)
                animation = _Animation(now, options, frames, style, old)
                self.animations.append((key, animation))
                self.names.update(animation.tracks)
        if oldStyle is None or 'transition-duration' not in style:
            return
        options = list(_options(style, 'transition'))
        for name in set(oldStyle) | set(style):
            if name.startswith(('transition-', 'animation-', '--')):
                continue
            old = previous and previous.transitions.get(name)
            start, end = _value(oldStyle, name), _value(style, name)
            if old is None and start == end:
                continue
            for index, prop, params in reversed(options):
                if prop not in ('all', name) and not name.startswith(prop + '-'):
                    continue
                if old and start == end:
                    self.transitions[name] = old
                elif params['duration'] + params['delay'] > 0:
                    if old:
                        current = old.value(now)
                        if current is not None:
                            start = current
                    sample = interpolate(name, start, end)
                    if sample is not None:
                        self.transitions[name] = _Transition(now, params, sample)
                break
        self.names.update(self.transitions)

    def update(self, now):
        values = {}
        self.running = False
        for key, animation in self.animations:
            animation.apply(now, values)
            self.running |= animation.running
        for name, transition in list(self.transitions.items()):
            value = transition.value(now)
            if value is None:
                del self.transitions[name]
            else:
                values[name] = value
                self.running = True
        changed = layout = False
        for name in self.names:
            value = values.get(name, self.base.get(name))
            if self.node.style.get(name) == value:
                continue
            if value is None:
                self.node.style.pop(name, None)
            else:
                self.node.style[name] = value
            if name == 'color':
                _inherits(self.node, value or 'black')
            self.node.decorations = None
            self.node._edgeKey = None
            changed = True
            layout |= name not in _PAINT and not name.endswith('-color')
        return changed, layout


class Timeline(object):

    def __init__(self):
        self.clock = time.time
        self.hidden = None
        self.offset = 0.0
        self.clear()

    def clear(self):
        self.styles = {}
        self.motions = {}
        self.active = []

    def _now(self):
        return (self.clock() if self.hidden is None else self.hidden) - self.offset

    def bind(self, nodes, sheet, unchanged=None):
        now = self._now()
        styles, motions = {}, {}
        self.active = []
        for node in nodes:
            key, style = node.key, node.style
            if style['display'] == 'none':
                continue
            if unchanged and key in unchanged and key in self.motions:
                motion = self.motions[key]
                motions[key] = motion
                styles[key] = motion.base
                if motion.running:
                    self.active.append(motion)
                continue
            styles[key] = style
            if 'animation-name' not in style and 'transition-duration' not in style:
                continue
            motion = self.motions.get(key)
            if (motion and motion.sheet is sheet and motion.base == style and
                    motion.variables == node.variables):
                # 只换了组件实例或相邻元素的状态，不必重新解析关键帧和缓动曲线。
                motion.node = node
            else:
                motion = _Motion(node, sheet, now, motion, self.styles.get(key))
            motions[key] = motion
            styles[key] = motion.base
            motion.update(now)
            if motion.running:
                self.active.append(motion)
        self.styles, self.motions = styles, motions

    def tick(self, visible):
        if not visible:
            if self.hidden is None:
                self.hidden = self.clock()
            return False, False
        if self.hidden is not None:
            self.offset += self.clock() - self.hidden
            self.hidden = None
        if not self.active:
            return False, False
        now = self._now()
        changed = layout = False
        for motion in self.active[:]:
            dirty, size = motion.update(now)
            changed |= dirty
            layout |= size
            if not motion.running:
                self.active.remove(motion)
        return changed, layout
