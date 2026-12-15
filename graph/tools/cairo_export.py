#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Cairo reference renderer for passive SIS Display List v1 (not an execution engine)."""
import argparse
import json
import math
from pathlib import Path


def load_scene(path):
    with path.open('rb') as f:
        data = f.read(32 * 1024 * 1024 + 1)
    if len(data) > 32 * 1024 * 1024:
        raise ValueError('display list exceeds size limit')
    scene = json.loads(data)
    if not isinstance(scene, dict) or scene.get('schema') != 'sis-graph.display-list.v1':
        raise ValueError('unsupported display list')
    for dim in ('width', 'height'):
        if type(scene.get(dim)) is not int or not 1 <= scene[dim] <= 4096:
            raise ValueError('invalid dimensions')
    paths = scene.get('paths')
    if not isinstance(paths, list) or len(paths) > 32768:
        raise ValueError('invalid paths')
    count = 0
    for p in paths:
        rgba, segments = p['rgba'], p['segments']
        if not isinstance(rgba, list) or len(rgba) != 4 or any(type(v) is not int or not 0 <= v <= 255 for v in rgba):
            raise ValueError('invalid color')
        if not isinstance(segments, list):
            raise ValueError('invalid segments')
        count += len(segments)
        if count > 262144:
            raise ValueError('segment limit')
        opened = False
        for s in segments:
            if not isinstance(s, list) or not s or s[0] not in ('M', 'L', 'C', 'Z'):
                raise ValueError('invalid command')
            if len(s) != {'M': 3, 'L': 3, 'C': 7, 'Z': 1}[s[0]]:
                raise ValueError('invalid command arity')
            if any(type(v) not in (float, int) or abs(v) > 16384 or not math.isfinite(v) for v in s[1:]):
                raise ValueError('invalid coordinate')
            if s[0] != 'M' and not opened:
                raise ValueError('missing move')
            opened = s[0] != 'Z'
    return scene


def draw(cairo, surface, scene):
    ctx = cairo.Context(surface)
    ctx.set_source_rgb(1, 1, 1)
    ctx.paint()
    ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    for p in scene['paths']:
        ctx.new_path()
        for op, *args in p['segments']:
            if op == 'M': ctx.move_to(*args)
            elif op == 'L': ctx.line_to(*args)
            elif op == 'C': ctx.curve_to(*args)
            else: ctx.close_path()
        ctx.set_source_rgba(*(v / 255 for v in p['rgba']))
        ctx.fill()
    surface.flush()


def export(scene, directory):
    try:
        import cairo
    except ImportError as exc:
        raise RuntimeError('install python3-cairo (PyCairo)') from exc
    directory.mkdir(parents=True, exist_ok=True)
    w, h = scene['width'], scene['height']
    image = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    draw(cairo, image, scene)
    image.write_to_png(str(directory / 'cairo.png'))
    image.finish()
    for filename, factory in [('cairo.pdf', cairo.PDFSurface), ('cairo.svg', cairo.SVGSurface)]:
        surface = factory(str(directory / filename), w, h)
        draw(cairo, surface, scene)
        surface.finish()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scene', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        export(load_scene(args.scene), args.output)
    except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
