#!/usr/bin/env bash
# Replace every "change-me..." secret in .env with a strong random value.
# Usage: ./scripts/generate-secrets.sh [path/to/.env]   (default: ./.env)
set -euo pipefail
ENV_FILE="${1:-.env}"
[ -f "$ENV_FILE" ] || { echo "$ENV_FILE not found (cp .env.example .env first)"; exit 1; }

rand() { python3 -c "import secrets; print(secrets.token_urlsafe($1))"; }
fernet() { python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"; }

set_var() {
  local key="$1" value="$2"
  if grep -qE "^${key}=change-me" "$ENV_FILE"; then
    python3 - "$ENV_FILE" "$key" "$value" <<'PY'
import sys, re
path, key, value = sys.argv[1:]
text = open(path).read()
text = re.sub(rf"^{key}=change-me.*$", f"{key}={value}", text, flags=re.M)
open(path, "w").write(text)
PY
    echo "  generated $key"
  fi
}

echo "Filling secrets in $ENV_FILE"
set_var POSTGRES_PASSWORD "$(rand 24)"
set_var SECRET_KEY "$(rand 48)"
set_var FIELD_ENCRYPTION_KEY "$(fernet)"
set_var SERVICE_API_KEYS "$(rand 32)"
set_var CENTRIFUGO_API_KEY "$(rand 32)"
set_var CENTRIFUGO_TOKEN_HMAC_SECRET "$(rand 48)"
set_var ARI_PASSWORD "$(rand 24)"
echo "Done. Review FIRST_ADMIN_PASSWORD before production."
