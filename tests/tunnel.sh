# Guest only. The VM has no physical or virtual uplink.
set -euo pipefail
umask 077
bulletin() {
  local port=$1 revision=${REVISION:-a}
  shift
  "$@" curl --noproxy '*' --max-time 10 -fsS "http://127.0.0.1:$port$(cat /root/path)" |
    cmp - "/etc/placeville/$revision/news/flood-1.html"
}
if [[ ${1:-} == read-local ]]; then
  REVISION=b bulletin 7509
  exit
fi
ip -n client link set lo up
ip -n client link add dev mgmt type wireguard
wg genkey > /run/client.key
wg set wg0 peer "$(wg pubkey </run/client.key)" allowed-ips 10.77.0.2/32
ip netns exec client wg set mgmt private-key /run/client.key peer "$(wg show wg0 public-key)" \
    endpoint 192.0.2.1:51820 allowed-ips 10.77.0.1/32
ip -n client addr add 10.77.0.2/24 dev mgmt
ip -n client link set mgmt up

ssh-keygen -q -t ed25519 -N "" -f /run/test-login
install -d -m755 /run/test-keys
install -m644 /run/test-login.pub /run/test-keys/operator
echo "10.77.0.1 $(cat /etc/ssh/ssh_host_ed25519_key.pub)" >/run/test-hosts
ssh_client=(ip netns exec client ssh -i /run/test-login -o BatchMode=yes -o ConnectTimeout=5
    -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/run/test-hosts)
"${ssh_client[@]}" operator@10.77.0.1 sudo -n id -u | grep -x 0
if "${ssh_client[@]}" root@10.77.0.1 true; then exit 1; fi
"${ssh_client[@]}" -o ExitOnForwardFailure=yes -fN -L 127.0.0.1:7509:127.0.0.1:7509 operator@10.77.0.1
ip netns exec client curl --max-time 5 -fsS http://127.0.0.1:7509/ >/dev/null

# Publish synthetic content inside the isolated VM, then test two devices
# sequentially. The dedicated account deliberately has only one grant.
bash /etc/publisher /etc/placeville /run/publisher a >/root/path
bulletin 7509 ip netns exec client
# Laptop uses a manual grant.
ssh-keygen -q -t ed25519 -N "" -f /run/customer
if cat /run/{customer,test-login}.pub | everyware-access grant ew-demo; then exit 1; fi
everyware-access grant ew-demo </run/customer.pub
if everyware-access grant ew-demo </run/test-login.pub; then exit 1; fi
install -d -m700 /root/.ssh
install -m600 /run/test-hosts /root/.ssh/known_hosts
client=(ip netns exec client ssh -F /dev/null -o IdentitiesOnly=yes -o BatchMode=yes
        -o StrictHostKeyChecking=yes -o ConnectTimeout=4 -i /run/customer)
reject() {
  if timeout 6 "$@"; then echo "unexpected access" >&2; exit 1; else
    test "$?" -eq 255
  fi
}
# A file created in the operator home must never authorize an extra login.
install -d -m700 -o operator -g users /home/operator/.ssh
install -m600 -o operator -g users /run/customer.pub /home/operator/.ssh/authorized_keys
reject "${client[@]}" operator@10.77.0.1 id
reject "${client[@]}" ew-demo@10.77.0.1 sudo -n id
reject "${client[@]}" -W 127.0.0.1:9100 ew-demo@10.77.0.1
reject "${client[@]}" -W 127.0.0.1:22 ew-demo@10.77.0.1
reject "${client[@]}" -o ExitOnForwardFailure=yes -N -R 17000:localhost:22 ew-demo@10.77.0.1
ip netns exec client /etc/test-python /etc/everyware-cli connect --customer demo --host 10.77.0.1 \
  --identity /run/customer --no-reconnect --port 17509 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
ip netns exec client curl --retry 5 --retry-connrefused --retry-delay 1 --max-time 5 \
  -fsS http://127.0.0.1:17509/ >/dev/null
bulletin 17509 ip netns exec client
everyware-access revoke ew-demo
reject "${client[@]}" -N ew-demo@10.77.0.1
if wait "$pid"; then exit 1; fi
trap - EXIT
if ip netns exec client curl --max-time 3 -fsS http://127.0.0.1:17509/ >/dev/null; then exit 1; fi

# Independent operator recovery channel survives loss of the laptop.
"${ssh_client[@]}" operator@10.77.0.1 sudo -n id -u | grep -x 0
# Desktop uses a new key. Route the fixture invitation through the client's WireGuard address.
export XDG_CONFIG_HOME=/run/customer-profile
invite=$(everyware-access invite ew-demo)
invite=${invite/127.0.0.1/10.77.0.1}
setup_client() {
  printf '%s\n' "$invite" | ip netns exec client setsid --wait /etc/test-python /etc/everyware-cli setup --batch
}
# Exercise server-side expiry independently of sshd's expiry-time check.
sed -i 's/ [0-9]*$/ 1/' /run/everyware-invite/state
if XDG_CONFIG_HOME=/run/expired setup_client; then exit 1; fi
test ! -e /etc/everyware/keys/ew-demo
invite=$(everyware-access invite ew-demo)
invite=${invite/127.0.0.1/10.77.0.1}
setup_client
test "$(stat -c %a "$XDG_CONFIG_HOME/everyware/identity")" = 600
test "$(stat -c %a "$XDG_CONFIG_HOME/everyware/known_hosts")" = 600
test ! -e /run/everyware-invite/everyware-enroll
test -f /etc/everyware/keys/ew-demo
test "$(cut -d' ' -f2 /run/customer.pub)" != "$(cut -d' ' -f2 "$XDG_CONFIG_HOME/everyware/identity.pub")"
reject "${client[@]}" -N ew-demo@10.77.0.1
if everyware-access invite ew-demo >/dev/null; then exit 1; fi
ip netns exec client /etc/test-python /etc/everyware-cli connect --port 17509 --check
ip netns exec client /etc/test-python /etc/everyware-cli connect --port 17509 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
ip netns exec client curl --retry 5 --retry-connrefused --retry-delay 1 --max-time 5 \
  -fsS http://127.0.0.1:17509/ >/dev/null
bulletin 17509 ip netns exec client
# Drop only this test client's SSH child. The parent must reconnect.
pkill -TERM -P "$pid" -x ssh
sleep 2
for _ in {1..10}; do
  if bulletin 17509 ip netns exec client; then break; fi
  sleep 1
done
bulletin 17509 ip netns exec client
everyware-access revoke ew-demo
if wait "$pid"; then exit 1; fi
trap - EXIT
export XDG_CONFIG_HOME=/run/replay
if setup_client; then exit 1; fi
test ! -e /etc/everyware/keys/ew-demo
# The returned destination must remain the same. Check fresh state after restart.
bash /etc/publisher /etc/placeville /run/publisher b | cmp - /root/path
