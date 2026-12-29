let
  flake = builtins.getFlake (toString ../.);
  test = enabled: ((flake.lib.mkHost ../hosts/example).extendModules {
    modules = [ ({ lib, ... }: {
      everyware = lib.mkForce {
        interface = "eth0";
        publicIPv4 = "198.51.100.42";
        enablePeer = enabled;
        publicSSH = !enabled;
        autoStart = true;
        adminKey = "ssh-ed25519 " + lib.concatStrings (lib.replicate 68 "A");
        managerKey = "eJumKGYKp9yY11F8dw6foLhOMiYbu6knRVBeWLE9MSU=";
      };
      fileSystems."/".device = lib.mkForce "/dev/vda1";
    }) ];
  }).config;
  c = test true;
  base = test false;
  s = c.systemd.services.everyware.serviceConfig;
  fw = c.networking.firewall;
  ssh = c.services.openssh.settings;
in
assert fw.enable && fw.allowedTCPPorts == [] && fw.allowedUDPPorts == [];
assert fw.allowedTCPPortRanges == [] && fw.allowedUDPPortRanges == [];
assert fw.interfaces.eth0.allowedTCPPorts == [] && fw.interfaces.eth0.allowedUDPPorts == [ 31337 51820 ];
assert fw.interfaces.wg0.allowedTCPPorts == [ 22 ] && fw.interfaces.wg0.allowedUDPPorts == [];
assert base.networking.firewall.interfaces.eth0.allowedTCPPorts == [ 22 ];
assert base.services.openssh.settings.AllowUsers == [ "operator" ];
assert base.networking.firewall.interfaces.eth0.allowedUDPPorts == [ 51820 ];
assert !(base.systemd.services ? everyware);
assert ssh.PermitRootLogin == "no" && !ssh.PasswordAuthentication && !ssh.KbdInteractiveAuthentication;
assert ssh.AuthenticationMethods == "publickey" && !c.services.openssh.openFirewall;
assert c.services.openssh.authorizedKeysFiles == [ "/etc/ssh/authorized_keys.d/%u" ];
assert ssh.MaxAuthTries == 3 && ssh.LoginGraceTime == 30 && ssh.PerSourceMaxStartups == 5;
assert ssh.AllowStreamLocalForwarding == "no" && !ssh.PermitUserRC;
assert c.services.resolved.settings.Resolve.LLMNR == "no";
assert c.services.resolved.settings.Resolve.MulticastDNS == "no";
assert s.User == "everyware" && s.ProtectSystem == "strict" && s.NoNewPrivileges;
assert s.Restart == "on-failure" && s.StateDirectoryMode == "0700" && s.MemoryMax == "2560M";
assert builtins.all (flag: flake.inputs.nixpkgs.lib.hasInfix flag s.ExecStart)
  [ "--ws-api-address 127.0.0.1 --ws-api-port 7509" "--network-address 198.51.100.42 --network-port 31337"
    "--telemetry-enabled=false" "--otel-telemetry-enabled=false" "--disable-auto-update" ];
{
  system = c.system.build.toplevel.drvPath;
  bootstrap = base.system.build.toplevel.drvPath;
  command = s.ExecStart;
}
