---
name: opencode-chrome-extension
description: >-
  Validate Creative Lab UIs with OpenCode Browse (Chrome extension + browse MCP).
  Default BenchBase browser integration.
metadata:
  opencode/autoinvoke: false
---

# OpenCode Browse (default)

BenchBase default: **creative_browser_integration = opencode_extension**.

## Operator setup (once, before first Creative scored run)

1. **Local testing computer** (Windows, Mac, or Linux with Chrome): install **OpenCode Browse** from the Chrome Web Store:  
   https://chromewebstore.google.com/detail/opencode-browse/mfnicocicmmlkpjnaffgihfjhdgjkdjg  

2. **OpenCode host:** register MCP (not Creative-specific):

   ```bash
   curl -fsSL https://opencode.ai/browse/install | bash
   ```

3. **Pair** (`browse pair` or extension onboarding); restart OpenCode.

4. **Verify:** `GET /api/mcp` → browse status `connected`.

The creative-builder agent is provisioned from BenchBase templates — operators do not configure agent ids in the UI.

## Agent workflow (Creative attempts)

1. Build under `project/` per **interactive-html-lab**.
2. Use browse / `browser_*` tools against the served app URL.
3. Save `media/preview.png` when useful.

## Dev servers

Bind to `127.0.0.1`. Reach the app from your testing computer or via Tailscale to the OpenCode host.