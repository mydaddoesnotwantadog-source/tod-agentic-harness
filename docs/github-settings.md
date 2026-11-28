# GitHub settings

Values to paste into the repository's settings by hand. No tool in this repository sets them.

## About: description

```
Run several Claude Code agents in parallel on one codebase without shipping regressions. A multi-agent orchestration harness: one coordinator session, helper sessions and subagents, AI code review sized to each diff, a comparison against the shipped version, and a handoff that survives context compaction.
```

306 characters (the limit is 350).

## About: website

Leave empty.

## About: topics

20 topics, each lowercase and hyphenated, all under 50 characters:

```
claude-code
claude
anthropic
ai-agents
agentic-coding
agentic-workflow
multi-agent
agent-orchestration
subagents
ai-coding-assistant
ai-code-review
code-review
developer-tools
regression-testing
context-compaction
coding-agents
agent-harness
workflow-automation
llm
llm-agents
```

## Social preview

Settings, General, Social preview: upload a 1280×640 PNG (GitHub takes PNG, JPG or GIF under 1 MB; SVG is not
accepted). Render `assets/social.svg`, which is drawn at 1280×640. Work in a scratch folder outside the repository, so
nothing new lands in it: `npm i playwright`, then `npx playwright install chromium`, save this there as `social.cjs`,
and run `node social.cjs <repo>/assets/social.svg`:

```js
const { chromium } = require('playwright');
const svg = require('fs').readFileSync(process.argv[2] || 'assets/social.svg').toString('base64');
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 640 } });
  await page.emulateMedia({ colorScheme: 'light' });
  await page.setContent('<body style="margin:0">'
    + `<img src="data:image/svg+xml;base64,${svg}" width="1280" height="640" style="display:block"></body>`);
  await page.screenshot({ path: process.argv[3] || 'social-preview.png' });
  await browser.close();
})();
```

It writes `social-preview.png` in the scratch folder. Upload it in the settings; do not commit it.

## Publishing a folder of a private repository as a new public one

Tod was extracted from a folder of a private repository. These steps publish such a folder with none of the private
repository's files, history or author identity. Commit the folder's final state on a branch of the private repository
first: the copy takes what is committed, not the working tree.

1. **Copy the folder's tracked files into a fresh, empty folder** outside the private checkout:

   ```sh
   mkdir <new folder>
   git -C <private repo> archive <branch>:<folder> | tar -x -C <new folder>
   cd <new folder>
   ```

   Never `git checkout --orphan` or `git add -A` inside the private checkout: git acts on the whole repository
   wherever it is run, so that commits every private file, with the folder nested below them.

2. **A new repository with the public identity:**

   ```sh
   git init -b main
   git config user.name "<public handle>"
   git config user.email "<id>+<public handle>@users.noreply.github.com"
   ```

   The noreply address is on GitHub's Settings, Emails. Turn on "Keep my email addresses private" and "Block command
   line pushes that expose my email" there. A handle is enough for the copyright line in `LICENSE`.

3. **Run the project's scrub and tests in the new folder:**

   ```sh
   python3 -m unittest discover -s tests -p 'test_*.py'
   TOD_SCRUB_FILE=<file> python3 -m unittest tests/test_docs.py   # with a private word list, kept outside the folder
   ```

4. **One commit, of the files you meant.** Read `git status --short`: it must list only the copied files. Then
   `git add` them (with explicit paths, or `git add .` once the status shows nothing else) and
   `git commit -m "Tod 0.1.0"`.

5. **Before the push,** check the author and message, and the file list:

   ```sh
   git log --format='%an <%ae>%n%B'     # one commit, the public handle, the noreply address
   git ls-files                         # only the folder's files, at the root
   ```

6. **Push to a new, empty private repository first,** read it there (files, the commit's author, the README as GitHub
   renders it), then make it public in Settings, General, Danger zone.

## Going public: checklist

- [ ] Publish as above: one commit, the public identity, pushed to a private repository and read there first.
- [ ] Settings, Code security: enable private vulnerability reporting (`SECURITY.md` points to it).
- [ ] Settings, Actions: allow Actions, so `.github/workflows/ci.yml` runs on Linux and macOS; check the first run is
      green.
- [ ] Tag it `v0.1.0` and create a release from the `CHANGELOG.md` entry.
- [ ] Description, topics and social preview as above.
- [ ] Settings, General, Features: turn on Issues (the templates are in `.github/ISSUE_TEMPLATE/`).
