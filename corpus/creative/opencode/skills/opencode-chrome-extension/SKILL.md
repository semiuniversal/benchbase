---
name: opencode-chrome-extension
description: >-
  Validate Creative Lab UIs with OpenCode Browse (Chrome extension + browse MCP)
  on the same Linux machine as OpenCode (default BenchBase integration).
metadata:
  opencode/autoinvoke: false
---

# OpenCode Browse (default)

BenchBase default: **creative_browser_integration = opencode_extension**.

## Assumption

Chrome and the OpenCode daemon run on the **same Linux host** (or you use Chrome on the machine where you open the OpenCode web UI). BenchBase in Docker only **verifies** `GET /api/mcp` → `browse` **connected**.

## Operator setup (once, before first Creative scored run)

1. **Chrome Web Store:** install **OpenCode Browse**  
   https://chromewebstore.google.com/detail/opencode-browse/mfnicocicmmlkpjnaffgihfjhdgjkdjg  
   (BenchBase cannot install this for you.)

2. **OpenCode host:** register MCP (not Creative-specific):

   ```bash
   curl -fsSL https://opencode.ai/browse/install | bash
   systemctl --user restart opencode.service   # if you use user service
   ```

3. **Pair:** `browse pair` and complete the code in the extension Options page, or follow the extension onboarding after install.

4. **Verify:** `browse pair --list` and OpenCode `GET /api/mcp` → `browse` status `connected`.

## If browse is missing

Open a **normal** OpenCode session (before Creative) and ask the agent to set up browse — e.g. run the install script above. OpenCode may prompt you with tasks until the extension and MCP are paired.

## Agent workflow (Creative attempts)

1. Build under `project/` per **interactive-html-lab**.
2. Use **browser_*** / browse MCP against the served app URL.
3. Save `media/preview.png` when useful.

## Dev servers

Bind to `127.0.0.1`. Chrome on the same machine reaches localhost; remote operators use Tailscale to the OpenCode UI, not to bind `0.0.0.0`.