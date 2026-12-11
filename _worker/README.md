# The Worker that serves hughqlee.com

`index.js` serves the site from static assets in `_dist/`, which `_scripts/build_dist.py` builds
from the repository: the files GitHub Pages publishes (tracked by git, minus names starting with
`.` or `_`), plus `<page>/index.md`, a markdown version of every page, and
`knowledge/index.json`, every knowledge page in one file (title, question, summary, field, dates,
reading order, citations, addresses in Korean and English). On top of the files it

- answers a page URL with that markdown when the request's `Accept` header prefers
  `text/markdown` (`Content-Type: text/markdown; charset=utf-8`, `Vary: Accept`);
- adds `Link: <…/index.md>; rel="alternate"; type="text/markdown"` to HTML pages, and
  `Link: <…/knowledge/index.json>; rel="alternate"; type="application/json"` to `/knowledge/` and
  `/knowledge/en/`;
- lets any site read the markdown and `knowledge/index.json` (`Access-Control-Allow-Origin: *`);
- makes redirects to a page's canonical path permanent (`/maker` → `/maker/`, 301);
- labels text files UTF-8;
- lets browsers keep pages, text and redirects for 10 minutes and images and zips for 4 hours
  (`Cache-Control: public, max-age=…`), as when GitHub Pages served the site behind Cloudflare;
- answers `410 Gone` (with the 404 page) for `/books/` and everything under it: the bookshelf left
  the site for good in December 2026.

The repository root stays the source and GitHub Pages keeps building it, so it is the fallback.

## Local check

    python3 _scripts/build_dist.py
    npx wrangler@4.171.0 dev -c _worker/wrangler.jsonc

then, for example,

    curl -H 'Accept: text/markdown' http://localhost:8787/knowledge/protein-folding/

## Deploy (Workers Builds)

Cloudflare dashboard → Workers & Pages → Create → Import a repository → `hughqlee/hughqlee.com`:

| Setting | Value |
|---|---|
| Worker name | `hughqlee-com` (must match `name` in `wrangler.jsonc`) |
| Root directory | `/` |
| Build command | `python3 _scripts/build_dist.py` |
| Deploy command | `npx wrangler@4.171.0 deploy -c _worker/wrangler.jsonc` |
| Non-production branch deploy command | `npx wrangler@4.171.0 versions upload -c _worker/wrangler.jsonc` |

Every push to `main` then builds and deploys. The Worker also answers at
`hughqlee-com.<account>.workers.dev`.

## The route

The Worker serves hughqlee.com through this route in `wrangler.jsonc`:

    "routes": [{ "pattern": "hughqlee.com/*", "zone_name": "hughqlee.com" }]

The MCP apps keep their own, more specific routes (`hughqlee.com/mcp/stamp*`,
`hughqlee.com/mcp/annotate*`), and the more specific route wins. `www.hughqlee.com` is not on the
route: GitHub Pages redirects it to `https://hughqlee.com/`.

Every request runs the Worker (`run_worker_first`), so it counts against the Workers free plan's
100,000 requests a day. In the dashboard (Worker → Settings → Domains & Routes → the route), set
the request limit failure mode to **Fail open**: past the limit, requests then go to GitHub Pages
instead of failing.

## Roll back

Delete the route `hughqlee.com/*` in the dashboard (Worker → Settings → Domains & Routes).
Requests go straight back to GitHub Pages, which has kept building every push. Then take
`routes` out of `wrangler.jsonc` so the next deploy does not add it again.
