"""Build only named public files. Supply the three WOFF2 files locally."""
from html import escape
import json
import os
from pathlib import Path
import shutil
from string import Template
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "result-site" / "public"
ASSETS = ("everyware.css", "theme.js", "connect.png", "operator.png", "stack.svg", "station-day.webp", "station-night.webp")
FONTS = ("vault-alarm-regular", "atkinson-hyperlegible-regular", "berkeley-mono-regular")
PAGES = {
    "/": ("Everyware", "Self-host a Freenet node", "Keep your Freenet node online when you close your laptop. Use Everyware Connect on Linux to reach your own NixOS peer."),
    "/how-it-works/": ("How it works", "Get connected", "See how Everyware Connect opens a private tunnel for your Freenet dashboard or a local app like Tributary."),
    "/pricing/": ("Pricing", "Hosting costs", "Self-host Everyware on your own server or read about the proposed managed pilot."),
    "/network/": ("Network", "Where the node sits", "Follow the private tunnel from your device to the node and the peer connections out to Freenet."),
    "/status/": ("Status", "Developer preview", "Everyware pilot status and the scope of our testing. No live monitoring feed."),
    "/404.html": ("404", "Signal lost.", "This address has no page. Return to Everyware or see how it works."),
}


def font_files():
    for name in FONTS:
        filename = name + ".woff2"
        if directory := os.getenv("EVERYWARE_FONTS"):
            data = (Path(directory) / filename).read_bytes()
        else:
            archive = os.getenv("EVERYWARE_KIT", Path.home() / "Downloads/Everyware-Starter.zip")
            with ZipFile(archive) as kit:
                data = kit.read("Everyware/private-fonts/" + filename)
        if not data.startswith(b"wOF2"):
            raise ValueError(f"Invalid WOFF2 file: {filename}")
        yield filename, data


def render(public):
    assets = public / "assets"
    assets.mkdir(parents=True)
    for name in ASSETS:
        shutil.copyfile(ROOT / "assets" / name, assets / name)
    for name, data in font_files():
        (assets / name).write_bytes(data)

    layout = Template((ROOT / "layout.html").read_text())
    content = ROOT / "content"
    offer = json.loads((content / "offer.json").read_text())
    offer["terms"] = "<br>".join(map(escape, offer["terms"]))
    flow = (ROOT / "assets/flow.svg").read_text().replace(
        "<svg ", '<svg class="flow" role="img" aria-label="Your device connects privately to a node that exchanges traffic with Freenet" ', 1)
    for route, (label, heading, description) in PAGES.items():
        def current(path):
            return ' aria-current="page"' if route == path else ""

        def links(*paths):
            return "\n".join(f'<a href="{p}"{current(p)}>{PAGES[p][0]}</a>' for p in paths)

        name = route.strip("/").removesuffix(".html") or "home"
        body = Template((content / (name + ".html")).read_text()).substitute(flow=flow, **offer)
        if route != "/":
            body = f"<article><small>Everyware / {label}</small><h1>{heading}</h1>{body}</article>"
        html = layout.substitute(
            route=route, title=escape(heading), description=escape(description), content=body,
            home=current("/"), navigation=links("/how-it-works/", "/network/", "/pricing/"),
            footer=links("/", "/status/", "/pricing/"))
        dest = public / route.lstrip("/")
        if route.endswith("/"):
            dest /= "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(html)


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=OUT.parent) as stage:
        render(Path(stage))
        if OUT.exists():
            shutil.rmtree(OUT)
        Path(stage).rename(OUT)
    print(OUT)
