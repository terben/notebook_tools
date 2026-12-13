"""Integration tests for the notebook utilities.

Run from the repository root:  python3 -m unittest discover tests
"""
import base64
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook, new_output

ROOT = Path(__file__).resolve().parent.parent
# 1x1 transparent PNG
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==')
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>'


def run(*args, **kwargs):
    return subprocess.run(args, cwd=kwargs.pop('cwd', None), check=True,
                          capture_output=True, text=True, **kwargs)


class NotebookToolsTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def write_nb(self, name, cells):
        path = self.dir / name
        nbformat.write(new_notebook(cells=cells), path)
        return path

    def test_clear_output(self):
        if shutil.which('jupyter') is None:
            self.skipTest('jupyter not installed')
        cell = new_code_cell('print(1)', execution_count=1,
                             outputs=[new_output('stream', name='stdout', text='1\n')])
        nb_path = self.write_nb('nb.ipynb', [cell, new_markdown_cell('Text')])
        run(ROOT / 'clear_output_notebook.sh', '--backup', nb_path)

        nb = nbformat.read(nb_path, as_version=4)
        self.assertEqual(nb.cells[0].outputs, [])
        self.assertIsNone(nb.cells[0].execution_count)
        self.assertEqual(nb.cells[0].source, 'print(1)')
        self.assertEqual(nb.cells[1].source, 'Text')
        backup = nbformat.read(str(nb_path) + '.bak', as_version=4)
        self.assertEqual(len(backup.cells[0].outputs), 1)

    def test_student_notebook(self):
        nb_path = self.write_nb('sheet.ipynb', [
            new_markdown_cell('# Exercise 1'),
            new_code_cell('## SOLUTION\nx = 42'),
            new_markdown_cell('!! SOLUTION\nThe answer is 42.'),
            new_code_cell('x = ...  # your code'),
            new_markdown_cell('Not a ## SOLUTION cell'),
        ])
        run(sys.executable, ROOT / 'create_student_notebook.py', nb_path)

        nb = nbformat.read(self.dir / 'sheet_student.ipynb', as_version=4)
        self.assertEqual([c.source for c in nb.cells],
                         ['# Exercise 1', 'x = ...  # your code', 'Not a ## SOLUTION cell'])
        self.assertEqual(len(nbformat.read(nb_path, as_version=4).cells), 5)

        # stdin/stdout
        out = run(sys.executable, ROOT / 'create_student_notebook.py', '-', '-o', '-',
                  input=nb_path.read_text()).stdout
        self.assertEqual(len(nbformat.reads(out, as_version=4).cells), 3)

    def test_embed_extract_restore(self):
        (self.dir / 'img').mkdir()
        (self.dir / 'img' / 'dot.png').write_bytes(PNG)
        (self.dir / 'my figure.svg').write_bytes(SVG)
        code = new_code_cell('1 + 1', execution_count=1,
                             outputs=[new_output('execute_result', {'text/plain': '2'}, execution_count=1)])
        md = ('Intro\n'
              '![dot](img/dot.png "A dot")\n'
              '![again](img/dot.png)\n'
              '![spaces](<my figure.svg>)\n'
              '<img src="img/dot.png" width="50">\n'
              '<img src=\'my%20figure.svg\'>\n'
              '![remote](https://example.org/x.png)\n'
              '![missing](nope.png)\n')
        # A second cell gets an attachment with the same name.
        nb_path = self.write_nb('lecture.ipynb', [code, new_markdown_cell(md),
                                                  new_markdown_cell('![dot](img/dot.png)')])
        original = nb_path.read_bytes()

        # embed
        result = run(sys.executable, ROOT / 'embed_images.py', nb_path)
        self.assertIn('Embedded 4 Markdown and 2 HTML image(s)', result.stderr)
        self.assertIn('nope.png', result.stderr)
        self.assertEqual(nb_path.read_bytes(), original)
        embedded_path = self.dir / 'lecture_embedded.ipynb'
        nb = nbformat.read(embedded_path, as_version=4)
        self.assertEqual(nb.cells[0], nbformat.read(nb_path, as_version=4).cells[0])
        cell = nb.cells[1]
        self.assertEqual(set(cell.attachments), {'dot.png', 'my_figure.svg'})
        self.assertIn('![dot](attachment:dot.png "A dot")', cell.source)
        self.assertIn('![again](attachment:dot.png)', cell.source)
        self.assertIn('![spaces](attachment:my_figure.svg)', cell.source)
        self.assertIn('<img src="data:image/png;base64,', cell.source)
        self.assertIn("<img src='data:image/svg+xml;base64,", cell.source)
        self.assertIn('![remote](https://example.org/x.png)', cell.source)
        self.assertIn('![missing](nope.png)', cell.source)

        # extract only: source notebook unchanged, no restored notebook
        embedded = embedded_path.read_bytes()
        run(sys.executable, ROOT / 'extract_images.py', embedded_path, '-d', self.dir / 'only')
        self.assertEqual(embedded_path.read_bytes(), embedded)
        self.assertFalse((self.dir / 'lecture_restored.ipynb').exists())
        files = sorted(p.name for p in (self.dir / 'only').iterdir())
        self.assertEqual(files, ['cell_002_image.png', 'cell_002_image.svg',
                                 'dot.png', 'dot_1.png', 'my_figure.svg'])
        self.assertEqual((self.dir / 'only' / 'dot.png').read_bytes(), PNG)
        self.assertEqual((self.dir / 'only' / 'cell_002_image.svg').read_bytes(), SVG)

        # extract and restore, with relative paths and the image directory
        # (containing a space) and the restored notebook in different directories
        restored_path = self.dir / 'out' / 'restored.ipynb'
        run(sys.executable, ROOT / 'extract_images.py', 'lecture_embedded.ipynb',
            '-d', 'my images', '-o', 'out/restored.ipynb', cwd=self.dir)
        nb = nbformat.read(restored_path, as_version=4)
        cell = nb.cells[1]
        self.assertNotIn('attachments', cell)
        self.assertNotIn('data:', cell.source)
        self.assertIn('![dot](../my%20images/dot.png "A dot")', cell.source)
        self.assertIn('![spaces](../my%20images/my_figure.svg)', cell.source)
        self.assertIn('<img src="../my%20images/cell_002_image.png" width="50">', cell.source)
        self.assertEqual(nb.cells[2].source, '![dot](../my%20images/dot_1.png)')
        self.assertEqual(nb.cells[0].outputs[0].data['text/plain'], '2')

        # re-embedding the restored notebook gives the same images again
        reembedded_path = self.dir / 'again.ipynb'
        run(sys.executable, ROOT / 'embed_images.py', restored_path, '-o', reembedded_path)
        before = nbformat.read(embedded_path, as_version=4).cells[1]
        after = nbformat.read(reembedded_path, as_version=4).cells[1]
        self.assertEqual(after.source, before.source)
        self.assertEqual(after.attachments, before.attachments)

    def test_notebook_to_pdf(self):
        if not all(importlib.util.find_spec(m) for m in ('typst', 'pypandoc')):
            self.skipTest('typst or pypandoc not installed')
        (self.dir / 'dot.png').write_bytes(PNG)
        png64 = base64.b64encode(PNG).decode('ascii')
        md = new_markdown_cell(
            '# Title\n'
            'Math $x^2$, see [below](#below) and [nowhere](#nowhere).\n\n'
            '![file](dot.png)\n![attached](attachment:a.png)\n\n'
            f'<div align="center"><img src="data:image/png;base64,{png64}" width="40"></div>\n\n'
            '![remote](https://example.org/x.png)\n![missing](nope.png)\n\n'
            '## Below\n\n'
            # MathJax-only TeX: line breaks outside an environment, vmatrix,
            # a trailing \\ and \label
            '$$\\det A = \\begin{vmatrix} a & b \\\\ c & d \\\\ \\end{vmatrix} \\\\ = ad - bc'
            ' \\label{eq:det}$$\n')
        md.attachments = {'a.png': {'image/png': png64}}
        code = new_code_cell('print("a\\\\b")', execution_count=1, outputs=[
            new_output('stream', name='stdout', text='a\\b\n'),
            new_output('display_data', {'image/svg+xml': SVG.decode(), 'text/plain': '<svg>'}),
            # SymPy-like formula: the LaTeX is used, not the PNG
            new_output('execute_result', {'text/latex': r'$\displaystyle \rho_{\rm c} \odot$',
                                          'image/png': png64, 'text/plain': 'rho_c'},
                       execution_count=1),
            new_output('display_data', {'text/markdown': 'x = $\\frac{1}{2}$',
                                        'text/plain': '<Markdown object>'})])
        nb_path = self.write_nb('lecture.ipynb', [md, code])

        result = run(sys.executable, ROOT / 'notebook_to_pdf.py', nb_path, '--keep-typst')
        self.assertIn('nope.png', result.stderr)
        self.assertTrue((self.dir / 'lecture.pdf').read_bytes().startswith(b'%PDF'))
        typ = (self.dir / 'lecture.typ').read_text(encoding='utf-8')
        self.assertEqual(typ.count('image("'), 4)  # file, attachment, <img>, SVG output
        self.assertIn('#link(<below>)', typ)
        self.assertNotIn('<nowhere>', typ)
        self.assertIn('#link("https://example.org/x.png")', typ)
        self.assertIn('missing image: nope.png', typ)
        self.assertIn('#prompt("In [1]:")', typ)
        self.assertEqual(typ.count('#richoutput['), 2)
        self.assertIn('upright(c)', typ)
        self.assertIn('⊙', typ)
        self.assertIn('x = $1 / 2$', typ)
        self.assertNotIn('Markdown object', typ)
        self.assertIn('mat(delim: "|", a, b; c, d)', typ)
        self.assertIn('\\\n= a d - b c', typ)
        self.assertNotIn('eq:det', typ)

        run(sys.executable, ROOT / 'notebook_to_pdf.py', nb_path, '-o', self.dir / 'other.pdf')
        self.assertTrue((self.dir / 'other.pdf').is_file())

    def test_notebook_to_pdf_cases(self):
        """All handled cases convert without error or Pandoc warning; this
        mainly checks that the installed Pandoc and Typst versions still fit."""
        if not all(importlib.util.find_spec(m) for m in ('typst', 'pypandoc')):
            self.skipTest('typst or pypandoc not installed')
        result = run(sys.executable, ROOT / 'notebook_to_pdf.py',
                     ROOT / 'tests' / 'notebook_to_pdf_cases.ipynb', '-o', self.dir / 'cases.pdf')
        self.assertNotIn('WARNING', result.stderr)
        self.assertNotIn('could not be typeset', result.stderr)
        self.assertTrue((self.dir / 'cases.pdf').is_file())

    def test_notebook_to_pdf_typst_errors(self):
        """Parts that Typst rejects are replaced by a note; a PDF is still written."""
        if not all(importlib.util.find_spec(m) for m in ('typst', 'pypandoc')):
            self.skipTest('typst or pypandoc not installed')
        broken_png = base64.b64encode(b'not a png').decode('ascii')
        md = new_markdown_cell('## Below\nA damaged image: ![x](attachment:bad.png)')
        md.attachments = {'bad.png': {'image/png': broken_png}}
        nb_path = self.write_nb('broken.ipynb', [
            new_markdown_cell('# Top\nSee [below](#Below).'),
            md,
            new_code_cell('plot()', execution_count=1, outputs=[
                new_output('display_data', {'image/png': broken_png, 'text/plain': '<Figure>'}),
                new_output('stream', name='stdout', text='still here\n')])])

        result = run(sys.executable, ROOT / 'notebook_to_pdf.py', nb_path)
        self.assertIn('warning: cell 2 could not be typeset: failed to decode image', result.stderr)
        self.assertIn('warning: output of cell 3 could not be typeset: failed to decode image',
                      result.stderr)
        self.assertNotIn('cell 1 ', result.stderr)  # the link to the replaced cell still works
        self.assertTrue((self.dir / 'broken.pdf').read_bytes().startswith(b'%PDF'))

    def test_notebook_to_pdf_damaged_input(self):
        """Damaged cells and outputs give warnings, not tracebacks; code in
        Markdown stays unchanged; the notebook is never overwritten."""
        if not all(importlib.util.find_spec(m) for m in ('typst', 'pypandoc')):
            self.skipTest('typst or pypandoc not installed')
        nb_path = self.write_nb('damaged.ipynb', [
            new_markdown_cell('# Code\n```latex\n\\label{eq:a} {\\bf x} \\tag{1} ![p](plot.png)\n```\n'
                              'and `\\label{b}`, raw Typst `#nonexistent()`{=typst}'),
            new_markdown_cell('# Comment\n<!-- not closed'),  # swallows the cell separator
            new_markdown_cell('# Fence\n```python\nprint(1)'),  # closed at the end of the cell
            new_markdown_cell('# After'),
            new_code_cell('plot()', execution_count=1, outputs=[
                new_output('display_data', {'image/png': 'not base64!', 'text/plain': '<Figure>'})])])

        result = run(sys.executable, ROOT / 'notebook_to_pdf.py', nb_path, '--keep-typst')
        self.assertEqual(result.stderr.count('warning:'), 1)
        self.assertIn('warning: invalid image/png output', result.stderr)
        typ = (self.dir / 'damaged.typ').read_text(encoding='utf-8')
        self.assertIn('\\label{eq:a} {\\bf x} \\tag{1} ![p](plot.png)', typ)
        self.assertIn('`\\label{b}`', typ)
        self.assertIn('`#nonexistent()`', typ)
        self.assertIn('= After', typ)
        self.assertIn('"<Figure>"', typ)

        before = nb_path.read_bytes()
        failed = subprocess.run([sys.executable, ROOT / 'notebook_to_pdf.py', nb_path, '-o', nb_path],
                                capture_output=True, text=True)
        self.assertEqual(failed.returncode, 2)
        self.assertIn('would overwrite', failed.stderr)
        self.assertEqual(nb_path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
