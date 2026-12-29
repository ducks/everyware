{ config, lib, pkgs, everywareTools, ... }:
let
  c = config.everyware;
  inherit (everywareTools) freenet fdev;
  state = "/var/lib/everyware";
  sandbox = {
    NoNewPrivileges = true;
    PrivateTmp = true;
    PrivateDevices = true;
    ProtectSystem = "strict";
    ProtectHome = true;
    ProtectKernelTunables = true;
    ProtectKernelModules = true;
    ProtectControlGroups = true;
    RestrictSUIDSGID = true;
    RestrictAddressFamilies = [ "AF_INET" "AF_INET6" "AF_UNIX" "AF_NETLINK" ];
    CapabilityBoundingSet = "";
    LimitCORE = 0;
    UMask = "0077";
    Restart = "on-failure";
    RestartSec = 10;
    StandardOutput = "null";
    StandardError = "null";
  };
in {
  config = lib.mkIf c.enablePeer {
    users.groups.everyware = {};
    users.users.everyware = { isSystemUser = true; group = "everyware"; home = state; };
    environment.systemPackages = [ (pkgs.writeShellScriptBin "everyware-archive" ''
      exec ${pkgs.python3}/bin/python ${../scripts/archive.py} "$@"
    '') pkgs.curl ];
    systemd.services.everyware = {
      description = "Everyware single Freenet peer";
      wantedBy = lib.optional c.autoStart "multi-user.target";
      wants = [ "network-online.target" ];
      after = [ "network-online.target" ];
      startLimitIntervalSec = 300;
      startLimitBurst = 5;
      environment.HOME = state;
      serviceConfig = sandbox // {
        User = "everyware";
        Group = "everyware";
        WorkingDirectory = state;
        StateDirectory = "everyware";
        StateDirectoryMode = "0700";
        RuntimeDirectory = "everyware";
        RuntimeDirectoryMode = "0700";
        ExecStartPre = "${pkgs.coreutils}/bin/mkdir -p ${state}/config ${state}/data";
        ExecStart = lib.concatStringsSep " " [
          "${freenet}/bin/freenet network"
          "--network-address ${c.publicIPv4} --network-port 31337"
          "--public-network-address ${c.publicIPv4} --public-network-port 31337"
          "--ws-api-address 127.0.0.1 --ws-api-port 7509"
          "--config-dir ${state}/config --data-dir ${state}/data --log-dir /run/everyware"
          "--log-level error --disable-auto-update --enable-event-log=false"
          "--telemetry-enabled=false --otel-telemetry-enabled=false"
          "--total-bandwidth-limit 1000000 --max-hosting-disk 5368709120"
          "--shutdown-drain-secs 30"
        ];
        KillSignal = "SIGTERM";
        TimeoutStopSec = 90;
        MemoryHigh = "2304M";
        MemoryMax = "2560M";
        MemorySwapMax = 0;
        TasksMax = 256;
        CPUQuota = "150%";
        MemoryAccounting = true;
      };
    };
    systemd.services.everyware-metrics = {
      wantedBy = [ "multi-user.target" ];
      path = [ fdev pkgs.systemd ];
      environment.HOME = "/run/everyware-metrics";
      serviceConfig = sandbox // {
        DynamicUser = true;
        RuntimeDirectory = "everyware-metrics";
        WorkingDirectory = "/run/everyware-metrics";
        IPAddressDeny = "any";
        IPAddressAllow = "localhost";
        MemoryMax = "192M";
        ExecStart = "${pkgs.python3}/bin/python ${../scripts/metrics.py} ${c.interface} ${freenet.version}";
      };
    };
  };
}
