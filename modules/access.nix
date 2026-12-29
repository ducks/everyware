{ config, lib, pkgs, ... }:
let
  c = config.everyware;
  enabled = c.customerId != null;
  account = if enabled then "ew-${c.customerId}" else "ew-disabled";
  option = type: lib.mkOption { inherit type; };
in {
  options.everyware = with lib.types; {
    interface = option (strMatching "[a-zA-Z0-9_-]+");
    publicIPv4 = option (strMatching "[0-9]+[.][0-9]+[.][0-9]+[.][0-9]+");
    customerId = lib.mkOption {
      type = nullOr (strMatching "[a-z][a-z0-9-]{0,23}");
      default = null;
      description = "Single customer of this dedicated peer. Null disables customer SSH.";
    };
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
    users.groups.everyware-clients = lib.mkIf enabled {};
    users.users.${account} = lib.mkIf enabled {
      isSystemUser = true;
      group = "everyware-clients";
      shell = "${pkgs.shadow}/bin/nologin";
      createHome = false;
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
        AllowUsers = [ "operator" ] ++ lib.optional enabled account;
        AllowTcpForwarding = "local";
        PermitOpen = "127.0.0.1:7509 127.0.0.1:9100";
        AllowAgentForwarding = false;
      };
    };
    services.openssh.extraConfig = lib.mkIf enabled (lib.mkAfter ''
      Match User ${account}
        AuthorizedKeysFile /etc/everyware/keys/%u
        PubkeyAcceptedAlgorithms ssh-ed25519
        MaxSessions 0
        PermitTTY no
        X11Forwarding no
        AllowAgentForwarding no
        AllowStreamLocalForwarding no
        AllowTcpForwarding local
        PermitOpen 127.0.0.1:7509
        PermitListen none
        PermitTunnel no
        PermitUserRC no
    '');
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
    environment.systemPackages = [ pkgs.wireguard-tools ] ++ lib.optional enabled
      (pkgs.writeShellApplication {
        name = "everyware-access";
        runtimeInputs = [ pkgs.coreutils pkgs.openssh pkgs.procps ];
        text = ''
          [[ $EUID == 0 && $# == 2 && $2 == "${account}" ]] || {
            echo "Usage as root: everyware-access grant|revoke ${account}" >&2
            exit 2
          }
          dir=/etc/everyware/keys
          target=$dir/${account}
          case "$1" in
            grant)
              umask 077
              install -d -m755 "$dir"
              tmp=$(mktemp "$dir/.enroll.XXXXXXXX")
              trap 'rm -f "$tmp"' EXIT
              read -r kind data _ || exit 2
              if read -r extra || [[ -n $extra ]]; then exit 2; fi
              [[ $kind == ssh-ed25519 && $data =~ ^[a-zA-Z0-9+/]{68}$ ]]
              [[ "$data" != "${builtins.elemAt (lib.splitString " " c.adminKey) 1}" ]]
              printf '%s %s\n' "$kind" "$data" > "$tmp"
              ssh-keygen -lf "$tmp"
              chmod 0644 "$tmp"
              ln -T "$tmp" "$target"
              ;;
            revoke)
              rm -f "$target"
              pkill -KILL -u ${account} || [[ $? == 1 ]]
              ;;
            *) exit 2 ;;
          esac
        '';
      });
    services.journald.settings.Journal.SystemMaxUse = "128M";
    systemd.coredump.settings.Coredump = { Storage = "none"; ProcessSizeMax = 0; };
  };
}
