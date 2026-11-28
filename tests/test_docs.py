"""The docs stay true: every relative link resolves, every tool and flag a doc names exists, nothing private is in the tree."""
import os, re, subprocess, sys, unittest

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {'.git', 'node_modules', '__pycache__'}


def files(exts):
    for d, dirs, names in os.walk(HOME):
        dirs[:] = [x for x in dirs if x not in SKIP]
        for n in names:
            if n.endswith(exts):
                yield os.path.join(d, n)


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


class Docs(unittest.TestCase):
    def test_every_relative_link_and_image_resolves(self):
        bad = []
        for p in files(('.md', 'llms.txt')):
            text = re.sub(r'```.*?```', '', read(p), flags=re.S)
            for target in re.findall(r'\]\(([^)\s]+)\)', text) + re.findall(r'(?:src|href)="([^"]+)"', text):
                if re.match(r'[a-z]+:|#|<', target):
                    continue
                path = os.path.normpath(os.path.join(os.path.dirname(p), target.split('#')[0]))
                if not os.path.exists(path):
                    bad.append(f'{os.path.relpath(p, HOME)}: {target}')
        self.assertEqual(bad, [])

    def test_every_tool_a_doc_names_exists(self):
        bad = []
        for p in files(('.md', 'llms.txt')):
            if os.path.basename(p) == 'case-study.md':
                continue   # it cites the origin project's own files in "how these were counted"
            for rel in set(re.findall(r'(?<![\w/-])((?:tools|workflows|prompts|templates|examples|docs|assets)/[\w./-]+\.(?:py|js|mjs|sh|md|svg|json))', read(p))):
                if not os.path.exists(os.path.join(HOME, rel)):
                    bad.append(f'{os.path.relpath(p, HOME)}: {rel}')
        self.assertEqual(sorted(set(bad)), [])

    def test_every_flag_a_doc_gives_a_tool_is_one_it_takes(self):
        bad = []
        for p in files(('.md',)):
            for tool, args in re.findall(r'(\w+\.py)((?:[ \t]+(?:--[\w-]+|[^\s`|)]+))+)', read(p)):
                src = next((os.path.join(d, tool) for d in (os.path.join(HOME, 'tools', 'tod'), os.path.join(HOME, 'tools', 'harness'), os.path.join(HOME, 'tools'))
                            if os.path.exists(os.path.join(d, tool))), None)
                if not src:
                    continue
                code = read(src)
                for flag in re.findall(r'(?<!\S)(--[a-z][\w-]*)', args):
                    if f"'{flag}'" not in code and f'"{flag}"' not in code:
                        bad.append(f'{os.path.relpath(p, HOME)}: {tool} {flag}')
        self.assertEqual(sorted(set(bad)), [])

    def text_files(self):
        """Every file in the tree that reads as text, hidden ones too (no extension list to fall behind)."""
        for p in files(('',)):
            try:
                yield p, read(p)
            except (UnicodeDecodeError, OSError):
                continue

    def test_the_scrub(self):
        """Generic shapes a public repository must not carry: a home path, a session, trigger, environment or project
        id, an artifact link. Built from pieces, so this file passes the same search run by hand over the tree."""
        parts = [r'/home/' + r'\w', r'/Users/' + r'\w', 'session' + r'_0\w{8}', 'trig' + r'_0\w{8}', 'env' + r'_0\w{8}', 'prj' + r'_\w{8}',
                 r'claude\.ai/' + 'artifact/']
        private = re.compile('|'.join(parts))
        hits = [f'{os.path.relpath(p, HOME)}:{n}' for p, text in self.text_files() for n, line in enumerate(text.splitlines(), 1)
                if private.search(line)]
        self.assertEqual(hits, [])

    def test_the_projects_own_words_stay_out(self):
        """A project's private word list (one regex or word a line, # comments) is no part of a public tree: it is read
        from the file TOD_SCRUB_FILE names, and the test is skipped without it. A line `allow <path>: <regex>` lets that
        file carry that pattern (a case study that names its origin)."""
        src = os.environ.get('TOD_SCRUB_FILE')
        if not src:
            self.skipTest('maintainers only: set TOD_SCRUB_FILE to a private word list to run it')
        words, allow = [], {}
        for line in read(src).splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            m = re.match(r'allow (\S+): (.+)$', line)
            if m:
                allow.setdefault(m.group(1), []).append(re.compile(m.group(2), re.I))
            else:
                words.append(line)
        self.assertTrue(words, f'{src} lists no word')
        vocab = re.compile('|'.join(f'(?:{w})' for w in words), re.I)
        hits = []
        for p, text in self.text_files():
            rel = os.path.relpath(p, HOME).replace(os.sep, '/')
            for n, line in enumerate(text.splitlines(), 1):
                rest = line
                for ok in allow.get(rel, []):
                    rest = ok.sub('', rest)
                if vocab.search(rest):
                    hits.append(f'{rel}:{n}: {vocab.search(rest).group(0)}')
        self.assertEqual(hits, [])

    def test_the_templates_keep_their_size_and_the_headings_the_tools_read(self):
        claude = read(os.path.join(HOME, 'templates', 'CLAUDE.md'))
        self.assertLess(len(claude.encode()), 15000)
        self.assertLess(len(read(os.path.join(HOME, 'docs', 'playbook.md')).encode()), 45000)
        for h in ('## How to work', '## Helpers', '## Verification tiers'):
            self.assertIn(h, claude)
        hand = read(os.path.join(HOME, 'templates', 'HANDOFF.md'))
        for shape in (r'\*\*Last updated:\*\* \d{4}-\d\d-\d\d \d\d:\d\d UTC', r'Production: v?[\w.+-]+\*\* \([^\s`]+ `[0-9a-f]{7,40}`',
                      r'\n\| Lane [^\n]*\n\|[-| ]+\n', r'\n## Children', r'\n## Ready to start', r'\n## For the owner', r'\n## This machine', r'Heartbeat `[^`]+`'):
            self.assertRegex(hand, shape)
        for kind, line in (('builder', 'Tier: '), ('harness', 'This is harness only: '), ('docs', 'Docs only: '), ('measure', 'Measure only: ')):
            self.assertIn(line, read(os.path.join(HOME, 'templates', 'briefs', kind + '.md')))

    def test_svgs_are_well_formed_and_self_contained(self):
        import xml.dom.minidom
        for p in files(('.svg',)):
            xml.dom.minidom.parse(p)
            self.assertNotRegex(read(p), r'<script|href="https?:|url\(https?:|<image')


    def test_each_section_pointer_in_the_tools_names_a_heading_in_its_template(self):
        """A tool's `(CLAUDE.md, X)` or `(TOD.md, X)` names a `## X` heading or a `**X` bold lead in templates/ (a stranger
        once looked up "CLAUDE.md, Keep the lanes full": it is in TOD.md). Adjacent string literals are joined first."""
        heads = {}
        for name in ('CLAUDE.md', 'TOD.md'):
            t = read(os.path.join(HOME, 'templates', name))
            heads[name] = [h.strip().lower() for h in re.findall(r'(?m)^##+ (.+)$', t) + re.findall(r'\*\*([^*]+)', t)]
        bad, seen = [], 0
        for p in files(('.py',)):
            if os.sep + 'tests' + os.sep in p:
                continue
            src = re.sub(r"""['"]\s*\n\s*f?['"]""", '', read(p))
            for m in re.finditer(r'\b(CLAUDE|TOD)\.md, ([A-Z][^:;),\n]*)', src):
                name, want = m.group(1) + '.md', m.group(2).strip().lower()
                seen += 1
                if not any(h.startswith(want) for h in heads[name]):
                    bad.append(f'{os.path.relpath(p, HOME)}: ({name}, {m.group(2).strip()})')
        self.assertGreater(seen, 5)
        self.assertEqual(bad, [])


if __name__ == '__main__':
    unittest.main()
