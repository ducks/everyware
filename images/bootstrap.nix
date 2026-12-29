{ modulesPath, pkgs, lib, ... }:
{
  imports = [ (modulesPath + "/virtualisation/digital-ocean-config.nix") ];
  system.stateVersion = "26.11";
  nix.settings.experimental-features = [ "nix-command" "flakes" ];
  networking = {
    hostName = "everyware-bootstrap";
    useDHCP = false;
    useNetworkd = true;
    enableIPv6 = false;
    firewall.enable = true;
  };
  boot.kernelModules = [ "sr_mod" "iso9660" ];
  services.do-agent.enable = false;
  virtualisation.digitalOcean = {
    setSshKeys = false;
    setRootPassword = false;
    seedEntropy = false;
    rebuildFromUserData = false;
  };
  services.cloud-init = {
    enable = true;
    network.enable = true;
    settings = {
      datasource_list = [ "ConfigDrive" "DigitalOcean" ];
      preserve_hostname = true;
      disable_root = true;
      allow_userdata = false;
      vendor_data.enabled = false;
      vendor_data2.enabled = false;
      users = [];
      cloud_init_modules = [];
      cloud_config_modules = [];
      cloud_final_modules = [];
    };
  };
  users.users.operator = {
    isNormalUser = true;
    extraGroups = [ "wheel" ];
  };
  security.sudo.wheelNeedsPassword = false;
  services.openssh = {
    enable = true;
    openFirewall = true;
    authorizedKeysFiles = lib.mkForce [ "/run/everyware-bootstrap/%u" ];
    settings = {
      PermitRootLogin = "no";
      PasswordAuthentication = false;
      KbdInteractiveAuthentication = false;
      AuthenticationMethods = "publickey";
      AllowUsers = [ "operator" ];
      AllowTcpForwarding = "no";
      AllowAgentForwarding = false;
    };
  };
  # Consume cloud-init's normalized keys. Never leave a bootstrap key in the
  # operator home where the permanent NixOS configuration might still trust it.
  systemd.services.everyware-bootstrap = {
    before = [ "sshd.service" ];
    requiredBy = [ "sshd.service" ];
    after = [ "cloud-init.service" "sshd-keygen.service" ];
    requires = [ "cloud-init.service" "sshd-keygen.service" ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      RuntimeDirectory = "everyware-bootstrap";
    };
    path = [ pkgs.jq pkgs.openssh ];
    script = ''
      set -euo pipefail
      cd /run/everyware-bootstrap
      jq -er '.v1.public_ssh_keys | select(length == 1) | .[0]
        | select(test("^ssh-ed25519 [A-Za-z0-9+/]{68}( [^\\r\\n]*)?$"))
        | split(" ") | .[0:2] | join(" ")' /run/cloud-init/instance-data.json > candidate
      ssh-keygen -lf candidate >/dev/null
      chmod 0644 candidate
      mv candidate operator
      ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub > /dev/ttyS0
    '';
  };
  environment.systemPackages = [ pkgs.wireguard-tools ];
}
