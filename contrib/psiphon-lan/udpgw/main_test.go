package main

import (
	"bytes"
	"encoding/binary"
	"net/netip"
	"testing"
)

func TestFrame(t *testing.T) {
	for _, tc := range []struct {
		to         string
		flag, atyp byte
	}{
		{"192.0.2.9:3478", 2, 1}, {"[2001:db8::42]:443", 10, 4},
	} {
		d := netip.MustParseAddrPort(tc.to)
		data := []byte("test datagram")
		packet := frame(0x1209, true, d, data)
		if binary.LittleEndian.Uint16(packet) != uint16(len(packet)-2) || packet[2] != tc.flag || packet[3] != 9 || packet[4] != 0x12 {
			t.Fatal("incorrect UDPGW header")
		}
		if frame(0x1209, false, d, data)[2]&2 != 0 {
			t.Fatal("rebind on existing flow")
		}
		packet[2] = 0
		out := response(packet[2:], d)
		if len(out) < 4 || out[3] != tc.atyp {
			t.Fatal("wrong SOCKS reply type")
		}
		r := bytes.NewReader(out[4:])
		got, err := address(r, out[3])
		if err != nil || got != d || r.Len() != len(data) || !bytes.HasSuffix(out, data) {
			t.Fatal("reply mismatch")
		}
		for i := 2; i < len(packet)-len(data); i++ {
			if response(packet[2:i], d) != nil {
				t.Fatal("accepted truncated address")
			}
		}
		if response(packet[2:], netip.AddrPortFrom(d.Addr(), 80)) != nil {
			t.Fatal("accepted wrong port")
		}
		packet[5] ^= 1
		if response(packet[2:], d) != nil {
			t.Fatal("accepted wrong IP")
		}
	}
}

func TestRejectNames(t *testing.T) {
	if _, err := address(bytes.NewReader([]byte{3, 'a', 'b', 'c', 0, 80}), 3); err == nil {
		t.Fatal("must not use host DNS")
	}
}
