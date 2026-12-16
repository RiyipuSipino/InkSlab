# Contributing to InkSlab

Thanks for taking the time to improve InkSlab.

## Development setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Run the checks before opening a pull request:

```bash
pytest
ruff check src tests examples
python -m build
```

The test suite uses a tiny synthetic TrueType font generated in `tests/`, so it
does not require any proprietary or downloaded font.  If you test on a real
font, keep it outside the repository; `*.ttf`, `*.otf`, `out/`, and `_work/`
are ignored.

## What makes a useful contribution

- **A bug report** with a small reproducer, the source upem, a minimal glyph
  or character, the parameters used, and expected vs. actual output.  Do not
  upload a font you are not permitted to share.
- **A behavioural change** to the growth law, grey control, terminal detection,
  continuity, or counter handling, with a synthetic-font test and a short note
  about the intended design effect.
- **A new parameter** that updates the dataclass, default config, parameter
  reference, CLI docs, and tests in the same change.
- **Documentation** that makes the method or its limitations clearer.
- **A cross-platform or packaging fix**.

Please avoid:

- checking in fonts, generated masters, proprietary screenshots, absolute
  paths, API keys, or private user data;
- committing `out/`, `_work/`, `build/`, `dist/`, virtual environments, or
  caches;
- claiming that automatic output is production-ready or equivalent to manual
  type design.

## Engine changes and evaluation

If a change alters outlines, include at least one of:

1. a unit test on synthetic contours;
2. a comparison on an open-licensed font (for example, an instance of Noto
   Serif SC) with the commands and parameters in the pull request;
3. an audit report containing H/V medians, area ratios, lost counters, and
   advance mismatches.

Changes that affect terminal detection should state which of the acute or
flat-cap conditions changed and why.  The development history of this project
showed that small geometric changes can silently affect obtuse cap corners;
tests and visual evidence are both valuable.

## Style

- Formatting and lint rules are in `pyproject.toml`.
- Prefer a focused change over a broad refactor.
- Docstrings should describe the measurement/geometry assumption, not just the
  signature.
- Diagnostics should be deterministic and write reports as JSON.

## Commit and licensing

By contributing, you agree that your code contributions are licensed under the
MIT License and your documentation contributions under CC BY 4.0 (see
`LICENSE` and `LICENSE-docs.md`).  If you do not have the right to license a
contribution, do not submit it.

Please sign off your commits (`git commit -s`) to certify the Developer
Certificate of Origin.  A sign-off is not a copyright assignment.

## Review and conduct

All participants are expected to follow `CODE_OF_CONDUCT.md`.  Security issues
should follow `SECURITY.md` rather than a public issue.
