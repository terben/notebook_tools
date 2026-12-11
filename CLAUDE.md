# Project Guidelines

## Purpose

This repository contains small, standalone command-line utilities for working with Jupyter notebooks, particularly in teaching workflows.

The tools should remain easy to understand, adapt, and combine in the Unix toolbox style. This is a collection of scripts, **not a Python package**.

## Core principles

- **Keep it simple.** Prefer short, direct implementations over abstractions and general-purpose frameworks.
- **Preserve independence.** Each script must remain usable on its own; do not introduce shared project modules merely to eliminate a little duplication.
- **Favor composability.** Use predictable command-line behavior, paths, exit statuses, and output suitable for shell workflows.
- **Minimize dependencies.** Prefer the Python standard library and existing tools such as `nbformat` and `jupyter nbconvert` where appropriate.
- **Target experienced users.** Handle common mistakes clearly, but avoid extensive validation or defensive code for malformed notebooks and obscure edge cases.
- **Avoid feature creep.** Document reasonable limitations instead of implementing every possible variant.

## Code and CLI conventions

- Write code comments, docstrings, CLI help, and documentation in English.
- Use `argparse` in Python scripts; provide `-h` / `--help` for every utility, including shell scripts.
- Accept the input notebook as a positional argument. Prefer `-o` / `--output` for output paths where applicable.
- Do not overwrite input notebooks by default. The output-clearing script is intentionally an in-place tool; document that behavior clearly.
- Keep shell utilities in shell when they are clearer that way. Do not convert scripts to Python solely for uniformity.
- Prefer descriptive names and a few useful comments over lengthy explanations of obvious code.
- Keep the scripts easy to read as individual files; avoid unnecessary configuration and packaging infrastructure.

## Existing tools

- `clear_output_notebook.sh`: clear cell outputs, intentionally in place, with an optional backup.
- `create_student_notebook.py`: remove cells whose sources begin with `## SOLUTION` or `!! SOLUTION` to create a student version.
- `embed_images.py`: embed local Markdown images as notebook attachments and local HTML images as data URIs; leave remote images unchanged.
- `extract_images.py`: extract embedded images and optionally create a notebook referring to extracted local files.
- `notebook_to_pdf.py`: convert a notebook to PDF via Pandoc (Markdown cells) and Typst, without LaTeX or a browser; HTML `<img>` tags are kept, other raw HTML is dropped.

Preserve these intended behaviors unless a change is explicitly requested. In particular, do not introduce complex solution parsing or require byte-for-byte notebook round trips.

## Testing and changes

- For behavioral changes, run a few focused checks using representative notebooks, including the embed → extract → restore workflow when relevant.
- Prefer small integration tests or fixtures over a comprehensive testing framework.
- Review changes for unnecessary code growth and new dependencies.
- Update the README when usage, options, behavior, or limitations change.
- Explain non-obvious tradeoffs and remaining limitations briefly in the final report.
- Do not create commits, push, publish, or change repository remotes unless explicitly asked.

## Current work: `notebook_to_pdf.py` (branch `pdf_tool`)

Status as of 2026-12-11: first complete version committed on branch `pdf_tool`; not merged. The user is testing it with real teaching notebooks before continuing in a new chat.

Background and agreed architecture (do not reopen without a new reason):

- Goal: reliable notebook → PDF on Linux, macOS and Windows, also for unattended batch runs over many notebooks; primarily used by teachers; notebooks rarely contain widgets or other special output.
- Rejected: `nbconvert --to pdf` (LaTeX, failed on real notebooks), `nbconvert --to webpdf` (could not be installed on Windows), `nbconvert --to html` (unreliable across systems and setups), any headless browser (unwanted dependency for batch use), WeasyPrint (Pango/GTK system libraries on Windows).
- Chosen: own Typst generation. Markdown cells go through one Pandoc call (`commonmark_x` → Typst, TeX math translated offline); code cells and outputs are written directly as Typst markup; the `typst` Python package compiles the PDF with built-in fonts only (`ignore_system_fonts=True`) for identical output everywhere. Dependencies: `nbformat`, `typst`, `pypandoc_binary` (all pip wheels, no system installs).
- Agreed details: built-in Typst fonts; missing local images → warning plus a note in the PDF, no abort; one notebook per call, batches via shell loops (README shows bash and PowerShell).
- Requirements from the user: a notebook-like look (not pixel-identical), and images embedded in HTML (`<img src="data:...">`, as produced by `embed_images.py`) must be kept.

Handled on purpose: `<img>` tags become Markdown images (alt, width); `<div>`/`<center>`/`<p>` wrapper tags are removed so their content survives; links to unknown labels become plain text (Typst would abort); long words in code/output get zero-width spaces; Windows CRLF from Pandoc is normalized; `text/markdown` and `text/latex` outputs (SymPy) go through the same Pandoc call and win over a PNG of the same formula; a single-formula LaTeX output is set as left-aligned display math; display math wider than the page is set as breakable inline math in display style and scaled only as far as its widest top-level part (fraction, matrix) requires; math: `{\rm x}`- and `\cal{X}`-style font switches become `\mathrm`/`\mathcal`, `\tag{n}` becomes `\qquad (n)` (Pandoc drops it or fails after a letter), and symbol names Pandoc 3.9 writes but Typst 0.15 removed (`dot.circle` etc. → Unicode characters, `sect` → defined in the preamble); MIME types map to fixed file extensions (Typst detects formats by extension). Documented limitations are in the README.

Testing without installing anything permanently:

```sh
# one notebook (writes NOTEBOOK.pdf next to it)
uv run --no-project --with nbformat --with typst --with pypandoc_binary python notebook_to_pdf.py NOTEBOOK.ipynb

# additionally keep the generated Typst source (NOTEBOOK.typ) for debugging a problem notebook
uv run --no-project --with nbformat --with typst --with pypandoc_binary python notebook_to_pdf.py NOTEBOOK.ipynb --keep-typst

# many notebooks (bash)
for nb in DIR/*.ipynb; do uv run --no-project --with nbformat --with typst --with pypandoc_binary python notebook_to_pdf.py "$nb" || echo "failed: $nb"; done
```

```powershell
# many notebooks (PowerShell)
Get-ChildItem DIR\*.ipynb | ForEach-Object { uv run --no-project --with nbformat --with typst --with pypandoc_binary python notebook_to_pdf.py $_.FullName }
```

Open points:

- Collect the user's findings from testing real notebooks and fix what fits the decision rule below.
- Tested on the SymPy course `physik_mit_sympy_tutor_ws2526` (SymPy_Kurs, Woche_*; 33 notebooks, all convert). Notebooks with graphviz trees must be executed in the conda env `physik_mit_sympy_ss2026` (has `dot`); the SVG output then converts fine.
- Only tested on Windows so far (Python 3.12); macOS and Linux untested; Python 3.9 only checked for dependency availability.
- Unrelated, pre-existing: `test_clear_output` fails on Windows (it executes the `.sh` file directly, WinError 193). On this Windows checkout the four older scripts show a mode change 755 → 644 in the working tree; it was deliberately not committed.

## Decision rule

When choosing between a compact implementation with a documented limitation and a significantly more complex implementation that covers rare edge cases, prefer the compact implementation unless the edge case is important for the intended teaching workflows.
