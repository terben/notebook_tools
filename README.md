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
# Linux / macOS (Bash)
for nb in lectures/*.ipynb; do python notebook_to_pdf.py "$nb" || echo "failed: $nb"; done
```

```powershell
# Windows (PowerShell)
Get-ChildItem lectures\*.ipynb | ForEach-Object { python notebook_to_pdf.py $_.FullName }
```

Problems that still allow a PDF are reported as `warning: ...` lines on
stderr: missing images, and cells that Typst cannot typeset (these appear in
the PDF as a red note with the error and the cell source). To find them in a
batch, collect stderr, e.g. `... 2>> pdf_warnings.txt`.

## Limitations

For known limitations of the tools, see [LIMITATIONS.md](LIMITATIONS.md).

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
