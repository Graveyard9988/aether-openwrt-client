#!/bin/sh
set -e
debug_fail() {
 set +e
 nft list chain inet fw4 aether_lan_redirect
 nft list chain inet fw4 aether_lan_input
 nft list chain inet fw4 aether_lan_guard
 netstat -lnptu |grep -E '15181|15353|1819'
 logread -e 'sing-box' |tail -10
 logread -e aether-lan |tail -8
 echo DIAG_DONE
 exit 1
}
trap 'echo LAN_FAIL' EXIT
echo TEST guest-$(uname -m)
case "$1" in armv7) arch=arm;; aarch64) arch=arm64;; x86_64) arch=amd64;; esac
fetch() { wget -T 90 -qO /tmp/$1 http://10.0.2.2:8124/$1; }
for name in app.tar "$1" ps-$arch lan.tar;do fetch "$name";done
tar -C / -xf /tmp/app.tar
chmod +x /etc/init.d/aether /usr/bin/aether-* /tmp/$1 /tmp/ps-$arch
mkdir -p /etc/aether /tmp/lan
ln -s /tmp/$1 /usr/bin/aether
ln -s /tmp/ps-$arch /usr/bin/psiphon-shiro
for pair in enabled=1 watchdog_enabled=0 socks_listen=127.0.0.1:1819 psiphon_mode=only psiphon_bin=/usr/bin/psiphon-shiro psiphon_history=1;do uci set aether.main.$pair;done
uci commit aether
echo TEST installing
apk add curl sing-box-tiny >/tmp/pkg 2>&1 || { echo TEST package-failed; tail /tmp/pkg; exit 1; }
tar -C /tmp/lan -xf /tmp/lan.tar
cp /tmp/lan/aether-lan.json /etc/
cp /tmp/lan/aether-lan /etc/init.d/
chmod +x /etc/init.d/aether-lan
ip -6 addr add fd42:beef::1/64 dev br-lan
ip -6 route replace default via fe80::2 dev eth1
echo TEST baseline
curl -q -4 -fsS --max-time 20 https://1.1.1.1/cdn-cgi/trace >/tmp/direct
ipof() { sed -n 's/^ip=//p' "$1" | tr -d '\r'; }
[ -n "$(ipof /tmp/direct)" ]
echo BASELINE_IP=$(ipof /tmp/direct)
read ok
[ "$ok" = yes ] || debug_fail
echo TEST firewall
fetch app.tar
cp /tmp/lan/aether-lan.nft /etc/nftables.d/80-aether-lan.nft
fw4 check
/etc/init.d/firewall reload
/etc/init.d/aether start
/etc/init.d/aether-lan start
sleep 5
nft list chain inet fw4 aether_lan_guard >/dev/null
pidof sing-box || pidof sing-box-tiny || { echo TEST relay-failed;logread -e aether-lan|tail;exit 1; }
for stage in first recovery;do
 echo TEST waiting-$stage
 for i in $(seq 1 45);do
  if curl -q --socks5-hostname 127.0.0.1:1819 -fsS --max-time 8 https://1.1.1.1/cdn-cgi/trace >/tmp/tunnel && [ -s /var/run/aether-psiphon/recent ];then break;fi
  sleep 3
 done
 [ -n "$(ipof /tmp/tunnel)" ] && [ "$(ipof /tmp/direct)" != "$(ipof /tmp/tunnel)" ] || exit 1
 fetch probe; chmod +x /tmp/probe
 resolve() { nslookup "$1" | awk '/^Address: [0-9]+\./ && !/127.0.0.1|10.0.2.3/{print $2;exit}'; }
 for i in 1 2 3;do
  if curl -q --socks5-hostname 127.0.0.1:1819 -fsS --max-time 10 "https://[2606:4700:4700::1111]/cdn-cgi/trace" >/tmp/v6;then echo TEST v6-ok;else echo TEST v6-fail;fi
  /tmp/probe 162.159.200.1:123 162.159.200.1:123 "$(resolve stun.l.google.com):19302" "$(resolve stun.cloudflare.com):3478" "[2606:4700:f1::1]:123" "[2001:4860:4806:8::]:123" 216.239.35.0:123 "$(resolve stun1.l.google.com):19302" "$(resolve stun.nextcloud.com):443"
  [ "$i" = 3 ] && break
  /etc/init.d/aether restart; sleep 18
 done
 trap - EXIT; echo LAN_PASS; exit 0
 echo TUNNEL_IP=$(ipof /tmp/tunnel)
 read ok
 [ "$ok" = yes ] || debug_fail
 if [ "$stage" = first ];then
  /etc/init.d/aether stop
  sleep 4
  echo TEST stopped
  read ok
  [ "$ok" = yes ] || debug_fail
  /etc/init.d/firewall reload
  /etc/init.d/aether start
 fi
done
nft list chain inet fw4 aether_lan_guard |grep -Eq 'packets [1-9]'
echo TEST policy-hit
trap - EXIT
echo LAN_PASS
