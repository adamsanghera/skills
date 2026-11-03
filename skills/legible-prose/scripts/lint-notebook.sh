#!/usr/bin/env bash
# Lint markdown cells from a Datadog notebook API with lint-prose.py.
# Usage: lint-notebook.sh <notebook-id> [lint-prose.py args...]
# Requires DD_API_KEY and DD_APP_KEY in the environment. Optional DD_SITE
# (default datadoghq.com; use us5.datadoghq.com when your org lives on us5).
set -euo pipefail

NB="${1:?usage: lint-notebook.sh <notebook-id> [lint args]}"; shift || true
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SITE="${DD_SITE:-datadoghq.com}"

: "${DD_API_KEY:?set DD_API_KEY}"
: "${DD_APP_KEY:?set DD_APP_KEY}"

curl -sS "https://api.${SITE}/api/v1/notebooks/${NB}" \
  -H "DD-API-KEY: ${DD_API_KEY}" -H "DD-APPLICATION-KEY: ${DD_APP_KEY}" \
  | jq -r '"# " + .data.attributes.name + "\n\n" + ([.data.attributes.cells[].attributes.definition | select(.type=="markdown") | .text] | join("\n\n"))' \
  | python3 "$HERE/lint-prose.py" "$@"
