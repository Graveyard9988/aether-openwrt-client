set -eu
ip link add br-test type bridge
ip link set br-test up
ip tuntap add dev tap0 mode tap
ip link set tap0 master br-test
ip link set tap0 up
for i in 2 3;do
 ip netns add c$i
 ip link add v$i type veth peer name client netns c$i
 ip link set v$i master br-test
 ip link set v$i up
 ip -n c$i link set lo up
 ip -n c$i link set client up
 ip -n c$i addr add 192.168.1.$i/24 dev client
 ip -n c$i route add default via 192.168.1.1
 ip -n c$i -6 addr add fd42:beef::$i/64 dev client nodad
 ip -n c$i -6 route add default via fd42:beef::1
done
