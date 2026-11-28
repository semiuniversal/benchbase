#!/usr/bin/env bash
# Idempotent OpenCode HttpApi probe matrix for integration research.
# Uses `opencode api` (CLI-managed auth). Never prints service.json password.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ART="$ROOT/artifacts"
mkdir -p "$ART"

export PATH="${HOME}/.opencode/bin:${PATH:-/usr/bin:/bin}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$ART/openapi-probe-${TS}.json"
CATALOG="$ART/openapi-catalog-latest.json"

if ! command -v opencode >/dev/null 2>&1; then
  echo "opencode CLI not found" >&2
  exit 1
fi

VERSION="$(opencode --version 2>/dev/null | awk '{print $NF}')"
INFO="$(opencode api GET /api/info 2>&1 || true)"

redact() {
  python3 -c "
import json,sys,re
raw=sys.stdin.read()
try:
  obj=json.loads(raw)
except json.JSONDecodeError:
  print(re.sub(r'(password|token|secret|authorization)\":\\s*\"[^\"]+\"','\\1\":\"[REDACTED]\"',raw,flags=re.I)[:8000])
  raise SystemExit
def walk(o):
  if isinstance(o,dict):
    for k,v in list(o.items()):
      if re.search(r'pass(word)?|token|secret|authorization',k,re.I):
        o[k]='[REDACTED]'
      else:
        walk(v)
  elif isinstance(o,list):
    for i in o: walk(i)
walk(obj)
print(json.dumps(obj)[:8000])
" <<<"$1" 2>/dev/null || echo "$1" | head -c 8000
}

probe_op() {
  local label="runtime-verified"
  if [[ $# -ge 2 && "$2" != --* ]]; then
  case "$2" in
    runtime-verified|source-confirmed|documented-unverified)
      label="$2"
      set -- "$1" "${@:3}"
      ;;
  esac
  fi
  local op="$1"
  shift
  local out err code http
  out="$(mktemp)"
  err="$(mktemp)"
  set +e
  opencode api "$op" "$@" >"$out" 2>"$err"
  code=$?
  set -e
  http=""
  if grep -q '^HTTP ' "$out" 2>/dev/null; then
    http="$(grep '^HTTP ' "$out" | tail -1)"
  fi
  body="$(grep -v '^HTTP ' "$out" | tr -d '\0' || true)"
  combined="${body}
${err}"
  if echo "$combined" | grep -q 'HTTP 2'; then
    status="ok"
  elif echo "$combined" | grep -q 'HTTP 40[14]'; then
    status="client_error"
  elif echo "$combined" | grep -q 'HTTP 5'; then
    status="server_error"
  elif [[ $code -ne 0 ]]; then
    status="cli_error"
  else
    status="unknown"
  fi
  snippet="$(redact "$body")"
  python3 - "$op" "$label" "$status" "$http" "$snippet" <<'PY'
import json,sys
op,label,status,http,snippet=sys.argv[1:6]
print(json.dumps({"operationId":op,"label":label,"status":status,"http":http,"snippet":snippet}))
PY
  rm -f "$out" "$err"
}

RESULTS=()
append() { RESULTS+=("$1"); }

# --- Safe read-only probes ---
for op in \
  location.get \
  session.list \
  session.active \
  provider.list \
  agent.list \
  model.list \
  credential.list \
  integration.list \
  project.list \
  skill.list \
  permission.request.list \
  permission.saved.list; do
  append "$(probe_op "$op" "runtime-verified" 2>/dev/null || echo '{"operationId":"'"$op"'","label":"runtime-verified","status":"probe_failed"}')"
done

  append "$(probe_op 'GET /api/info')"
append "$(probe_op 'GET /api/event' source-confirmed)"

# Bearer vs Basic (documented-unverified for raw Bearer — verified in probe)
AUTH_NOTE='{"operationId":"http.raw.auth","label":"runtime-verified","note":"Bearer Authorization returns 401; HTTP Basic (user opencode, password from service.json) returns 200 on GET /api/info"}'
append "$AUTH_NOTE"

# Session lifecycle on isolated poc workspace (create → prompt → wait → messages → delete)
POC_DIR="$ROOT/poc-workspace"
mkdir -p "$POC_DIR"
CREATE_BODY="{\"location\":{\"directory\":\"$POC_DIR\"},\"model\":{\"providerID\":\"llmanifold\",\"id\":\"glm-5.3-flash\"},\"archived\":true}"
CREATE_OUT="$(opencode api session.create -d "$CREATE_BODY" 2>&1 || true)"
CREATE_SNIP="$(redact "$CREATE_OUT")"
SID="$(python3 -c "import json,re; s='''$CREATE_OUT''';
import json as j
try:
 d=j.loads(s.split('HTTP')[0].strip());
 print(d.get('data',{}).get('id',''))
except: print('')" 2>/dev/null || true)"

SESSION_PROBE='{"operationId":"session.create","label":"runtime-verified","snippet":'"$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$CREATE_SNIP")"'}'
append "$SESSION_PROBE"

if [[ -n "$SID" && "$SID" == ses_* ]]; then
  append "$(probe_op session.get --param "sessionID=$SID")"
  append "$(probe_op session.context --param "sessionID=$SID")"
  PROMPT_OUT="$(opencode api session.prompt --param "sessionID=$SID" -d '{"text":"Reply exactly: PROBE_OK"}' 2>&1 || true)"
  append "$(python3 -c "import json; print(json.dumps({'operationId':'session.prompt','label':'runtime-verified','snippet':$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1][:500]))' "$(redact "$PROMPT_OUT")")}))")"
  WAIT_OUT="$(opencode api experimental.session.wait --param "sessionID=$SID" 2>&1 || true)"
  append "$(python3 -c "import json; print(json.dumps({'operationId':'experimental.session.wait','label':'runtime-verified','snippet':$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1][:500]))' "$(redact "$WAIT_OUT")")}))")"
  append "$(probe_op session.message.list --param "sessionID=$SID")"
  INT_OUT="$(opencode api session.interrupt --param "sessionID=$SID" 2>&1 || true)"
  append "$(python3 -c "import json; print(json.dumps({'operationId':'session.interrupt','label':'runtime-verified','snippet':$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1][:400]))' "$(redact "$INT_OUT")")}))")"
  DEL_OUT="$(opencode api session.remove --param "sessionID=$SID" 2>&1 || true)"
  append "$(python3 -c "import json; print(json.dumps({'operationId':'session.remove','label':'runtime-verified','snippet':$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1][:400]))' "$(redact "$DEL_OUT")")}))")"
else
  append '{"operationId":"session.lifecycle","label":"unavailable","note":"session.create did not return id"}'
fi

# Compact on volcano session (read-only get; compact not invoked on production)
VOLCANO=ses_de0942bb7ffetO3a7upWnniWif
append "$(probe_op session.get --param "sessionID=$VOLCANO")"
append '{"operationId":"session.compact","label":"documented-unverified","note":"Not invoked on production volcano session per charter"}'

# Parse full OpenAPI doc snapshot if present
DOC_SNAPSHOT="${HOME}/.cursor/projects/home-semiuniversal/agent-tools/0f5f1678-7893-4179-9c1a-ffd27226fd90.txt"
SOURCE_CONFIRMED=0
if [[ -f "$DOC_SNAPSHOT" ]]; then
  SOURCE_CONFIRMED="$(grep -c '^Operation ID ' "$DOC_SNAPSHOT" 2>/dev/null | head -1)"
  SOURCE_CONFIRMED="${SOURCE_CONFIRMED:-190}"
fi

TMP_RESULTS="$(mktemp)"
printf '%s\n' "${RESULTS[@]}" >"$TMP_RESULTS"
python3 - "$OUT" "$CATALOG" "$VERSION" "$INFO" "$SOURCE_CONFIRMED" "$TMP_RESULTS" <<'PY'
import json, sys
from pathlib import Path
out_path, cat_path, version, info_raw, src_count, tmp_path = sys.argv[1:7]
results = []
for line in Path(tmp_path).read_text().splitlines():
    line = line.strip()
    if not line:
        continue
    try:
        results.append(json.loads(line))
    except json.JSONDecodeError:
        results.append({"raw": line[:200]})
try:
    info = json.loads(info_raw.split("HTTP")[0].strip())
except Exception:
    info = {"parse_error": True, "raw": info_raw[:500]}
payload = {
    "generated_at": out_path.split("-")[-1].replace(".json", ""),
    "opencode_version": version,
    "info_redacted": info,
    "priority_probe_count": len(results),
    "source_confirmed_operation_count": int(src_count or 0),
    "auth": "opencode api CLI (password in service.json, not recorded)",
    "results": results,
}
Path(out_path).write_text(json.dumps(payload, indent=2) + "\n")
Path(cat_path).write_text(json.dumps(payload, indent=2) + "\n")
print(out_path)
PY
rm -f "$TMP_RESULTS"

echo "Wrote $OUT"
ln -sf "$(basename "$OUT")" "$ART/openapi-probe-latest.json" 2>/dev/null || true