# -*- coding: utf-8 -*-
"""生成 FormUI 纸娃娃字形所用的独立实体标识和共用模型。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SLOTS = 192
GLYPHS = 8


def write(path, data):
    target = ROOT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=4) + '\n', encoding='utf-8')


def entity(index):
    name = 'fui_label_%02d' % index
    identifier = 'formui:' + name
    write('behavior/entities/client_entities/%s.json' % name, {
        'format_version': '1.19.50',
        'minecraft:entity': {
            'description': {'identifier': identifier, 'is_spawnable': False, 'is_summonable': False},
            'components': {}
        }
    })
    write('resource/entity/%s.entity.json' % name, {
        'format_version': '1.10.0',
        'minecraft:client_entity': {
            'description': {
                'identifier': identifier,
                'materials': {'default': 'fui_react_label'},
                'textures': {'default': 'textures/ui/fui_fonts/sans_00',
                             'symbols': 'textures/ui/fui_fonts/sans_01',
                             'extra': 'textures/ui/fui_fonts/sans_02'},
                'geometry': {'default': 'geometry.fui_react_label'},
                'render_controllers': ['controller.render.fui_react_glyphs']
            }
        }
    })


def geometry():
    # 每个面只用一半宽度，UV 的整数部分标识序号，余数标识顶点在左侧还是右侧。
    faces = []
    for index in range(GLYPHS):
        faces.append({
            'origin': [index - GLYPHS / 2, 0, 0],
            'size': [1, 1, 0.01],
            'uv': {'north': {'uv': [2 * index, 0], 'uv_size': [1, 16]}}
        })
    write('resource/models/entity/fui_react_label.geo.json', {
        'format_version': '1.12.0',
        'minecraft:geometry': [{
            'description': {
                'identifier': 'geometry.fui_react_label',
                'texture_width': 2 * GLYPHS, 'texture_height': 16,
                'visible_bounds_width': 4, 'visible_bounds_height': 4,
                'visible_bounds_offset': [0, 0, 0]
            },
            'bones': [{'name': 'root', 'pivot': [0, 0, 0], 'cubes': faces}]
        }]
    })


if __name__ == '__main__':
    geometry()
    for slot in range(SLOTS):
        entity(slot)
