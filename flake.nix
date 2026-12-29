{
  description = "Everyware | Moist Infrastructure";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs { inherit system; };
      # Same release pair as Berth's Linux adapter.
      upstream = name: sha256: pkgs.stdenvNoCC.mkDerivation {
        pname = name;
        version = "1.0.0";
        src = pkgs.fetchurl {
          url = "https://github.com/freenet/freenet-core/releases/download/v1.0.0/${name}-x86_64-unknown-linux-musl.tar.gz";
          inherit sha256;
        };
        sourceRoot = ".";
        installPhase = "install -Dm755 ${name} $out/bin/${name}";
      };
      tools = {
        freenet = upstream "freenet" "c4b7d1bda2b5fc06fc01bbea9a247c70bbf64b13c7ea44df81d557377077affc";
        fdev = upstream "fdev" "0e6ab0e18f6cead5db497001f8aad6f51393f63e241cacdf857400ee6659888f";
      };
    in {
      packages.${system} = tools;
      nixosModules.default = { ... }: {
        imports = [ ./modules/access.nix ./modules/peer.nix ];
        _module.args.everywareTools = tools;
      };
      lib.mkHost = host: nixpkgs.lib.nixosSystem {
        inherit system;
        modules = [ self.nixosModules.default host ];
      };
      nixosConfigurations = nixpkgs.lib.optionalAttrs (builtins.pathExists ./hosts/local/default.nix) {
        peer = self.lib.mkHost ./hosts/local;
      };
    };
}
