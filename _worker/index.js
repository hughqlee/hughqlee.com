// The Worker that serves hughqlee.com.
//
// Every file comes from the static assets in _dist/, which _scripts/build_dist.py builds from the
// repository: the same files GitHub Pages publishes, plus <page>/index.md, a markdown version of
// each page, and knowledge/index.json, every knowledge page in one file. This Worker only adds
// what static files cannot do on their own:
//   - a request for a page whose Accept header prefers text/markdown (as AI agents send) gets
//     that page's markdown at the page's own URL;
//   - HTML pages that have a markdown version say so in a Link header, and the knowledge index
//     pages also name knowledge/index.json;
//   - the markdown and knowledge/index.json may be read from any site (Access-Control-Allow-Origin);
//   - redirects to a page's canonical path ("/maker" -> "/maker/") are permanent (301);
//   - text files are labelled UTF-8;
//   - browsers may keep a page for 10 minutes and an image or zip for 4 hours;
//   - the bookshelf, once at /books/, is gone for good: its addresses answer 410 with the 404 page.
// Taking the route away in Cloudflare puts GitHub Pages back in front: see _worker/README.md.

export default {
  async fetch(request, env) {
    const method = request.method;
    if (method !== "GET" && method !== "HEAD") return env.ASSETS.fetch(request);

    const url = new URL(request.url);
    if (isGone(url.pathname)) return gone(url, env);
    const mdPath = markdownPathFor(url.pathname);

    if (mdPath && wantsMarkdown(request.headers.get("Accept"))) {
      const md = await env.ASSETS.fetch(new Request(new URL(mdPath, url), request));
      if (md.status === 200 || md.status === 304) {
        const res = new Response(md.body, md);
        res.headers.set("Content-Type", "text/markdown; charset=utf-8");
        res.headers.set("Content-Location", mdPath);
        res.headers.set("Cache-Control", cacheControlFor(url.pathname));
        res.headers.set("Access-Control-Allow-Origin", "*");
        res.headers.append("Vary", "Accept");
        return res;
      }
      // No markdown for this page: answer with the HTML below.
    }

    const [asset, mdHead] = await Promise.all([
      env.ASSETS.fetch(request),
      mdPath ? env.ASSETS.fetch(new Request(new URL(mdPath, url), { method: "HEAD" })) : null,
    ]);
    return finish(asset, url, mdPath && mdHead && mdHead.status === 200 ? mdPath : null);
  },
};

// "/knowledge/x/" or "/knowledge/x/index.html" -> "/knowledge/x/index.md"; other paths -> null.
export function markdownPathFor(pathname) {
  if (pathname.endsWith("/")) return pathname + "index.md";
  if (pathname.endsWith("/index.html")) return pathname.slice(0, -"html".length) + "md";
  return null;
}

// True when the Accept header lists text/markdown with a quality at least that of text/html.
export function wantsMarkdown(accept) {
  if (!accept) return false;
  let md = -1;
  let html = -1;
  for (const part of accept.split(",")) {
    const [type, ...params] = part.trim().toLowerCase().split(";");
    let q = 1;
    for (const p of params) {
      const [k, v] = p.trim().split("=");
      if (k === "q") q = Number.parseFloat(v);
    }
    if (!Number.isFinite(q)) q = 0;
    if (type === "text/markdown" || type === "text/x-markdown") md = Math.max(md, q);
    else if (type === "text/html") html = Math.max(html, q);
  }
  return md > 0 && md >= html;
}

// How long a browser may keep a response before asking again: 4 hours for images and zips, 10
// minutes for everything else, as when GitHub Pages served the site behind Cloudflare. Static
// assets alone send "max-age=0, must-revalidate", so a repeat visit would ask again for every
// file, and each ask is a Worker request against the free plan's daily limit.
const KEEP_LONGER = /\.(png|jpe?g|webp|gif|avif|svg|ico|zip)$/i;
export function cacheControlFor(pathname) {
  return `public, max-age=${KEEP_LONGER.test(pathname) ? 14400 : 600}`;
}

// Pages taken off the site for good. 410 tells search engines to drop them sooner than a 404 would.
// Data meant for programs: any site may read it, so a page elsewhere can fetch it in a browser.
export function isOpenData(pathname) {
  return pathname.endsWith(".md") || pathname === KNOWLEDGE_INDEX;
}

const KNOWLEDGE_INDEX = "/knowledge/index.json";
const KNOWLEDGE_PAGES = new Set(["/knowledge/", "/knowledge/en/"]);

export function isGone(pathname) {
  return pathname === "/books" || pathname.startsWith("/books/");
}

async function gone(url, env) {
  const page = await env.ASSETS.fetch(new Request(new URL("/404", url)));
  const res = new Response(page.body, { status: 410, statusText: "Gone", headers: page.headers });
  res.headers.set("Content-Type", "text/html; charset=utf-8");
  res.headers.set("Cache-Control", cacheControlFor(url.pathname));
  return res;
}

function finish(asset, url, mdPath) {
  const type = asset.headers.get("Content-Type") || "";
  // Static assets redirect only to a page's canonical path ("/maker" -> "/maker/",
  // "/index.html" -> "/"), and that never changes, so say so as GitHub Pages did.
  const slashRedirect = asset.status === 307 || asset.status === 308;
  const status = slashRedirect ? 301 : asset.status;
  const res = new Response(asset.body, {
    status,
    statusText: slashRedirect ? "Moved Permanently" : asset.statusText,
    headers: asset.headers,
  });
  if (/^(text\/|application\/(xml|json|javascript))/.test(type) && !/charset=/i.test(type)) {
    res.headers.set("Content-Type", type + "; charset=utf-8");
  }
  // A 304 sets the cache time again in the browser, so it gets the same header as the 200.
  if (status === 200 || status === 301 || status === 304) {
    res.headers.set("Cache-Control", cacheControlFor(url.pathname));
  }
  if (status === 200 && isOpenData(url.pathname)) {
    res.headers.set("Access-Control-Allow-Origin", "*");
  }
  if (status === 200 && type.startsWith("text/html") && KNOWLEDGE_PAGES.has(url.pathname)) {
    res.headers.append("Link", `<${new URL(KNOWLEDGE_INDEX, url).href}>; rel="alternate"; type="application/json"`);
  }
  if (mdPath && ((status === 200 && type.startsWith("text/html")) || status === 304)) {
    if (status === 200) {
      res.headers.append("Link", `<${new URL(mdPath, url).href}>; rel="alternate"; type="text/markdown"`);
    }
    res.headers.append("Vary", "Accept");
  }
  return res;
}
