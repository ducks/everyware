# Build only the first-boot OS. Switch to the reviewed pilot flake after access checks.
let
  flake = builtins.getFlake (toString ../.);
  inherit (flake.inputs) nixpkgs;
  inherit (nixpkgs) lib;
  host = lib.nixosSystem {
    system = "x86_64-linux";
    modules = [ ./bootstrap.nix ];
  };
  inherit (host) config pkgs;
  # At c6886d4 the builder initrd omits libz, which its insmod needs.
  # Limit this fix to the disposable GRUB installer VM.
  vmTools = pkgs.vmTools.override {
    runCommand = name: attrs: script: pkgs.runCommand name attrs (
      if name != "initrd-utils" then script else
      lib.replaceStrings [ "mkdir -p $out/lib" ] [ ''
        mkdir -p $out/lib
        cp -L ${pkgs.zlib}/lib/libz.so.1 $out/lib/
      '' ] script
    );
  };
  disk = import (nixpkgs + "/nixos/lib/make-disk-image.nix") {
    inherit config lib;
    pkgs = pkgs // { inherit vmTools; };
    name = "everyware-do-image";
    baseName = "everyware-do-x86_64";
    partitionTableType = "legacy";
    format = "qcow2-compressed";
    diskSize = 4096;
    copyChannel = false;
  };
in
# Keep multi-GiB staging files on the store volume, even with a small /tmp.
lib.overrideDerivation disk (old: {
  # nixos-install cannot register a GC root inside another store path.
  # Register the closure in the target store and create its initial profile
  # before the standard builder enters the VM to install GRUB.
  preVM = let
    install = ''
      nix --extra-experimental-features nix-command copy --to "$root" --no-check-sigs \
        --substituters "" ${config.system.build.toplevel}
      mkdir -p "$root/nix/var/nix/profiles" "$root/etc"
      ln -s ${config.system.build.toplevel} "$root/nix/var/nix/profiles/system-1-link"
      ln -s system-1-link "$root/nix/var/nix/profiles/system"
      touch "$root/etc/NIXOS"
    '';
    beforeInstall = builtins.head (lib.splitString "nixos-install --root" old.preVM);
    afterInstall = builtins.elemAt (lib.splitString "diskImage=nixos.raw" old.preVM) 1;
  in assert lib.hasInfix "nixos-install --root" old.preVM;
    assert lib.hasInfix ''root="$PWD/root"'' beforeInstall;
    builtins.replaceStrings [ ''root="$PWD/root"'' ] [ ''root="$out/staging"'' ] beforeInstall
    + install + ''
      diskImage=$out/nixos.raw
    '' + afterInstall + ''
      # Nix copies directories read-only. Only change the disposable copy.
      find "$out/staging" -type d -exec chmod u+w {} +
      rm -rf "$out/staging"
    '';
  postVM = old.postVM + ''
    rm "$out/nixos.raw"
    cd "$out"
    sha256sum everyware-do-x86_64.qcow2 > SHA256SUMS
  '';
})
