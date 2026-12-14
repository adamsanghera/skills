#!/bin/sh
# Record a fresh transcript fixture with the installed Claude Code: a lead
# session that hands a fixed list of tool calls to one sub-agent, in a
# scratch repo of invented files. Writes transcripts/<claude version>/.
# Re-run after a Claude Code upgrade; tests/test_transcripts.py checks
# every recorded version. When the brief in record-prompt.md changes, delete the
# older versions' recorded/ folders: they follow the old brief. Keep real/.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=$(mktemp -d /tmp/receipts-fixture.XXXXXX)
cd "$repo"
git init -q
mkdir orders-worker
printf 'replicas: 4\nmaxReplicas: 40\nmaxSurge: 50%%\n' > orders-worker/values.yaml
printf 'def handle(session):\n    session.commit()\n' > orders-worker/worker.py
git add -A
git -c user.email=dev@example.com -c user.name=dev commit -q -m "raise maxSurge to 50%"
# The tools live inside the scratch repo, so their paths scrub to /repo/bin.
mkdir bin
cp "$here/../evidence" "$here/../fetch-source.py" bin/

prompt=$(python3 -I -c 'import sys; print(open(sys.argv[1]).read().replace("{REPO}", sys.argv[2]))' \
  "$here/record-prompt.md" "$repo")
claude -p < /dev/null --model haiku --permission-mode bypassPermissions --output-format json \
  "$prompt" > session.json
session=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["session_id"])' session.json)
version=$(claude --version | cut -d' ' -f1)
lead=$(ls "$HOME"/.claude/projects/*/"$session".jsonl)
agent=$(ls "${lead%.jsonl}"/subagents/agent-*.jsonl)

out="$here/transcripts/$version/recorded"
rm -rf "$out"
"$here/scrub-transcript.py" "$lead" "$out/lead.jsonl" --keep-tools --root "$repo"
"$here/scrub-transcript.py" "$agent" "$out/subagents/$(basename "$agent")" --keep-tools --root "$repo"
echo "recorded $out"

# The scrubber keeps tool results verbatim, so a new Claude Code version
# can put harness text where it survives. Refuse to keep a leaky recording.
if ! (cd "$here/.." && python3 -I -m unittest discover -s tests -t . -k FixturesArePublishable) >/dev/null 2>&1; then
  echo "record.sh: $out holds text the scrubber should have removed; see tests/test_transcripts.py FixturesArePublishable" >&2
  exit 1
fi
