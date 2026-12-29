"""Exercise the installed doctl against an isolated HTTP fixture only."""
import fcntl
import json
from types import SimpleNamespace
import os
from pathlib import Path
import socket
import shutil
import sys
import struct
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

if [line.split(":")[0].strip() for line in Path("/proc/net/dev").read_text().splitlines()[2:]] != ["lo"]:
    raise SystemExit("expected an empty network namespace")
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    fcntl.ioctl(sock, 0x8914, struct.pack("16sH22x", b"lo", 1))

sys.path.insert(0, "scripts")
import digitalocean as do

admin = "8.8.8.8"
name = "everyware-integration"
fw = {}
droplets = []
tags = []
image = dict(id=22, name="nixos", type="custom", status="available", public=False,
             regions=["ams3"], min_disk_size=10)
size = dict(slug="s-2vcpu-4gb", memory=4096, vcpus=2, disk=80, price_monthly=24,
            transfer=4, available=True, regions=["ams3"])


class Handler(BaseHTTPRequestHandler):
    def reply(self, data=None):
        self.send_response(200 if data else 204)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        if data:
            self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        routes = {
            "/v2/sizes": {"sizes": [size]},
            "/v2/images/22": {"image": image},
            "/v2/account/keys/33": {"ssh_key": dict(id=33, public_key="ssh-ed25519 test", fingerprint="fixture")},
            "/v2/droplets": {"droplets": droplets},
            "/v2/droplets/44": {"droplet": next(iter(droplets), {})},
            "/v2/tags": {"tags": tags},
            "/v2/firewalls": {"firewalls": [fw] if fw else []},
            "/v2/droplets/44/firewalls": {"firewalls": [fw]},
        }
        self.reply(routes[self.path.split("?")[0]])

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/v2/tags":
            tags.append(body)
            self.reply({"tag": body})
        elif self.path == "/v2/firewalls":
            fw.update(body, id="abc", status="succeeded")
            self.reply({"firewall": fw})
        elif self.path == "/v2/droplets":
            assert body["image"] == 22 and body["ssh_keys"] == [33]
            assert body["tags"] == [name] and body["size"] == size["slug"]
            assert body.get("with_droplet_agent") is False and not body.get("ipv6"), body
            assert body["region"] == "ams3" and body["name"] == name
            droplets.append(dict(id=44, region=dict(slug=body["region"]), name=body["name"], tags=body["tags"],
                                 status="active", image=dict(id=22),
                                 networks={"v4": [dict(ip_address="1.1.1.1", type="public")]}))
            self.reply({"droplet": droplets[0]})
        elif self.path == "/v2/firewalls/abc/rules":
            fw["inbound_rules"].extend(body["inbound_rules"])
            self.reply()
        else:
            raise AssertionError(self.path)

    def do_PUT(self):
        assert self.path == "/v2/firewalls/abc"
        fw.update(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.reply({"firewall": fw})

    def do_DELETE(self):
        if self.path == "/v2/droplets/44":
            droplets.clear()
        elif self.path == "/v2/firewalls/abc/rules":
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            fw["inbound_rules"].remove(body["inbound_rules"][0])
        else:
            raise AssertionError(self.path)
        self.reply()


server = HTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
with tempfile.TemporaryDirectory() as tmp:
    binary = shutil.which("doctl")
    if not binary:
        raise SystemExit("Install doctl for integration checks")
    os.environ.clear()
    os.environ.update(HOME=tmp, PATH=str(Path(binary).parent), DO_NAME=name, DO_REGION="ams3", DO_SIZE=size["slug"],
                      DO_CONTEXT="lab", DO_ADMIN_IP=admin, DO_IMAGE_ID="22", DO_KEY_ID="33", DO_ID="44")
    cfg = Path(tmp) / "config.yaml"
    cfg.write_text("auth-contexts:\n  lab: dummy\n")
    original = do.subprocess.check_output

    def local(cmd, **kwargs):
        cmd[1:1] = ["--api-url", f"http://127.0.0.1:{server.server_port}/", "--config", str(cfg)]
        return original(cmd, timeout=12, **kwargs)

    do.subprocess.check_output = local
    for action in ["prepare", "create", "status", "lock", "open-peer", "close-peer", "destroy"]:
        os.environ["DO_CONFIRM"] = action + "-" + (name if action in ("prepare", "create") else "44")
        do.main(action)
        if action == "prepare":
            assert fw["tags"] == [name] and len(fw["outbound_rules"]) == 3
        if action in ("lock", "close-peer"):
            assert do.rules(fw) == {("udp", "51820", "0.0.0.0/0")}
        if action == "open-peer":
            assert ("udp", "31337", "0.0.0.0/0") in do.rules(fw)
    assert not droplets
    print("Isolated doctl lifecycle passed")
    fw.clear()
    tags.clear()
    name = "ew-demo"
    import control_plane as control
    state = Path(tmp) / "state"
    state.mkdir()
    control.run(SimpleNamespace(action="request", customer="demo", region="ams3"), state)
    control.run(SimpleNamespace(action="provision", customer="demo", confirm="create-ew-demo"), state)
    record = json.loads((state / "demo.json").read_text())
    assert record["phase"] == "awaiting-pin" and record["id"] == "44"
    os.environ["DO_ID"] = record["id"]
    control.change(record, "roam")
    control.change(record, "open-peer")
    assert control.check_target(record)[1] == {control.WG, control.PUBLIC, control.PEER}
    print("Isolated control plane provisioning passed")
    fw.clear()
    droplets.clear()
    tags.clear()
    name = "everyware-node"
    os.environ.update(DO_NAME=name, DO_ROAMING_SSH="0")
    owner = dict(name=name, id="44", region="ams3", firewall="abc", image="22")
    control.change(owner, "prepare")
    control.change(owner, "create")
    control.change(owner, "open-peer", restricted_ssh=True)
    assert control.check_target(owner)[1] == {control.WG, control.PEER, ("tcp", "22", admin + "/32")}
    print("Self-hosted peer kept SSH restricted to the operator")
