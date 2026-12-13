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
- Update the README when usage or options change, and LIMITATIONS.md when behavior or limitations change.
- Explain non-obvious tradeoffs and remaining limitations briefly in the final report.
- Do not create commits, push, publish, or change repository remotes unless explicitly asked.

## `notebook_to_pdf.py`: background and status

Status as of 2026-12-13: first version finished. Developed on branch `pdf_tool` (last commit `ce898f2`) and merged into `master`; the branch is deleted afterwards. Tested with real teaching notebooks (see "Testing history"); further findings from real notebooks are fixed one by one (see "Open points"). Pushing from this Windows machine needs `GIT_SSH_COMMAND=C:/Windows/System32/OpenSSH/ssh.exe` (Git Bash's ssh has no access to the GitHub key).

Background and agreed architecture (do not reopen without a new reason):

- Goal: reliable notebook → PDF on Linux, macOS and Windows, also for unattended batch runs over many notebooks; primarily used by teachers; notebooks rarely contain widgets or other special output.
- Rejected: `nbconvert --to pdf` (LaTeX, failed on real notebooks), `nbconvert --to webpdf` (could not be installed on Windows), `nbconvert --to html` (unreliable across systems and setups), any headless browser (unwanted dependency for batch use), WeasyPrint (Pango/GTK system libraries on Windows).
- Chosen: own Typst generation. Markdown cells go through one Pandoc call (`commonmark_x` → Typst, TeX math translated offline); code cells and outputs are written directly as Typst markup; the `typst` Python package compiles the PDF with built-in fonts only (`ignore_system_fonts=True`) for identical output everywhere. Dependencies: `nbformat`, `typst`, `pypandoc_binary` (all pip wheels, no system installs).
- Agreed details: built-in Typst fonts; missing local images → warning plus a note in the PDF, no abort; cells Typst cannot typeset → the same (always on, exit status 0, agreed 2026-12-12); one notebook per call, batches via shell loops (README shows bash and PowerShell).
- Requirements from the user: a notebook-like look (not pixel-identical), and images embedded in HTML (`<img src="data:...">`, as produced by `embed_images.py`) must be kept.

Handled on purpose (documented limitations are in LIMITATIONS.md):

- HTML in Markdown: `<img>` tags become Markdown images (alt, width); `<div>`/`<center>`/`<p>` wrapper tags are removed so their content survives; other raw HTML is dropped.
- Internal links: Jupyter anchors (`#Intro-Part-1.2`, case and punctuation kept) are matched to Pandoc's labels (`intro-part-12`) in a reduced form (lowercase, only `\w` and `-`); links to unknown labels become plain text (Typst would abort); long words in code/output get zero-width spaces; Windows CRLF from Pandoc is normalized; MIME types map to fixed file extensions (Typst detects formats by extension).
- Outputs: preference `text/markdown`, `text/latex`, images (PNG, JPEG, GIF, SVG), `text/plain`. Markdown and LaTeX outputs (SymPy) go through the same single Pandoc call as the Markdown cells (parts are collected as `(markdown, template)` tuples in `notebook_to_typst`) and win over a PNG of the same formula. A LaTeX output that is one formula (`$\displaystyle ...$`) or bare LaTeX is set as display math, left-aligned via `#richoutput`.
- Wide display math (Typst show rule in `PREAMBLE`): if wider than the page, it is set as inline math in display style, which Typst breaks at operators (also inside large parentheses); it is scaled down only as far as its widest top-level part (a fraction or matrix, which cannot break) requires; `top-edge/bottom-edge: "bounds"` prevents overlapping tall lines. Typst cannot measure overflow of a broken paragraph, hence the top-level-part heuristic.
- TeX math fixes before Pandoc (`prepare_math`, for MathJax-accepted TeX that texmath rejects): environments (`\begin{equation}`, `align`, ...) outside `$$` at the start of a line (max. 3 spaces, so indented code stays code) are wrapped in `$$`; spaces inside `$ ... $` are removed (Pandoc ignores such math); `\hspace{Nmm}` becomes `cm` (texmath knows no mm); `$$...$$` is skipped by these two regexes (`KEEP`); `{\rm x}` and `\cal{X}`-style font switches (rm, bf, it, sf, tt, cal) become `\mathrm` etc.; `\label{...}` is removed; `\tag{n}` becomes `\qquad (n)` (Pandoc drops it, or fails after a letter); `vmatrix` becomes `\left|` around `matrix`; line breaks `\\` in `$$...$$` outside any environment are wrapped in `aligned` (if `&` at top level) or `gathered`; a `\\` right before `\end{...}` is removed (it would add an empty row).
- Typst fixes after Pandoc (Pandoc 3.9 output that Typst 0.15 rejects): symbol names Typst removed (`dot.circle`, `times.circle`, ... → Unicode characters; `sect` for `\cap` → defined as a symbol in the preamble so prose like "sect. 3" is untouched); `delim: "||"`, which Pandoc writes for vmatrix, Vmatrix and `\left\|` alike, becomes `"‖"` (vmatrix was rewritten before, so what is left is a double bar).
- Typst errors (`compile_pdf`): `notebook_to_typst` returns parts `(name, Typst markup, fallback text)`, one per Markdown cell, code cell and output (name `cell N` or `output of cell N`; fallback text is the cell source or the output's `text/plain`). If the whole document fails, each part is compiled alone with the preamble (Typst errors carry no position); other parts' labels are added as `#metadata(none) <label>` so internal links do not fail. Failing parts become a red box `Cell N could not be typeset: <error>` (or `Output of cell N ...`) plus the fallback text as raw text, keeping their labels; stderr gets `warning: cell N could not be typeset: ...`; exit status 0. Only if the second full compile still fails: error with installed and tested versions (`TESTED_VERSIONS`), exit 1. The regression-notebook test asserts that no cell was replaced, otherwise version problems would go unnoticed.
- `\ref{x}`/`\eqref{x}` (in any Markdown cell) become `n`/`(n)` if some cell has `\label{x}` next to `\tag{n}`; otherwise they stay as TeX text. ANSI colour codes are removed from stream, error and `text/plain` outputs.
- An unreadable notebook (e.g. not JSON) gives `error: cannot read notebook ...` and exit status 1 instead of a traceback.
- Not handled (rare): `\atop` and other macros texmath does not know stay as TeX source with a Pandoc warning.
- Review `gutachten.md` (external report, untracked, 2026-12-13), implemented: all Markdown rewrites (math fixes, images, HTML wrappers, `\ref`) run only outside code (`CODE`: fenced ``` and ~~~ blocks, code spans; indented code is not recognized because it looks like nested lists, documented); a code block left open at the end of a cell is closed there; if Pandoc swallows a cell separator (e.g. unclosed `<!--`), each Markdown text is converted alone; Pandoc failures → `error: Pandoc failed ...`, exit 1; invalid base64 in image outputs → warning, text form; red notes for failing outputs show the output's `text/plain` and say `output of cell N`; `-o` equal to the input is refused (exit 2); raw Typst is disabled (`commonmark_x-raw_attribute`); README: limitations per tool (now in LIMITATIONS.md), trusted notebooks, `--keep-typst` not compilable on its own, uv command for the tests. Checked: all 56 lecture notebooks in `notebook_test/Week_*` give byte-identical PDFs before and after; tests pass with Python 3.9 and 3.12.

Testing history (all on Windows, Python 3.12, Pandoc 3.9, Typst 0.15.2):

- `Cosmological_Simulations_III_tutor.ipynb` (astronomy lecture, many `{\rm ...}`, `\odot`, `\tag`): converts cleanly after the math fixes.
- SymPy course (33 notebooks, executed with nbclient in a uv environment with sympy, numpy, scipy, matplotlib, sympy_plot_backends, ipywidgets, graphviz, nbclient, ipykernel): all convert; this led to the Markdown/LaTeX output rendering and the wide-formula handling. Notebooks that draw expression trees with `graphviz` need the `dot` program (not in the pip package); executed in the user's conda env `physik_mit_sympy_ss2026` (which has `dot`), their SVG outputs convert fine. The course folder has been removed from this checkout again.
- 46 student submissions of one astronomy project (catalogue crossmatching; saved without outputs; folder `notebook_test`, not part of the repository): all convert after the fixes above, except a damaged file (Python code saved as `.ipynb`, clear error message) and one formula with mismatched `\begin{pmatrix}...\end{bmatrix}` (invalid TeX, stays as TeX source). Seen but left as is: `||e||` written with plain bars is set with small gaps between the bars.
- Lecture course "Scientific Programming with Python" (56 notebooks in `notebook_test/Week_01` ... `Week_10`, almost all saved without outputs; converted as they are, 2026-12-13): led to the bare-environment, spaced-inline-math, `\hspace{mm}`, `\ref`/`\tag` and stream-ANSI fixes. Left: one `\atop` (Week_02/04_Lecture_Review), two images missing in the notebooks themselves (Week_07). Executing them was judged not worth it (outputs mostly Matplotlib images and text).
- `tests/notebook_to_pdf_cases.ipynb`: on creation it found that `Vmatrix` was still broken (fixed) and that Jupyter-style internal links (e.g. tables of contents) were turned into plain text (fixed).
- Visual checks: render the finished PDF to PNG with pypdfium2, e.g. `uv run --no-project --with pypdfium2 python -c "import pypdfium2 as p; p.PdfDocument('X.pdf')[0].render(scale=1.3).to_pil().save('X.png')"`, then view the PNG.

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

- Maintenance (agreed 2026-12-12): much of the code is small TeX/Typst fixes, because the tool translates MathJax-style TeX (very permissive) with Pandoc's texmath (a subset) and because Pandoc's Typst output and Typst versions drift apart. Measures taken: tested versions in the README and in `TESTED_VERSIONS`; regression notebook `tests/notebook_to_pdf_cases.ipynb` with every handled case (the test fails on any error or Pandoc warning; look at its PDF after updates). Every new fix gets a case there. The user keeps providing notebooks; if new problems keep appearing (no convergence), evaluate the Typst package `mitex` (LaTeX math → Typst inside Typst; would need to be bundled for offline use) as a replacement for texmath.
- Next step: the user has several notebooks with **very** long formulas; check them with the new wide-formula handling. If single fractions or matrices are far wider than the page (and become unreadably small), discuss options before implementing anything (e.g. breaking them is not possible in Typst; alternatives would be more complex).
- Continue collecting the user's findings from real notebooks and fix what fits the decision rule below. The user puts new test notebooks into the checkout (e.g. `notebook_test/`, untracked; may contain student names, never commit or publish them). Workflow used so far: copy them to the scratchpad (no PDFs in the user's folder), convert each with the bash loop below, collect every stderr line that is not `wrote ...` (Pandoc `[WARNING]`, `warning: ...`, `error: ...`), group by cause, render suspicious pages with pypdfium2 and look at them; notebooks without outputs are converted as they are, executing them needs their packages (ask first). Each fix gets a case in `tests/notebook_to_pdf_cases.ipynb`, then re-run all test sets still available.
- Only tested on Windows so far; macOS and Linux untested; Python 3.9 tested (test suite, 2026-12-13). The minimum `typst` package version needed by the preamble (`measure` without styles, `layout`, `scale(reflow:)`) is not verified; the symbol-name fixes depend on the Pandoc/Typst versions (newer versions may rename further symbols).
- Unrelated, pre-existing: `test_clear_output` fails on Windows (it executes the `.sh` file directly, WinError 193). On this Windows checkout all five scripts show a mode change 755 → 644 in the working tree; it was deliberately not committed (stage with `git update-index --chmod=+x` after `git add` to keep 755).

## Decision rule

When choosing between a compact implementation with a documented limitation and a significantly more complex implementation that covers rare edge cases, prefer the compact implementation unless the edge case is important for the intended teaching workflows.
