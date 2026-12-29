{ config, lib, ... }: {
  imports = [ ./hardware.nix ];
  networking.hostName = "everyware-pilot";
  system.stateVersion = "26.11";
  nix.settings.experimental-features = [ "nix-command" "flakes" ];

  # End the aggregate pilot sample window on 2027-01-05 at 01:30 UTC.
  systemd.services.everyware-metrics = lib.mkIf config.everyware.enablePeer {
    environment.EVERYWARE_SAMPLE_UNTIL = "1799112600";
    serviceConfig = {
      StateDirectory = "everyware-metrics";
      StateDirectoryMode = "0700";
    };
  };

  everyware = {
    interface = "ens3";
    publicIPv4 = "192.0.2.10";
    adminKey = "ssh-ed25519 AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";
    managerKey = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=";
    publicSSH = true;
    enablePeer = true;
  };
}
