# jacob-smith-r.github.io: how to publish

Quarto website. Source `.qmd` at the root and in `papers/`; rendered output in `docs/`, which is committed. GitHub Pages serves `docs/` on `main` through GitHub's built-in "pages-build-deployment" run. There is no Actions file in the repo, and no gh-pages branch or `quarto publish`.

Full steps: the `/publish-website` skill. In short:

1. **Edit source only**: `*.qmd`, `_quarto.yml`, `theme*.scss`, `images/`, and the root PDFs (`Smith_Jacob_CV.pdf`, `Smith_Jacob_JMP.pdf`). Never hand-edit `docs/`: the next render overwrites it.
2. **Dry run**: `python scripts/publish.py --expect "<new text>" --forbid "<old text>"`. It renders the whole site with Quarto (RStudio's bundled copy at `C:\Program Files\RStudio\resources\app\bin\quarto\bin\quarto.exe`; no Quarto on PATH, no R needed), then checks:
   - every page is rendered;
   - local links resolve;
   - root PDFs match their `docs/` copies;
   - the expect/forbid strings.
3. **Look at it**: run `python -m http.server 8765 --bind 127.0.0.1 -d docs` and open `http://127.0.0.1:8765/`.
4. **Show Jacob** the source diff (`git diff -- . ":!docs"`) and wait for his OK. No standing OK to push is recorded (2026-11-30).
5. **Publish**: `python scripts/publish.py --no-render --apply -m "<message>" --expect "<new text>"`. It commits `docs/` plus tracked edits, then pushes to `main` over HTTPS with `gh` auth (account jacob-smith-r). It watches the Pages run, re-runs it once on a GitHub 500, and checks the live site.

Rules:

- Always render the whole site. A single-page render leaves `search.json`, listings and `sitemap.xml` out of step.
- Line endings: files are LF in git and Windows keeps CRLF on disk. Edit in place with targeted edits; don't rewrite whole files.
- The CV page (`cv.qmd`) and the CV PDF must say the same thing. The skill says where the PDF is built.
- Live working copy is `D:\GIT`. `J:\GIT` is a nightly mirror; never edit there.
