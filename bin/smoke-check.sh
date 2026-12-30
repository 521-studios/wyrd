#!/usr/bin/env bash
# Fail unless a deployed wyrd site serves its manifest and generates a name.
# A deploy whose code needs a newer runtime DB than S3 holds returns 500 on
# every kenning request while terraform and Lambda both report success.
#
# Usage: bin/smoke-check.sh <site-domain>
set -euo pipefail

BASE="https://${1:?site domain required}"

get() {
    curl --fail --silent --show-error --max-time 30 \
        --retry 3 --retry-delay 5 --retry-all-errors "$BASE$1"
}

get /api/manifest | jq -e '.generators | length > 0' >/dev/null
get '/api/kenning?culture=english&seed=1' | jq -er '"generated: " + (.results[0].result | select(length > 0))'
echo "smoke check passed: $BASE"
