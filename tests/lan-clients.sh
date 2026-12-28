#!/bin/bash
set -eu
failed=0
stage=$1
expected=${2%%,*}
expected6=${2#*,}
for i in 2 3; do
 ns=(ip netns exec c$i)
 ipcheck() {
   "${ns[@]}" curl -q -4 --noproxy '*' --connect-timeout 12 --max-time 18 -fsS https://1.1.1.1/cdn-cgi/trace |sed -n 's/^ip=//p' | tr -d '\r'
 }
 result=$(ipcheck)
 if [ "$stage" = stopped ];then
  [ -z "$result" ] || { echo unexpected-fallback; exit 1; }
 else
  [ -n "$result" ] && [ "$result" = "$expected" ] || { echo "IP mismatch or missing (length ${#result})"; exit 1; }
 fi
 echo "$stage c$i IP OK"
 [ "$stage" != baseline ] || continue
 for item in "192.168.1.1 +notcp" "9.9.9.9 +notcp" "8.8.8.8 +tcp" "fd42:beef::1 +notcp" "2001:4860:4860::8888 +tcp";do
  set -- $item
  out=$("${ns[@]}" dig @"$1" "$2" +time=5 +tries=2 +short example.org A 2>/dev/null || true)
  if [ "$stage" = stopped ];then
   if grep -Eq '^[0-9]+\.' <<<"$out";then echo DNS-fallback;exit 1;fi
  else
   grep -Eq '^[0-9]+\.' <<<"$out" || { echo "DNS failed: $item";exit 1; }
  fi
 done
 echo "$stage c$i DNS OK"
 v6=$("${ns[@]}" curl -q -g -6 --noproxy '*' --max-time 12 -fsS 'https://[2606:4700:4700::1111]/cdn-cgi/trace' 2>/dev/null |sed -n 's/^ip=//p' | tr -d '\r')
 if [ "$stage" = stopped ];then
  test -z "$v6"
 elif [[ "$v6" = *:* && "$v6" = "$expected6" ]];then
  echo "$stage c$i IPv6-TCP OK"
 else
  echo "$stage c$i IPv6-TCP missing or wrong";exit 1
 fi
 "${ns[@]}" python3 - "$stage" <<'PY'
import socket,sys,secrets,select,time
sockets={}
for family,host in [(socket.AF_INET,'162.159.200.1'), (socket.AF_INET,'216.239.35.0'), (socket.AF_INET6,'2606:4700:f1::1'), (socket.AF_INET6,'2001:4860:4806:8::')]:
 s=socket.socket(family,socket.SOCK_DGRAM)
 s.connect((host,123))
 nonce=secrets.token_bytes(8)
 sockets[s]=nonce
 s.send(bytes([35])+bytes(39)+nonce)
ok=set()
limit=time.monotonic()+5
while time.monotonic()<limit and len(ok)<2:
 for s in select.select(list(sockets),[],[],0.5)[0]:
  try: data=s.recv(2048)
  except OSError:continue
  if len(data)>=48 and data[24:32]==sockets[s] and data[0]&7==4:
   ok.add(s.family)
print('TEST NTP replies:',sorted(x.name for x in ok))
if sys.argv[1]=='stopped':assert not ok
else: assert ok=={socket.AF_INET,socket.AF_INET6}, "missing live NTP response"
PY
done
if [ "$stage" != baseline ];then
 d=$(mktemp -d)
 pids=()
 for i in 2 3;do
  SSL_CERT_FILE="$PWD/test-ca.pem" ip netns exec c$i /tmp/rt/bin/python tests/realtime.py "$stage" "$expected" "$expected6" "$d" "$i" &
  pids+=($!)
 done
 rc=0
 for pid in "${pids[@]}";do wait "$pid" || rc=1;done
 if [ -f "$d/targets" ];then cat "$d/targets" >>rtc-targets;fi
 rm -rf "$d"
 if [ "$rc" != 0 ];then touch failed-probes;fi
fi
