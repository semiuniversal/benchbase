"""OpenCode integration — live when BENCHBASE_OPENCODE_LIVE=1, else mock (WP7)."""

from __future__ import annotations

import os
from pathlib import Path

from benchbase.creative.opencode_versions import MINIMUM_TESTED_VERSION, recommended_version_for_display

# Deprecated name; minimum tested floor, not a hard product pin.
PINNED_OPENCODE_VERSION = MINIMUM_TESTED_VERSION


async def run_attempt(*, workspace: str, prompt: str, endpoint_url: str) -> dict:
    """Run creative attempt in workspace; never executes on API host."""
    root = Path(workspace)
    if os.environ.get("BENCHBASE_OPENCODE_LIVE", "").lower() not in ("1", "true", "yes"):
        from benchbase.creative.mock_harness import materialize_static_app

        out = materialize_static_app(root, prompt)
        return {
            "harness": "mock",
            "opencode_version": recommended_version_for_display(),
            "endpoint_url": endpoint_url,
            **out,
        }
    from benchbase.creative.workspace import host_visible_workspace_path
    from benchbase.creative.opencode_http import assisted_kickoff

    host_dir = host_visible_workspace_path(root)
    kick = assisted_kickoff(host_dir, model_id=os.environ.get("BENCHBASE_OPENCODE_MODEL", "default"))
    return {
        "harness": "opencode",
        "opencode_version": recommended_version_for_display(),
        "endpoint_url": endpoint_url,
        **kick,
    }