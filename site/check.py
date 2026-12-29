"""Crawl the static build with a temporary loopback server."""
from functools import partial
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import urlopen
import json
import re

from build import ASSETS, FONTS, OUT, PAGES, ROOT
from serve import Preview

INTEREST = "mailto:everyware@getmoist.dev?subject=Everyware%20early%20access"
REPO = "https://github.com/ducks/everyware"
EXTERNAL = {"https://research.getmoist.dev/", REPO, REPO + "/releases/latest",
            REPO + "#operator-access", REPO + "/blob/main/docs/operations.md",
            REPO + "/blob/main/docs/control-plane.md"}


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class Quiet(Preview):
    def log_message(self, *args):
        pass


def check(base):
    def get(path, expected=200):
        try:
            response = urlopen(base + path, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            assert response.status == expected, (path, response.status)
            return response.read()

    allowed = {"assets/" + f for f in ASSETS} | {"assets/" + f + ".woff2" for f in FONTS}
    titles, headings, descriptions, links = set(), set(), set(), set()
    offer = json.loads((ROOT / "content/offer.json").read_text())
    for route in PAGES:
        allowed.add(route[1:] + ("index.html" if route.endswith("/") else ""))
        html = get(route).decode()
        doc = Document()
        doc.feed(html)
        for element, values in [("title", titles), ("h1", headings)]:
            found = re.findall(f"<{element}>(.*?)</{element}>", html, re.S)
            assert len(found) == 1 and found[0] and found[0] not in values, route
            values.add(found[0])
        desc = [a["content"] for _, a in doc.tags if a.get("name") == "description"]
        assert len(desc) == 1 and desc[0] and desc[0] not in descriptions
        descriptions.add(desc[0])
        assert html.count('href="https://research.getmoist.dev/"') == 1
        current = set()
        canonicals = []
        for tag, attrs in doc.tags:
            assert tag not in ("form", "iframe")
            if attrs.get("rel") == "canonical":
                canonicals.append(attrs["href"])
                continue
            if attrs.get("aria-current") == "page":
                current.add(attrs["href"])
            for key in ("src", "href"):
                if key not in attrs:
                    continue
                path = attrs[key]
                if tag == "a" and path == INTEREST:
                    assert route == "/pricing/"
                    continue
                if tag == "a" and path in EXTERNAL:
                    continue
                assert path.startswith("/") and not path.startswith("//") and "#" not in path, path
                if tag == "a":
                    assert path in PAGES, path
                    links.add(path)
                assert get(path)
        assert canonicals == ["https://everyware.getmoist.dev" + route]
        assert current == (set() if route == "/404.html" else {route}), route
        if route == "/pricing/":
            assert html.count(INTEREST) == 1
            for term in [offer["amount"], offer["unit"], offer["status"], *offer["terms"]]:
                assert html.count(term) == 1, term
        else:
            assert not re.search(r"\$\d", html)
    assert links == set(PAGES) - {"/404.html"}
    for retired in ("/nodes/", "/field-notes/", "/research/"):
        assert get(retired, 404) == get("/404.html")
    assert get("/missing/a/b/", 404) == get("/404.html")
    for name in re.findall(r"url\(([^)]+)\)", get("/assets/everyware.css").decode()):
        assert get(urljoin("/assets/", name.strip('"\'')))
    actual = {str(p.relative_to(OUT)) for p in OUT.rglob("*") if p.is_file()}
    assert actual == allowed, actual ^ allowed
    print(f"{len(PAGES)} pages checked, including links, assets, price, metadata and deep 404.")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=OUT)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            check(f"http://127.0.0.1:{server.server_port}")
        finally:
            server.shutdown()
