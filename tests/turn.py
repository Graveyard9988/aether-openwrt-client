import asyncio, os, secrets, ssl
from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection
from aioice import Connection
from aioice.ice import TransportPolicy

# aiortc lacks an iceTransportPolicy setting. Exclude host sockets from
# the TURN client's checklist as well as filtering its advertised candidates.
original = Connection.get_component_candidates
async def gather(self, *args, **kwargs):
    if not self.turn_server:
        return await original(self, *args, **kwargs)
    assert self.turn_ssl and self.turn_transport == "tcp"
    self._transport_policy = TransportPolicy.RELAY
    candidates = await original(self, *args, **kwargs)
    for protocol in self._protocols[:]:
        if protocol.local_candidate.type != "relay":
            self._protocols.remove(protocol)
            await protocol.close()
    return [c for c in candidates if c.type == "relay"]
Connection.get_component_candidates = gather

async def trial(online):
    relay = RTCIceServer("turns:10.77.0.1:443?transport=tcp","lab",os.environ['LAB_PASS'])
    a = RTCPeerConnection(RTCConfiguration([relay]))
    b = RTCPeerConnection(RTCConfiguration([]))
    done = asyncio.Event()
    challenge = secrets.token_hex(24)
    @b.on('datachannel')
    def received(dc):
        dc.on('message', lambda data: dc.send(data))
    dc = a.createDataChannel('echo')
    dc.on('open', lambda: dc.send(challenge))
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
        await asyncio.wait_for(done.wait(), 15)
        pair = a.sctp.transport.transport._connection._nominated[1]
        assert pair.local_candidate.type == 'relay'
        print("PASS TLS/TCP 443: relay nominated, DTLS/SCTP nonce echo verified",flush=True)
    finally:
        await asyncio.gather(a.close(),b.close())

asyncio.run(trial(os.environ['ONLINE']=='1'))
