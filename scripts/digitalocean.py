"""DigitalOcean adapter for the single Everyware pilot."""
import ipaddress
import json
import os
import re
import subprocess
import sys

NAME = "everyware-pilot"
WG = "protocol:udp,ports:51820,address:0.0.0.0/0"
PEER = "protocol:udp,ports:31337,address:0.0.0.0/0"
EGRESS = ("protocol:tcp,ports:all,address:0.0.0.0/0 "
          "protocol:udp,ports:all,address:0.0.0.0/0 "
          "protocol:icmp,address:0.0.0.0/0")


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def value(key, pattern=r"[A-Za-z0-9][A-Za-z0-9_.-]*"):
    arg = os.getenv("DO_" + key, "")
    require(re.fullmatch(pattern, arg), "Set a valid DO_" + key)
    return arg


def confirm(action, target):
    expected = action + "-" + target
    require(os.getenv("DO_CONFIRM") == expected, "Requires DO_CONFIRM=" + expected)


def cli(*args):
    cmd = ["doctl", "--context", value("CONTEXT"), "--output", "json",
           "--http-retry-max", "0", "compute", *args]
    output = subprocess.check_output(cmd, text=True)
    return json.loads(output) if output.strip() else []


def one(result):
    if isinstance(result, list):
        require(len(result) == 1, "Expected one resource")
        result = result[0]
    require(isinstance(result, dict), "Expected a resource object")
    return result


def catalog():
    for resource, action, fields in [
        ("region", "list", ("slug", "available")),
        ("size", "list", ("slug", "price_monthly", "transfer", "regions")),
        ("image", "list-user", ("id", "name", "status", "regions")),
        ("ssh-key", "list", ("id", "name", "fingerprint")),
    ]:
        for row in cli(resource, action):
            if resource == "size" and row["slug"] != value("SIZE"):
                continue
            print(resource, json.dumps({f: row.get(f) for f in fields}))


def matches(droplet, image_ids):
    return (NAME in (droplet.get("tags") or []) or
            "everyware" in droplet["name"].lower() or
            str((droplet.get("image") or {}).get("id")) in image_ids)


def discover():
    images = [i for i in cli("image", "list-user")
              if i.get("type") == "custom" and not i.get("public")]
    ids = {str(i["id"]) for i in images}
    droplets = [d for d in cli("droplet", "list") if matches(d, ids)]
    print(json.dumps({
        "private_custom_images": [{k: i.get(k) for k in ("id", "name", "status", "regions")}
                                  for i in images],
        "candidate_droplets": [dict(id=d["id"], name=d["name"], status=d["status"],
                                    image_id=(d.get("image") or {}).get("id"),
                                    region=d["region"]["slug"]) for d in droplets],
    }, indent=2))


def preflight():
    region, size = value("REGION"), value("SIZE")
    image, key = value("IMAGE_ID", r"[1-9]\d*"), value("KEY_ID", r"[1-9]\d*")
    require(size == "s-2vcpu-4gb", "Only the pilot size is supported")
    offer = one([s for s in cli("size", "list") if s["slug"] == size])
    require(offer["available"] and region in offer["regions"] and
            offer["memory"] == 4096 and offer["vcpus"] == 2 and
            offer["disk"] == 80 and offer["price_monthly"] <= 24 and
            offer["transfer"] >= 4, "Check region, price, transfer and size")
    img = one(cli("image", "get", image))
    require(str(img["id"]) == image and img["type"] == "custom" and
            img["status"] == "available" and not img.get("public", False) and
            region in img["regions"] and img["min_disk_size"] <= offer["disk"],
            "Need an available private custom image in this region")
    ssh = one(cli("ssh-key", "get", key))
    require(str(ssh["id"]) == key and ssh["public_key"].startswith("ssh-ed25519 "),
            "Need the operator Ed25519 key")
    require(not any(matches(d, {image})
                    for d in cli("droplet", "list")), "Pilot or Droplet using this image already exists. Inspect do-discover.")
    print(json.dumps(dict(region=region, monthly_usd=offer["price_monthly"],
                          image=img["name"], fingerprint=ssh["fingerprint"])))
    return ["droplet", "create", NAME, "--size", size, "--region", region,
            "--image", image, "--ssh-keys", key, "--tag-name", NAME,
            "--droplet-agent=false", "--wait"]


def source():
    ip = ipaddress.IPv4Address(value("ADMIN_IP"))
    require(ip.is_global and not ip.is_multicast, "Need one public operator IPv4")
    return str(ip) + "/32"


def rules(firewall):
    result = set()
    for rule in firewall["inbound_rules"]:
        src = {k: v for k, v in rule["sources"].items() if v}
        require(set(src) == {"addresses"} and len(src["addresses"]) == 1,
                "Unexpected firewall sources")
        addr = str(ipaddress.ip_network(src["addresses"][0]))
        result.add((rule["protocol"], rule["ports"], addr))
    return result


def firewall():
    fw = one([f for f in cli("firewall", "list")
              if f["name"] == NAME or NAME in (f.get("tags") or [])])
    require(fw["name"] == NAME and fw["tags"] == [NAME] and
            not fw.get("droplet_ids") and fw["status"] == "succeeded" and
            not fw.get("pending_changes"), "Check dedicated tag firewall and wait for it to settle")
    return fw


def existing(did):
    droplet = one(cli("droplet", "get", did))
    require(str(droplet["id"]) == did and droplet["name"] == NAME and
            NAME in (droplet.get("tags") or []), "Wrong Droplet ID, name or tag")
    return droplet


def main(action):
    if action == "plan":
        print(f"{NAME} in {value('REGION')} / {value('SIZE')} / private NixOS image")
        print("2 vCPU, 4 GiB, 80 GiB, 4000 GiB monthly transfer, $24/month (~$6/week before extras)")
        print("IPv4 only. Bootstrap SSH from operator /32 and WireGuard UDP 51820.")
        print("Remove WAN SSH after verification. Separate approval for UDP 31337.")
        print("No account access. Availability, pricing and owner authorization pending.")
        return
    if action == "discover":
        return discover()
    if action == "catalog":
        return catalog()
    if action in ("preflight", "prepare", "create"):
        admin = source()
        if action != "preflight":
            confirm(action, NAME)
        command = preflight()
        if action == "preflight":
            return
        if action == "prepare":
            require(not any(t["name"].lower() == NAME for t in cli("tag", "list")),
                    "Tag exists. Inspect prior setup before proceeding.")
            require(not any(f["name"] == NAME for f in cli("firewall", "list")),
                    "Firewall already exists")
            cli("tag", "create", NAME)
            cli("firewall", "create", "--name", NAME, "--tag-names", NAME,
                "--inbound-rules", WG + " protocol:tcp,ports:22,address:" + admin,
                "--outbound-rules", EGRESS)
            print("Firewall requested. Wait for successful application before creation.")
            return
        fw = firewall()
        expected = {("udp", "51820", "0.0.0.0/0"), ("tcp", "22", admin)}
        require(rules(fw) == expected,
                "Unexpected bootstrap firewall")
        did = str(one(cli(*command))["id"])
        print("Created billable Droplet", did, "Check do-status before continuing.", flush=True)
        existing(did)
        attached = one(cli("firewall", "list-by-droplet", did))
        require(attached["id"] == fw["id"] and rules(attached) == expected,
                "Unexpected firewall after creation. Inspect the Droplet immediately.")
        return

    require(action in ("status", "roam", "lock", "open-peer", "close-peer", "destroy"), "Unknown action")
    did = value("ID", r"[1-9]\d*")
    if action != "status":
        confirm(action, did)
    droplet = existing(did)
    if action == "destroy":
        cli("droplet", "delete", did, "--force")
        print("Deletion requested. Check retained firewall, tag, image and billing.")
        return
    attached = cli("firewall", "list-by-droplet", did)
    if action == "status":
        print(json.dumps(dict(id=did, status=droplet["status"], networks=droplet["networks"],
                              firewalls=attached), indent=2))
        return
    require([str(d["id"]) for d in cli("droplet", "list", "--tag-name", NAME)] == [did],
            "Tag must select only this Droplet")
    fw = firewall()
    require(one(attached)["id"] == fw["id"], "Unexpected attached firewall")
    allowed = {("udp", "51820", "0.0.0.0/0")}
    if action in ("open-peer", "close-peer") and os.getenv("DO_ROAMING_SSH") == "1":
        allowed.add(("tcp", "22", "0.0.0.0/0"))
    rule = PEER
    if action == "roam":
        require(rules(fw) == allowed | {("tcp", "22", source())},
                "Expected restricted bootstrap SSH")
        outbound = fw["outbound_rules"]
        require(len(outbound) == 3 and {r["protocol"] for r in outbound} == {"tcp", "udp", "icmp"}
                and all(r["ports"] == "0" and r.get("action", "allow") == "allow"
                        and {k: v for k, v in r["destinations"].items() if v}
                        == {"addresses": ["0.0.0.0/0"]} for r in outbound),
                "Unexpected egress policy")
        cli("firewall", "update", fw["id"], "--name", NAME, "--tag-names", NAME,
            "--inbound-rules", WG + " protocol:tcp,ports:22,address:0.0.0.0/0",
            "--outbound-rules", EGRESS)
        print("SSH source change requested. Verify do-status and a new key login.")
        return
    if action == "lock":
        admin = "0.0.0.0/0" if ("tcp", "22", "0.0.0.0/0") in rules(fw) else source()
        allowed.add(("tcp", "22", admin))
        rule = "protocol:tcp,ports:22,address:" + admin
    elif action == "close-peer":
        allowed.add(("udp", "31337", "0.0.0.0/0"))
    require(rules(fw) == allowed, "Unexpected inbound policy. Inspect do-status.")
    verb = "add-rules" if action == "open-peer" else "remove-rules"
    cli("firewall", verb, fw["id"], "--inbound-rules", rule)
    print("Change requested. Verify do-status and effective connectivity.")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except (OSError, subprocess.CalledProcessError, KeyError, ValueError, TypeError) as error:
        sys.exit(f"DigitalOcean operation failed ({error}). Inspect resources before retrying.")
