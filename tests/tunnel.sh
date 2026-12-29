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
