#!/bin/sh
set -e
trap 'echo LIVE_FAIL' EXIT
echo TEST "$(uname -m) $(cat /etc/openwrt_version)"
case "$1" in armv7) arch=arm;; aarch64) arch=arm64;; x86_64) arch=amd64;; esac
for name in app.tar "$1" ps-$arch;do wget -qO /tmp/$name http://10.0.2.2:8124/$name; done
tar -C / -xf /tmp/app.tar
chmod +x /etc/init.d/aether /usr/bin/aether-* /tmp/$1 /tmp/ps-$arch
mkdir -p /etc/aether
ln -s /tmp/$1 /usr/bin/aether
ln -s /tmp/ps-$arch /usr/bin/psiphon-shiro
aether --version
psiphon-shiro -v
for pair in enabled=1 watchdog_enabled=0 dashboard=1 stats=1 stats_secs=15 socks_listen=127.0.0.1:1819 psiphon_mode=only psiphon_bin=/usr/bin/psiphon-shiro psiphon_history=1;do uci set aether.main.$pair;done
uci commit aether
/etc/init.d/aether start
sleep 7
pidof psiphon-shiro && echo TEST companion-started
if ! wget -T 12 -qO /tmp/direct https://www.cloudflare.com/cdn-cgi/trace; then
 echo TEST direct-network-failed
 nslookup downloads.openwrt.org || true
fi
apk add curl >/tmp/apk.log 2>&1 || { echo TEST curl-unavailable; tail -3 /tmp/apk.log; }
for n in 1 2 3 4 5 6 7 8 9 10 11 12;do
 sleep 10
 if [ -s /var/run/aether-psiphon/recent ];then
 echo TEST history-recorded
 aether-ctl check-ip >/tmp/exit && aether-ctl check-psiphon >/tmp/psi || continue
 grep -q 'IP: ' /tmp/exit && grep -q 'IP: ' /tmp/psi || continue
 aether-ctl dashboard | grep -q '^Server 1 ' || continue
 echo TEST verified-both-exit-checks
 aether-ctl psi-forget
 test ! -f /var/run/aether-psiphon/recent
 trap - EXIT
 echo LIVE_PASS
 exit 0
 fi
done
echo TEST no-verified-session
