# OpenCode operator scripts (vendored from Revenant research)

See [doc/vnext/OPENCODE_INTEGRATION_SURFACE.md](../../doc/vnext/OPENCODE_INTEGRATION_SURFACE.md).

- **Do not commit** `service.json` or artifacts with session content.
- `poc_integration.py` defaults to `poc-workspace` under the research tree; override `POC_DIR` when running from BenchBase.
- BenchBase runtime uses `src/benchbase/creative/opencode_http.py` for production kickoff.

```bash
export PATH="$HOME/.opencode/bin:$PATH"
./scripts/opencode/opencode_openapi_probe.sh
python3 scripts/opencode/sync_llmanifold_models.py
python3 scripts/opencode/poc_integration.py
```