{
  boot.loader.grub.device = "/dev/vda";
  boot.kernelParams = [ "console=ttyS0" "panic=1" ];
  boot.initrd.availableKernelModules = [ "virtio_pci" "virtio_blk" "virtio_net" ];
  fileSystems."/" = { device = "/dev/disk/by-label/nixos"; fsType = "ext4"; };

  networking = {
    useDHCP = false;
    useNetworkd = true;
    enableIPv6 = false;
    wireguard.useNetworkd = false;
  };
  # This VPS needs unicast DNS only, including on the VPC interface.
  services.resolved.settings.Resolve = {
    LLMNR = "no";
    MulticastDNS = "no";
  };
  # Match the observed DHCP leases, gateway and DNS. Precede cloud-init files.
  systemd.network.networks = builtins.listToAttrs (map (name: {
    name = "05-${name}";
    value = {
      matchConfig.Name = name;
      linkConfig.MTUBytes = 1500;
      networkConfig.DHCP = "ipv4";
    };
  }) [ "ens3" "ens4" ]);
}
