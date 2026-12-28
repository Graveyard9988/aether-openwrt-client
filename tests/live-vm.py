import sys,os,subprocess,time,select,re
a=sys.argv[1]
cpu={'armv7':'arm','aarch64':'aarch64','x86_64':'x86_64'}[a]
args=['qemu-system-'+cpu,'-m','1024','-smp','1' if a=='armv7' else '2','-nographic','-monitor','none','-no-reboot',
 '-netdev','tap,id=lan,ifname=tap0,script=no,downscript=no','-device','virtio-net-pci,netdev=lan,mac=52:54:00:11:22:01,romfile=',
 '-netdev','user,id=wan','-device','virtio-net-pci,netdev=wan,mac=52:54:00:11:22:02,romfile=',
 '-object','filter-dump,id=capture,netdev=wan,file=wan.pcap']
args+=['-object','filter-dump,id=lanpcap,netdev=lan,file=lan.pcap']
if a!='x86_64':
 args+=['-M','virt','-cpu','cortex-a15' if a=='armv7' else 'cortex-a57','-kernel','armv7.bin' if a=='armv7' else 'armv8.bin','-append','console=ttyAMA0']
else:args+=['-vga','none','-cpu','max','-drive','file=fresh,format=raw,if=virtio']
p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
start=time.time();buf=b''
def send(cmd):
 p.stdin.write(cmd.encode()+b'\r');p.stdin.flush()
def expect(pattern):
 global buf
 while time.time()-start<1250 and p.poll() is None:
  m=re.search(pattern,buf)
  if m:
   for tag in set(re.findall(rb"(?:ICEgw [0-9]+ [0-9a-f]{16} [0-9]+|POLICY [0-9]+ (?:true|false))",buf[:m.end()])):print(tag.decode(),flush=True)
   for counter in re.findall(rb"UDPGW-writes-\d+-replies-\d+",buf[:m.end()]):print(counter.decode(),flush=True)
   if b"TUNNEL_IP=" in buf:print(re.findall(rb"TEST trying-[A-Za-z]+",buf),flush=True)
   if pattern==b'DIAG_DONE':
    print(re.sub(r'(?:[0-9]{1,3}[.]){3}[0-9]{1,3}', 'IP',buf[:m.end()].decode(errors='replace')[-3400:]))
   buf=buf[m.end():]
   return m

  if b"LAN_FAIL" in buf:break
  if not select.select([p.stdout],[],[],2)[0]:continue
  data=os.read(p.stdout.fileno(),65536)
  buf+=data
  for line in data.decode(errors='ignore').splitlines():
   if line.startswith(("TEST ","Restarting Aether","IPv6 HTTPS")):print(line,flush=True)
 print(re.sub(r'[0-9a-fA-F.:]{6,}','...',buf.decode(errors='replace')[-900:]))
 raise SystemExit('guest failed')
def check(stage,ip='none'):
 if subprocess.call(["bash","tests/lan-clients.sh",stage,ip]):
  send('no')
  print("client failure details",flush=True)
  expect(b'DIAG_DONE')
  time.sleep(1)
  raise SystemExit('Client checks failed at '+stage)
 send('yes')
try:
 expect(b'entered forwarding state');send('');expect(b"root@")
 time.sleep(12)
 send('ip route; wget -T 30 -O /tmp/live http://10.0.2.2:8124/live && sh /tmp/live '+a+' || echo LAN_""FAIL')
 direct=expect(rb'BASELINE_IP=([0-9a-fA-F:.]+)\r?\n')[1].decode()
 check('baseline',direct)
 for stage in ['first','recovery']:
  ip=expect(rb'TUNNEL_IP=([0-9a-fA-F:.,]+)\r?\n')[1].decode()
  assert ip.split(',')[0]!=direct and ':' in ip.split(',')[1]
  check(stage,ip)
  if stage=='first':
   expect(b'TEST stopped');check('stopped')
 expect(b'LAN_PASS')
finally:
 p.terminate();p.wait()
def packets(expr):
 return subprocess.check_output(['tcpdump','-tt','-nn','-r','wan.pcap',expr],stderr=subprocess.DEVNULL)
print("LAN high UDP count",len(subprocess.check_output(["tcpdump","-nn","-r","lan.pcap","udp and src net 192.168.1.0/24 and dst portrange 30000-65535"],stderr=subprocess.DEVNULL).splitlines()))
boundary=float(packets("dst host 10.0.2.2 and tcp dst port 8124 and tcp[tcpflags] & tcp-syn != 0").splitlines()[-1].split()[0])
# Count only new connections. Ignore delayed teardown of baseline sessions.
syns=packets('dst host 1.1.1.1 and tcp dst port 443 and tcp[tcpflags] & tcp-syn != 0').splitlines()
assert len(syns)>=3, 'missing direct control'
assert not any(float(line.split()[0])>boundary for line in syns), 'direct TCP bypass'
print('WAN baseline visible; no new direct TCP probes after policy activation')
for target in ["9.9.9.9","8.8.8.8","2606:4700:4700::1111","2001:4860:4860::8888","162.159.200.1","216.239.35.0","2606:4700:f1::1","2001:4860:4806:8::"]:
 for line in packets("dst host "+target).splitlines()[:4]:
  print("WAN diagnostic",target,"after activation",float(line.split()[0])>boundary,line.split(b" > ")[-1][:65])
assert not packets('dst host 9.9.9.9 or dst host 8.8.8.8 or dst host 2606:4700:4700::1111 or dst host 2001:4860:4860::8888 or dst host 162.159.200.1 or dst host 216.239.35.0 or dst host 2606:4700:f1::1 or dst host 2001:4860:4806:8::')
assert b'example.org' not in packets('port 53').lower()
def after(expr):
 return [line for line in packets(expr).splitlines() if float(line.split()[0]) > boundary]
assert not any(b"janus.conf.meetecho.com" in line.lower() for line in after("port 53"))
assert not after('udp and (dst host 1.1.1.1 or dst port 3478 or dst port 19302)')
if os.path.exists("rtc-targets"):
 for host in set(open("rtc-targets").read().split()):assert not after("udp and dst host "+host)
print('WAN H3 and STUN clear')

import tempfile
with tempfile.TemporaryDirectory() as d:
 result=subprocess.run(['/tmp/rt/bin/python','tests/realtime.py','control','-','-',d,'2'],env=dict(os.environ,SSL_CERT_FILE=os.path.abspath('test-ca.pem')),timeout=90)
 print('Independent runner Janus echo:',result.returncode,flush=True)
assert not os.path.exists("failed-probes"), "protocol probe failed"
print(a, "LAN_PASS: two clients, dual-stack H3, ICE, WebRTC echo, DNS, outage and recovery")
