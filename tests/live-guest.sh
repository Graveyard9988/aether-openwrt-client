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
for pair in enabled=1 watchdog_enabled=0 dashboard=1 auto_exit=1 stats=1 stats_secs=15 socks_listen=127.0.0.1:1819 psiphon_mode=only psiphon_bin=/usr/bin/psiphon-shiro psiphon_history=1;do uci set aether.main.$pair;done
uci commit aether
apk add curl > /tmp/apk.log 2>&1 || { echo TEST curl-install-failed; exit 1; }
wget -qO /tmp/check http://10.0.2.2:8124/check
/etc/init.d/aether start
sh /tmp/check
trap - EXIT
echo LIVE_PASS
