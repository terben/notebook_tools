# Limitations

Known limitations of the tools. The README describes how to use them.

## `embed_images.py` and `extract_images.py`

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

## `create_student_notebook.py`

- Only whole cells are removed; partial solutions inside cells are not parsed.

## `notebook_to_pdf.py`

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
