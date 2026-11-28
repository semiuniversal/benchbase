#!/usr/bin/env python3
"""Merge LLManifold /v1/models into OpenCode llmanifold provider models (proposal only by default)."""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from copy import deepcopy
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFOLD = "http://127.0.0.1:20004/v1/models"
PROD_CONFIG = Path.home() / ".config/opencode/opencode.jsonc"
ISOLATED_CONFIG = ROOT / "config/opencode.isolated.jsonc"
PROPOSAL_OUT = ROOT / "models-sync-proposal.jsonc"

PROTECTED_TOP_KEYS = {"compaction", "agents"}
PROTECTED_MODEL_IDS = {
    "qwen3.6-35b-a3b-ud-iq2-xxs-prism",
    "qwen3.6-35b-a3b-ud-iq2-xxs-prism-nothink",
}


def strip_jsonc(text: str) -> str:
    text = re.sub(r"/\*[\s\S]*?\*/", "", text)
    text = re.sub(r"(^|[^:])//.*?$", r"\1", text, flags=re.M)
    text = re.sub(r",\s*([\]}])", r"\1", text)
    return text


def load_jsonc(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    return json.loads(strip_jsonc(raw))


def fetch_models(url: str) -> list[dict[str, Any]]:
    with urllib.request.urlopen(url, timeout=30) as resp:
        data = json.loads(resp.read().decode())
    return list(data.get("data") or [])


def model_entry_from_manifold(m: dict[str, Any], existing: dict[str, Any] | None) -> dict[str, Any]:
    mid = m["id"]
    if mid in PROTECTED_MODEL_IDS and existing:
        return deepcopy(existing)
    entry: dict[str, Any] = {"name": mid}
    ctx = m.get("context_length")
    if ctx:
        lim = (existing or {}).get("limit", {})
        entry["limit"] = {"context": ctx, **{k: v for k, v in lim.items() if k != "context"}}
    elif existing and "limit" in existing:
        entry["limit"] = deepcopy(existing["limit"])
    vision = bool(m.get("supports_vision"))
    if vision:
        entry["capabilities"] = {"input": ["text", "image"], "output": ["text"]}
    else:
        entry["capabilities"] = {"input": ["text"], "output": ["text"]}
    if existing:
        for k, v in existing.items():
            if k in ("name", "limit", "capabilities"):
                continue
            entry[k] = deepcopy(v)
    return entry


def merge_models(
    base: dict[str, Any],
    manifold: list[dict[str, Any]],
    prune_stale: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    providers = deepcopy(base.get("providers") or {})
    llm = deepcopy(providers.get("llmanifold") or {})
    models = deepcopy(llm.get("models") or {})
    manifold_ids = {m["id"] for m in manifold}
    added, updated, kept = [], [], []

    for m in manifold:
        mid = m["id"]
        prev = models.get(mid)
        new = model_entry_from_manifold(m, prev)
        if prev is None:
            models[mid] = new
            added.append(mid)
        elif new != prev:
            models[mid] = new
            updated.append(mid)
        else:
            kept.append(mid)

    if prune_stale:
        for mid in list(models):
            if mid not in manifold_ids and mid not in PROTECTED_MODEL_IDS:
                del models[mid]

    llm["models"] = models
    providers["llmanifold"] = llm

    fragment = {"providers": {"llmanifold": {"models": models}}}
    merged = deepcopy(base)
    for pk in PROTECTED_TOP_KEYS:
        if pk in base:
            merged[pk] = deepcopy(base[pk])
    merged["providers"] = providers
    return merged, {"added": added, "updated": updated, "kept": kept, "fragment": fragment}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifold-url", default=DEFAULT_MANIFOLD)
    ap.add_argument("--base-config", type=Path, default=PROD_CONFIG)
    ap.add_argument("--apply", action="store_true", help="Write isolated jsonc only")
    ap.add_argument("--prune-stale", action="store_true")
    ap.add_argument("--proposal-out", type=Path, default=PROPOSAL_OUT)
    args = ap.parse_args()

    if not args.base_config.is_file():
        print(f"Base config missing: {args.base_config}", file=sys.stderr)
        return 1

    base = load_jsonc(args.base_config)
    manifold = fetch_models(args.manifold_url)
    merged, meta = merge_models(base, manifold, args.prune_stale)

    proposal = {
        "_comment": "Merge fragment for providers.llmanifold.models only; review before production",
        **meta["fragment"],
        "_sync_meta": {
            "manifold_url": args.manifold_url,
            "manifold_model_count": len(manifold),
            **{k: v for k, v in meta.items() if k != "fragment"},
        },
    }
    args.proposal_out.parent.mkdir(parents=True, exist_ok=True)
    args.proposal_out.write_text(json.dumps(proposal, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote proposal: {args.proposal_out}")
    print(f"  added={meta['added']} updated={meta['updated']} kept={len(meta['kept'])}")

    if args.apply:
        ISOLATED_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        ISOLATED_CONFIG.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote isolated config: {ISOLATED_CONFIG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())