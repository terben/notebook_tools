#!/usr/bin/env python3
"""Convert a Jupyter notebook to PDF without LaTeX or a web browser.

Markdown cells are translated by Pandoc (CommonMark with TeX math), code cells
and outputs are written directly as Typst markup, and the Typst compiler
produces the PDF. Both come as Python packages (pypandoc_binary, typst), so the
conversion works the same way on Linux, macOS and Windows and needs no network.

Images in Markdown (![alt](src)) and HTML (<img src="...">) are included:
attachments, data URIs and local files (relative to the notebook directory).
Remote images become links. Other raw HTML in Markdown cells is dropped. Code
outputs are rendered as Markdown or LaTeX (e.g. SymPy formulas), images (PNG,
JPEG, GIF, SVG) or plain text. Cells that Typst cannot typeset are replaced
by a note with the error and their source (for outputs: their plain text),
with a warning on stderr; the PDF is still written. Code in Markdown cells
is left as it is. Meant for trusted notebooks: local images are read from
any path the notebook refers to.
"""
import argparse
import base64
import binascii
import hashlib
import mimetypes
import re
import shutil
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path
from urllib.parse import unquote, urlsplit

import nbformat

try:
    import pypandoc
    import typst
except ImportError:
    sys.exit('error: notebook_to_pdf.py needs typst and pypandoc: pip install typst pypandoc_binary')

# Pandoc writes Typst code for its own idea of Typst, and Typst renames things
# between versions; the fixes below were made for these versions (README).
TESTED_VERSIONS = 'typst 0.15.2, Pandoc 3.9 (pypandoc_binary 1.17)'

# ![alt](src) or ![alt](<src with spaces> "title"); groups: prefix, src, suffix
MD_IMAGE = re.compile(r'(!\[[^\]]*\]\(\s*)(<[^>\n]*>|[^\s)]+)((?:\s+(?:"[^"]*"|\'[^\']*\'))?\s*\))')
HTML_IMAGE = re.compile(r'<img\b[^>]*>', re.IGNORECASE)
# Block wrappers such as <div align="center"> would turn their whole content
# into raw HTML, which Pandoc drops; removing the tags keeps the content.
HTML_WRAPPER = re.compile(r'</?(?:div|center|p)\b[^>]*>', re.IGNORECASE)
# Long runs without spaces get invisible break points, so they wrap at the margin.
LONG_WORD = re.compile(r'(\S{60})(?=\S)')
HTML_ATTR = re.compile(r'(\w+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))')
LABEL = re.compile(r'^<([^<>\s]+)>$', re.MULTILINE)
INTERNAL_LINK = re.compile(r'#link\(<([^<>\s]+)>\)')
ANSI_ESCAPE = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')
SINGLE_FORMULA = re.compile(r'\s*\$(?!\$)([^$]*)\$\s*')
# Old TeX font switches such as {\rm crit} or \cal{R}, which Pandoc's math
# parser rejects.
OLD_FONT_COMMAND = re.compile(r'\\(rm|bf|it|sf|tt|cal)\s*(?=\{)')
OLD_FONT_SWITCH = re.compile(r'\{\\(rm|bf|it|sf|tt|cal)\b\s*([^{}]*)\}')
# Pandoc drops \tag{...} (or fails on it), so equation numbers are written out;
# \label{...} has no use in the PDF and makes Pandoc fail next to a tag.
EQUATION_TAG = re.compile(r'\\tag\*?\{([^{}]*)\}')
EQUATION_LABEL = re.compile(r'\\label\{[^{}]*\}')
# \ref{label} and \eqref{label} become the number of a tagged equation.
LABEL_TAG = re.compile(r'\\label\{([^{}]*)\}\s*\\tag\*?\{([^{}]*)\}|\\tag\*?\{([^{}]*)\}\s*\\label\{([^{}]*)\}')
EQUATION_REF = re.compile(r'\\(eq)?ref\{([^{}]*)\}')
# Code in Markdown, which the rewrites below must leave alone: fenced blocks
# (group 2 matches if the block is not closed in the cell) and code spans.
# Indented code blocks are not recognized (they look like nested list items).
CODE = re.compile(r'^[ ]{0,3}(`{3,}(?=[^`\n]*$)|~{3,}).*?(?:\n[ ]{0,3}\1[ \t]*$|(\Z))'
                  r'|``[^\n]*?``|`[^`\n]*`', re.DOTALL | re.MULTILINE)
# Display math is matched first to leave it as it is.
KEEP = r'\$\$.*?\$\$'
# MathJax also typesets environments such as \begin{align} outside $$ (at the
# start of a line, not indented as code), Pandoc does not.
BARE_ENVIRONMENT = re.compile(KEEP + r'|^([ ]{0,3})(\\begin\{([A-Za-z]+\*?)\}.*?\\end\{\3\})',
                              re.DOTALL | re.MULTILINE)
# Pandoc ignores $ x$ with spaces inside the dollars, MathJax does not.
SPACED_MATH = re.compile(KEEP + r'|(?<![\\$])\$(?!\$)([ \t]*)([^$\n]*?)([ \t]*)(?<!\\)\$', re.DOTALL)
# Pandoc's math parser knows no mm (only em, pt, in, cm).
HSPACE_MM = re.compile(r'\\hspace\{\s*([\d.]+)\s*mm\s*\}')
# Pandoc writes the invalid Typst delimiter "||" for vmatrix and Vmatrix (and
# \left\|): vmatrix is rewritten before Pandoc, so "||" left after it is ‖.
VMATRIX = re.compile(r'\\(begin|end)\{vmatrix\}')
# A line break \\ just before \end{...} would add an empty row.
TRAILING_BREAK = re.compile(r'\\\\\s*(?=\\end\{)')
DISPLAY_MATH = re.compile(r'\$\$(.+?)\$\$', re.DOTALL)
INNERMOST_ENVIRONMENT = re.compile(r'\\begin\{([^{}]*)\}(?:(?!\\begin\{).)*?\\end\{\1\}', re.DOTALL)
# Math symbol names Pandoc writes but recent Typst versions no longer know;
# the characters themselves work with every Typst version.
OLD_SYMBOLS = {'dot.circle.big': '⨀', 'times.circle.big': '⨂', 'dot.circle': '⊙',
               'minus.circle': '⊖', 'times.circle': '⊗', 'dash.circle': '⊝'}
OLD_SYMBOL = re.compile(r'(?<![A-Za-z.])(?:' + '|'.join(map(re.escape, OLD_SYMBOLS)) + r')(?![A-Za-z])')
CELL_SEPARATOR = 'NOTEBOOKTOPDFCELLSEPARATOR'
# Raw Typst in Markdown (`...`{=typst}) is not passed through.
MARKDOWN_FORMAT = 'commonmark_x-raw_attribute'
# Typst recognizes image formats by file extension.
EXTENSIONS = {'image/png': '.png', 'image/jpeg': '.jpg', 'image/gif': '.gif',
              'image/svg+xml': '.svg', 'image/webp': '.webp'}
OUTPUT_IMAGES = ('image/png', 'image/jpeg', 'image/gif', 'image/svg+xml')

# Typst set-up for a notebook-like look. Only fonts built into Typst are used,
# so the PDF looks the same on every system.
PREAMBLE = '''#set page(paper: "a4", margin: 15mm)
#set text(font: "Libertinus Serif", size: 10.5pt)
#show raw: set text(font: "DejaVu Sans Mono", size: 8.5pt)
#show link: set text(fill: rgb("#1a5fb4"))
#set image(fit: "contain")
#let horizontalrule = line(length: 100%, stroke: 0.5pt + luma(180))
#let prompt(label) = block(sticky: true, above: 1.2em, below: 0.4em,
  text(size: 8pt, fill: rgb("#303f9f"), raw(label)))
#let code(body) = block(width: 100%, fill: luma(247), stroke: 0.5pt + luma(215),
  inset: 6pt, radius: 2pt, body)
#let output(body) = block(width: 100%, inset: (x: 6pt, y: 2pt), body)
// Display math that is too wide is set as inline math in display style, which
// Typst breaks at operators. It is scaled down only as far as needed to fit
// its widest top-level part, which cannot break (a fraction or a matrix).
#show math.equation.where(block: true): it => layout(size => {
  if measure(it).width <= size.width { return it }
  let inline(body) = math.equation(block: false, math.display(body))
  let parts = if it.body.has("children") { it.body.children } else { (it.body,) }
  let widest = calc.max(..parts.map(part => measure(inline(part)).width))
  let factor = calc.min(1, size.width / widest)
  scale(x: factor * 100%, y: factor * 100%, reflow: true,
    block(width: size.width / factor, {
      // line heights from the actual formula size, so tall lines do not overlap
      set text(top-edge: "bounds", bottom-edge: "bounds")
      set par(leading: 0.8em)
      inline(it.body)
    }))
})
#let richoutput(body) = output({
  show math.equation.where(block: true): set align(start)
  body
})
#let sect = symbol("∩", ("sq", "⊓"), ("big", "⋂"))
'''


class ImageStore:
    """Write images to the Typst working directory and return their file names."""

    def __init__(self, workdir, notebook_dir):
        self.workdir, self.notebook_dir = workdir, notebook_dir

    def add(self, data, suffix):
        name = hashlib.sha1(data).hexdigest()[:16] + suffix.lower()
        (self.workdir / name).write_bytes(data)
        return name

    def from_src(self, src, attachments):
        """Return the file name for an image reference, 'remote' or None if missing."""
        src = src.strip().removeprefix('<').removesuffix('>')
        try:
            if src.startswith('attachment:'):
                mime, data = next(iter(attachments[unquote(src[11:])].items()))
                return self.add(base64.b64decode(data), EXTENSIONS.get(mime, '.png'))
            if src.startswith('data:'):
                header, data = src[5:].split(',', 1)
                return self.add(base64.b64decode(data), EXTENSIONS.get(header.split(';')[0], '.png'))
        except (KeyError, StopIteration, ValueError, binascii.Error):
            print(f'warning: invalid embedded image: {src[:60]}', file=sys.stderr)
            return None
        parsed = urlsplit(src)
        if parsed.scheme or parsed.netloc:
            return 'remote'
        path = self.notebook_dir / unquote(parsed.path)
        mime, _ = mimetypes.guess_type(path)
        if not path.is_file() or not mime or not mime.startswith('image/'):
            print(f'warning: image not found: {src}', file=sys.stderr)
            return None
        return self.add(path.read_bytes(), path.suffix)


def outside_code(function, source):
    """Apply function to the parts of the Markdown source outside code."""
    result, start = [], 0
    for match in CODE.finditer(source):
        result += [function(source[start:match.start()]), match.group(0)]
        start = match.end()
    return ''.join(result) + function(source[start:])


def wrap_line_breaks(match):
    """Wrap display math with line breaks \\\\ outside any environment, which
    MathJax accepts but Pandoc does not, in aligned (with &) or gathered."""
    math = top_level = match.group(1)
    while True:
        stripped = INNERMOST_ENVIRONMENT.sub('', top_level)
        if stripped == top_level:
            break
        top_level = stripped
    if '\\\\' not in top_level:
        return match.group(0)
    environment = 'aligned' if '&' in top_level else 'gathered'
    return f'$$\\begin{{{environment}}}{math}\\end{{{environment}}}$$'


def prepare_math(source):
    """Rewrite TeX math that MathJax accepts but Pandoc rejects or drops."""
    source = BARE_ENVIRONMENT.sub(
        lambda m: f'{m.group(1)}$${m.group(2)}$$' if m.group(2) else m.group(0), source)
    source = SPACED_MATH.sub(
        lambda m: f'${m.group(2)}$' if m.group(2) and (m.group(1) or m.group(3)) else m.group(0), source)
    source = HSPACE_MM.sub(lambda m: f'\\hspace{{{float(m.group(1)) / 10:g}cm}}', source)
    source = OLD_FONT_COMMAND.sub(r'\\math\1', source)
    source = OLD_FONT_SWITCH.sub(r'{\\math\1{\2}}', source)
    source = EQUATION_LABEL.sub('', source)
    source = EQUATION_TAG.sub(r'\\qquad (\1)', source)
    source = VMATRIX.sub(lambda m: r'\left|\begin{matrix}' if m.group(1) == 'begin'
                         else r'\end{matrix}\right|', source)
    source = DISPLAY_MATH.sub(wrap_line_breaks, source)
    return TRAILING_BREAK.sub('', source)


def prepare_markdown(source, attachments, images):
    """Point image references to files in the working directory and fix math,
    outside code.

    HTML <img> tags become Markdown images (keeping alt and width), because
    raw HTML does not survive the conversion to Typst. A code block left open
    is closed, as Jupyter does at the end of a cell.
    """
    def image_markdown(alt, src, width=''):
        name = images.from_src(src, attachments)
        if name == 'remote':
            return f'[{alt or src}]({src})'
        if name is None:
            return f'`missing image: {src}`'
        if width.isdigit():
            width += 'px'
        return f'![{alt}]({name})' + (f'{{width={width}}}' if width else '')

    def replace_md(match):
        alt = match.group(1)[2:].split(']')[0]
        return image_markdown(alt, match.group(2))

    def replace_html(match):
        attrs = {m.group(1).lower(): m.group(2) or m.group(3) or m.group(4) or ''
                 for m in HTML_ATTR.finditer(match.group(0))}
        if 'src' not in attrs:
            return match.group(0)
        return image_markdown(attrs.get('alt', ''), attrs['src'], attrs.get('width', ''))

    def fix(text):
        text = HTML_IMAGE.sub(replace_html, MD_IMAGE.sub(replace_md, text))
        return HTML_WRAPPER.sub('\n', prepare_math(text))

    unclosed = [m.group(1) for m in CODE.finditer(source) if m.group(2) is not None]
    return outside_code(fix, source) + (f'\n{unclosed[0]}' if unclosed else '')


def typst_string(text):
    return '"' + text.replace('\\', '\\\\').replace('"', '\\"') + '"'


def typst_raw(text, language=None):
    """Return a Typst raw block for code or text output."""
    text = LONG_WORD.sub('\\1\u200b', text)
    lang = f'lang: {typst_string(language)}, ' if language else ''
    return f'raw(block: true, {lang}{typst_string(text)})'


def output_typst(out, images):
    """Return Typst markup for one code cell output.

    Markdown and LaTeX outputs (e.g. SymPy formulas) are returned as a tuple
    (Markdown text, Typst template) to be converted later by Pandoc. They take
    precedence over images, because SymPy may add a PNG of the same formula.
    """
    if out.output_type == 'stream':
        text = ANSI_ESCAPE.sub('', out.text)
    elif out.output_type == 'error':
        text = ANSI_ESCAPE.sub('', '\n'.join(out.traceback))
    else:
        data = out.get('data', {})
        for mime in ('text/markdown', 'text/latex'):
            if mime in data:
                text = data[mime]
                if mime == 'text/latex':
                    # A single formula ($\displaystyle ...$ from SymPy) or bare
                    # LaTeX such as \begin{align} is set as display math.
                    single = SINGLE_FORMULA.fullmatch(text)
                    if single or '$' not in text:
                        text = f'$$\n{single.group(1) if single else text}\n$$'
                return (prepare_markdown(text, {}, images), '#richoutput[\n{}\n]\n')
        for mime in OUTPUT_IMAGES:
            if mime in data:
                content = data[mime]
                try:
                    raw = content.encode() if mime == 'image/svg+xml' else base64.b64decode(content)
                except ValueError:  # the text form below is used instead
                    print(f'warning: invalid {mime} output', file=sys.stderr)
                    break
                return f'#output(image({typst_string(images.add(raw, EXTENSIONS[mime]))}))\n'
        text = ANSI_ESCAPE.sub('', data.get('text/plain', ''))
    text = text.rstrip('\n')
    return f'#output({typst_raw(text)})\n' if text else ''


def markdown_to_typst(texts):
    """Convert Markdown texts to Typst with as few Pandoc calls as possible."""
    # One Pandoc call for all texts keeps the conversion fast.
    converted = pypandoc.convert_text(f'\n\n{CELL_SEPARATOR}\n\n'.join(texts),
                                      'typst', format=MARKDOWN_FORMAT).split(CELL_SEPARATOR)
    if len(converted) != len(texts):  # e.g. an unclosed <!-- swallowed a separator
        converted = [pypandoc.convert_text(text, 'typst', format=MARKDOWN_FORMAT) for text in texts]
    return [text.replace('\r\n', '\n') for text in converted]


def notebook_to_typst(nb, images):
    """Return the Typst parts of nb as (name such as 'cell 3', Typst markup,
    text to show if the part fails: the source, or an output's plain text);
    images are written via images."""
    language = (nb.metadata.get('language_info', {}).get('name')
                or nb.metadata.get('kernelspec', {}).get('language') or 'python')

    # Equation numbers by label, for \ref and \eqref in any Markdown cell.
    tags = {}
    for cell in nb.cells:
        if cell.cell_type == 'markdown':
            for m in LABEL_TAG.finditer(cell.source):
                tags[m.group(1) or m.group(4)] = m.group(2) or m.group(3)

    def equation_ref(match):
        tag = tags.get(match.group(2))
        if tag is None:
            return match.group(0)
        return f'({tag})' if match.group(1) else tag

    # The markup is Typst, or (Markdown text, Typst template) for Pandoc.
    parts = []
    for number, cell in enumerate(nb.cells, 1):
        if cell.cell_type == 'markdown':
            source = outside_code(lambda text: EQUATION_REF.sub(equation_ref, text), cell.source)
            markdown = prepare_markdown(source, cell.get('attachments', {}), images)
            parts.append((f'cell {number}', (markdown, '{}'), cell.source))
        elif cell.cell_type == 'code':
            count = cell.execution_count or ' '
            parts.append((f'cell {number}',
                          f'#prompt("In [{count}]:")\n#code({typst_raw(cell.source, language)})\n',
                          cell.source))
            parts.extend((f'output of cell {number}', output_typst(out, images),
                          ANSI_ESCAPE.sub('', out.get('data', {}).get('text/plain', '')))
                         for out in cell.outputs)

    markdown = [markup[0] for _, markup, _ in parts if isinstance(markup, tuple)]
    converted = markdown_to_typst(markdown)

    # Typst refuses links to unknown labels (e.g. anchors of dropped HTML):
    # keep their text only.
    # Jupyter anchors keep case and punctuation (#Intro-Part-1.2), Pandoc's
    # labels do not (intro-part-12), so they are compared in a reduced form.
    def reduced(label):
        return re.sub(r'[^\w-]', '', label.lower())

    labels = {reduced(label): label for label in LABEL.findall('\n'.join(converted))}

    def fix(typst_text):
        typst_text = OLD_SYMBOL.sub(lambda m: OLD_SYMBOLS[m.group(0)], typst_text)
        typst_text = typst_text.replace('delim: "||"', 'delim: "‖"')
        return INTERNAL_LINK.sub(
            lambda m: f'#link(<{labels[reduced(m.group(1))]}>)' if reduced(m.group(1)) in labels
            else '#box', typst_text)

    converted = iter(map(fix, converted))
    return [(name, markup[1].format(next(converted)) if isinstance(markup, tuple) else markup, text)
            for name, markup, text in parts]


def compile_pdf(parts, source, output, workdir):
    """Compile the parts from notebook_to_typst to the PDF output.

    If Typst fails, each part is compiled on its own (Typst errors have no
    position) and failing parts are replaced by a note with the error and
    their source as plain text, so that a PDF is still written. Returns
    warnings for the replaced parts; raises TypstError if it still fails.
    """
    def compile_typst(markup, output=None):
        source.write_text(PREAMBLE + markup, encoding='utf-8')
        return typst.compile(str(source), output=str(output) if output else None,
                             root=str(workdir), ignore_system_fonts=True)

    try:
        compile_typst('\n'.join(markup for _, markup, _ in parts), output)
        return []
    except typst.TypstError:
        pass
    # Labels of other parts, so that links to them work in a part on its own.
    labels = set(LABEL.findall('\n'.join(markup for _, markup, _ in parts)))
    warnings = []
    for i, (name, markup, text) in enumerate(parts):
        own_labels = set(LABEL.findall(markup))
        try:
            compile_typst(markup + ''.join(f'\n#metadata(none) <{label}>' for label in labels - own_labels))
        except typst.TypstError as error:
            message = f'{name} could not be typeset: {str(error)[:200]}'
            warnings.append(message)
            note = f'#text(fill: red, {typst_string(message[0].upper() + message[1:])})'
            if text:
                note += f'\n#{typst_raw(text)}'
            # keep the labels, so that links to this cell still work
            parts[i] = (name, f'#block(width: 100%, stroke: 0.5pt + red, inset: 6pt)[{note}]\n'
                        + ''.join(f'#metadata(none) <{label}>\n' for label in own_labels), text)
    compile_typst('\n'.join(markup for _, markup, _ in parts), output)
    return warnings


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('notebook', help='input notebook')
    parser.add_argument('-o', '--output', help='output PDF (default: NOTEBOOK.pdf)')
    parser.add_argument('--keep-typst', action='store_true',
                        help='also write the generated Typst source next to the PDF (for debugging; '
                             'its images are in a temporary directory that is deleted, so it '
                             'does not compile on its own)')
    args = parser.parse_args()

    notebook = Path(args.notebook)
    output = Path(args.output) if args.output else notebook.with_suffix('.pdf')
    if not notebook.is_file():
        parser.error(f'notebook not found: {notebook}')
    if output.resolve() == notebook.resolve():
        parser.error(f'output would overwrite the notebook: {output}')
    try:
        nb = nbformat.read(notebook, as_version=4)
    except Exception as error:  # e.g. not JSON (a damaged file)
        sys.exit(f'error: cannot read notebook {notebook}: {str(error)[:200]}')

    workdir = Path(tempfile.mkdtemp(prefix='notebook_to_pdf_'))
    try:
        try:
            parts = notebook_to_typst(nb, ImageStore(workdir, notebook.parent))
        except RuntimeError as error:  # raised by pypandoc if Pandoc fails
            sys.exit(f'error: Pandoc failed for {notebook}: {str(error)[:300]}')
        if args.keep_typst:  # the complete document, even if parts fail later
            output.with_suffix('.typ').write_text(
                PREAMBLE + '\n'.join(markup for _, markup, _ in parts), encoding='utf-8')
        try:
            for warning in compile_pdf(parts, workdir / 'notebook.typ', output, workdir):
                print(f'warning: {warning}', file=sys.stderr)
        except typst.TypstError as error:
            # Typst errors often come from Pandoc output the Typst version
            # does not accept, so the versions help to find the cause.
            sys.exit(f'error: Typst failed for {notebook}: {error}\n'
                     f'  (installed: typst {version("typst")}, Pandoc {pypandoc.get_pandoc_version()};'
                     f' tested: {TESTED_VERSIONS})')
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    print(f'wrote {output}', file=sys.stderr)


if __name__ == '__main__':
    main()
