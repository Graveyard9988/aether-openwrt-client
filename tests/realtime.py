import asyncio, sys, secrets
from pathlib import Path
from aioquic.asyncio import connect, QuicConnectionProtocol
from aioquic.quic.configuration import QuicConfiguration
from aioquic.h3.connection import H3Connection
from aioquic.h3.events import DataReceived, HeadersReceived
from aiortc import RTCPeerConnection, RTCConfiguration, RTCIceServer, RTCSessionDescription

stage, v4, v6, directory, peer = sys.argv[1:]
stopped = stage == "stopped"

class Trace(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.http = H3Connection(self._quic)
        self.body = b""
        self.status = None
        self.done = asyncio.Event()

    def quic_event_received(self, event):
        for e in self.http.handle_event(event):
            if isinstance(e, HeadersReceived):
                self.status = dict(e.headers).get(b":status")
            if isinstance(e, DataReceived):
                self.body += e.data
                if e.stream_ended:
                    self.done.set()

async def trace(host, expected):
    cfg = QuicConfiguration(is_client=True, alpn_protocols=["h3"],
                            server_name="one.one.one.one", idle_timeout=6)
    async with connect(host, 443, configuration=cfg, create_protocol=Trace) as c:
        assert not stopped, "unexpected QUIC handshake"
        print(peer, host, "QUIC connected", flush=True)
        c.http.send_headers(0, [(b":method", b"GET"), (b":scheme", b"https"),
            (b":authority", b"one.one.one.one"), (b":path", b"/cdn-cgi/trace")], end_stream=True)
        c.transmit()
        await c.done.wait()
        assert c.status == b"200", c.status
        lines = c.body.decode().splitlines()
        assert "http=http/3" in lines
        assert "ip=" + expected in lines, "H3 exit mismatch"
        print(peer, host, "HTTP/3 exit matched", flush=True)

async def h3(host, expected):
    for i in range(1 if stopped else 2):
        try:
            await asyncio.wait_for(trace(host, expected), 10)
            return
        except (TimeoutError, ConnectionError):
            print(peer, host, "no QUIC response", flush=True)
    assert stopped

async def echo(pc, dc, done, offer):
    import aiohttp, ipaddress
    base = "https://janus.conf.meetecho.com/janus"
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as client:
        async def post(path, op, **params):
            params.update(janus=op, transaction=secrets.token_hex(8))
            async with client.post(base+path, json=params, allow_redirects=False) as res:
                print("Janus", op, res.status, flush=True)
                res.raise_for_status()
                data = await res.json(content_type=None)
                assert data["janus"] in ("success", "ack"), data.get("error")
                return data.get("data", {}).get("id")
        session = "/" + str(await post("", "create"))
        try:
            handle = await post(session, "attach", plugin="janus.plugin.echotest")
            await post(session+"/"+str(handle), "message", body={"audio":True,"video":False},
                       jsep={"type":"offer","sdp":offer,"trickle":False})
            while True:
                async with client.get(base+session) as response:
                    data = await response.json(content_type=None)
                print("Janus", data.get("janus"), flush=True)
                if "jsep" in data:
                    break
                assert "error" not in data.get("plugindata",{}).get("data",{})
            answer = data["jsep"]["sdp"]
            # Never let a TCP or LAN candidate satisfy the UDP check.
            lines = []
            targets = set()
            for line in answer.splitlines():
                if line.startswith("a=candidate:"):
                    c = line.split()
                    if c[2].lower() != "udp" or not ipaddress.ip_address(c[4]).is_global:
                        continue
                    targets.add(c[4])
                lines.append(line)
            assert targets, "No public UDP candidate"
            answer = "\r\n".join(lines)+"\r\n"
            with open(Path(directory, "targets"),"a") as f:
                for host in targets:
                    print(host,file=f)
            pc.on("connectionstatechange", lambda: print("RTC state", pc.connectionState,flush=True))
            pc.on("iceconnectionstatechange", lambda: print("RTC ice", pc.iceConnectionState,flush=True))
            print("RTC candidates",[(l.split()[5],l.split()[7]) for l in lines if l.startswith("a=candidate:")],flush=True)
            await pc.setRemoteDescription(RTCSessionDescription(answer, "answer"))
            pc.sctp.transport.on("statechange",lambda:print("RTC DTLS",pc.sctp.transport.state,flush=True))
            await asyncio.wait_for(done.wait(), 25)
            print(peer, "WebRTC data OK", flush=True)
        finally:
            await post(session, "destroy")

async def rtc():
    from aiortc import RTCBundlePolicy
    pc = RTCPeerConnection(RTCConfiguration([] if stage=="signal" else [RTCIceServer("stun:162.159.207.1:3478")], bundlePolicy=RTCBundlePolicy.MAX_BUNDLE))
    done = asyncio.Event()
    nonce = secrets.token_hex(20)
    try:
        pc.addTransceiver("audio", direction="sendrecv")
        dc = pc.createDataChannel("JanusDataChannel")
        dc.on("open", lambda: dc.send(nonce))
        dc.on("message", lambda data: done.set() if isinstance(data,str) and nonce in data else None)
        offer = await pc.createOffer()
        if stage != "signal": await pc.setLocalDescription(offer)
        lines = offer.sdp.splitlines()
        candidates = [l for l in (pc.localDescription.sdp.splitlines() if pc.localDescription else []) if l.startswith("a=candidate:") and " typ srflx " in l]
        print(peer, "WebRTC srflx", len(candidates), flush=True)
        for l in candidates:
            assert not stopped and l.split()[4] == v4, "STUN exit mismatch"
        if stopped:
            return
        if stage != "signal": assert candidates
        if peer == "3":
            await pc.close()
            pc = RTCPeerConnection(RTCConfiguration([], bundlePolicy=RTCBundlePolicy.MAX_BUNDLE))
            pc.addTransceiver("audio", direction="sendrecv")
            dc = pc.createDataChannel("JanusDataChannel")
            dc.on("open", lambda: dc.send(nonce))
            dc.on("message", lambda data: done.set() if isinstance(data,str) and nonce in data else None)
            offer = await pc.createOffer()
            await pc.setLocalDescription(offer)
            lines = offer.sdp.splitlines()
        sdp = "\r\n".join(l for l in lines if not l.startswith(("a=candidate:", "a=fingerprint:sha-384 ", "a=fingerprint:sha-512 ")))+"\r\n"
        import re
        public = re.sub(r" raddr \S+ rport \d+", " raddr 0.0.0.0 rport 0", candidates[0])
        if peer=="2": sdp = sdp.replace("a=setup:actpass", "a=setup:actpass\r\n"+public+"\r\na=end-of-candidates")
        sdp = sdp.replace("192.168.1."+peer, "0.0.0.0").replace("fd42:beef::"+peer, "::")
        await echo(pc, dc, done, sdp)
    finally:
        await pc.close()

async def run():
    results = await asyncio.gather(h3("1.1.1.1", v4), h3("2606:4700:4700::1111", v6),
                                   asyncio.wait_for(rtc(), 70), return_exceptions=True)
    print(peer, stage, [type(x).__name__ for x in results], flush=True)
    for x in results:
        if isinstance(x, BaseException):
            raise x

asyncio.run(rtc() if stage=="signal" else run())
