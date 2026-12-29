{ ... }: {
  imports = [ ./hardware.nix ];
  networking.hostName = "everyware-node";
  system.stateVersion = "26.11";
  nix.settings.experimental-features = [ "nix-command" "flakes" ];

  everyware = {
    interface = "ens3";
    publicIPv4 = "192.0.2.10";
    adminKey = "replace with the operator SSH public key";
    managerKey = "replace with the WireGuard client public key";
    serverKey = "replace with the WireGuard server public key";
    publicSSH = false;
    enablePeer = false;
  };
}
