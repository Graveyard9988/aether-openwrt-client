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

async def rtc():
    pc = RTCPeerConnection(RTCConfiguration([RTCIceServer("stun:162.159.207.1:3478")]))
    done = asyncio.Event()
    nonce = secrets.token_bytes(32)
    @pc.on("datachannel")
    def channel(dc):
        @dc.on("message")
        def echo(data):
            dc.send(data)
            done.set()
    async def receive(kind):
        path = Path(directory, kind)
        while not path.exists():
            await asyncio.sleep(.1)
        await pc.setRemoteDescription(RTCSessionDescription(path.read_text(), kind))
    try:
        if peer == "2":
            dc = pc.createDataChannel("probe")
            dc.on("open", lambda: dc.send(nonce))
            dc.on("message", lambda data: done.set() if data == nonce else None)
            desc = await pc.createOffer()
        else:
            await receive("offer")
            desc = await pc.createAnswer()
        await pc.setLocalDescription(desc)
        lines = pc.localDescription.sdp.splitlines()
        candidates = [l for l in lines if l.startswith("a=candidate:") and " typ srflx " in l]
        print(peer, "WebRTC srflx", len(candidates), flush=True)
        for l in candidates:
            assert not stopped and l.split()[4] == v4, "STUN exit mismatch"
        sdp = "\r\n".join(l for l in lines if not l.startswith("a=candidate:") or l in candidates)+"\r\n"
        tmp = Path(directory, peer)
        tmp.write_text(sdp)
        tmp.rename(Path(directory, desc.type))
        if peer == "2":
            await receive("answer")
        if stopped:
            return
        assert candidates
        await asyncio.wait_for(done.wait(), 18)
        print(peer, "WebRTC data OK", flush=True)
        await asyncio.sleep(1)
    finally:
        await pc.close()

async def run():
    results = await asyncio.gather(h3("1.1.1.1", v4), h3("2606:4700:4700::1111", v6),
                                   asyncio.wait_for(rtc(), 40), return_exceptions=True)
    print(peer, stage, [type(x).__name__ for x in results], flush=True)
    for x in results:
        if isinstance(x, BaseException):
            raise x

asyncio.run(run())
