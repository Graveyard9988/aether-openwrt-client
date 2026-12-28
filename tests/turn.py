import asyncio, os, secrets, ssl
from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection
from aioice import Connection
from aioice.ice import TransportPolicy

# aiortc lacks an iceTransportPolicy setting. Exclude host sockets from
# the TURN client's checklist as well as filtering its advertised candidates.
original = Connection.get_component_candidates
async def gather(self, component, addresses, timeout=5):
    if not self.turn_server:
        return await original(self, component, ["10.77.0.2"], timeout)
    assert self.turn_ssl and self.turn_transport == "tcp"
    self._transport_policy = TransportPolicy.RELAY
    return await original(self, component, [], timeout)
Connection.get_component_candidates = gather
import logging
logging.basicConfig(level=logging.INFO)
for name in ['aiortc.rtcdtlstransport','aiortc.rtcsctptransport','aiortc.rtcdatachannel']:
    logging.getLogger(name).setLevel(logging.DEBUG)

import aioice.turn
from aioice.ice import StunProtocol
orig = StunProtocol.datagram_received
def rx(self, data, addr):
    if data and 19 < data[0] < 64:
        print("dtls rx",self.local_candidate.type,len(data),flush=True)
    return orig(self,data,addr)
StunProtocol.datagram_received = rx
async def trial(online):
    relay = RTCIceServer("turns:10.77.0.1:443?transport=tcp","lab",os.environ['LAB_PASS'])
    a = RTCPeerConnection(RTCConfiguration([relay]))
    b = RTCPeerConnection(RTCConfiguration([]))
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
        answer = await b.createAnswer()
        answer.sdp = answer.sdp.replace("a=setup:active","a=setup:passive")
        await b.setLocalDescription(answer)
        await a.setRemoteDescription(b.localDescription)
        await asyncio.wait_for(opened.wait(), 20)
        print("Channel open",flush=True)
        dc.send(challenge)
        await asyncio.wait_for(done.wait(), 10)
        pair = a.sctp.transport.transport._connection._nominated[1]
        assert pair.local_candidate.type == 'relay'
        print("PASS TLS/TCP 443: relay nominated, DTLS/SCTP nonce echo verified",flush=True)
    finally:
        await asyncio.gather(a.close(),b.close())

asyncio.run(trial(os.environ['ONLINE']=='1'))
