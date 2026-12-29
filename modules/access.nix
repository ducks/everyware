{ config, lib, pkgs, ... }:
let
  c = config.everyware;
  enabled = c.customerId != null;
  account = if enabled then "ew-${c.customerId}" else "ew-disabled";
  enrollment = "everyware-enroll";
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
    serverKey = lib.mkOption {
      type = nullOr (strMatching "[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=");
      default = null;
      description = "WireGuard server public key for the management client.";
    };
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
    users.users.${enrollment} = lib.mkIf enabled {
      isSystemUser = true;
      group = "everyware-clients";
      shell = pkgs.bashInteractive;
      createHome = false;
    };
    security.sudo.extraRules = lib.optional enabled {
      users = [ enrollment ];
      commands = [{
        command = "/run/current-system/sw/bin/everyware-access redeem ${account}";
        options = [ "NOPASSWD" ];
      }];
    };
    security.sudo.wheelNeedsPassword = false;
    services.openssh = {
      enable = true;
      openFirewall = false;
      authorizedKeysInHomedir = false;
      settings = {
        PermitRootLogin = "no";
        PasswordAuthentication = false;
        KbdInteractiveAuthentication = false;
        AuthenticationMethods = "publickey";
        LoginGraceTime = 30;
        MaxAuthTries = 3;
        PerSourceMaxStartups = 5;
        PermitUserRC = false;
        AllowStreamLocalForwarding = "no";
        AllowUsers = [ "operator" ] ++ lib.optionals enabled [ account enrollment ];
        AllowTcpForwarding = "local";
        PermitOpen = "127.0.0.1:7509 127.0.0.1:9100";
        AllowAgentForwarding = false;
      };
    };
    services.openssh.extraConfig = lib.mkIf enabled (lib.mkAfter ''
      Match User ${enrollment}
        AuthorizedKeysFile /run/everyware-invite/%u
        PubkeyAcceptedAlgorithms ssh-ed25519
        DisableForwarding yes
        PermitTTY no
        PermitUserRC no
        MaxSessions 1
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
        runtimeInputs = [ pkgs.coreutils pkgs.openssh pkgs.procps pkgs.util-linux ];
        text = ''
          [[ $EUID == 0 && $# == 2 && $2 == "${account}" ]] || {
            echo "Usage as root: everyware-access invite|grant|revoke ${account}" >&2
            exit 2
          }
          dir=/etc/everyware/keys
          target=$dir/${account}
          umask 077
          pending=/run/everyware-invite
          auth=$pending/${enrollment}
          install -d -m755 "$pending"
          # Read untrusted input before locking so an idle session cannot block revoke.
          if [[ $1 == redeem ]]; then
            read -r -t 10 -n 80 ticket
          fi
          if [[ $1 == grant || $1 == redeem ]]; then
            read -r -t 10 -n 512 kind data _ || exit 2
            if read -r -t 2 -n 1 extra || [[ -n $extra ]]; then exit 2; fi
          fi
          exec 9>"$pending/lock"
          flock -x 9
          case "$1" in
            invite)
              [[ ! -e $target ]] || { echo "Revoke existing access first" >&2; exit 1; }
              tmp=$(mktemp -d "$pending/.invite.XXXXXXXX")
              trap 'rm -rf "$tmp"' EXIT
              ssh-keygen -q -t ed25519 -C "" -N "" -f "$tmp/key"
              read -r _ hostkey _ </etc/ssh/ssh_host_ed25519_key.pub
              ticket=$(cat /proc/sys/kernel/random/uuid)
              until=$(date -u -d '+15 minutes' +%s)
              expiry=$(date -u -d "@$until" +%Y%m%d%H%M%SZ)
              # Bind even an already-authenticated SSH connection to this invitation.
              cmd="(echo $ticket; cat) | /run/wrappers/bin/sudo -n /run/current-system/sw/bin/everyware-access redeem ${account}"
              printf 'restrict,expiry-time="%s",command="%s" %s\n' "$expiry" "$cmd" "$(cat "$tmp/key.pub")" > "$tmp/auth"
              chmod 0644 "$tmp/auth"
              printf '%s %s\n' "$ticket" "$until" > "$pending/state"
              mv -fT "$tmp/auth" "$auth"
              printf 'ew1:%s:%s:%s:%s\n' '${c.publicIPv4}' "${account}" "$hostkey" "$(base64 -w0 "$tmp/key")"
              ;;
            grant|redeem)
              if [[ $1 == redeem ]]; then
                read -r current expiry < "$pending/state"
                [[ -f $auth && $ticket == "$current" && $(date +%s) -lt $expiry ]]
              fi
              install -d -m755 "$dir"
              tmp=$(mktemp "$dir/.enroll.XXXXXXXX")
              trap 'rm -f "$tmp"' EXIT
              [[ $kind == ssh-ed25519 && $data =~ ^[a-zA-Z0-9+/]{68}$ ]]
              [[ "$data" != "${builtins.elemAt (lib.splitString " " c.adminKey) 1}" ]]
              printf '%s %s\n' "$kind" "$data" > "$tmp"
              ssh-keygen -lf "$tmp"
              chmod 0644 "$tmp"
              ln -T "$tmp" "$target"
              rm -f "$auth" "$pending/state"
              ;;
            revoke)
              rm -f "$auth" "$pending/state" "$target"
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
