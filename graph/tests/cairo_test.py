#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
import importlib.util
import pathlib
import subprocess
import sys
import tempfile
import cairo

root = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('cairo_export', root / 'tools/cairo_export.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
with tempfile.TemporaryDirectory() as temp:
    out = pathlib.Path(temp)
    mode = sys.argv[2] if len(sys.argv) > 2 else 'menu'
    subprocess.run([sys.argv[1], str(out), mode], check=True)
    scene = m.load_scene(out / 'workspace.json')
    m.export(scene, out)
    assert (out / 'cairo.pdf').read_bytes().startswith(b'%PDF-')
    assert b'<svg' in (out / 'cairo.svg').read_bytes()
    png = cairo.ImageSurface.create_from_png(str(out / 'cairo.png'))
    assert (png.get_width(), png.get_height()) == (960, 528)
    # Compare flat interior pixels, not antialiased edges. Cairo and SIS have different AA.
    ppm = (out / 'workspace.ppm').read_bytes().split(b'\n', 3)[3]
    data = png.get_data()
    # Choose guaranteed flat regions, away from font-dependent glyph edges.
    samples = [(140, 10), (300, 100), (700, 400), (5, 20)] if mode == 'menu' else [(900, 40), (900, 400), (780, 420), (740, 420), (850, 445)]
    for x, y in samples:
        offset = y * png.get_stride() + x * 4
        p = int.from_bytes(data[offset:offset+4], sys.byteorder)
        rgb = ((p >> 16) & 255, (p >> 8) & 255, p & 255)
        i = (y * 960 + x) * 3
        assert all(abs(a-b) <= 1 for a, b in zip(rgb, ppm[i:i+3])), (x,y,rgb,ppm[i:i+3])
    invalid = out / 'invalid.json'
    invalid.write_text('{"schema":"sis-graph.display-list.v1","width":9999,"height":1,"paths":[]}')
    try:
        m.load_scene(invalid)
    except ValueError:
        pass
    else:
        raise AssertionError('invalid dimensions accepted')
