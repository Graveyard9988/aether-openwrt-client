#!/bin/bash
set -euo pipefail
ip link set lo up
ip link add lab0 type dummy
ip addr add 10.77.0.1/24 dev lab0
ip addr add 10.77.0.2/24 dev lab0
ip link set lab0 up
test -z "$(ip route show default)"
D=$(mktemp -d)
trap 'if [ -n "${pid:-}" ];then kill "$pid" || true;fi; rm -rf "$D"' EXIT
export LAB_PASS=$(openssl rand -hex 24)
export SSL_CERT_FILE="$D/cert.pem"
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=turn.lab -addext subjectAltName=IP:10.77.0.1 -keyout "$D/key.pem" -out "$SSL_CERT_FILE" 2>/dev/null
umask 077
cat >"$D/config" <<EOF
listening-ip=10.77.0.1
relay-ip=10.77.0.1
tls-listening-port=443
cert=$SSL_CERT_FILE
pkey=$D/key.pem
realm=turn.lab
lt-cred-mech
user=lab:$LAB_PASS
no-cli
no-udp
no-dtls
no-tcp
no-tcp-relay
no-multicast-peers
no-software-attribute
pidfile=$D/pid
EOF
turnserver -c "$D/config" >"$D/log" 2>&1 &
pid=$!
sleep 2
openssl s_client -connect 10.77.0.1:443 -verify_ip 10.77.0.1 -verify_return_error -CAfile "$SSL_CERT_FILE" </dev/null >/dev/null
tcpdump -i lo -nn -l udp >"$D/udp" 2>/dev/null &
cap=$!
sleep 1
rc=0
timeout 45 env ONLINE=1 /tmp/rt/bin/python tests/turn.py || rc=$?
kill "$cap" || :
head -20 "$D/udp"
if [ "$rc" != 0 ];then exit "$rc";fi
kill "$pid"
wait "$pid" || :
pid=''
timeout 20 env ONLINE=0 /tmp/rt/bin/python tests/turn.py
