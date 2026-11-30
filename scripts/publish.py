"""Render, check, commit, push and watch the GitHub Pages deploy for this Quarto site.

Usage (from anywhere; plain `python` works, stdlib only):
  python scripts/publish.py                                # dry run: render + checks + show what would be committed
  python scripts/publish.py --expect "Essay Award"         # also require text in the rendered docs/ (repeatable)
  python scripts/publish.py --forbid "Essay Contest"       # and forbid stale text (repeatable)
  python scripts/publish.py --apply -m "message"           # commit + push + watch the deploy + check the live site
  python scripts/publish.py --no-render ...                # reuse the docs/ already rendered
  python scripts/publish.py --apply -m "..." --add papers/new.qmd   # include a new (untracked) source file

Commits docs/ in full plus edits to tracked files; untracked files outside docs/ only via --add.

Always renders the whole site: a single-page render leaves listings, search.json and sitemap.xml out of step.
The deploy is GitHub's built-in "pages-build-deployment" over the committed docs/ (no Actions file in the repo).
A deploy that fails with a GitHub 500 is re-run once automatically (`gh run rerun --failed`).
"""
import argparse, json, re, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOCS = REPO / 'docs'
QUARTO_CANDIDATES = [
    shutil.which('quarto'),
    r'C:\Program Files\RStudio\resources\app\bin\quarto\bin\quarto.exe',  # RStudio's bundled Quarto (what Jacob uses)
    r'C:\Program Files\Quarto\bin\quarto.exe',
]
GH_REPO = 'jacob-smith-r/jacob-smith-r.github.io'
LIVE = 'https://jacob-smith-r.github.io'
ROOT_FILES = ['Smith_Jacob_CV.pdf', 'Smith_Jacob_JMP.pdf']  # linked from pages; docs/ copies must match


def run(cmd, check=True, capture=True):
    r = subprocess.run(cmd, cwd=REPO, text=True, encoding='utf-8', errors='replace',
                       capture_output=capture)
    if check and r.returncode != 0:
        sys.exit(f'FAILED: {" ".join(map(str, cmd))}\n{r.stdout or ""}{r.stderr or ""}')
    return r


def git(*a, check=True):
    return run(['git', *a], check=check).stdout.strip()


ap = argparse.ArgumentParser()
ap.add_argument('--apply', action='store_true')
ap.add_argument('-m', '--message')
ap.add_argument('--expect', action='append', default=[])
ap.add_argument('--forbid', action='append', default=[])
ap.add_argument('--no-render', action='store_true')
ap.add_argument('--add', action='append', default=[], help='untracked source file to include in the commit')
args = ap.parse_args()
if args.apply and not args.message:
    sys.exit('--apply needs -m "commit message"')

# ---- step 1: preflight ----
assert git('rev-parse', '--abbrev-ref', 'HEAD') == 'main', 'step 1 (preflight): not on main'
git('fetch', '-q', 'origin')
behind = git('rev-list', '--count', 'HEAD..origin/main')
assert behind == '0', f'step 1 (preflight): {behind} commit(s) on origin/main not pulled; run git pull first'
quarto = next((q for q in QUARTO_CANDIDATES if q and Path(q).exists()), None)
assert quarto, 'step 1 (preflight): no Quarto found (RStudio bundles one; see QUARTO_CANDIDATES)'
print(f'preflight ok: main, up to date with origin; quarto = {quarto}')

# ---- step 2: render ----
if not args.no_render:
    t0 = time.time()
    r = run([quarto, 'render'], check=False)
    tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
    assert r.returncode == 0, 'step 2 (render): quarto render failed:\n' + (r.stdout + r.stderr)[-3000:]
    assert not re.search(r'^(ERROR|WARN)', r.stdout + r.stderr, re.M), 'step 2 (render): errors/warnings:\n' + (r.stdout + r.stderr)[-3000:]
    print(f'render ok ({time.time() - t0:.0f}s): {" / ".join(tail)}')

# ---- step 3: checks on docs/ ----
problems = []
for src in REPO.rglob('*.qmd'):
    rel = src.relative_to(REPO)
    if any(part.startswith(('_', '.')) for part in rel.parts) or rel.parts[0] in ('docs', 'scripts'):
        continue
    out = DOCS / rel.with_suffix('.html')
    if not out.exists():
        problems.append(f'no rendered page for {rel}')
    elif out.stat().st_mtime < src.stat().st_mtime:
        problems.append(f'{out.relative_to(REPO)} older than {rel} (render again)')
for name in ROOT_FILES:
    a, b = REPO / name, DOCS / name
    if a.exists() and (not b.exists() or a.read_bytes() != b.read_bytes()):
        problems.append(f'docs/{name} differs from ./{name} (render copies it; re-render)')
html = {p: p.read_text(encoding='utf-8', errors='replace') for p in DOCS.rglob('*.html')}
for p, s in html.items():
    for href in re.findall(r'(?:href|src)="([^"#?]+)', s):
        if re.match(r'^(https?:|mailto:|data:|javascript:|//)', href):
            continue
        target = (DOCS / href.lstrip('/')) if href.startswith('/') else (p.parent / href)  # site-root links (404 page)
        target = Path(urllib.request.url2pathname(str(target))).resolve()
        if not target.exists():
            problems.append(f'{p.relative_to(REPO)}: broken local link {href}')
alltext = '\n'.join(html.values())
for e in args.expect:
    if e not in alltext:
        problems.append(f'--expect not found in docs/: {e!r}')
for f in args.forbid:
    hits = [str(p.relative_to(REPO)) for p, s in html.items() if f in s]
    if hits:
        problems.append(f'--forbid found {f!r} in {hits}')
assert not problems, 'step 3 (checks):\n  ' + '\n  '.join(sorted(set(problems)))
print(f'checks ok: {len(html)} pages, local links resolve, root PDFs match docs/, '
      f'{len(args.expect)} expect / {len(args.forbid)} forbid')

# ---- step 4: what would be committed ----
status = git('status', '--short')
if not status:
    print('nothing to commit'); sys.exit(0)
print('changes:\n' + status)
print(git('diff', '--stat') or '')
if not args.apply:
    print('DRY RUN: review `git diff -- . ":!docs"` (source) and the rendered pages, then rerun with --apply -m "..."')
    sys.exit(0)

# ---- step 5: commit + push ----
git('add', '-A', 'docs')   # rendered output, including new pages and images
git('add', '-u')           # edits to tracked source files
for extra in args.add:     # new source files are added only when named
    git('add', '--', extra)
left = [l for l in git('status', '--short').splitlines() if l.startswith('??')]
if left:
    print('not committed (untracked; pass --add PATH to include):\n  ' + '\n  '.join(left))
git('commit', '-q', '-m', args.message)
sha = git('rev-parse', 'HEAD')
run(['git', 'push', 'origin', 'main'])
print(f'pushed {sha[:7]}')

# ---- step 6: watch the Pages deploy ----
def find_run():
    for _ in range(40):  # up to ~4 minutes for the run to appear
        out = run(['gh', 'run', 'list', '-R', GH_REPO, '-w', 'pages-build-deployment', '-L', '5',
                   '--json', 'databaseId,headSha,status,conclusion']).stdout
        for rr in json.loads(out):
            if rr['headSha'] == sha:
                return rr['databaseId']
        time.sleep(6)
    sys.exit('step 6 (deploy): no pages-build-deployment run appeared for this commit; check GitHub Actions')

rid = find_run()
for attempt in (1, 2):
    w = run(['gh', 'run', 'watch', str(rid), '-R', GH_REPO, '--exit-status', '--interval', '10'], check=False)
    if w.returncode == 0:
        print(f'deploy ok (run {rid})'); break
    log = run(['gh', 'run', 'view', str(rid), '-R', GH_REPO, '--log-failed'], check=False).stdout
    if attempt == 1 and ('status: 500' in log or 'Server error' in log):
        print('deploy hit a GitHub 500; re-running failed jobs once')
        run(['gh', 'run', 'rerun', str(rid), '-R', GH_REPO, '--failed'])
        time.sleep(10)
        continue
    sys.exit(f'step 6 (deploy): run {rid} failed:\n{log[-2000:]}')
else:
    sys.exit(f'step 6 (deploy): run {rid} still failing after a re-run')

# ---- step 7: live check ----
missing = list(args.expect)
for _ in range(12):  # Pages CDN can lag a minute or two
    live = ''
    for page in ['index.html', 'cv.html', 'research.html'] + [str(p.relative_to(DOCS)).replace('\\', '/') for p in (DOCS / 'papers').glob('*.html')]:
        try:
            live += urllib.request.urlopen(f'{LIVE}/{page}?v={sha[:7]}', timeout=20).read().decode('utf-8', 'replace')
        except Exception as e:  # report, don't hide
            print(f'  live fetch {page}: {e}')
    missing = [e for e in args.expect if e not in live]
    if not missing:
        break
    time.sleep(15)
assert not missing, f'step 7 (live): deployed but not yet showing {missing}; hard-refresh later or check the run'
print(f'live ok: {LIVE} shows the new content' if args.expect else f'live: deployed {sha[:7]} (no --expect given)')
