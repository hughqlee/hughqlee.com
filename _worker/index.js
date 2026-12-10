// The Worker that serves hughqlee.com.
//
// Every file comes from the static assets in _dist/, which _scripts/build_dist.py builds from the
// repository: the same files GitHub Pages publishes, plus <page>/index.md, a markdown version of
// each page. This Worker only adds what static files cannot do on their own:
//   - a request for a page whose Accept header prefers text/markdown (as AI agents send) gets
//     that page's markdown at the page's own URL;
//   - HTML pages that have a markdown version say so in a Link header;
//   - redirects to a page's canonical path ("/maker" -> "/maker/") are permanent (301);
//   - text files are labelled UTF-8.
// Taking the route away in Cloudflare puts GitHub Pages back in front: see _worker/README.md.

export default {
  async fetch(request, env) {
    const method = request.method;
    if (method !== "GET" && method !== "HEAD") return env.ASSETS.fetch(request);

    const url = new URL(request.url);
    const mdPath = markdownPathFor(url.pathname);

    if (mdPath && wantsMarkdown(request.headers.get("Accept"))) {
      const md = await env.ASSETS.fetch(new Request(new URL(mdPath, url), request));
      if (md.status === 200 || md.status === 304) {
        const res = new Response(md.body, md);
        res.headers.set("Content-Type", "text/markdown; charset=utf-8");
        res.headers.set("Content-Location", mdPath);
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

function finish(asset, url, mdPath) {
  const type = asset.headers.get("Content-Type") || "";
  // Static assets redirect only to a page's canonical path ("/maker" -> "/maker/",
  // "/index.html" -> "/"), and that never changes, so say so as GitHub Pages did.
  const slashRedirect = asset.status === 307 || asset.status === 308;
  const needsCharset = /^(text\/|application\/(xml|json|javascript))/.test(type) && !/charset=/i.test(type);
  if (!slashRedirect && !needsCharset && !mdPath) return asset;

  const res = new Response(asset.body, {
    status: slashRedirect ? 301 : asset.status,
    statusText: slashRedirect ? "Moved Permanently" : asset.statusText,
    headers: asset.headers,
  });
  if (needsCharset) res.headers.set("Content-Type", type + "; charset=utf-8");
  if (mdPath && asset.status === 200 && type.startsWith("text/html")) {
    res.headers.append("Link", `<${new URL(mdPath, url).href}>; rel="alternate"; type="text/markdown"`);
    res.headers.append("Vary", "Accept");
  }
  return res;
}
