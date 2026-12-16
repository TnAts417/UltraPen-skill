"""Measure known Han advances and check an independent line after reloading style.json."""
import json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from PIL import Image
import pymupdf as fitz
from test_cjk import CS, E, PT, SCRIPTS, fill_cells
import calibrate as K
import render_sheet as RS


def fill_han(out, delta):
    """Place ink at known centres in the printed writing area, independently of the fitter."""
    layout = json.loads((out / 'template_layout.json').read_text('utf8'))
    files = []
    with fitz.open(out / 'template.pdf') as doc:
        for pg in layout['pages']:
            lines = [ln for ln in pg.get('lines', []) if ln['kind'] == 'text' and all(map(CS.is_han, ln['text']))]
            if not lines:
                continue
            pix = doc[pg['page'] - 1].get_pixmap(dpi=300, colorspace=fitz.csGRAY)
            page = Image.frombytes('L', (pix.width, pix.height), pix.samples)
            for ln in lines:
                unit = ln['xh_mm'] * 300 / 25.4
                side = round(unit * 1.8)
                for i, ch in enumerate(ln['text']):
                    x = round(250 + i * (1.8 + delta) * unit)
                    y = round(ln['base_mm'] * 300 / 25.4 - unit * 1.6)
                    mask = Image.fromarray((E.LIB.by[ch][0].A * 255).astype('uint8')).resize((side, side))
                    page.paste(0, (x, y, x + side, y + side), mask)
            files.append(out / f"line{pg['page']}.png")
            page.save(files[-1])
    assert files, 'No Han calibration lines'
    return files


def check(root):
    root.mkdir(exist_ok=True)
    text = '学习中文分析数据，数学分析中文学习。'
    src = root / 'sheet.md'
    src.write_text(text, encoding='utf8')
    subprocess.run([sys.executable, SCRIPTS / 'plan_template.py', '--content', src, '--out', root,
                    '--effort', 'quick'], check=True)
    files, _ = fill_cells(root)
    lib = root / 'lib'
    cmd = [sys.executable, SCRIPTS / 'extract_template.py', '--layout', root / 'template_layout.json',
           '--library', lib, '--no-harvest']
    subprocess.run(cmd + ['--fresh', *files], check=True)
    E.set_library(E.Lib(lib))
    assert E.HAND.get('han_gap', 0) == 0
    blank = np.ones((100, 600), np.float32)
    for s in ('中，文', '中 文', '中A1文', '中$x$文', '学习中文', '学习中文甲'):
        assert not K.han_gaps(blank, s)
    assert not K.han_gaps(blank * 0, '学习中文')
    sample = K.render_text('学习中文', 48, 3)
    assert not K.han_gaps(sample, '学习中甲')
    assert not K.han_gaps(sample, '学，中文')
    assert not K.han_gaps(sample, '学 中文')
    assert not K.han_gaps(sample, '学A中文')
    for delta in (-0.18, 0.24):
        lines = fill_han(root, delta)
        subprocess.run(cmd + lines, check=True)
        style = json.loads((lib / 'style.json').read_text('utf8'))
        gap = style['params']['han_gap']
        ev = style['evidence']['han_gap']
        assert ev['lines'] == 2 and ev['pairs'] == 14
        # Three pixels at the 4 mm guide for registration and the two ink edges.
        assert abs(gap - delta) < 3 / (4 * 300 / 25.4), (gap, delta)
        E.set_library(E.Lib(lib))
        E.HAND.update(word_size=0, jit_size=0)
        held = '数据学习中文'
        chunks = E.para_chunks(held)
        line, = E.break_lines(chunks, 20)
        for (x, a), (y, b) in zip(line.items, line.items[1:]):
            assert x + E.ink_right(a.items[-1]) <= y + E.ink_left(b.items[0])
        measured = float(np.mean(np.diff([x for x, b in line.items]))) - 1.8
        print('planted, estimated, held-out advance correction:', delta, gap, measured)
        assert abs(measured - delta) < abs(delta)
        assert all(x + b.w <= 4 for ln in E.break_lines(chunks, 4) for x, b in ln.items)
        assert all(ln.items[0][0] == 0 for ln in E.break_lines(chunks, 4))
        assert [round(g, 4) for b, g in E.para_chunks('中**文**，学习')] == [0, gap, 0, gap]
        assert all(g == 0 for b, g in E.para_chunks('中A文1中$x$文'))
        assert E.para_chunks('中 文')[1][1] > 0
        cfg = root / 'manual.json'
        cfg.write_text(json.dumps({'hand': {'han_gap': 0}}), encoding='utf8')
        RS.setup(cfg, lib, [], str(src))
        assert all(g == 0 for b, g in E.para_chunks(held))
        subprocess.run(cmd + lines, check=True)
        assert E.Lib(lib).hand['han_gap'] == gap
        bad = dict(kind='text', text='学习中文', n=blank)
        assert K.calibrate(lib, [bad], 'unreadable', keep=True) is None
        assert K.calibrate(lib, [], 'blank', keep=True) is None
        assert E.Lib(lib).hand['han_gap'] == gap
    merged, evidence = K.merge_habits({'han_gap': -0.2}, {'han_gap': ev}, {'han_gap': 0.2}, {'han_gap': ev})
    assert merged['han_gap'] == 0 and evidence['han_gap'] == {'lines': 4, 'pairs': 28}


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(sys.argv[1] if len(sys.argv) > 1 else tmp))
    print('PASS')
