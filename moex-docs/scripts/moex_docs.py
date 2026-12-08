"""Read public MOEX Docs Hub pages and their published search indexes."""

import argparse
import gzip
import json
import os
import re
import ssl
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote, unquote, urldefrag, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
from xml.etree import ElementTree as ET


HUB = "https://docshub.moex.com"
ROOT_CA = Path(__file__).resolve().parents[1] / "assets" / "russian-trusted-root.pem"
INDEX_TAGS = {
    "general": "docs-default-current",
    "asts": "docs-asts_docs-prod",
    "asts-next": "docs-asts_docs-current",
    "spectra": "docs-spectra_docs-prod",
    "iss": "docs-iss_docs-current",
    "releases": "docs-releases-current",
}


def hub_url(value):
    url = urlsplit(urljoin(HUB + "/", value))
    if url.scheme != "https" or url.netloc.lower() != "docshub.moex.com":
        raise ValueError("Expected an HTTPS URL on docshub.moex.com")
    return url._replace(path=quote(url.path, safe="/%:@-._~!$&'()*+,;=")).geturl()


class HubRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, hub_url(newurl))


def fetch(opener, url, types, size):
    url, _ = urldefrag(hub_url(url))
    req = Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": "moex-docs/1"})
    with opener.open(req, timeout=30) as response:
        mime = response.headers.get_content_type()
        if mime not in types:
            raise ValueError(f"{url} returned {mime}, expected {' or '.join(types)}")
        if response.headers.get("Content-Encoding", "").lower() == "gzip":
            with gzip.GzipFile(fileobj=response) as stream:
                data = stream.read(size + 1)
        else:
            data = response.read(size + 1)
        if len(data) > size:
            raise ValueError(f"Response exceeds {size} bytes at {url}")
        return data, response.geturl()


class Page(HTMLParser):
    """Collect the Docusaurus article and its edition, excluding the site navigation."""

    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self, homepage=False):
        super().__init__()
        self.homepage = homepage
        self.meta = {}
        self.body = None
        self.badge = None
        self.stack = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "meta" and "name" in attrs:
            self.meta[attrs["name"]] = attrs.get("content", "")
        if self.stack:
            node = ET.SubElement(self.stack[-1], tag, attrs)
        elif "theme-doc-markdown" in classes or (self.homepage and tag == "main"):
            self.body = node = ET.Element(tag, attrs)
        elif "theme-doc-version-badge" in classes:
            self.badge = node = ET.Element(tag, attrs)
        else:
            return
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.stack:
            node = self.stack[-1]
            if len(node):
                node[-1].tail = (node[-1].tail or "") + data
            else:
                node.text = (node.text or "") + data


def read_page(opener, url):
    data, source = fetch(opener, url, ["text/html"], 32 << 20)
    page = Page(homepage=urlsplit(source).path in ("", "/"))
    page.feed(data.decode("utf-8"))
    page.close()
    if page.body is None:
        raise ValueError(f"No rendered document at {source}. Open this route in the Hub browser.")
    return page, source


def code_text(node):
    if node.tag == "br":
        return "\n"
    return (node.text or "") + "".join(code_text(c) + (c.tail or "") for c in node)


def render(node, url):
    tag = node.tag
    if tag in ("script", "style", "svg") or "hash-link" in node.get("class", "").split():
        return ""
    if tag == "pre":
        return "\n```\n" + code_text(node) + "\n```\n"
    if tag == "img":
        return f"{node.get('alt', '')} <{urljoin(url, node.get('src', ''))}>"
    body = re.sub(r"\s+", " ", node.text or "")
    for child in node:
        body += render(child, url) + re.sub(r"\s+", " ", child.tail or "")
    if tag == "a" and node.get("href"):
        target = urljoin(url, node.get("href"))
        if urlsplit(target).scheme in ("http", "https"):
            return f"{body.strip()} <{target}>"
    if tag in ("td", "th"):
        return " | " + body.strip()
    if tag in ("br", "hr"):
        return "\n"
    if tag == "li":
        return "\n- " + body.strip() + "\n"
    if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
        return "\n" + "#" * int(tag[1]) + " " + body.strip() + "\n"
    if tag in ("p", "tr", "div", "section", "summary", "blockquote"):
        return "\n" + body.strip() + "\n"
    return body


def get_document(opener, url):
    url, anchor = urldefrag(hub_url(url))
    page, source = read_page(opener, url)
    sections = [page.body]
    if anchor:
        target = next((n for n in page.body.iter() if n.get("id") == unquote(anchor)), None)
        if target is None:
            raise ValueError(f"Section #{anchor} is absent. Read the full page at {source}")
        sections = [target]
        if re.fullmatch(r"h[1-6]", target.tag):
            parent = next(n for n in page.body.iter() if target in n)
            for sibling in list(parent)[list(parent).index(target) + 1:]:
                if re.fullmatch(r"h[1-6]", sibling.tag) and sibling.tag <= target.tag:
                    break
                sections.append(sibling)
    title = page.body.find(".//h1")
    header = [source + ("#" + anchor if anchor else "")]
    if anchor and title is not None:
        header.insert(0, "".join(title.itertext()))
    if page.badge is not None:
        header.append("".join(page.badge.itertext()))
    if page.meta.get("docusaurus_version"):
        header.append("docusaurus_version = " + page.meta["docusaurus_version"])
    body = "".join(render(n, source) for n in sections).strip()
    if not body:
        raise ValueError(f"Empty document or section at {source}")
    return "\n".join(filter(None, header)) + "\n\n" + body + "\n"


def list_routes(opener, query, limit):
    data, _ = fetch(opener, "/sitemap.xml", ["application/xml", "text/xml"], 8 << 20)
    root = ET.fromstring(data)
    urls = root.findall("{*}url/{*}loc")
    if not urls:
        raise ValueError("No document URLs in the Hub sitemap")
    terms = query.casefold().split()
    hits = []
    for loc in urls:
        url = hub_url(loc.text)
        path = unquote(urlsplit(url).path)
        if path.startswith(("/docs/", "/releases/")) and all(t in path.casefold() for t in terms):
            hits.append(url)
    return {"total": len(hits), "urls": hits[:limit]}


def search(opener, scope, query, limit):
    tag = INDEX_TAGS.get(scope)
    if tag is None:
        if not scope.startswith(("/", HUB + "/")):
            raise ValueError("Unknown scope. Choose " + ", ".join(INDEX_TAGS) + " or a Hub document URL.")
        page, _ = read_page(opener, scope)
        tag = page.meta.get("docusaurus_tag", "")
    if not re.fullmatch(r"[\w-]+", tag):
        raise ValueError("The page does not identify a Hub search index")
    data, _ = fetch(opener, f"/search-index-{tag}.json", ["application/json"], 96 << 20)
    records = json.loads(data).get("documents")
    if not isinstance(records, list):
        raise ValueError(f"Missing documents in the {tag} search index")
    terms = query.casefold().split()
    if not terms:
        raise ValueError("Enter a search term")
    hits = {}
    for record in records:
        path = record["sectionRoute"]
        title = record["pageTitle"]
        heading = record["sectionTitle"]
        content = record.get("snippetSource") or ""
        labels = f"{title} {heading} {unquote(path)}".casefold()
        haystack = labels + " " + content.casefold()
        if not all(t in haystack for t in terms):
            continue
        score = sum(2 * (t in heading.casefold()) + (t in labels) for t in terms)
        if path in hits and hits[path][0] >= score:
            continue
        pos = min((p for t in terms if (p := content.casefold().find(t)) >= 0), default=0)
        start = max(0, pos - 60)
        hits[path] = (score, {"title": title, "section": heading, "url": hub_url(path),
                              "snippet": content[start:start + 240]})
    ranked = sorted(hits.values(), key=lambda hit: -hit[0])
    return {"index": tag, "total": len(hits), "results": [item for _, item in ranked[:limit]]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="Find document paths in the complete sitemap")
    listing.add_argument("query", nargs="?", default="")
    listing.add_argument("--limit", type=int, help="Maximum URLs to return (default: all matches)")
    finding = commands.add_parser("search", help="Search titles, paths and indexed section text")
    finding.add_argument("query")
    finding.add_argument("--scope", default="general", help=", ".join(INDEX_TAGS) + ", or a document URL")
    finding.add_argument("--limit", type=int, default=10, help="Maximum results to return (default: 10)")
    get = commands.add_parser("get", help="Read a document or its linked section")
    get.add_argument("url")
    get.add_argument("--output", type=Path, help="Save the document as UTF-8 text")
    args = parser.parse_args()
    if getattr(args, "limit", None) is not None and args.limit < 1:
        parser.error("--limit must be positive")
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=str(ROOT_CA))
    opener = build_opener(HubRedirect(), HTTPSHandler(context=context))
    if args.command == "get":
        result = get_document(opener, args.url)
        if args.output:
            args.output.write_text(result, encoding="utf-8")
            return
    else:
        result = (search(opener, args.scope, args.query, args.limit) if args.command == "search"
                  else list_routes(opener, args.query, args.limit))
        result = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    try:
        sys.stdout.write(result)
        sys.stdout.flush()
    except BrokenPipeError:
        # A reader such as head has finished. Route any shutdown flush to the null device.
        with open(os.devnull, "wb") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, URLError, ValueError, KeyError, ET.ParseError, EOFError) as exc:
        sys.exit(f"moex-docs: {exc}")
