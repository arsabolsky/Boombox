#!/usr/bin/env bash
# Starts the demo fresh and opens it in a new herdr tab: the victim's "hacked screen" on
# the left, the attacker's listener on the right. Run it from a herdr pane.
# Without herdr, use victim-screen.sh and attacker-listen.sh in two terminals instead.
set -e
cd "$(dirname "$0")"

if [ "${HERDR_ENV:-}" != 1 ]; then
  echo "Run this from inside herdr. Without herdr: ./start.sh, then ./victim-screen.sh and"
  echo "./attacker-listen.sh in two terminals (see README.md)."
  exit 1
fi

./start.sh

# The new tab's first pane is the victim; split it to the right for the attacker.
pane_id() { python3 -c 'import sys, json; r = json.load(sys.stdin)["result"]; print((r.get("root_pane") or r["pane"])["pane_id"])'; }
victim=$(herdr tab create --workspace "$HERDR_WORKSPACE_ID" --cwd "$PWD" --label "Boombox demo" --focus | pane_id)
attacker=$(herdr pane split "$victim" --direction right --cwd "$PWD" --no-focus | pane_id)
herdr pane rename "$victim" victim >/dev/null
herdr pane rename "$attacker" attacker >/dev/null

herdr pane run "$victim" ./victim-screen.sh >/dev/null
herdr pane run "$attacker" ./attacker-listen.sh >/dev/null
herdr pane focus --pane "$victim" --direction right >/dev/null 2>&1 || true   # start in the attacker pane

open http://localhost 2>/dev/null || true   # the dashboard (macOS)

# Put the attack (funny-messages.txt) on the clipboard, ready to paste into the attacker pane.
pbcopy < funny-messages.txt

echo
echo "Demo is open in the \"Boombox demo\" tab. The attack is on your clipboard."
echo "In the attacker pane: once it shows root@demo-web-01, paste and press Enter."
echo "Then approve the fix on the dashboard."
