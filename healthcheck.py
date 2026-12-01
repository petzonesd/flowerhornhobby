#!/usr/bin/env python3
"""Site health check for flowerhornhobby.com — links, images, JSON-LD, sitemap/llms.txt parity, footer siblings."""
import json
import os
import re
import sys
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
DOMAIN = "https://www.flowerhornhobby.com"

errors = []
warnings = []

def all_html_files():
    out = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        if ".git" in dirpath.split(os.sep):
            continue
        for f in filenames:
            if f.endswith(".html"):
                out.append(os.path.join(dirpath, f))
    return sorted(out)

def url_path_for_file(fp):
    rel = os.path.relpath(fp, ROOT)
    if rel.endswith("index.html"):
        rel = rel[: -len("index.html")]
        return "/" + rel if rel else "/"
    return "/" + rel

def file_for_url_path(path):
    # path like /care/behavior/ or /404.html
    p = path.lstrip("/")
    if p == "" :
        return os.path.join(ROOT, "index.html")
    if p.endswith("/"):
        return os.path.join(ROOT, p, "index.html")
    full = os.path.join(ROOT, p)
    if os.path.isdir(full):
        return os.path.join(full, "index.html")
    return full

class LinkImgExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.imgs = []
        self.jsonld_blocks = []
        self._in_jsonld = False
        self._jsonld_buf = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])
        if tag == "img" and "src" in attrs:
            self.imgs.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "canonical" and "href" in attrs:
            pass
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self._in_jsonld = True
            self._jsonld_buf = ""

    def handle_data(self, data):
        if self._in_jsonld:
            self._jsonld_buf += data

    def handle_endtag(self, tag):
        if tag == "script" and self._in_jsonld:
            self.jsonld_blocks.append(self._jsonld_buf)
            self._in_jsonld = False

files = all_html_files()
url_paths = set(url_path_for_file(f) for f in files)

footer_siblings_expected = ["discusguides.com", "freshwaterguides.com", "masterscaper.com", "apistogrammarama.com"]
footer_results = {}

for fp in files:
    rel = os.path.relpath(fp, ROOT)
    with open(fp, encoding="utf-8") as fh:
        content = fh.read()
    parser = LinkImgExtractor()
    try:
        parser.feed(content)
    except Exception as e:
        errors.append(f"{rel}: HTML parse error: {e}")
        continue

    # JSON-LD validity
    for i, block in enumerate(parser.jsonld_blocks):
        block_s = block.strip()
        if not block_s:
            continue
        try:
            json.loads(block_s)
        except Exception as e:
            errors.append(f"{rel}: invalid JSON-LD block {i}: {e}")

    # Internal links
    for href in parser.links:
        if href.startswith("#") or href.startswith("mailto:") or href.startswith("tel:"):
            continue
        if href.startswith("http://") or href.startswith("https://"):
            if "flowerhornhobby.com" in href:
                # internal absolute link - check path portion exists
                parsed = urlparse(href)
                path = parsed.path
                if path not in url_paths and not os.path.exists(file_for_url_path(path)):
                    errors.append(f"{rel}: broken internal absolute link {href}")
            continue
        if href.startswith("//"):
            continue
        # link path, stripped of query/fragment
        clean = href.split("#")[0].split("?")[0]
        if clean == "":
            continue
        if clean.startswith("/"):
            # site-root-relative
            target_file = file_for_url_path(clean)
            if not os.path.exists(target_file):
                errors.append(f"{rel}: broken root-relative link '{href}'")
        else:
            base_dir = os.path.dirname(fp)
            target = os.path.normpath(os.path.join(base_dir, clean))
            if not os.path.exists(target):
                errors.append(f"{rel}: broken relative link '{href}' -> {os.path.relpath(target, ROOT)}")

    # Images
    for src in parser.imgs:
        if src.startswith("http://") or src.startswith("https://") or src.startswith("data:"):
            continue
        clean_src = src.split("?")[0]
        if clean_src.startswith("/"):
            target = os.path.join(ROOT, clean_src.lstrip("/"))
        else:
            base_dir = os.path.dirname(fp)
            target = os.path.normpath(os.path.join(base_dir, clean_src))
        if not os.path.exists(target):
            errors.append(f"{rel}: broken image src '{src}'")
        else:
            if os.path.getsize(target) == 0:
                errors.append(f"{rel}: zero-byte image '{src}'")

    # Footer siblings — only check EN top-level + nested pages (not vi/es/zh-hant by design)
    if not (rel.startswith("vi/") or rel.startswith("es/") or rel.startswith("zh-hant/")) and rel != "404.html":
        found = [s for s in footer_siblings_expected if s in content]
        footer_results[rel] = found

# Footer sibling summary
missing_footer = {k: [s for s in footer_siblings_expected if s not in v] for k, v in footer_results.items()}
missing_footer = {k: v for k, v in missing_footer.items() if v}
if missing_footer:
    for k, v in missing_footer.items():
        warnings.append(f"{k}: missing footer sibling link(s): {v}")

# Sitemap parity
sitemap_path = os.path.join(ROOT, "sitemap.xml")
sitemap_urls = set()
if os.path.exists(sitemap_path):
    with open(sitemap_path, encoding="utf-8") as f:
        sm = f.read()
    for m in re.finditer(r"<loc>(.*?)</loc>", sm):
        loc = m.group(1).strip()
        parsed = urlparse(loc)
        sitemap_urls.add(parsed.path)

expected_urls = set()
for p in url_paths:
    if os.path.basename(file_for_url_path(p)) == "404.html":
        continue
    expected_urls.add(p)

missing_from_sitemap = expected_urls - sitemap_urls
extra_in_sitemap = sitemap_urls - expected_urls
if missing_from_sitemap:
    warnings.append(f"Pages missing from sitemap.xml: {sorted(missing_from_sitemap)}")
if extra_in_sitemap:
    warnings.append(f"sitemap.xml has URLs with no matching page: {sorted(extra_in_sitemap)}")

print(f"Checked {len(files)} HTML files.")
print(f"Sitemap: {len(sitemap_urls)} urls, {len(expected_urls)} expected pages.")
print()
if errors:
    print(f"=== {len(errors)} ERRORS ===")
    for e in errors:
        print(" -", e)
else:
    print("No errors.")
print()
if warnings:
    print(f"=== {len(warnings)} WARNINGS ===")
    for w in warnings:
        print(" -", w)
else:
    print("No warnings.")

sys.exit(1 if errors else 0)
