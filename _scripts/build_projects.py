#!/usr/bin/env python3
"""Write the projects pages from projects/projects.json.

The projects section looks like Knowledge and Maker: a list page with one card per project, and a page
for each project. projects/projects.json holds every word of it, Korean (the original) and English side
by side, and this script writes all of it:

    projects/index.html               https://hughqlee.com/projects/             the list, Korean
    projects/en/index.html            https://hughqlee.com/projects/en/          the list, English
    projects/<id>/index.html          https://hughqlee.com/projects/<id>/        a project, Korean
    projects/en/<id>/index.html       https://hughqlee.com/projects/en/<id>/     a project, English

The pages are generated whole: edit projects/projects.json, never the HTML. The order of the projects
in the file is the order of the list. A project's picture is optional; without one the card shows a
plain panel. The production systems are proprietary, so the file holds only published or cleared
material.

The run reports used to open on one page as /projects/#<id> (and, before that, /#<id>). The list pages
send those addresses to the project's own page.

Run from the repository root (folders starting with "_" are not published by GitHub Pages):
    python3 _scripts/build_projects.py           write the pages
    python3 _scripts/build_projects.py --check   only report; write nothing
"""
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "projects" / "projects.json"
SITE = "https://hughqlee.com/"
LIST = {"ko": "/projects/", "en": "/projects/en/"}
HOME = {"ko": "/", "en": "/en/"}
OG_IMAGE = {"ko": "images/og-cover-ko.jpg", "en": "images/og-cover.jpg"}
LOCALE = {"ko": "ko_KR", "en": "en_US"}
SAME_AS = ["https://github.com/hughqlee", "https://www.linkedin.com/in/hughqlee/", "https://x.com/hughqlee/",
           "https://www.youtube.com/@hughqlee"]
UI = {
    "ko": {"lang_switch": ('<a class="lang-switch" href="{href}" hreflang="en" lang="en">English</a>'),
           "theme_aria": ("라이트 모드로 전환", "다크 모드로 전환")},
    "en": {"lang_switch": ('<a class="lang-switch" href="{href}" hreflang="ko" lang="ko">한국어</a>'),
           "theme_aria": ("Switch to light mode", "Switch to dark mode")},
}
OTHER = {"ko": "en", "en": "ko"}
TEXT_KEYS = ("title", "fullTitle", "category", "statusLabel", "summary", "outcome", "workflow",
             "engineeringRole", "stack", "tags", "evidenceNote")


def text(value):
    return html.escape(value, quote=False)


def attr(value):
    return html.escape(value, quote=True)


def url(path):
    return SITE + path.lstrip("/")


def detail_path(lang, project_id):
    return f"{LIST[lang]}{project_id}/"


def load():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    problems, seen = [], set()
    for project in data["projects"]:
        pid = project.get("id", "(no id)")
        if pid in seen:
            problems.append(f"{pid}: id is used twice")
        seen.add(pid)
        for lang in ("ko", "en"):
            words = project.get(lang, {})
            for key in TEXT_KEYS:
                if not words.get(key):
                    problems.append(f"{pid}: {lang}.{key} is missing")
            if project.get("href") and not words.get("hrefLabel"):
                problems.append(f"{pid}: {lang}.hrefLabel is missing (the project has a link)")
            if project.get("image") and not words.get("artifactAlt"):
                problems.append(f"{pid}: {lang}.artifactAlt is missing (the project has a picture)")
    for key in data["page"]["ko"]:
        if not data["page"]["en"].get(key):
            problems.append(f"page.en.{key} is missing")
    if problems:
        sys.exit("projects/projects.json:\n  " + "\n  ".join(problems))
    return data["page"], data["projects"]


STYLE = """
        :root {
            --bg: #050607;
            --panel: #090d10;
            --panel-soft: #0d1216;
            --line: #202a33;
            --line-strong: #3a5666;
            --text: #e7edf2;
            --muted: #8b9aa6;
            --faint: #7b8b96;
            --accent: #69d2ff;
            --accent-green: #9ce37d;
            --accent-warn: #f0c674;
            --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
            --sans: Inter, -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Noto Sans KR", "Malgun Gothic", "Segoe UI", sans-serif;
            --radius: 8px;
            --measure: 720px;
            color-scheme: dark;
        }

        :root[data-theme="light"] {
            --bg: #f6f8fb;
            --panel: #ffffff;
            --panel-soft: #f1f5f8;
            --line: #d6e0e8;
            --line-strong: #8fa9bd;
            --text: #18212a;
            --muted: #53616d;
            --faint: #5f6d78;
            --accent: #0969a8;
            --accent-green: #25723f;
            --accent-warn: #966a10;
            color-scheme: light;
        }

        * { box-sizing: border-box; }

        body {
            margin: 0;
            background: var(--bg);
            color: var(--text);
            font-family: var(--sans);
            font-size: 17px;
            line-height: 1.7;
            word-break: keep-all;
            overflow-wrap: anywhere;
        }

        a { color: var(--accent); text-underline-offset: 3px; }
        :focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; border-radius: 4px; }
        p { margin: 0 0 12px; }

        .skip {
            position: absolute;
            left: 16px;
            top: -48px;
            z-index: 10;
            padding: 8px 12px;
            border-radius: var(--radius);
            background: var(--panel);
            color: var(--text);
        }
        .skip:focus { top: 12px; }

        .wrap { width: min(var(--measure), 100% - 32px); margin-inline: auto; }

        .topbar {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            padding: 16px 0;
            font-family: var(--mono);
            font-size: 14px;
        }
        .crumbs { color: var(--faint); }
        .crumbs a { color: var(--muted); text-decoration: none; }
        .crumbs a:hover { color: var(--accent); }
        .theme-toggle {
            min-height: 40px;
            padding: 6px 12px;
            border: 1px solid var(--line);
            border-radius: var(--radius);
            background: transparent;
            color: var(--muted);
            font: inherit;
            cursor: pointer;
        }
        .theme-toggle:hover { border-color: var(--line-strong); color: var(--text); }
        .topbar-tools { display: flex; flex-shrink: 0; align-items: center; gap: 8px; }
        .topbar-tools > * { white-space: nowrap; }
        .lang-switch {
            display: inline-flex;
            align-items: center;
            min-height: 40px;
            padding: 6px 12px;
            border: 1px solid var(--line);
            border-radius: var(--radius);
            color: var(--muted);
            font-family: var(--mono);
            font-size: 14px;
            text-decoration: none;
        }
        .lang-switch:hover { border-color: var(--line-strong); color: var(--text); }

        .hero { padding: 40px 0 28px; }
        .eyebrow {
            margin: 0 0 12px;
            color: var(--accent);
            font-family: var(--mono);
            font-size: 13px;
            letter-spacing: 0.08em;
        }
        h1 { margin: 0 0 16px; font-size: clamp(28px, 6vw, 44px); line-height: 1.3; letter-spacing: -0.02em; }
        .lead { color: var(--muted); }
        .facts { margin: 0 0 8px; color: var(--faint); font-family: var(--mono); font-size: 13px; }
        .hero .note-line { margin: 0; color: var(--faint); font-size: 15px; }

        footer {
            margin-top: 48px;
            padding: 24px 0 48px;
            border-top: 1px solid var(--line);
            color: var(--muted);
            font-family: var(--mono);
            font-size: 14px;
        }
"""

LIST_STYLE = """
        .pages { display: grid; gap: 12px; margin: 0; padding: 0; list-style: none; }
        .pages article {
            position: relative;
            display: grid;
            grid-template-columns: 168px minmax(0, 1fr);
            align-items: center;
            gap: 20px;
            padding: 18px 20px;
            border: 1px solid var(--line);
            border-radius: var(--radius);
            background: var(--panel);
        }
        .pages article:hover { border-color: var(--line-strong); }
        .pages h2 { margin: 0 0 6px; font-size: 20px; line-height: 1.4; }
        .pages h2 a { color: var(--text); text-decoration: none; }
        .pages h2 a::after { content: ""; position: absolute; inset: 0; }  /* the whole card is the link */
        .pages p { margin: 0; color: var(--muted); }
        .pages .meta { margin: 0 0 6px; color: var(--faint); font-family: var(--mono); font-size: 13px; }
        /* The project's picture beside the text (4:3, cropped); on a phone, above it and cropped wider. */
        .pages .thumb {
            display: block;
            width: 100%;
            height: auto;
            aspect-ratio: 4 / 3;
            object-fit: cover;
            border: 1px solid var(--line);
            border-radius: 6px;
            background: var(--bg);
        }
        .pages .thumb-none {
            display: grid;
            place-items: center;
            margin: 0;
            color: var(--faint);
            font-family: var(--mono);
            font-size: 12px;
            text-align: center;
        }
        @media (max-width: 560px) {
            .pages article { grid-template-columns: minmax(0, 1fr); gap: 14px; }
            .pages .thumb { aspect-ratio: 16 / 9; }
        }
"""

DETAIL_STYLE = """
        .hero { padding: 40px 0 32px; border-bottom: 1px solid var(--line); }
        h1 { margin: 0 0 20px; }
        .answer { margin: 0; padding-left: 14px; border-left: 3px solid var(--accent); font-size: 19px; }

        section { padding: 32px 0; }
        h2 { margin: 0 0 12px; font-size: 22px; line-height: 1.4; }

        figure { margin: 0; }
        .shot { margin: 24px 0 0; }
        .shot img {
            display: block;
            width: 100%;
            height: auto;
            border: 1px solid var(--line);
            border-radius: var(--radius);
            background: var(--panel-soft);
        }
        figcaption { margin-top: 8px; color: var(--muted); font-size: 14px; line-height: 1.6; }

        .specs { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; margin: 20px 0 0; }
        .specs div { padding: 12px 14px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel); }
        .specs dt { color: var(--faint); font-family: var(--mono); font-size: 12px; letter-spacing: 0.04em; }
        .specs dd { margin: 2px 0 0; font-size: 15px; font-weight: 600; line-height: 1.5; }

        .plain { margin: 0; padding-left: 1.2em; }
        .plain li { margin: 6px 0; }

        .chips { display: flex; flex-wrap: wrap; gap: 8px; margin: 0; padding: 0; list-style: none; }
        .chips li {
            padding: 4px 12px;
            border: 1px solid var(--line);
            border-radius: 999px;
            color: var(--muted);
            font-family: var(--mono);
            font-size: 13px;
        }

        .note {
            padding: 16px 20px;
            border: 1px solid var(--line);
            border-radius: var(--radius);
            background: var(--panel-soft);
        }
        .note p { margin: 6px 0; }
        .note strong { margin-right: 8px; color: var(--accent-warn); font-family: var(--mono); font-size: 13px; }
        .note .fact strong { color: var(--accent-green); }

        footer { margin-top: 0; }
"""

THEME_HEAD = """    <link rel="icon" href="/favicon.svg" type="image/svg+xml">
    <link rel="icon" href="/favicon.ico" sizes="32x32">
    <link rel="apple-touch-icon" href="/apple-touch-icon.png">
    <meta name="theme-color" content="#050607" media="(prefers-color-scheme: dark)">
    <meta name="theme-color" content="#f6f8fb" media="(prefers-color-scheme: light)">
    <script>
        // Same rule as the home page: a stored theme wins, else the system's. Decided before first paint.
        (function () {
            var stored = null;
            try {
                stored = localStorage.getItem("theme");
            } catch (error) {
                stored = null;
            }
            var theme = stored === "light" || stored === "dark"
                ? stored
                : (window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
            document.documentElement.dataset.theme = theme;
        })();
    </script>
"""

THEME_SCRIPT = """    <script>
        // Theme toggle (shared with the home page through localStorage "theme").
        (function () {
            var root = document.documentElement;
            var toggle = document.getElementById("theme-toggle");
            function label() {
                var dark = root.dataset.theme !== "light";
                toggle.textContent = dark ? "light" : "dark";
                toggle.setAttribute("aria-label", dark ? toggle.dataset.toLight : toggle.dataset.toDark);
            }
            toggle.addEventListener("click", function () {
                var next = root.dataset.theme === "light" ? "dark" : "light";
                root.dataset.theme = next;
                try {
                    localStorage.setItem("theme", next);
                } catch (error) {
                    // Without storage the switch still holds for this visit.
                }
                label();
            });
            label();
        })();
    </script>
"""


def jsonld(graph):
    body = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, indent=2).replace("</", "<\\/")
    return '    <script type="application/ld+json">\n' + "\n".join("    " + line for line in body.splitlines()) + "\n    </script>\n"


def head(lang, path, other_path, title, description, keywords, og_description, og_image_alt, og_type, graph, extra=""):
    ko_path, en_path = (path, other_path) if lang == "ko" else (other_path, path)
    lines = [
        "<head>",
        '    <meta charset="UTF-8">',
        '    <meta name="viewport" content="width=device-width, initial-scale=1.0">',
        f"    <title>{text(title)}</title>",
        f'    <meta name="description" content="{attr(description)}">',
        '    <meta name="author" content="Hugh Q Lee">',
        f'    <meta name="keywords" content="{attr(keywords)}">',
        '    <meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1">',
        f'    <link rel="canonical" href="{url(path)}">',
        f'    <link rel="alternate" hreflang="ko" href="{url(ko_path)}">',
        f'    <link rel="alternate" hreflang="en" href="{url(en_path)}">',
        f'    <link rel="alternate" hreflang="x-default" href="{url(en_path)}">',
        f'    <meta property="og:type" content="{og_type}">',
        '    <meta property="og:site_name" content="Hugh Q Lee">',
        f'    <meta property="og:locale" content="{LOCALE[lang]}">',
        f'    <meta property="og:locale:alternate" content="{LOCALE[OTHER[lang]]}">',
        f'    <meta property="og:title" content="{attr(title)}">',
        f'    <meta property="og:description" content="{attr(og_description)}">',
        f'    <meta property="og:url" content="{url(path)}">',
        f'    <meta property="og:image" content="{SITE + OG_IMAGE[lang]}">',
        '    <meta property="og:image:width" content="1200">',
        '    <meta property="og:image:height" content="630">',
        f'    <meta property="og:image:alt" content="{attr(og_image_alt)}">',
        '    <meta name="twitter:card" content="summary_large_image">',
        f'    <meta name="twitter:title" content="{attr(title)}">',
        f'    <meta name="twitter:description" content="{attr(og_description)}">',
        f'    <meta name="twitter:image" content="{SITE + OG_IMAGE[lang]}">',
    ]
    return "\n".join(lines) + "\n" + jsonld(graph) + extra + THEME_HEAD


def topbar(lang, page, crumbs, other_path):
    theme_to_light, theme_to_dark = UI[lang]["theme_aria"]
    return f"""    <a class="skip" href="#main">{text(page["skip"])}</a>

    <header class="wrap topbar">
        <nav class="crumbs" aria-label="{attr(page["crumbsAria"])}">
            <a href="{HOME[lang]}">hughqlee.com</a> / {crumbs}
        </nav>
        <div class="topbar-tools">
            {UI[lang]["lang_switch"].format(href=other_path)}
            <button id="theme-toggle" class="theme-toggle" type="button" data-to-light="{attr(theme_to_light)}" data-to-dark="{attr(theme_to_dark)}">light</button>
        </div>
    </header>
"""


def generated_note(lang, path):
    return (f"<!--\n  {url(path)}: written by _scripts/build_projects.py from projects/projects.json.\n"
            "  Do not edit this file: edit projects/projects.json and run the script.\n-->\n")


def person(lang):
    return {"@type": "Person", "@id": SITE + "#person", "name": "Hugh Q Lee", "url": url(HOME[lang]),
            "sameAs": SAME_AS}


def thumb(project, words, page):
    image = project.get("image")
    if image:
        return (f'<img class="thumb" src="{attr(image["src"])}" width="{image["width"]}" height="{image["height"]}" '
                f'alt="" loading="lazy" decoding="async">')
    return f'<p class="thumb thumb-none" aria-hidden="true">{text(page["noImage"])}</p>'


def list_page(lang, page, projects):
    path, other_path = LIST[lang], LIST[OTHER[lang]]
    title = "Projects | Hugh Q Lee"
    papers = sum(1 for p in projects if p["status"] == "paper")
    facts = page["facts"].replace("{count}", str(len(projects))).replace("{papers}", str(papers))
    items = [{"@type": "ListItem", "position": i, "url": url(detail_path(lang, p["id"])), "name": p[lang]["fullTitle"]}
             for i, p in enumerate(projects, 1)]
    collection = {"@type": "CollectionPage", "@id": url(path) + "#collection", "url": url(path), "name": "Projects",
                  "description": page["description"], "inLanguage": lang, "isPartOf": {"@id": SITE + "#website"},
                  "author": {"@id": SITE + "#person"},
                  "mainEntity": {"@type": "ItemList", "numberOfItems": len(items), "itemListElement": items}}
    if lang == "ko":
        collection["workTranslation"] = {"@id": url(other_path) + "#collection"}
    else:
        collection["translationOfWork"] = {"@id": url(other_path) + "#collection"}
    graph = [collection, person(lang),
             {"@type": "BreadcrumbList", "itemListElement": [
                 {"@type": "ListItem", "position": 1, "name": "Hugh Q Lee", "item": url(HOME[lang])},
                 {"@type": "ListItem", "position": 2, "name": "Projects", "item": url(path)}]}]
    ids = json.dumps([p["id"] for p in projects])
    redirect = f"""    <script>
        // The run reports used to open on this page as #<project-id>; each project now has its own page.
        (function () {{
            var id = location.hash.slice(1);
            if ({ids}.indexOf(id) !== -1) {{
                location.replace("{path}" + id + "/");
            }}
        }})();
    </script>
"""
    cards = []
    for project in projects:
        words = project[lang]
        cards.append(f"""            <li>
                <article>
                    {thumb(project, words, page)}
                    <div>
                        <p class="meta">{text(words["category"])} · {text(words["statusLabel"])}</p>
                        <h2><a href="{detail_path(lang, project["id"])}">{text(words["fullTitle"])}</a></h2>
                        <p>{text(words["summary"])}</p>
                    </div>
                </article>
            </li>""")
    return (f"<!DOCTYPE html>\n{generated_note(lang, path)}<html lang=\"{lang}\" data-theme=\"dark\">\n"
            + head(lang, path, other_path, title, page["description"], page["keywords"], page["ogDescription"],
                   page["ogImageAlt"], "website", graph, extra=redirect)
            + f"    <style>{STYLE}{LIST_STYLE}    </style>\n</head>\n<body>\n"
            + topbar(lang, page, '<span aria-current="page">projects</span>', other_path)
            + f"""
    <main id="main" class="wrap">
        <section class="hero" aria-labelledby="page-title">
            <p class="eyebrow">PROJECTS</p>
            <h1 id="page-title">Projects</h1>
            <p class="lead">{text(page["lead"])}</p>
            <p class="facts">{text(facts)}</p>
            <p class="note-line">{text(page["note"])}</p>
        </section>

        <ol class="pages" aria-label="{attr(page["listAria"])}">
{chr(10).join(cards)}
        </ol>
    </main>

    <footer class="wrap">
        <a href="{HOME[lang]}">Hugh Q Lee</a>
    </footer>

{THEME_SCRIPT}</body>
</html>
""")


def detail_page(lang, page, project):
    words, pid = project[lang], project["id"]
    path, other_path = detail_path(lang, pid), detail_path(OTHER[lang], pid)
    title = f'{words["fullTitle"]} | Hugh Q Lee'
    work = {"@type": "CreativeWork", "@id": url(path) + "#work", "url": url(path), "name": words["fullTitle"],
            "alternateName": words["title"], "genre": words["category"], "description": words["summary"],
            "abstract": words["outcome"], "keywords": words["tags"], "inLanguage": lang,
            "creator": {"@id": SITE + "#person"}, "isPartOf": {"@id": url(LIST[lang]) + "#collection"}}
    if lang == "ko":
        work["workTranslation"] = {"@id": url(other_path) + "#work"}
    else:
        work["translationOfWork"] = {"@id": url(other_path) + "#work"}
    image = project.get("image")
    if image:
        work["image"] = url(image["src"])
    if project.get("href"):
        work["subjectOf"] = {"@type": "ScholarlyArticle", "url": project["href"]}
    graph = [work, person(lang),
             {"@type": "BreadcrumbList", "itemListElement": [
                 {"@type": "ListItem", "position": 1, "name": "Hugh Q Lee", "item": url(HOME[lang])},
                 {"@type": "ListItem", "position": 2, "name": "Projects", "item": url(LIST[lang])},
                 {"@type": "ListItem", "position": 3, "name": words["fullTitle"], "item": url(path)}]}]

    figure = ""
    if image:
        caption = text(words.get("artifactCaption", ""))
        credit = image.get("credit")
        if credit:
            caption += (f' · {text(page["imageCredit"])}: <a href="{attr(credit["href"])}">{text(credit["text"])}</a>, '
                        f'<a href="{attr(credit["licenseHref"])}">{text(credit["license"])}</a>')
        figure = f"""
            <figure class="shot">
                <img src="{attr(image["src"])}" width="{image["width"]}" height="{image["height"]}" alt="{attr(words["artifactAlt"])}" decoding="async">
                <figcaption>{caption}</figcaption>
            </figure>"""
    workflow = "\n".join(f"                <li>{text(step)}</li>" for step in words["workflow"])
    role = "\n".join(f"                <li>{text(item)}</li>" for item in words["engineeringRole"])
    stack = "\n".join(f"                <li>{text(item)}</li>" for item in words["stack"])
    evidence = ""
    if project.get("href"):
        evidence += (f'\n                <p class="fact"><strong>{text(page["public"])}</strong>'
                     f'<a href="{attr(project["href"])}">{text(words["hrefLabel"])}</a></p>')
    evidence += f'\n                <p><strong>{text(page["proprietary"])}</strong>{text(words["evidenceNote"])}</p>'

    return (f"<!DOCTYPE html>\n{generated_note(lang, path)}<html lang=\"{lang}\" data-theme=\"dark\">\n"
            + head(lang, path, other_path, title, words["summary"], ", ".join(["Hugh Q Lee"] + words["tags"]),
                   words["summary"], page["ogImageAlt"], "article", graph)
            + f"    <style>{STYLE}{DETAIL_STYLE}    </style>\n</head>\n<body>\n"
            + topbar(lang, page, f'<a href="{LIST[lang]}">projects</a>', other_path)
            + f"""
    <main id="main" class="wrap">
        <section class="hero">
            <p class="eyebrow">PROJECTS · {text(words["category"])}</p>
            <h1>{text(words["fullTitle"])}</h1>
            <p class="answer">{text(words["summary"])}</p>{figure}
            <dl class="specs">
                <div><dt>{text(page["status"])}</dt><dd>{text(words["statusLabel"])}</dd></div>
                <div><dt>{text(page["field"])}</dt><dd>{text(words["category"])}</dd></div>
                <div><dt>{text(page["stack"])}</dt><dd>{text(" · ".join(words["stack"][:3]))}</dd></div>
            </dl>
        </section>

        <section aria-labelledby="outcome-title">
            <h2 id="outcome-title">{text(page["outcome"])}</h2>
            <p>{text(words["outcome"])}</p>
        </section>

        <section aria-labelledby="workflow-title">
            <h2 id="workflow-title">{text(page["workflow"])}</h2>
            <ol class="plain">
{workflow}
            </ol>
        </section>

        <section aria-labelledby="role-title">
            <h2 id="role-title">{text(page["engineeringRole"])}</h2>
            <ul class="plain">
{role}
            </ul>
        </section>

        <section aria-labelledby="stack-title">
            <h2 id="stack-title">{text(page["stackAll"])}</h2>
            <ul class="chips">
{stack}
            </ul>
        </section>

        <section aria-labelledby="evidence-title">
            <h2 id="evidence-title">{text(page["evidence"])}</h2>
            <div class="note">{evidence}
            </div>
        </section>
    </main>

    <footer class="wrap">
        <a href="{LIST[lang]}">{text(page["back"])}</a> · <a href="{HOME[lang]}">Hugh Q Lee</a>
    </footer>

{THEME_SCRIPT}</body>
</html>
""")


def build():
    pages, projects = load()
    outputs = {}
    for lang in ("ko", "en"):
        base = ROOT / LIST[lang].strip("/")
        outputs[base / "index.html"] = list_page(lang, pages[lang], projects)
        for project in projects:
            outputs[base / project["id"] / "index.html"] = detail_page(lang, pages[lang], project)
    return outputs


def main():
    check = "--check" in sys.argv[1:]
    outputs = build()
    changed = [path for path, doc in outputs.items() if not path.exists() or path.read_text(encoding="utf-8") != doc]
    names = ", ".join(str(path.relative_to(ROOT)) for path in changed)
    if check:
        print("up to date" if not changed else f"out of date: {names} (run without --check)")
        sys.exit(1 if changed else 0)
    for path in changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(outputs[path], encoding="utf-8")
    print("wrote " + names if changed else "already up to date")


if __name__ == "__main__":
    main()
