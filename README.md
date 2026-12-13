# Jupyter Notebook Tools

## Motivation

When preparing Jupyter notebooks for teaching, I often need to create student-facing versions of my teaching materials. In particular, I want to:

- **Remove cell outputs** before distributing notebooks, so students receive clean notebooks without results from previous executions.
- **Remove solutions** from exercise notebooks while keeping them in the original notebooks used to prepare the course.
- **Embed images directly into notebooks** so students can open them without having to manage additional image files.
- **Create PDF versions** of notebooks reliably on any operating system, without LaTeX or a web browser.

I originally wrote a few small scripts to automate these recurring tasks. Over time, they evolved into a collection of small command-line utilities.

The tools are intentionally simple, independent, and designed to be combined in different workflows.

## The Tools

The collection currently consists of five small command-line utilities:

| Tool | Purpose |
| --- | --- |
| `clear_output_notebook.sh` | Clear all cell outputs, **in place** |
| `create_student_notebook.py` | Remove solution cells from an exercise notebook |
| `embed_images.py` | Embed local images referenced in Markdown cells |
| `extract_images.py` | Extract embedded images to files, optionally restoring local image links |
| `notebook_to_pdf.py` | Convert a notebook to PDF (Typst and Pandoc, no LaTeX or browser) |

Each tool is a standalone script with no dependencies on the other tools. You can use them individually, combine them in shell pipelines, or adapt them to your own teaching workflow.

## Prerequisites

- Python 3.9 or later
- [`nbformat`](https://pypi.org/project/nbformat/) for the Python tools
- `jupyter nbconvert` and Bash for `clear_output_notebook.sh`
- [`typst`](https://pypi.org/project/typst/) and [`pypandoc_binary`](https://pypi.org/project/pypandoc-binary/) for `notebook_to_pdf.py`; both are
  wheels with the Typst compiler and Pandoc included, so no system-wide
  installation is needed

```sh
pip install nbformat nbconvert typst pypandoc_binary
```

`notebook_to_pdf.py` was tested with typst 0.15.2 and pypandoc_binary 1.17
(Pandoc 3.9), with Python 3.9 and 3.12 on Windows; it is not yet tested on
Linux and macOS, although both packages provide wheels for them. Pandoc writes Typst code for its own view of Typst, and Typst
renames things between versions, so other versions may fail on some formulas
(`error: Typst failed ...`, which also shows the installed versions). To get
the tested versions:

```sh
pip install "typst==0.15.2" "pypandoc_binary==1.17"
```

## Installation

Clone the repository and put the scripts on your `PATH`, or call them by path:

```sh
git clone <repository-url> notebook_tools
export PATH="$PWD/notebook_tools:$PATH"
```

## Quick reference

All tools take a Jupyter notebook as their first argument. Use `-h` or `--help` for the full command-line options.

| Tool | Example |
| --- | --- |
| `clear_output_notebook.sh` | `clear_output_notebook.sh -b lecture.ipynb` |
| `create_student_notebook.py` | `create_student_notebook.py exercise.ipynb` |
| `embed_images.py` | `embed_images.py lecture.ipynb` |
| `extract_images.py` | `extract_images.py lecture_embedded.ipynb -r` |
| `notebook_to_pdf.py` | `notebook_to_pdf.py lecture.ipynb` |

Some important conventions:

- `clear_output_notebook.sh` modifies notebooks **in place**. Use `-b` to create a backup.
- `create_student_notebook.py` removes cells starting with `## SOLUTION` or `!! SOLUTION`.
- `embed_images.py` converts local Markdown images into notebook attachments and HTML images into data URIs. Image paths are resolved relative to the input notebook.
- `extract_images.py` writes embedded images to files. With `-r` or `-o`, it also creates a notebook with local image links.
- `notebook_to_pdf.py` writes `NOTEBOOK.pdf` next to the notebook unless `-o` is given. It works offline and uses only fonts built into Typst, so the PDF looks the same on every system.
- For the notebook-producing Python tools, `-o` specifies the output notebook. Input notebooks are not modified by default.
- `create_student_notebook.py` and `embed_images.py` support `-` for stdin/stdout, making shell pipelines possible.

Status messages and warnings are written to stderr.

## Examples

The [examples directory](examples/README.md) contains a small teaching notebook with exercises, solutions, saved outputs and local images.

Its step-by-step guide demonstrates how to:

1. Embed local images into a self-contained notebook.
2. Remove solution cells to create a student version.
3. Clear saved cell outputs.
4. Extract embedded images and restore local image links.
5. Create PDF versions of the teacher and the student notebook.

All generated files are kept separate from the original example notebook.

## Converting many notebooks to PDF

`notebook_to_pdf.py` converts one notebook per call and exits with a non-zero
status only if no PDF could be written (e.g. a damaged notebook file), so
batches are simple shell loops:

```sh
for nb in lectures/*.ipynb; do python notebook_to_pdf.py "$nb" || echo "failed: $nb"; done
```

```powershell
Get-ChildItem lectures\*.ipynb | ForEach-Object { python notebook_to_pdf.py $_.FullName }
```

Problems that still allow a PDF are reported as `warning: ...` lines on
stderr: missing images, and cells that Typst cannot typeset (these appear in
the PDF as a red note with the error and the cell source). To find them in a
batch, collect stderr, e.g. `... 2>> pdf_warnings.txt`.


## Limitations

### `embed_images.py` and `extract_images.py`

- Only images in Markdown cells are handled; images in code cell outputs are
  neither embedded nor extracted.
- Image references are found with simple regular expressions, not a full
  Markdown or HTML parser. Not supported: reference-style Markdown images
  (`![alt][ref]`), titles in parentheses (`![alt](x.png (Title))`), alt text
  containing `]`, paths containing `)` unless written as `<path>`, unquoted
  HTML `src` attributes, and data URIs containing line breaks.
- Image references inside Markdown code blocks are treated like any others.
- Markdown images with data URIs (`![alt](data:...)`) are not extracted.
- Images are recognized by file extension (`mimetypes`), not by content.
- Spaces in attachment names are replaced by underscores, because a Markdown
  link target must not contain unescaped spaces.
- Embedding and extracting is not a byte-for-byte round trip: attachment and
  file names may change (the same image used in two cells is extracted twice,
  e.g. as `plot.png` and `plot_1.png`), and the notebook JSON is rewritten by
  `nbformat`.

### `create_student_notebook.py`

- Only whole cells are removed; partial solutions inside cells are not parsed.

### `notebook_to_pdf.py`

The PDF has a notebook-like layout, not a pixel-identical copy of Jupyter's
view.

- Raw HTML in Markdown cells is dropped, except `<img>` tags (with `alt` and
  `width`) and the content of `<div>`, `<center>` and `<p>` wrappers. HTML
  tables, colours and other styling are lost. Raw Typst
  (`` `...`{=typst} ``) is not passed through either.
- Links to headings (`[...](#Heading-text)`) work; links to anchors
  defined in raw HTML (`<a id="...">`) become plain text.
- Remote images become links; missing local images become a short note
  (with a warning on stderr). Local image paths are resolved relative to the
  notebook, but may point anywhere (`../`, absolute paths): the tool is meant
  for trusted notebooks, like Jupyter itself.
- A cell that Typst cannot typeset (e.g. a damaged image, or Pandoc output
  that the installed Typst version rejects) is replaced by a red note with
  the error and the cell source as plain text (for an output: its plain text
  form, if the notebook has one), with a warning on stderr. Finding such
  cells compiles each part of the notebook separately, which takes a few
  seconds for large notebooks.
- Code outputs are shown as Markdown or LaTeX (e.g. SymPy formulas, set
  like math in Markdown cells and preferred over a PNG of the same formula),
  images (PNG, JPEG, GIF, SVG) or plain text; HTML outputs such as pandas
  tables appear in their text form, and JavaScript and widget outputs are
  not rendered. An image output with invalid data is shown in its text form
  (with a warning).
- Display formulas wider than the page are broken into several lines at
  `=`, `+`, `-` etc. Parts that cannot be broken (large fractions or
  matrices) are scaled down to fit, which can make them small.
- Math is translated from LaTeX to Typst by Pandoc; unusual macros may not
  be supported (Pandoc then warns, and the formula appears as TeX source).
  Some TeX that Jupyter's MathJax accepts is rewritten first: old font
  switches such as `{\rm crit}` or `\cal{R}` become `\mathrm{crit}` or
  `\mathcal{R}`; line breaks `\\` in display math outside an environment
  are wrapped in `aligned` (if the formula contains `&`) or `gathered`;
  `vmatrix`/`Vmatrix` become a `matrix` between `|` or `\|`; `\label{...}`
  is removed; environments such as `\begin{align}` written without `$$`
  (at the start of a line) are set as display math; spaces inside inline
  math (`$ x $`) are removed; `\hspace` in `mm` is converted to `cm`.
  Equation numbers from `\tag{n}` follow the formula instead of being
  aligned at the right margin. `\ref{label}` and `\eqref{label}` become the
  number of an equation with `\label{label}\tag{n}`; references to
  equations without `\tag` stay as TeX source, as does `\atop`.
- These rewrites (and image references) leave code in Markdown cells alone:
  fenced code blocks (```` ``` ```` or `~~~`) and code spans. Code blocks
  marked only by indentation are not recognized, because they look like
  nested list items; use fenced blocks for LaTeX examples. A code block left
  open at the end of a cell is closed there, as in Jupyter.
- Very long words in code and outputs get invisible break points, which
  also end up in text copied from the PDF.
- `--keep-typst` writes the generated Typst source for debugging. It refers
  to images in a temporary directory that is deleted afterwards, so it does
  not compile on its own, and it shows cells before any replacement by a red
  note.

## Tests

```sh
python3 -m unittest discover tests
```

The output-clearing test is skipped if `jupyter` is not installed, the PDF
tests if `typst` or `pypandoc_binary` is not installed (an `s` in the test
output). To run all tests without installing anything permanently:

```sh
uv run --no-project --with nbformat --with nbconvert --with typst --with pypandoc_binary python -m unittest discover tests
```

[`tests/notebook_to_pdf_cases.ipynb`](tests/notebook_to_pdf_cases.ipynb)
contains every case `notebook_to_pdf.py` handles on purpose (mostly TeX that
Jupyter accepts but Pandoc does not). The tests convert it and fail on any
error or Pandoc warning. After updating typst or pypandoc_binary, also convert
it by hand and look at the PDF: each case says what it should look like.
When a new problem is fixed, add a case to this notebook.

## License

MIT, see [LICENSE](LICENSE).

## Development note

### AI assistance

The original versions of these scripts were written by the
author. ChatGPT (OpenAI) and Claude Code (Anthropic) were subsequently
used to review and refactor the code, improve robustness and
consistency, and assist with documentation and testing.

The author reviewed the resulting changes and remains responsible for
the published code.
