#!/bin/bash
set -eu
stage=$1
expected=$2
for i in 2 3; do
 ns=(ip netns exec c$i)
 ipcheck() {
   "${ns[@]}" curl -q -4 --noproxy '*' --connect-timeout 6 --max-time 18 -fsS https://1.1.1.1/cdn-cgi/trace 2>/dev/null |sed -n 's/^ip=//p' | tr -d '\r'
 }
 result=$(ipcheck)
 if [ "$stage" = stopped ];then
  [ -z "$result" ] || { echo unexpected-fallback; exit 1; }
 else
  [ -n "$result" ] && [ "$result" = "$expected" ] || { echo "IP mismatch or missing (length ${#result})"; exit 1; }
 fi
 echo "$stage c$i IP OK"
 [ "$stage" != baseline ] || continue
 for item in "192.168.1.1 +notcp" "9.9.9.9 +notcp" "8.8.8.8 +tcp";do
  set -- $item
  out=$("${ns[@]}" dig @"$1" "$2" +time=8 +tries=1 +short example.org A 2>/dev/null || true)
  if [ "$stage" = stopped ];then
   if grep -Eq '^[0-9]+\.' <<<"$out";then echo DNS-fallback;exit 1;fi
  else
   grep -Eq '^[0-9]+\.' <<<"$out" || { echo "DNS failed: $item";exit 1; }
  fi
 done
 echo "$stage c$i DNS OK"
 "${ns[@]}" python3 - <<'PY'
import socket
for family,host in [(socket.AF_INET,'9.9.9.9'),(socket.AF_INET6,'2606:4700:4700::1111')]:
 s=socket.socket(family,socket.SOCK_DGRAM)
 s.sendto(b'aether-lan-probe',(host,443))
PY
done
