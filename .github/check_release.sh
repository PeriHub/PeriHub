#!/usr/bin/env bash
# Checks that a tag may become a release, and prints its part of CHANGELOG.md.
#
#     .github/check_release.sh v1.2.3
set -euo pipefail
cd "$(dirname "$0")/.."
fail() { echo "$1" >&2; exit 1; }

version="${1#v}"
grep -qxF "version = \"$version\"" pyproject.toml || fail "pyproject.toml has another version than $1"
grep -qxF "  \"version\": \"$version\"," package.json || fail "package.json has another version than $1"
grep -qxF "    version=\"$version\"," backend/app/main.py || fail "backend/app/main.py has another version than $1"
notes="$(awk -v title="## [$version]" '/^## \[/ { found = index($0, title) == 1; next } found' CHANGELOG.md)"
[[ "$notes" == *[![:space:]]* ]] || fail "CHANGELOG.md has no entry for $version"
echo "$notes"
