import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, "scripts")
import digitalocean as do


class Deployment(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, dict(
            DO_NAME="everyware-test", DO_REGION="nyc3", DO_SIZE="s-2vcpu-4gb", DO_ID="44", DO_CONTEXT="test",
            DO_ADMIN_IP="8.8.8.8", DO_IMAGE_ID="22", DO_KEY_ID="33"), clear=True))
        self.name = os.environ["DO_NAME"]
        self.cli = self.enterContext(patch.object(do, "cli"))

    def test_plan_offline(self):
        with patch("builtins.print"):
            do.main("plan")
        self.cli.assert_not_called()

    def test_target_required_before_account_access(self):
        for key, invalid in (("DO_REGION", ""), ("DO_NAME", ""), ("DO_NAME", "../other"),
                             ("DO_REGION", "bad region")):
            with patch.dict(os.environ, {key: invalid}):
                with self.assertRaisesRegex(SystemExit, key):
                    do.main("status")
        self.cli.assert_not_called()

    def test_region_mismatch_blocks_destroy(self):
        os.environ["DO_CONFIRM"] = "destroy-44"
        self.cli.return_value = dict(id=44, name=self.name, tags=[self.name], region=dict(slug="ams3"))
        with self.assertRaisesRegex(SystemExit, "Wrong Droplet"):
            do.main("destroy")
        self.cli.assert_called_once_with("droplet", "get", "44")

    def test_changes_require_specific_confirmation(self):
        for action in ("prepare", "create", "roam", "lock", "open-peer", "close-peer", "destroy"):
            os.environ["DO_CONFIRM"] = "destroy-45"
            with self.assertRaisesRegex(SystemExit, "DO_CONFIRM"):
                do.main(action)
        self.cli.assert_not_called()

    def test_scope(self):
        for ip in ("0.0.0.0/0", "127.0.0.1", "10.0.0.1", "192.0.2.1"):
            os.environ["DO_ADMIN_IP"] = ip
            with self.assertRaises(SystemExit):
                do.main("preflight")
        self.cli.assert_not_called()

    def test_discover_ui_droplet(self):
        self.cli.side_effect = [
            [dict(id=22, type="custom"), dict(id=23, type="snapshot")],
            [dict(id=44, name="ui-name", status="active", region=dict(slug="nyc3"),
                  image=dict(id=22)), dict(name="unrelated", image=dict(id=23))]]
        with patch("builtins.print") as output:
            do.main("discover")
        result = do.json.loads(output.call_args.args[0])
        self.assertEqual([d["id"] for d in result["candidate_droplets"]], [44])
        self.assertEqual([c.args for c in self.cli.call_args_list],
                         [("image", "list-user"), ("droplet", "list")])

    def test_price_and_duplicate(self):
        size = dict(slug="s-2vcpu-4gb", regions=["nyc3"], memory=4096, vcpus=2,
                    disk=80, transfer=4, price_monthly=24, available=True)
        image = dict(id=22, status="available", type="custom", public=False,
                     regions=["nyc3"], min_disk_size=10)
        key = dict(id=33, public_key="ssh-ed25519 example")
        os.environ["DO_CONFIRM"] = "create-" + self.name
        for responses, message in [
            ([[dict(size, price_monthly=25)]], "price"),
            ([[size], dict(image, public=True)], "private"),
            ([[size], image, key, [dict(name=self.name)]], "already exists"),
            ([[size], image, key, [dict(name="ui", image=dict(id=22))]], "already exists"),
        ]:
            self.cli.side_effect = responses
            with self.assertRaisesRegex(SystemExit, message):
                do.main("create")

    def test_wrong_identity(self):
        os.environ["DO_CONFIRM"] = "destroy-44"
        for d in [dict(id=45, name=self.name, tags=[self.name]),
                  dict(id=44, name="other", tags=[self.name]),
                  dict(id=44, name=self.name, tags=[])]:
            self.cli.reset_mock()
            self.cli.return_value = [d]
            with self.assertRaisesRegex(SystemExit, "Wrong Droplet"):
                do.main("destroy")
            self.cli.assert_called_once_with("droplet", "get", "44")

    def test_shared_image_only_for_recorded_sibling(self):
        sibling = dict(id=55, name="ew-other", image=dict(id=22))
        size = dict(slug="s-2vcpu-4gb", regions=["nyc3"], memory=4096, vcpus=2,
                    disk=80, transfer=4, price_monthly=24, available=True)
        image = dict(id=22, name="test", status="available", type="custom", public=False,
                     regions=["nyc3"], min_disk_size=10)
        key = dict(id=33, public_key="ssh-ed25519 example", fingerprint="fixture")
        managed = {("55", "ew-other")}
        for other in (dict(sibling, id=56), dict(sibling, name="wrong"), dict(sibling, tags=[self.name])):
            self.cli.side_effect = [[size], image, key, [other]]
            with self.assertRaisesRegex(SystemExit, "already exists"):
                do.main("preflight", managed=managed)
        self.cli.side_effect = [[size], image, key, [sibling]]
        with patch("builtins.print"):
            do.main("preflight", managed=managed)

    def test_no_public_peer_with_ssh_or_shared_tag(self):
        os.environ["DO_CONFIRM"] = "open-peer-44"
        d = dict(id=44, name=self.name, tags=[self.name], region=dict(slug="nyc3"))
        fw = dict(name=self.name, tags=[self.name], status="succeeded", id="fw",
                  inbound_rules=[dict(protocol="tcp", ports="22", sources={"addresses": ["8.8.8.8"]})])
        for resources, message in [([d, d], "only this"), ([d], "Unexpected inbound")]:
            self.cli.side_effect = [[d], [fw], resources, [fw]]
            with self.assertRaisesRegex(SystemExit, message):
                do.main("open-peer")

    def test_roaming_ssh(self):
        os.environ["DO_CONFIRM"] = "roam-44"
        d = dict(id=44, name=self.name, tags=[self.name], region=dict(slug="nyc3"))
        fw = dict(name=self.name, tags=[self.name], status="succeeded", id="fw",
                  inbound_rules=[dict(protocol="tcp", ports="22", sources={"addresses": ["8.8.8.8"]}),
                                 dict(protocol="udp", ports="51820", sources={"addresses": ["0.0.0.0/0"]})],
                  outbound_rules=[dict(protocol=p, ports="0", destinations={"addresses": ["0.0.0.0/0"]})
                                  for p in ("tcp", "udp", "icmp")])
        self.cli.side_effect = [d, [fw], [d], [fw], []]
        do.main("roam")
        args = self.cli.call_args.args
        self.assertEqual(args[:3], ("firewall", "update", "fw"))
        self.assertEqual(args[args.index("--inbound-rules") + 1],
                         do.WG + " protocol:tcp,ports:22,address:0.0.0.0/0")
        fw["outbound_rules"].pop()
        self.cli.side_effect = [d, [fw], [d], [fw]]
        with self.assertRaisesRegex(SystemExit, "egress"):
            do.main("roam")

    def test_peer_with_explicit_roaming(self):
        d = dict(id=44, name=self.name, tags=[self.name], region=dict(slug="nyc3"))
        rules = [dict(protocol=p, ports=port, sources={"addresses": ["0.0.0.0/0"]})
                 for p, port in [("tcp", "22"), ("udp", "51820")]]
        fw = dict(name=self.name, tags=[self.name], status="succeeded", id="fw", inbound_rules=rules)
        for action, verb in [("open-peer", "add-rules"), ("close-peer", "remove-rules")]:
            os.environ.update(DO_CONFIRM=action + "-44", DO_ROAMING_SSH="1")
            self.cli.side_effect = [d, [fw], [d], [fw], []]
            do.main(action)
            self.cli.assert_called_with("firewall", verb, "fw", "--inbound-rules", do.PEER)
            rules.append(dict(protocol="udp", ports="31337", sources={"addresses": ["0.0.0.0/0"]}))
