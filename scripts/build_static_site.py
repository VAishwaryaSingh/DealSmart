"""Freezes the read-only demo into static pages in site/, for GitHub Pages."""
import hashlib
import html
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site"
database = Path(tempfile.mkdtemp()) / "demo.db"
shutil.copy(ROOT / "seed" / "demo.db", database)
os.environ.update(DEMO_MODE="1", DEALSMART_DB=str(database), ANTHROPIC_API_KEY="")
sys.path.insert(0, str(ROOT))
from app import app  # noqa: E402

DEFAULTS = {"period": "p0", "industry": "services", "size": "s", "region": "europe"}
DEAL = 1          # full FDD demo (monthly ledger)
DEALS = (1, 2)    # 2 is built from a trial balance: net debt pages only
DOWNLOADS = {}
for _d in DEALS:
    DOWNLOADS.update({f"/deals/{_d}/net-debt/export": f"net_debt_schedule_{_d}.xlsx",
                      f"/deals/{_d}/net-debt/template.csv": f"net_debt_template_{_d}.csv",
                      f"/deals/{_d}/net-debt/scan/sample.csv": f"sample_trial_balance_{_d}.csv"})
DOWNLOADS[f"/deals/{DEAL}/nwc/export"] = "capcurve_nwc.xlsx"
for _d in DEALS:
    DOWNLOADS.update({f"/deals/{_d}/nwc/template.csv": "nwc_template.csv", f"/deals/{_d}/nwc/sample.csv": "sample_nwc_36m.csv"})
DOWNLOADS[f"/deals/{DEAL}/fdd/export"] = "dealscout_databook.xlsx"
DOWNLOADS[f"/deals/2/fdd/export"] = "dealscout_databook_2.xlsx"


def filename(url):
    """Must match go() below for the parameters the dropdowns use."""
    parts = urlsplit(url)
    if parts.path in DOWNLOADS:
        return DOWNLOADS[parts.path]
    name = parts.path.strip("/").replace("/", "-") or "index"
    query = sorted((k, v) for k, v in parse_qsl(parts.query) if v and DEFAULTS.get(k) != v)
    if query:
        tail = "_".join(f"{k}-{v}" for k, v in query)
        if not re.fullmatch(r"[A-Za-z0-9_-]+", tail):
            tail = hashlib.sha1(urlencode(query).encode()).hexdigest()[:12]
        name += "__" + tail
    return name + ".html"


SCRIPT = """<script>
function go(form) {
  var defaults = %s;
  var query = Array.from(new FormData(form))
    .filter(function (p) { return p[1] && defaults[p[0]] !== p[1]; })
    .sort()
    .map(function (p) { return p[0] + "-" + p[1]; });
  var name = form.dataset.page + (query.length ? "__" + query.join("_") : "");
  window.location.href = name + ".html";
}
</script>
</body>""" % DEFAULTS


def skipped(path):
    return path.startswith(("/static", "/api", "/new")) or path.endswith("/net-debt/inputs")


def rewrite(page):
    def link(match):
        url = html.unescape(match.group(1))
        if url.startswith("/static/"):
            return match.group(0).replace('"/static/', '"static/')
        if skipped(urlsplit(url).path):
            return 'href="#"'
        anchor = "#" + url.split("#", 1)[1] if "#" in url else ""
        return f'href="{filename(url.split("#")[0])}{anchor}"'

    page = re.sub(r'(?:href|src)="(/[^"]*)"', lambda m: link(m) if m.group(0).startswith("href")
                  else m.group(0).replace('"/static/', '"static/'), page)
    page = re.sub(r'<form([^>]*?)action="(/[^"]*)"',
                  lambda m: f'<form{m.group(1)}data-page="{filename(m.group(2))[:-5]}" action="#"', page)
    page = page.replace('onchange="this.form.submit()"', 'onchange="go(this.form)"')
    return page.replace("</body>", SCRIPT)


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    shutil.copytree(ROOT / "static", OUT / "static")
    client = app.test_client()
    base = f"/deals/{DEAL}"
    queue = ["/", "/methodology", base, f"{base}/net-debt", f"{base}/nwc", f"{base}/fdd/reconciliation"]
    for other in DEALS:
        if other != DEAL:
            queue += [f"/deals/{other}", f"/deals/{other}/net-debt"]
    for period in ("p0", "p1", "all"):
        queue += [f"{base}/fdd{tab}?period={period}" for tab in ("", "/trends", "/flags", "/charts")]
        for industry in ("services", "saas", "manufacturing", "retail", "healthcare"):
            for size in ("s", "m", "l", "xl"):
                for region in ("global", "europe", "uk", "north_america", "us",
                               "south_america", "asia", "africa", "oceania"):
                    queue.append(f"{base}/fdd/industry?" + urlencode(
                        dict(industry=industry, size=size, region=region, period=period)))
    done = set()
    while queue:
        url = queue.pop()
        name = filename(url)
        if name in done:
            continue
        response = client.get(url)
        assert response.status_code == 200, (url, response.status_code)
        done.add(name)
        if "text/html" not in response.content_type:
            (OUT / name).write_bytes(response.data)
            continue
        page = response.get_data(as_text=True)
        for href in re.findall(r'href="(/[^"]*)"', page):
            target = html.unescape(href).split("#")[0]
            if not skipped(urlsplit(target).path) and filename(target) not in done:
                queue.append(target)
        (OUT / name).write_text(rewrite(page))
    (OUT / ".nojekyll").touch()
    print(len(done), "files in", OUT)


if __name__ == "__main__":
    main()
