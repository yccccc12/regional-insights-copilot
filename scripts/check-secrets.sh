#!/usr/bin/env bash
# Block .env files, key files and likely secrets in a change.
# Usage: scripts/check-secrets.sh <git diff arguments>, e.g. --cached or <old>..<new>
set -euo pipefail

status=0

while IFS= read -r file; do
  case "$(basename "$file")" in
    .env.example) ;;
    .env | .env.* | *.pem | *.key | *.p12 | credentials.json)
      echo "BLOCKED: $file is a secrets file and must not be committed or pushed." >&2
      status=1
      ;;
  esac
done < <(git diff --name-only --diff-filter=AM "$@")

PATTERN='sk-[A-Za-z0-9]{20,}'
PATTERN+='|eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}'
PATTERN+='|AKIA[0-9A-Z]{16}'
PATTERN+='|-----BEGIN [A-Z ]*PRIVATE KEY-----'
PATTERN+='|postgres(ql)?://[^:/[:space:]]+:[^@[:space:]<$]{3,}@'
PATTERN+='|(API_KEY|SECRET|TOKEN|PASSWORD)[A-Z_]*[[:space:]]*=[[:space:]]*["'"'"']?[A-Za-z0-9/+_.-]{16,}'

hits=$(git diff -U0 "$@" | grep -E '^\+' | grep -vE '^\+\+\+' | grep -E "$PATTERN" || true)
if [ -n "$hits" ]; then
  echo "BLOCKED: possible secret in the change:" >&2
  echo "$hits" | cut -c1-80 | sed 's/^/  /' >&2
  status=1
fi

exit "$status"
