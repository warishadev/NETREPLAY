"""Parsers for raw ping and iperf3 text output (standard library only).

Both return plain lists of dicts with `t` = seconds from run start (t0), so the
runner can put them straight into the results JSON.

ping is run as:   ping -D -O -i 0.2 -W 1 -c <duration/0.2> <dst>
  -D  prefix every line with a wall-clock timestamp [epoch.micro]
  -O  print "no answer yet for icmp_seq=N" for probes without a reply
iperf3 client:    iperf3 -c <server> -t <duration> -i 1 -f m --forceflush
"""

import re

# [1732872000.123456] 64 bytes from 10.0.2.2: icmp_seq=1 ttl=62 time=10.4 ms
_PING_REPLY = re.compile(
    r"^\[(?P<ts>\d+\.\d+)\]\s+\d+ bytes from \S+?:? icmp_seq=(?P<seq>\d+) "
    r"ttl=(?P<ttl>\d+) time=(?P<rtt>[\d.]+) ms(?P<dup> \(DUP!\))?"
)
_PING_SEQ = re.compile(r"icmp_seq=(\d+)")
_PING_SENT = re.compile(r"(\d+) packets transmitted")

# [  5]   0.00-1.00   sec  1.14 MBytes  9.55 Mbits/sec    0   85.5 KBytes
_IPERF_INTERVAL = re.compile(
    r"^\[\s*\d+\]\s+(?P<start>[\d.]+)-(?P<end>[\d.]+)\s+sec\s+[\d.]+\s+\w?Bytes\s+"
    r"(?P<rate>[\d.]+)\s+(?P<unit>[KMG]?)bits/sec(?P<rest>.*)$"
)
_UNIT = {"": 1e-6, "K": 1e-3, "M": 1.0, "G": 1e3}


def parse_ping(text, t0_wall, interval_s=0.2):
    """Return one row per probe: {t, seq, rtt_ms (None if lost), ttl}.

    `t` is the send time of the probe relative to t0 (wall clock). For
    received probes it is the reply timestamp minus the RTT; for lost probes
    it is interpolated from the neighbouring received probes by sequence
    number (ping sends on a fixed schedule).
    """
    replies = {}
    max_seq = 0
    transmitted = None
    for line in text.splitlines():
        m = _PING_REPLY.match(line.strip())
        if m:
            if m.group("dup"):
                continue
            seq = int(m.group("seq"))
            rtt = float(m.group("rtt"))
            send_t = float(m.group("ts")) - rtt / 1000.0 - t0_wall
            replies.setdefault(seq, {"t": send_t, "rtt_ms": rtt, "ttl": int(m.group("ttl"))})
            max_seq = max(max_seq, seq)
            continue
        s = _PING_SEQ.search(line)
        if s:
            max_seq = max(max_seq, int(s.group(1)))
        tx = _PING_SENT.search(line)
        if tx:
            transmitted = int(tx.group(1))

    total = transmitted if transmitted is not None else max_seq
    if total == 0:
        return []

    received = sorted(replies)

    def estimate(seq):
        before = [s for s in received if s < seq]
        after = [s for s in received if s > seq]
        if before and after:
            a, b = before[-1], after[0]
            ta, tb = replies[a]["t"], replies[b]["t"]
            return ta + (tb - ta) * (seq - a) / (b - a)
        if before:
            a = before[-1]
            return replies[a]["t"] + (seq - a) * interval_s
        if after:
            b = after[0]
            return replies[b]["t"] - (b - seq) * interval_s
        return (seq - 1) * interval_s  # nothing received at all

    rows = []
    for seq in range(1, total + 1):
        if seq in replies:
            r = replies[seq]
            rows.append({"t": r["t"], "seq": seq, "rtt_ms": r["rtt_ms"], "ttl": r["ttl"]})
        else:
            rows.append({"t": estimate(seq), "seq": seq, "rtt_ms": None, "ttl": None})
    for r in rows:
        r["t"] = round(max(r["t"], 0.0), 3)
    rows.sort(key=lambda r: (r["t"], r["seq"]))
    return rows


def parse_iperf(text, start_offset_s=0.0):
    """Return one row per 1 s client interval: {t, mbps, retransmits}.

    `t` is the END of the interval relative to t0 (start_offset_s is when the
    iperf3 client was started, relative to t0). Summary lines (sender /
    receiver) are skipped.
    """
    rows = []
    for line in text.splitlines():
        m = _IPERF_INTERVAL.match(line.strip())
        if not m:
            continue
        rest = m.group("rest")
        if "sender" in rest or "receiver" in rest:
            continue
        start, end = float(m.group("start")), float(m.group("end"))
        if end - start > 1.5:  # a summary-like line without a label
            continue
        mbps = float(m.group("rate")) * _UNIT[m.group("unit")]
        retr = rest.split()
        rows.append({
            "t": round(start_offset_s + end, 3),
            "mbps": round(mbps, 3),
            "retransmits": int(retr[0]) if retr and retr[0].isdigit() else None,
        })
    return rows


def iperf_error(text):
    """The iperf3 error message, if the client failed; otherwise None."""
    for line in text.splitlines():
        if line.startswith("iperf3: error"):
            return line.strip()
    return None
