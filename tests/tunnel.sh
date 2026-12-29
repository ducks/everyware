# Guest only. The VM has no physical or virtual uplink.
set -euo pipefail
umask 077
ip -n client link set lo up
ip -n client link add dev mgmt type wireguard
wg genkey > /run/client.key
wg set wg0 peer "$(wg pubkey </run/client.key)" allowed-ips 10.77.0.2/32
ip netns exec client wg set mgmt private-key /run/client.key peer "$(wg show wg0 public-key)" \
    endpoint 192.0.2.1:51820 allowed-ips 10.77.0.1/32
ip -n client addr add 10.77.0.2/24 dev mgmt
ip -n client link set mgmt up

ssh-keygen -q -t ed25519 -N "" -f /run/test-login
install -d -m700 -o operator -g users /home/operator/.ssh
install -m600 -o operator -g users /run/test-login.pub /home/operator/.ssh/authorized_keys
echo "10.77.0.1 $(cat /etc/ssh/ssh_host_ed25519_key.pub)" >/run/test-hosts
ssh_client=(ip netns exec client ssh -i /run/test-login -o BatchMode=yes -o ConnectTimeout=5
    -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/run/test-hosts)
"${ssh_client[@]}" operator@10.77.0.1 sudo -n id -u | grep -x 0
if "${ssh_client[@]}" root@10.77.0.1 true; then exit 1; fi
"${ssh_client[@]}" -o ExitOnForwardFailure=yes -fN -L 127.0.0.1:7509:127.0.0.1:7509 operator@10.77.0.1
ip netns exec client curl --max-time 5 -fsS http://127.0.0.1:7509/ >/dev/null

# One customer's disposable key, enrolled outside the Nix store.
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
reject "${client[@]}" operator@10.77.0.1 id
reject "${client[@]}" ew-demo@10.77.0.1 sudo -n id
reject "${client[@]}" -W 127.0.0.1:9100 ew-demo@10.77.0.1
reject "${client[@]}" -W 127.0.0.1:22 ew-demo@10.77.0.1
reject "${client[@]}" -o ExitOnForwardFailure=yes -N -R 17000:localhost:22 ew-demo@10.77.0.1
ip netns exec client /etc/test-python /etc/everyware-cli connect --customer demo --host 10.77.0.1 \
  --identity /run/customer --port 17509 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
ip netns exec client curl --retry 5 --retry-connrefused --retry-delay 1 --max-time 5 \
  -fsS http://127.0.0.1:17509/ >/dev/null
everyware-access revoke ew-demo
reject "${client[@]}" -N ew-demo@10.77.0.1
if wait "$pid"; then exit 1; fi
trap - EXIT
if ip netns exec client curl --max-time 3 -fsS http://127.0.0.1:17509/ >/dev/null; then exit 1; fi
