{ config, lib, pkgs, ... }:
let
  c = config.everyware;
  option = type: lib.mkOption { inherit type; };
in {
  options.everyware = with lib.types; {
    interface = option (strMatching "[a-zA-Z0-9_-]+");
    publicIPv4 = option (strMatching "[0-9]+[.][0-9]+[.][0-9]+[.][0-9]+");
    adminKey = option str;
    managerKey = option str;
    autoStart = lib.mkOption { type = lib.types.bool; default = true; };
    publicSSH = lib.mkEnableOption "operator key login on the WAN interface";
    enablePeer = lib.mkEnableOption "public Freenet participation";
  };
  config = {
    assertions = [
      { assertion = builtins.match "ssh-ed25519 [A-Za-z0-9+/]{68}( .*)?" c.adminKey != null;
        message = "Set the verified operator's public Ed25519 key."; }
      { assertion = builtins.match "[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=" c.managerKey != null;
        message = "Set the management client's WireGuard public key."; }
      { assertion = c.interface != "wg0" && c.interface != "lo" && c.publicIPv4 != "192.0.2.10"
          && config.fileSystems."/".device != "/dev/disk/by-label/everyware-fixture";
        message = "Replace fixture hardware, public address and WAN interface."; }
    ];
    users.users.operator = {
      isNormalUser = true;
      extraGroups = [ "wheel" ];
      openssh.authorizedKeys.keys = [ c.adminKey ];
    };
    security.sudo.wheelNeedsPassword = false;
    services.openssh = {
      enable = true;
      openFirewall = false;
      settings = {
        PermitRootLogin = "no";
        PasswordAuthentication = false;
        KbdInteractiveAuthentication = false;
        AuthenticationMethods = "publickey";
        AllowUsers = [ "operator" ];
        AllowTcpForwarding = "local";
        PermitOpen = "127.0.0.1:7509 127.0.0.1:9100";
        AllowAgentForwarding = false;
      };
    };
    networking.firewall = {
      enable = true;
      interfaces = {
        wg0.allowedTCPPorts = [ 22 ];
        ${c.interface} = {
          allowedTCPPorts = lib.optional c.publicSSH 22;
          allowedUDPPorts = [ 51820 ] ++ lib.optional c.enablePeer 31337;
        };
      };
    };
    networking.wireguard.interfaces.wg0 = {
      ips = [ "10.77.0.1/24" ];
      listenPort = 51820;
      privateKeyFile = "/run/credentials/wireguard-wg0.service/wg.key";
      peers = [ { publicKey = c.managerKey; allowedIPs = [ "10.77.0.2/32" ]; } ];
    };
    systemd.services.wireguard-wg0.serviceConfig.LoadCredentialEncrypted =
      "wg.key:/etc/credstore.encrypted/wg.key";
    environment.systemPackages = [ pkgs.wireguard-tools ];
    services.journald.settings.Journal.SystemMaxUse = "128M";
    systemd.coredump.settings.Coredump = { Storage = "none"; ProcessSizeMax = 0; };
  };
}
