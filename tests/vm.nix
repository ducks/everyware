let
  flake = builtins.getFlake (toString ../.);
  pkgs = flake.inputs.nixpkgs.legacyPackages.x86_64-linux;
  tools = flake.packages.x86_64-linux;
in
pkgs.testers.runNixOSTest {
  name = "everyware-isolated";
  nodes.machine = { lib, ... }: {
    imports = [ ../modules/access.nix ../modules/peer.nix ];
    services.openssh.authorizedKeysFiles = lib.mkAfter [ "/run/test-keys/%u" ];
    environment.etc."placeville".source = ../examples/placeville;
    environment.etc."publisher".source = ./placeville.sh;
    environment.systemPackages = [ tools.fdev pkgs.procps ];
    environment.etc."test-tunnel".source = ./tunnel.sh;
    environment.etc."everyware-cli".source = ../scripts/everyware;
    environment.etc."test-python".source = "${pkgs.python3}/bin/python3";
    networking.useDHCP = false;
    virtualisation = {
      memorySize = 3072;
      cores = 2;
      vlans = [];
      qemu.networkingOptions = lib.mkForce [ "-nic none" ];
    };
    _module.args.everywareTools = tools // {
      freenet = (pkgs.writeShellScriptBin "freenet" ''
        exec ${tools.freenet}/bin/freenet "$@" --skip-load-from-network --is-gateway
      '') // { version = tools.freenet.version; };
    };
    everyware = {
      enablePeer = true;
      customerId = "demo";
      interface = "wan0";
      publicIPv4 = "127.0.0.1";
      adminKey = "ssh-ed25519 " + lib.concatStrings (lib.replicate 68 "A");
      managerKey = "eJumKGYKp9yY11F8dw6foLhOMiYbu6knRVBeWLE9MSU=";
    };
    systemd.services.test-key = {
      path = [ pkgs.iproute2 ];
      requiredBy = [ "wireguard-wg0.service" ];
      before = [ "wireguard-wg0.service" ];
      serviceConfig.Type = "oneshot";
      script = ''
        ip netns add client
        ip link add wan0 type veth peer name client0 netns client
        ip address add 192.0.2.1/24 dev wan0
        ip link set wan0 up
        ip -n client address add 192.0.2.2/24 dev client0
        ip -n client link set client0 up
        install -d -m700 /etc/credstore.encrypted
        if ! test -e /etc/credstore.encrypted/wg.key; then
          ${pkgs.wireguard-tools}/bin/wg genkey | systemd-creds encrypt --with-key=host --name=wg.key - /etc/credstore.encrypted/wg.key
        fi
      '';
    };
  };
  testScript = ''
    machine.start(allow_reboot=True)
    machine.wait_for_unit("multi-user.target")
    machine.succeed("test -z \"$(ip route show default)\"")
    machine.wait_for_unit("wireguard-wg0.service")
    machine.succeed("wg show wg0 listen-port | grep -w 51820")
    machine.succeed("wg show wg0 peers | grep -F eJumKGY")
    machine.succeed("ip netns exec client ping -c1 192.0.2.1")
    for port in [22, 7509, 9100]:
        machine.fail(f"ip netns exec client timeout 2 bash -c 'exec 3<>/dev/tcp/192.0.2.1/{port}'")
    healthy = "curl -fsS localhost:9100/metrics | grep 'everyware_diagnostics_up 1'"
    machine.wait_until_succeeds(healthy, timeout=60)
    machine.succeed("ss -lnt | grep 127.0.0.1:7509")
    machine.succeed("bash /etc/test-tunnel", timeout=130)
    machine.succeed("cd /var/lib/everyware && sha256sum data/secrets/transport_keypair > /root/identity")
    machine.succeed("systemctl kill -s SIGKILL everyware.service")
    machine.wait_until_succeeds("systemctl show everyware -p NRestarts | grep '=1'")
    machine.wait_until_succeeds(healthy, timeout=60)
    machine.succeed("cd /var/lib/everyware && sha256sum -c /root/identity")
    machine.succeed("bash /etc/test-tunnel read-local")
    machine.succeed("ip netns exec client curl -fsS --max-time 10 http://127.0.0.1:7509$(cat /root/path) | cmp - /etc/placeville/b/news/flood-1.html")
    machine.reboot()
    machine.wait_until_succeeds(healthy, timeout=90)
    machine.succeed("cd /var/lib/everyware && sha256sum -c /root/identity")
    machine.succeed("bash /etc/test-tunnel read-local")
  '';
}
