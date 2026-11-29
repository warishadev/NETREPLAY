"""A stand-in for builder.Network used by tests (no Mininet, no root).

`ping` and `iperf3` are real background Python processes that print output in
the same format as the real tools. They read a small state file so a cut link
makes probes fail until both backup routes are installed.
"""

import json
import subprocess
import sys
from pathlib import Path

FAKE_PING = r'''
import json, sys, time
state, n, interval = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
start = time.time()
print("PING 10.0.2.2 (10.0.2.2) 56(84) bytes of data.", flush=True)
received = 0
for seq in range(1, n + 1):
    target = start + (seq - 1) * interval
    time.sleep(max(0, target - time.time()))
    s = json.load(open(state))
    if s["up"]:
        rtt = 10.4 if s["primary"] else 40.6
        print(f"[{time.time() + rtt / 1000:.6f}] 64 bytes from 10.0.2.2: icmp_seq={seq} ttl={62 if s['primary'] else 61} time={rtt} ms", flush=True)
        received += 1
    else:
        print(f"[{time.time():.6f}] From 10.0.1.254 icmp_seq={seq} Destination Net Unreachable", flush=True)
print(f"\n--- 10.0.2.2 ping statistics ---\n{n} packets transmitted, {received} received, {100*(n-received)/n:.0f}% packet loss, time 1000ms", flush=True)
'''

FAKE_IPERF = r'''
import json, sys, time
state, secs = sys.argv[1], int(sys.argv[2])
print("Connecting to host 10.0.2.4, port 5201", flush=True)
print("[ ID] Interval           Transfer     Bitrate         Retr  Cwnd", flush=True)
start = time.time()
for k in range(1, secs + 1):
    time.sleep(max(0, start + k - 0.5 - time.time()))
    rate = 9.5 if json.load(open(state))["up"] else 0.0  # state mid-interval
    time.sleep(max(0, start + k - time.time()))
    print(f"[  5] {k-1:6.2f}-{k:<6.2f} sec  {rate/8:.2f} MBytes  {rate:.2f} Mbits/sec    0   85.5 KBytes", flush=True)
print("- - - - - - - - - - - - - - - - - - - - - - - - -", flush=True)
print(f"[  5]   0.00-{secs:.2f}  sec  5.00 MBytes  9.00 Mbits/sec    0             sender", flush=True)
'''


class _Node:
    def __init__(self, net, name):
        self.net, self.name = net, name

    def cmd(self, c):
        return ""

    def popen(self, args, stdout=None, stderr=None, stdin=None):
        if args[0] == "timeout":
            assert args[1:3] == ["-s", "KILL"], args
            args = args[4:]
        if args[0] == "ping":
            assert "-w" not in args, "ping must not use -w (exits on first error)"
            n = int(args[args.index("-c") + 1])
            script = [FAKE_PING, str(self.net.state), str(n), args[args.index("-i") + 1]]
        else:
            script = [FAKE_IPERF, str(self.net.state), args[args.index("-t") + 1]]
        return subprocess.Popen([sys.executable, "-c", *script], stdin=stdin, stdout=stdout, stderr=stderr)


class FakeNetwork:
    workdir = None  # set by the test

    def __init__(self, topo):
        self.topo = topo
        self.state = Path(self.workdir) / "fake_state.json"
        self._write(up=True, primary=True)
        self.backups = set()

    def _write(self, **s):
        self.state.write_text(json.dumps(s))

    def start(self):
        return self

    def stop(self):
        pass

    def node(self, name):
        return _Node(self, name)

    def host_ip(self, name):
        n = next(x for x in self.topo["nodes"] if x["id"] == name)
        return n["interfaces"][0]["ip"].split("/")[0]

    def set_link(self, link_id, up):
        self._write(up=up, primary=up)

    def set_route(self, router, destination, next_hop):
        self.backups.add(router)
        if self.backups >= {"r1", "r2"}:
            self._write(up=True, primary=False)
        return ""
