"""Incremental Chinese collection with printed ink. Pass a directory to keep the forms."""
import json, shutil, subprocess, sys, tempfile
from collections import Counter
from pathlib import Path
from test_cjk import CS, HL, PT, SCRIPTS, fill_cells


def test_order():
    freq = Counter('学习中文，分析数据。' + '学' * PT.FREQUENT + '数' * PT.COMMON)
    real = Counter('学中文，，。')
    _, need, seq, _ = PT.allocate(freq, real, 'quick', True)
    assert need['学'] == need['数'] == 2 and '中' not in need and '，' not in need
    chars = ''.join(filter(CS.is_cjk, seq))
    assert chars == '数习分据析学数学', chars


def incremental(root):
    root.mkdir(exist_ok=True)
    lib = root / 'lib'

    def plan(name, text, *args):
        out = root / name
        source = root / (name + '.md')
        source.write_text(text, encoding='utf8')
        subprocess.run([sys.executable, SCRIPTS / 'plan_template.py', '--content', source, '--out', out,
                        '--effort', 'quick', '--sentences', '0', *args], check=True)
        return json.loads((out / 'plan.json').read_text('utf8'))['boxes']['cjk']

    def collect(name, *flags):
        out = root / name
        files, _ = fill_cells(out)
        subprocess.run([sys.executable, SCRIPTS / 'extract_template.py', *files, '--library', lib,
                        '--layout', out / 'template_layout.json', *flags], check=True)
        return HL.load_index(lib)

    a, b = '学习中文，学习数学。', '学习中文，分析数据。'
    assert plan('A', a)['missing'] == len(set(a))
    idx = collect('A', '--fresh')
    g = next(g for g in idx['glyphs'] if g['ch'] == '中')
    g.update(ok=True, adj={'up': 0.1})
    HL.save_index(lib, idx)
    again = collect('A')
    assert len(again['glyphs']) == len(idx['glyphs'])
    saved = next(g for g in again['glyphs'] if g['ch'] == '中')
    assert saved['ok'] and saved['adj'] == {'up': 0.1}
    archive = shutil.make_archive(str(root / 'saved'), 'zip', lib)
    assert plan('B', b, '--library', archive) == dict(missing=3, extra=0, total=3)
    assert saved in collect('B')['glyphs']
    assert plan('repeat', b, '--library', lib)['total'] == 0
    more = collect('B', '--add-again')
    assert PT.library_state(lib)[0]['分'] == 2
    copies = [g for g in more['glyphs'] if g['ch'] == '分']
    copies[0]['on'] = False
    copies[1]['src'] = 'O'
    HL.save_index(lib, more)
    assert PT.library_state(lib)[0]['分'] == 0


if __name__ == '__main__':
    test_order()
    with tempfile.TemporaryDirectory() as tmp:
        incremental(Path(sys.argv[1] if len(sys.argv) > 1 else tmp))
    print('PASS')
