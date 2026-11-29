#!/bin/sh
# Let the backend start the Mininet runner and `mn -c` without a password.
# Only these two exact commands are allowed. Run once:  sh backend/scripts/install_sudoers.sh
set -e
USER_NAME="$(id -un)"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
RULE="$USER_NAME ALL=(root) NOPASSWD: /usr/bin/python3 $ROOT/simulation/runner.py *, /usr/bin/mn -c"

TMP="$(mktemp)"
echo "$RULE" > "$TMP"
sudo visudo -cf "$TMP"
sudo install -m 0440 -o root -g root "$TMP" /etc/sudoers.d/netreplay
rm -f "$TMP"
echo "Installed /etc/sudoers.d/netreplay:"
echo "  $RULE"
