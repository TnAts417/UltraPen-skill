"""Run the Chinese example with printed samples. Pass a fresh directory to keep the output."""
import json, sys, tempfile
from pathlib import Path
from test_cjk import CS, E, SCRIPTS, fill_cells
from test_han_gap import fill_han
from test_hwcs import hwcs
from selftest import pdf_differs

EXAMPLE = SCRIPTS.parent / 'examples' / 'chinese'


def read(path):
    return json.loads(path.read_text('utf8'))


def example(work):
    form = work / 'template'
    hwcs(work, 'start', EXAMPLE / 'sheet.tex', '--paper', 'A4', '--effort', 'quick')
    plan = read(form / 'plan.json')
    assert set('学习中文數據“《》”') <= set(plan['inventory']['characters'])
    assert not plan['fix_before_writing']
    files, _ = fill_cells(form)
    hwcs(work, 'ingest', *files)
    E.set_library(E.Lib(work / 'lib'))
    hwcs(work, 'ingest', *fill_han(form, -0.18))
    assert E.Lib(work / 'lib').hand['han_gap'] < 0
    hwcs(work, 'render', '--preview')
    assert not pdf_differs(work / 'out' / 'report.json')

    addition = (EXAMPLE / 'more.md').read_text('utf8')
    with (work / 'content.md').open('a', encoding='utf8') as f:
        f.write('\n\n' + addition)
    hwcs(work, 'supplement')
    extra = work / 'supplement1'
    assert read(extra / 'plan.json')['boxes']['cjk']['missing'] == 2
    files, _ = fill_cells(extra)
    assert 'every character' in hwcs(work, 'ingest', *files)
    hwcs(work, 'render', '--final', 'chinese')
    report = work / 'out' / 'report.json'
    r = read(report)
    assert not pdf_differs(report)
    assert not r['warnings']['missing'] and not r['warnings']['unknown_cmd']
    assert not read(work / 'out' / 'qa' / 'check.json')['problems']
    archive = work / 'chinese_handwriting_library.zip'
    assert archive.is_file()
    again = work / 'reuse'
    hwcs(again, 'start', EXAMPLE / 'sheet.tex', '--paper', 'Letter', '--effort', 'quick', '--library', archive)
    reused = read(again / 'template' / 'plan.json')
    assert reused['paper'] == 'Letter' and reused['boxes']['cjk']['total'] == 0
    hwcs(again, 'render', '--preview')
    assert not pdf_differs(again / 'out' / 'report.json')
    lines = [it for it in r['items'] if it['kind'] == 'line']
    assert any(it['li'] > 0 for it in lines)
    assert any('95.8%' in it['text'] for it in lines) and any('Python' in it['text'] for it in lines)
    assert any('再检查结果。' in it['text'].replace(' ', '') for it in lines)
    assert any(it['kind'] == 'display' for it in r['items'])
    for it in lines:
        text = it['text'].strip()
        assert text and text[0] not in CS.CLOSE and text[-1] not in CS.OPEN, text
        assert 'squeezed' not in it.get('marks', [])
        assert 0 <= it['x_mm'] < it['x_mm'] + it['w_mm'] <= r['page_mm'][0]
        assert 0 <= it['y_mm'] < it['y_mm'] + it['h_mm'] <= r['page_mm'][1]


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        example(Path(sys.argv[1] if len(sys.argv) > 1 else tmp).resolve())
    print('PASS')
