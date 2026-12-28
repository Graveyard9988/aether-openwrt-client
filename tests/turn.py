import asyncio, os, secrets, ssl
from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection
from aiortc.rtcconfiguration import RTCIceTransportPolicy
import logging
logging.basicConfig(level=logging.INFO)
for name in ['aiortc.rtcdtlstransport','aiortc.rtcsctptransport','aiortc.rtcdatachannel']:
    logging.getLogger(name).setLevel(logging.DEBUG)

async def trial(online):
    relay = RTCIceServer("turns:10.77.0.1:443?transport=tcp","lab",os.environ['LAB_PASS'])
    a = RTCPeerConnection(RTCConfiguration(iceServers=[relay], iceTransportPolicy=RTCIceTransportPolicy.RELAY))
    b = RTCPeerConnection(RTCConfiguration(iceServers=[]))
    done = asyncio.Event()
    challenge = secrets.token_hex(24)
    @b.on('datachannel')
    def received(dc):
        print("Remote channel created",flush=True)
        dc.on('message', lambda data: dc.send(data))
    dc = a.createDataChannel('echo')
    opened = asyncio.Event()
    dc.on('open', opened.set)
    dc.on('message', lambda data: done.set() if data == challenge else None)
    try:
        await a.setLocalDescription(await a.createOffer())
        candidates = [s for s in a.localDescription.sdp.splitlines() if s.startswith('a=candidate:')]
        if not online:
            assert not candidates
            print("No relay available: no direct candidate", flush=True)
            return
        assert candidates and all(' typ relay ' in s for s in candidates)
        await b.setRemoteDescription(a.localDescription)
        await b.setLocalDescription(await b.createAnswer())
        await a.setRemoteDescription(b.localDescription)
        await asyncio.wait_for(opened.wait(), 20)
        print("Channel open",flush=True)
        dc.send(challenge)
        await asyncio.wait_for(done.wait(), 10)
        assert a.iceConnectionState in ('completed','connected')
        print("PASS TLS/TCP 443: relay nominated, DTLS/SCTP nonce echo verified",flush=True)
    finally:
        await asyncio.gather(a.close(),b.close())

asyncio.run(trial(os.environ['ONLINE']=='1'))
