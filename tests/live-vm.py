import sys,os,subprocess,time,select
a=sys.argv[1]
arm=a!='x86_64'
cpu={'armv7':'arm','aarch64':'aarch64','x86_64':'x86_64'}[a]
args=['qemu-system-'+cpu,'-m','768','-smp','1' if a=='armv7' else '2','-nographic','-monitor','none','-no-reboot','-netdev','user,id=n0,ipv6=off','-device','virtio-net-pci,netdev=n0,romfile=']
if arm:
 args+=['-M','virt','-cpu','cortex-a15' if a=='armv7' else 'cortex-a57','-kernel','armv7.bin' if a=='armv7' else 'armv8.bin','-append','console=ttyAMA0']
else:
 args+=['-vga','none','-cpu','max','-drive','file=fresh,format=raw,if=virtio']
if os.path.isdir('q'):
 args+=['-L','q/usr/share/qemu']
 if not arm:args+=['-bios','q/usr/share/seabios/bios-256k.bin']
p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
start=time.time();buf=b'';sent=False;activated=False
try:
 while time.time()-start<1050 and p.poll() is None:
  if os.path.exists(a+'.in'):
   p.stdin.write(b'\r'+open(a+'.in','rb').read().strip()+b'\r');p.stdin.flush();os.remove(a+'.in')
  if not select.select([p.stdout],[],[],1)[0]:continue
  data=os.read(p.stdout.fileno(),65536);buf+=data
  if not activated and b"entered forwarding state" in buf:
   p.stdin.write(b"\r");p.stdin.flush();activated=True
  if activated and not sent and b"root@" in buf:
   time.sleep(8)
   p.stdin.write(b'\rip addr add 10.0.2.15/24 dev br-lan; ip route replace default via 10.0.2.2; echo nameserver 10.0.2.3 >/etc/resolv.conf; wget -qO /tmp/live http://10.0.2.2:8124/live; sh /tmp/live '+a.encode()+b'\r');p.stdin.flush();sent=True
  if os.path.isdir('q'):open(a+'.log','ab').write(data)
  if b"LIVE_PASS" in buf:
   for line in buf.decode(errors="replace").splitlines():
    if line.startswith("TEST "): print(line)
   print(a,"LIVE_PASS",flush=True);sys.exit(0)
  if b'LIVE_FAIL' in buf:break
finally:
 p.terminate();p.wait()
for line in buf.decode(errors='replace').splitlines():
 if line.startswith('TEST '):print(line)
sys.exit(1)
