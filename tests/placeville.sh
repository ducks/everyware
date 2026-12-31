# Only the disposable NixOS guest or the loopback-only lab may publish.
set -euo pipefail
umask 077
routes=$(ip route show default; ip -6 route show default)
test -z "$routes"
links=$(ip -o link show | cut -d: -f2)
if [[ $links != " lo" ]]; then
  test "$0" = /etc/publisher
  test "$(systemd-detect-virt)" = qemu || test "$(systemd-detect-virt)" = kvm
  test -e /etc/test-tunnel
fi
export HOME=$2 XDG_CONFIG_HOME="$2/.config"
case $3 in
  a)
    mkdir -m700 "$HOME"
    fdev website init placeville >/dev/null 2>&1
    action=publish ;;
  b) sleep 2; action=update ;;
  *) exit 2 ;;
esac
address=$(fdev website list | awk '$1 == "placeville" {print $2}')
[[ $address =~ ^[1-9A-HJ-NP-Za-km-z]{32,48}$ ]]
fdev -p 7509 network website "$action" --key placeville "$1/$3" --timeout 30 >"$HOME/$action" 2>&1
echo "/v1/contract/web/$address/news/flood-1.html"
