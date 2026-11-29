"""Run a scenario on the fake network (no Mininet, no root).

Same arguments and output as runner.py; real timing (a 30 s scenario takes
30 s), but ping/iperf3 are simulated. Used by the backend when
NETREPLAY_RUNNER=fake, so the frontend can be developed without Mininet.
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]

from fake_network import FakeNetwork  # noqa: E402
from runner import EXIT_CODES, Runner  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topology", required=True)
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--workdir", required=True)
    a = ap.parse_args()
    FakeNetwork.workdir = a.workdir
    Path(a.workdir).mkdir(parents=True, exist_ok=True)
    results, meta = Runner(json.loads(Path(a.topology).read_text()),
                           json.loads(Path(a.scenario).read_text()),
                           a.workdir, network_cls=FakeNetwork).run()
    print(json.dumps({k: meta[k] for k in ("status", "error", "ping_rows", "interval_rows")}))
    return EXIT_CODES[results["status"]]


if __name__ == "__main__":
    sys.exit(main())
