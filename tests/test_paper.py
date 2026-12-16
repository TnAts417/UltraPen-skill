"""Check physical paper geometry and cached rendering without changing ink or layout."""
import json, tempfile
from unittest.mock import patch
from pathlib import Path
import numpy as np
from PIL import Image
from test_cjk import E, PT
import render_sheet as R
from selftest import pdf_differs


def geometry(root):
    path = root / 'config.json'
    for key, value in [('paper_style', 'dots'), ('paper_spacing_mm', 0), ('paper_spacing_mm', -3)]:
        path.write_text(json.dumps({key: value}))
        try:
            R.load_cfg(path)
        except ValueError as e:
            assert key in str(e)
        else:
            raise AssertionError((key, value))
    cfg = R.load_cfg(None)
    cfg.update(columns=2, column_rules=False, header={}, paper_spacing_mm=6.27)
    for orientation, paper in [('portrait', 'A4'), ('landscape', 'Letter')]:
        cfg.update(orientation=orientation, paper=paper)
        geo = R.Geometry(cfg)
        for dpi in (72, 200):
            px = dpi / 25.4
            x, y = round(geo.ML * px), round(geo.MT * px)
            for style in ('plain', 'ruled', 'grid'):
                cfg['paper_style'] = style
                pages = list(R.draw_pages([[], [], []], geo, cfg, 2, dpi))
                assert len(pages) == 2 and np.array_equal(*pages)
                ink = pages[0].min(2) < 255
                assert not ink[:y].any() and not ink[:, :x].any()
                assert not ink[round((geo.H - geo.MB) * px):].any()
                assert not ink[:, round((geo.W - geo.MR) * px):].any()
                if style == 'plain':
                    assert not ink.any()
                    continue
                for i in range(30):
                    yy = round((geo.MT + i * 6.27) * px)
                    assert ink[yy, x + 5]
                    xx = round((geo.ML + i * 6.27) * px)
                    assert ink[y + 5, xx] == (style == 'grid')
                assert not ink[y + 5, x + 5]


def content(root):
    cfg = R.load_cfg(None)
    cfg.update(columns=2, pages=1)
    E.set_style(cfg)
    E.set_library(PT.font_library('中文0123456789abx+='))
    Image.new('RGB', (90, 40), (255, 240, 249)).save(root / 'fig.png')
    E.FIG_DIRS[:] = [str(root)]
    blocks = E.parse_blocks('**中文** ab $x+2$\n\n$$ a+b=2\n\n[fig fig.png 0.5 trim=0]')
    geo = R.Geometry(cfg)
    cache = E.Memo()
    paste = E.Canvas.paste

    def record(canvas, raster, x, y, **kwargs):
        for layers in (raster.layers, raster.marks):
            for color, (dx, dy, alpha) in layers.items():
                strokes.append((color, x + dx, y + dy, alpha.shape, alpha.tobytes()))
        paste(canvas, raster, x, y, **kwargs)

    for style in (None, 'plain', 'ruled', 'grid', 'plain'):
        if style:
            cfg['paper_style'] = style
        cols, _ = R.layout(blocks, geo, 2, cfg['seed'])
        placed, check = [], []
        strokes = []
        with patch.object(E.Canvas, 'paste', record):
            img, = R.draw_pages(cols, geo, cfg, 2, R.CHECK_DPI, placed, cache, check)
        fresh, = R.draw_pages(cols, geo, cfg, 2, R.CHECK_DPI)
        assert np.array_equal(img, fresh)
        if not style:
            original, records, issues = img, placed, check
            ink = strokes
            figure = (img == (255, 240, 249)).all(2)
            assert figure.any()
            continue
        assert placed == records and check == issues and strokes == ink
        assert np.array_equal(img, original) == (style == 'plain')
        assert np.array_equal(img[figure], original[figure])
        # Antialiased edges blend with the paper. Opaque ink must remain byte-identical.
        solid = original.max(2) == 0
        assert solid.any() and np.array_equal(img[solid], original[solid])
        paths = R.render(cols, geo, cfg, 2, 100, root, prefix=style)
        pdf = str(root / (style + '.pdf'))
        R.write_pdf(paths, pdf, 100)
        report = root / 'report.json'
        report.write_text(json.dumps(dict(pdf=pdf, pages=paths)))
        assert not pdf_differs(report)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        geometry(Path(tmp))
        content(Path(tmp))
    print('PASS')
