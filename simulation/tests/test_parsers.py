import pytest

from parsers import iperf_error, parse_iperf, parse_ping

T0 = 1732872000.0

PING = """PING 10.0.2.2 (10.0.2.2) 56(84) bytes of data.
[1732872000.210400] 64 bytes from 10.0.2.2: icmp_seq=1 ttl=62 time=10.4 ms
[1732872000.410500] 64 bytes from 10.0.2.2: icmp_seq=2 ttl=62 time=10.5 ms
[1732872000.800000] no answer yet for icmp_seq=3
[1732872000.800100] From 10.0.1.254 icmp_seq=4 Destination Net Unreachable
[1732872001.040600] 64 bytes from 10.0.2.2: icmp_seq=5 ttl=61 time=40.6 ms
[1732872001.040700] 64 bytes from 10.0.2.2: icmp_seq=5 ttl=61 time=40.7 ms (DUP!)

--- 10.0.2.2 ping statistics ---
6 packets transmitted, 3 received, +1 errors, 50% packet loss, time 1001ms
"""

IPERF = """Connecting to host 10.0.2.4, port 5201
[  5] local 10.0.1.3 port 48210 connected to 10.0.2.4 port 5201
[ ID] Interval           Transfer     Bitrate         Retr  Cwnd
[  5]   0.00-1.00   sec  1.14 MBytes  9.55 Mbits/sec    0   85.5 KBytes
[  5]   1.00-2.00   sec  0.00 Bytes  0.00 Mbits/sec    4   1.41 KBytes
[  5]   2.00-3.00   sec   390 KBytes  3120 Kbits/sec    2   42.4 KBytes
- - - - - - - - - - - - - - - - - - - - - - - - -
[ ID] Interval           Transfer     Bitrate         Retr
[  5]   0.00-3.00   sec  1.52 MBytes  4.25 Mbits/sec    6             sender
[  5]   0.00-3.05   sec  1.48 MBytes  4.07 Mbits/sec                  receiver
"""


def test_ping_received_and_lost():
    rows = parse_ping(PING, T0, 0.2)
    assert [r["seq"] for r in rows] == [1, 2, 3, 4, 5, 6]
    assert rows[0]["t"] == pytest.approx(0.2, abs=0.001)  # reply time minus RTT
    assert rows[0]["rtt_ms"] == 10.4 and rows[0]["ttl"] == 62
    assert rows[2]["rtt_ms"] is None and rows[3]["rtt_ms"] is None  # lost
    assert rows[4]["ttl"] == 61                                       # DUP ignored
    assert rows[5]["rtt_ms"] is None                                  # sent, never answered
    ts = [r["t"] for r in rows]
    assert ts == sorted(ts)
    # lost probes are interpolated between seq 2 (0.4 s) and seq 5 (1.0 s)
    assert rows[2]["t"] == pytest.approx(0.6, abs=0.01)
    assert rows[3]["t"] == pytest.approx(0.8, abs=0.01)


def test_ping_nothing_received():
    text = "[1732872000.2] no answer yet for icmp_seq=1\n2 packets transmitted, 0 received, 100% packet loss\n"
    rows = parse_ping(text, T0, 0.2)
    assert [r["rtt_ms"] for r in rows] == [None, None]


def test_ping_empty():
    assert parse_ping("", T0) == []


def test_iperf_intervals_units_and_offset():
    rows = parse_iperf(IPERF, start_offset_s=0.05)
    assert [r["t"] for r in rows] == [1.05, 2.05, 3.05]
    assert [r["mbps"] for r in rows] == [9.55, 0.0, 3.12]  # Kbits converted
    assert [r["retransmits"] for r in rows] == [0, 4, 2]


def test_iperf_error_detected():
    assert iperf_error(IPERF) is None
    assert iperf_error(IPERF + "iperf3: error - control socket has closed unexpectedly\n").startswith("iperf3: error")


def test_queue_size_is_about_20ms():
    import importlib, sys, types
    # builder imports Mininet; stub it so the pure helper can be tested.
    for name in ("mininet", "mininet.link", "mininet.log", "mininet.net", "mininet.node"):
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules["mininet.link"].TCLink = object
    sys.modules["mininet.log"].info = sys.modules["mininet.log"].setLogLevel = lambda *a: None
    sys.modules["mininet.net"].Mininet = object
    sys.modules["mininet.node"].Node = sys.modules["mininet.node"].OVSBridge = object
    builder = importlib.import_module("builder")
    assert builder.queue_packets(10) == 17      # 10 Mbps * 20 ms / 1500 B
    assert builder.queue_packets(100) == 167
    assert builder.queue_packets(1) == 10       # floor
