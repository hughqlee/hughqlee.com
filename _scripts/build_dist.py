#!/usr/bin/env python3
"""Build _dist/, the copy of the site that the Cloudflare Worker serves, with a markdown version of
every page.

The site is served by a Cloudflare Worker (_worker/) from static assets. The repository root
stays the source, and GitHub Pages still builds it, so taking the Worker's route away puts
GitHub Pages back in front. This script
  - copies what GitHub Pages publishes into _dist/: the files git tracks, except names starting
    with "." or "_" (at any depth), node_modules and CNAME. Untracked files are left out, as on
    GitHub Pages, so `git add` a new page before previewing it here;
  - writes index.md beside every index.html it copies, except pages marked noindex (404.html and
    folio.html are not index.html anyway). The markdown has the page's head as front matter
    (title, description, canonical URL, language, other language versions, dates) and the text of
    <main> and <footer>: scripts, styles, buttons, forms, drawings and anything hidden from
    readers (hidden, aria-hidden) are left out. A drawing named with role="img" and aria-label
    keeps its name;
  - writes knowledge/index.json, every knowledge page in one file for programs and agents: its
    title, question, summary, field, dates, the pages to read before and after it, its citations,
    and its HTML and markdown addresses in Korean and English. It is read from what the pages
    already carry: the TechArticle in their structured data and the knowledge map (#knowledge-map)
    that every knowledge page holds a copy of.
The Worker serves https://hughqlee.com/<page>/index.md as is, and answers a request for a page
with that markdown when the request's Accept header asks for text/markdown first.

Nothing it writes is committed: _dist/ is in .gitignore, and Workers Builds runs this script on
every push before `wrangler deploy`. It rewrites only files whose bytes changed and deletes what
no longer belongs, so a folder synced by iCloud does not fill with "index 2.html" copies.

Run from the repository root:
    python3 _scripts/build_dist.py            write _dist/
    python3 _scripts/build_dist.py --check    convert every page and report; write nothing
    python3 _scripts/build_dist.py --print knowledge/protein-folding/
                                              print one page's markdown
"""
import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "_dist"
SITE = "https://hughqlee.com"
SKIP_NAMES = {"node_modules", "CNAME"}
# Workers static assets limits (free plan): 20,000 files a version, 25 MiB a file.
MAX_FILES = 20000
MAX_FILE_BYTES = 25 * 1024 * 1024

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source",
        "track", "wbr"}
# Never shown as text: code, styling, controls and drawings.
DROP = {"script", "style", "template", "button", "input", "select", "textarea", "form", "option",
        "iframe", "object", "embed", "video", "audio", "map", "head", "title", "meta", "link"}
DRAWING = {"svg", "canvas"}
BLOCK = {"address", "article", "aside", "blockquote", "body", "dd", "details", "div", "dl", "dt",
         "fieldset", "figcaption", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6",
         "header", "hgroup", "hr", "li", "main", "nav", "noscript", "ol", "p", "picture", "pre",
         "section", "summary", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul"}
LABEL_TAGS = {"b", "strong"}
# Characters that start a word: letters and digits in Latin, Greek, Cyrillic, kana, CJK and Hangul,
# circled numbers, quotes and an opening parenthesis.
WORD = re.compile("[0-9A-Za-z\u00C0-\u024F\u0370-\u03FF\u0400-\u04FF\u3040-\u30FF\u3400-\u9FFF"
                  "\uAC00-\uD7A3\u2460-\u24FF\"'\u201C\u2018(]")


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs, parent):
        self.tag = tag
        self.attrs = dict(attrs)
        self.children = []
        self.parent = parent

    def cls(self):
        return self.attrs.get("class") or ""

    def text(self):
        out = []
        for c in self.children:
            out.append(c if isinstance(c, str) else c.text())
        return "".join(out)


class TreeBuilder(HTMLParser):
    """A forgiving tree: an end tag closes the nearest open element with that name."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None)
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        if tag == "p" and self.stack[-1].tag == "p":  # <p> cannot nest
            self.stack.pop()
        node = Node(tag, [(k, "" if v is None else v) for k, v in attrs], self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, [(k, "" if v is None else v) for k, v in attrs], self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def parse(html_text):
    builder = TreeBuilder()
    builder.feed(html_text)
    builder.close()
    return builder.root


def find(node, pred):
    for c in node.children:
        if isinstance(c, Node):
            if pred(c):
                return c
            hit = find(c, pred)
            if hit is not None:
                return hit
    return None


def find_all(node, pred, out=None):
    out = [] if out is None else out
    for c in node.children:
        if isinstance(c, Node):
            if pred(c):
                out.append(c)
            find_all(c, pred, out)
    return out


def hidden(node):
    a = node.attrs
    return "hidden" in a or a.get("aria-hidden") == "true" or "language-toggle" in node.cls().split()


def squash(s):
    return re.sub(r"\s+", " ", s)


class Renderer:
    def __init__(self, page_url):
        self.page_url = page_url
        self.heading = 1  # level of the last heading, so <summary> sits one below it

    # ---- links and images -------------------------------------------------------------------
    def url(self, href):
        href = href.strip()
        if not href or href.startswith(("mailto:", "tel:", "data:", "javascript:")):
            return href
        return urljoin(self.page_url, href)

    # ---- inline -----------------------------------------------------------------------------
    def inline(self, node):
        """Text of an element whose children are inline; block children become line breaks."""
        parts = []
        kids = node.children
        for i, c in enumerate(kids):
            if isinstance(c, str):
                parts.append(squash(c))
                continue
            piece = self.inline_el(c)
            if piece is None:
                continue
            nxt = kids[i + 1] if i + 1 < len(kids) else None
            # A bold label leading its block, glued to the text after it ("<b>Myth</b>All ...").
            if (c.tag in LABEL_TAGS and piece and self.first_content(node) is c
                    and isinstance(nxt, str) and nxt[:1] and WORD.match(nxt[:1])):
                piece += " "
            # <small> notes are set on their own line by CSS; keep a space before them.
            if c.tag == "small" and parts and parts[-1] and not parts[-1].endswith((" ", "\n")):
                piece = " " + piece
            # Two labelled spans side by side ("<span>Map</span><span>Software</span>").
            if (c.tag == "span" and isinstance(nxt, Node) and nxt.tag == "span"
                    and piece and not piece.endswith(" ")):
                piece += " "
            parts.append(piece)
        return "".join(parts)

    @staticmethod
    def first_content(node):
        for c in node.children:
            if isinstance(c, str):
                if c.strip():
                    return None
                continue
            return c
        return None

    def inline_el(self, c):
        t = c.tag
        if t in DROP or hidden(c):
            return None
        if t in DRAWING:
            label = drawing_label(c)
            return f"*({label})*" if label else None
        if t == "br":
            return "  \n"
        if t == "img":
            alt = squash(c.attrs.get("alt", "")).strip()
            src = c.attrs.get("src", "")
            return f"![{alt}]({self.url(src)})" if alt and src else None
        if t in BLOCK:
            inner = self.inline(c).strip()
            return f" {inner} " if inner else None
        inner = self.inline(c)
        if not inner.strip():
            return None
        lead = " " if inner[:1].isspace() else ""
        trail = " " if inner[-1:].isspace() else ""
        core = inner.strip()
        if t in ("b", "strong"):
            return f"{lead}**{core}**{trail}"
        if t in ("em", "i", "cite", "dfn"):
            return f"{lead}*{core}*{trail}"
        if t in ("code", "kbd", "samp"):
            fence = "``" if "`" in core else "`"
            return f"{lead}{fence}{core}{fence}{trail}"
        if t == "q":
            return f"{lead}“{core}”{trail}"
        if t == "a":
            href = c.attrs.get("href")
            if not href:
                return inner
            return f"{lead}[{core}]({self.url(href)}){trail}"
        return inner

    # ---- blocks -----------------------------------------------------------------------------
    def blocks(self, node):
        """Markdown blocks for the children of node, joined by blank lines."""
        out = []
        run = Node("#run", {}, None)

        def flush():
            if run.children:
                text = self.inline(run).strip()
                if text:
                    out.append(text)
                run.children = []

        for c in node.children:
            if isinstance(c, str) or (c.tag not in BLOCK and c.tag not in DRAWING) or c.tag == "br":
                run.children.append(c)
                continue
            if c.tag in DRAWING:
                flush()
                label = None if hidden(c) else drawing_label(c)
                if label:
                    out.append(f"*({label})*")
                continue
            flush()
            block = self.block(c)
            if block and block.strip():
                out.append(block.strip("\n"))
        flush()
        return "\n\n".join(out)

    def block(self, c):
        t = c.tag
        if t in DROP or hidden(c):
            return ""
        if t in ("h1", "h2", "h3", "h4", "h5", "h6"):
            level = int(t[1])
            self.heading = level
            text = self.inline(c).strip()
            return f"{'#' * level} {text}" if text else ""
        if t == "p":
            return self.inline(c).strip()
        if t in ("ul", "ol"):
            return self.list_block(c)
        if t == "dl":
            return self.dl_block(c)
        if t == "pre":
            # Code drawn as one <span class="ln"> per line (CSS puts each on its own line).
            lines = [k for k in c.children if isinstance(k, Node) and "ln" in k.cls().split()]
            code = ("\n".join(k.text() for k in lines) if lines else c.text()).strip("\n")
            fence = "````" if "```" in code else "```"
            return f"{fence}\n{code}\n{fence}"
        if t == "blockquote":
            body = self.blocks(c)
            return "\n".join(("> " + line) if line else ">" for line in body.split("\n"))
        if t == "table":
            return self.table_block(c)
        if t == "hr":
            return "---"
        if t == "summary":
            level = min(self.heading + 1, 6)
            text = self.inline(c).strip()
            return f"{'#' * level} {text}" if text else ""
        if t == "details":
            saved = self.heading
            body = self.blocks(c)
            self.heading = saved
            return body
        if t == "figcaption":
            text = self.inline(c).strip()
            return f"*{text}*" if text else ""
        if t in ("li", "dt", "dd", "tr", "td", "th", "thead", "tbody", "tfoot"):
            return self.blocks(c)
        return self.blocks(c)

    def list_block(self, c):
        items = [k for k in c.children if isinstance(k, Node) and k.tag == "li" and not hidden(k)]
        ordered = c.tag == "ol"
        start = int(c.attrs.get("start", "1") or 1) if ordered else 1
        lines = []
        for n, li in enumerate(items):
            body = self.blocks(li).strip()
            if not body:
                continue
            marker = f"{start + n}. " if ordered else "- "
            pad = " " * len(marker)
            body_lines = body.split("\n")
            lines.append(marker + body_lines[0])
            lines.extend((pad + line) if line else "" for line in body_lines[1:])
        return "\n".join(lines)

    def dl_block(self, c):
        pairs = []  # [term, [definitions]]

        def walk(node):
            for k in node.children:
                if not isinstance(k, Node) or hidden(k):
                    continue
                if k.tag == "dt":
                    pairs.append([self.inline(k).strip(), []])
                elif k.tag == "dd":
                    if not pairs:
                        pairs.append(["", []])
                    pairs[-1][1].append(self.inline(k).strip())
                else:
                    walk(k)

        walk(c)
        lines = []
        for term, defs in pairs:
            text = " / ".join(d for d in defs if d)
            if term and text:
                lines.append(f"- **{term}**: {text}")
            elif term or text:
                lines.append(f"- {('**' + term + '**') if term else text}")
        return "\n".join(lines)

    def table_block(self, c):
        rows = []
        for tr in find_all(c, lambda n: n.tag == "tr"):
            if hidden(tr):
                continue
            cells = [k for k in tr.children if isinstance(k, Node) and k.tag in ("td", "th")]
            row = []
            for cell in cells:
                text = squash(self.inline(cell)).strip().replace("|", "\\|")
                row.append(text)
                for _ in range(int(cell.attrs.get("colspan", "1") or 1) - 1):
                    row.append("")
            if row:
                rows.append(row)
        if not rows:
            return ""
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        caption = find(c, lambda n: n.tag == "caption")
        out = []
        if caption is not None:
            out.append(f"*{self.inline(caption).strip()}*\n")
        out.append("| " + " | ".join(rows[0]) + " |")
        out.append("|" + "|".join(["---"] * width) + "|")
        out.extend("| " + " | ".join(r) + " |" for r in rows[1:])
        return "\n".join(out)


def drawing_label(node):
    if node.attrs.get("aria-hidden") == "true":
        return None
    if node.attrs.get("role") == "img" and node.attrs.get("aria-label"):
        return squash(node.attrs["aria-label"]).strip()
    return None


def head_meta(root):
    head = find(root, lambda n: n.tag == "head") or root
    meta = {}
    title = find(head, lambda n: n.tag == "title")
    if title is not None:
        meta["title"] = squash(title.text()).strip()
    for m in find_all(head, lambda n: n.tag == "meta"):
        key = m.attrs.get("name") or m.attrs.get("property")
        if key and "content" in m.attrs:
            meta.setdefault(key, m.attrs["content"])
    links = find_all(head, lambda n: n.tag == "link")
    meta["canonical"] = next((l.attrs.get("href") for l in links if l.attrs.get("rel") == "canonical"), None)
    meta["alternates"] = {l.attrs["hreflang"]: l.attrs.get("href") for l in links
                          if l.attrs.get("rel") == "alternate" and l.attrs.get("hreflang")
                          and l.attrs["hreflang"] != "x-default"}
    html_el = find(root, lambda n: n.tag == "html")
    meta["lang"] = html_el.attrs.get("lang") if html_el is not None else None
    return meta


def yaml_str(s):
    return json.dumps(s, ensure_ascii=False)


def page_markdown(html_text, page_url):
    """The markdown for one page, or None when the page asks not to be indexed."""
    root = parse(html_text)
    meta = head_meta(root)
    if "noindex" in (meta.get("robots") or ""):
        return None
    url = meta.get("canonical") or page_url
    front = ["---"]
    if meta.get("title"):
        front.append(f"title: {yaml_str(meta['title'])}")
    if meta.get("description"):
        front.append(f"description: {yaml_str(meta['description'])}")
    front.append(f"url: {url}")
    if meta.get("lang"):
        front.append(f"lang: {meta['lang']}")
    others = {k: v for k, v in meta["alternates"].items() if v and v != url}
    if others:
        front.append("alternates:")
        front.extend(f"  {k}: {v}" for k, v in sorted(others.items()))
    if meta.get("article:published_time"):
        front.append(f"published: {meta['article:published_time']}")
    if meta.get("article:modified_time"):
        front.append(f"modified: {meta['article:modified_time']}")
    front.append("author: Hugh Q Lee")
    front.append("---")

    r = Renderer(url)
    body = []
    main = find(root, lambda n: n.tag == "main")
    if main is not None:
        body.append(r.blocks(main))
    footer = find(root, lambda n: n.tag == "footer" and (n.parent is None or n.parent.tag != "main"))
    if footer is not None:
        foot = r.blocks(footer)
        if foot.strip():
            body.append("---\n\n" + foot)
    text = "\n\n".join(b for b in body if b.strip())
    text = re.sub(r"[ \t]+\n", lambda m: "  \n" if m.group(0).startswith("  ") else "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return "\n".join(front) + "\n\n" + text + "\n"


def published_files():
    try:
        listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True,
                                check=True).stdout.decode("utf-8").split("\0")
        candidates = [Path(p) for p in listed if p]
    except (OSError, subprocess.CalledProcessError):  # no git: publish what is on disk
        candidates = [p.relative_to(ROOT) for p in ROOT.rglob("*")]
    for rel in sorted(set(candidates)):
        if any(part.startswith((".", "_")) or part in SKIP_NAMES for part in rel.parts):
            continue
        if (ROOT / rel).is_file():
            yield rel


def write_if_changed(dest, data):
    if dest.is_file() and dest.stat().st_size == len(data) and dest.read_bytes() == data:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return True


ARTICLE_TYPES = {"TechArticle", "Article", "ScholarlyArticle", "LearningResource"}


def ld_article(html_text):
    """The article in a page's JSON-LD (the first TechArticle or the like), or None."""
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', html_text, re.S):
        data = json.loads(m.group(1))
        for item in data.get("@graph", [data]):
            if item.get("@type") in ARTICLE_TYPES:
                return item
    return None


def citations(article):
    out = []
    items = article.get("citation") or []
    for c in items if isinstance(items, list) else [items]:
        if isinstance(c, str):
            out.append({"name": c})
            continue
        entry = {"name": c.get("name")}
        if c.get("url"):
            entry["url"] = c["url"]
        authors = c.get("author")
        if authors:
            entry["authors"] = [a.get("name") if isinstance(a, dict) else a
                                for a in (authors if isinstance(authors, list) else [authors])]
        if c.get("datePublished"):
            entry["year"] = str(c["datePublished"])[:4]
        out.append(entry)
    return out


def knowledge_index(files):
    """knowledge/index.json: every knowledge page, from its own structured data and the knowledge map.

    Returns (data, warnings). A page the knowledge map does not know yet is listed without a field.
    """
    ko, en = {}, {}
    for rel in files:
        parts = rel.parts
        if rel.name != "index.html" or parts[0] != "knowledge":
            continue
        if len(parts) == 3 and parts[1] != "en":
            ko[parts[1]] = rel
        elif len(parts) == 4 and parts[1] == "en":
            en[parts[2]] = rel
    warnings, kmap, pages = [], None, []
    html = {rel: (ROOT / rel).read_text(encoding="utf-8") for rel in list(ko.values()) + list(en.values())}
    for text in html.values():
        m = re.search(r'<script type="application/json" id="knowledge-map">(.*?)</script>', text, re.S)
        if m:
            found = json.loads(m.group(1))
            if kmap is None or found.get("updated", "") > kmap.get("updated", ""):
                kmap = found
    kmap = kmap or {"domains": [], "nodes": [], "edges": []}
    nodes = {n["id"]: n for n in kmap["nodes"]}
    parent = {d["id"]: d.get("parent") for d in kmap["domains"]}

    def field_path(field):
        path = []
        while field and field not in path:
            path.insert(0, field)
            field = parent.get(field)
        return path

    for slug, rel in ko.items():
        art = {"ko": ld_article(html[rel]), "en": ld_article(html[en[slug]]) if slug in en else None}
        if art["ko"] is None:
            warnings.append(f"{rel}: no TechArticle in its structured data; left out of knowledge/index.json")
            continue
        langs = [lang for lang in ("ko", "en") if art[lang]]
        node = nodes.get(slug)
        if node is None:
            warnings.append(f"{rel}: not in the knowledge map; listed in knowledge/index.json without a field")
        urls = {lang: art[lang].get("url") or f"{SITE}/{(ko if lang == 'ko' else en)[slug].parent.as_posix()}/"
                for lang in langs}
        image = art["ko"].get("image")
        pages.append({
            "id": slug,
            "field": node["domain"] if node else None,
            "fields": field_path(node["domain"]) if node else [],
            "title": {lang: art[lang].get("headline") for lang in langs},
            "question": {lang: art[lang].get("alternativeHeadline") for lang in langs
                         if art[lang].get("alternativeHeadline")},
            "summary": {lang: node.get("summary" if lang == "ko" else "summary_en") for lang in langs} if node else {},
            "description": {lang: art[lang].get("description") for lang in langs},
            "published": art["ko"].get("datePublished"),
            "modified": max(art[lang].get("dateModified") or "" for lang in langs) or None,
            "url": urls,
            "markdown": {lang: urls[lang] + "index.md" for lang in langs},
            "image": image.get("url") if isinstance(image, dict) else image,
            "read_after": [e["from"] for e in kmap["edges"] if e["to"] == slug],
            "read_next": [e["to"] for e in kmap["edges"] if e["from"] == slug],
            "citations": {lang: citations(art[lang]) for lang in langs},
        })
    pages.sort(key=lambda p: (p["published"] or "", p["id"]), reverse=True)
    listed = {p["id"] for p in pages}
    planned = [{"id": n["id"], "field": n["domain"], "title": {"ko": n.get("title"), "en": n.get("title_en")},
                "summary": {"ko": n.get("summary"), "en": n.get("summary_en")},
                "read_after": [e["from"] for e in kmap["edges"] if e["to"] == n["id"]]}
               for n in kmap["nodes"] if n.get("status") != "published" and n["id"] not in listed]
    data = {
        "name": "Hugh Q Lee · Knowledge",
        "description": ("Interactive explanations of concepts Hugh Q Lee has studied, each checked against "
                        "its original source. Korean originals with English translations; every page also "
                        "comes as markdown. read_after and read_next give the reading order, planned lists "
                        "pages not written yet, and citations are the sources each page names in its "
                        "structured data."),
        "url": {"ko": f"{SITE}/knowledge/", "en": f"{SITE}/knowledge/en/"},
        "author": {"name": "Hugh Q Lee", "url": f"{SITE}/"},
        "updated": max((p["modified"] or "" for p in pages), default=None),
        "fields": [{"id": d["id"], "name": {"ko": d.get("name"), "en": d.get("name_en")},
                    "parent": d.get("parent")} for d in kmap["domains"]],
        "pages": pages,
        "planned": planned,
    }
    return data, warnings


def page_url_for(rel):
    folder = rel.parent.as_posix()
    return f"{SITE}/" if folder == "." else f"{SITE}/{folder}/"


def main(argv):
    if "--print" in argv:
        target = argv[argv.index("--print") + 1].strip("/")
        rel = Path(target) / "index.html" if target else Path("index.html")
        md = page_markdown((ROOT / rel).read_text(encoding="utf-8"), page_url_for(rel))
        sys.stdout.write(md or "(noindex: no markdown)\n")
        return 0

    check = "--check" in argv
    files = list(published_files())
    problems = []
    if len(files) * 2 > MAX_FILES:
        problems.append(f"{len(files)} files: near the {MAX_FILES}-file limit of Workers static assets")
    for rel in files:
        size = (ROOT / rel).stat().st_size
        if size > MAX_FILE_BYTES:
            problems.append(f"{rel}: {size} bytes, over the 25 MiB limit of Workers static assets")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1

    pages = skipped = changed = removed = 0
    total = 0
    wanted = set()
    for rel in files:
        data = (ROOT / rel).read_bytes()
        total += len(data)
        wanted.add(rel)
        if not check:
            changed += write_if_changed(OUT / rel, data)
        if rel.name != "index.html":
            continue
        md = page_markdown(data.decode("utf-8"), page_url_for(rel))
        if md is None:
            skipped += 1
            continue
        pages += 1
        wanted.add(rel.parent / "index.md")
        if not check:
            changed += write_if_changed(OUT / rel.parent / "index.md", md.encode("utf-8"))
    index, warnings = knowledge_index(files)
    for w in warnings:
        print("warning: " + w, file=sys.stderr)
    if index["pages"]:
        rel = Path("knowledge/index.json")
        wanted.add(rel)
        if not check:
            text = json.dumps(index, ensure_ascii=False, indent=2) + "\n"
            changed += write_if_changed(OUT / rel, text.encode("utf-8"))
    if not check and OUT.exists():
        for path in sorted(OUT.rglob("*"), reverse=True):
            rel = path.relative_to(OUT)
            if path.is_file() and rel not in wanted:
                path.unlink()
                removed += 1
            elif path.is_dir() and not any(path.iterdir()):
                path.rmdir()
    if check:
        print(f"checked {len(files)} files ({total / 1024 / 1024:.1f} MiB) and {pages} markdown pages"
              + (f"; {skipped} noindex pages left out" if skipped else "")
              + f"; knowledge/index.json would list {len(index['pages'])} pages")
    else:
        print(f"_dist/: {len(files)} files ({total / 1024 / 1024:.1f} MiB), {pages} markdown pages"
              f" and knowledge/index.json ({len(index['pages'])} pages); {changed} written, {removed} removed"
              + (f"; {skipped} noindex pages left out" if skipped else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
