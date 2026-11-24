"""Confirm a BenchBase model name is a published LLManifold route.

Speed uses the same route as every other caller. There is no separate allow list.
"""

from __future__ import annotations

from typing import Any

import httpx

from benchbase.config import inference_server_origin, load_settings

PROCEDURE_DOC = "doc/vnext/SPEED_DECODE_ROUTE_PROCEDURE.md"


def _parse_routes_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if isinstance(payload, dict):
        routes = payload.get("routes")
        if isinstance(routes, list):
            return [r for r in routes if isinstance(r, dict)]
        if isinstance(routes, dict):
            return list(routes.values())
    return []


def assess_route_card(route: dict[str, Any] | None, model_name: str) -> dict[str, Any]:
    """Return {ok, model, allow, clients, reason, fix_hint}."""
    base = {"model": model_name, "allow": [], "clients": []}
    if route is None:
        return {
            **base,
            "ok": False,
            "reason": "route_not_listed",
            "fix_hint": f'No LLManifold route named "{model_name}".',
        }
    base["allow"] = sorted(str(x) for x in route.get("allow") or [])
    base["clients"] = [str(x) for x in route.get("clients") or []]
    return {**base, "ok": True, "reason": None, "fix_hint": None}


async def fetch_manifold_route(
    route_name: str,
    *,
    timeout: float = 15,
    origin: str | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    settings = load_settings()
    root = origin or inference_server_origin(settings.litellm_base_url)
    url = f"{root}/api/routes"
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(url)
    except httpx.HTTPError as exc:
        return None, f"could not reach LLManifold at {url}: {exc}"
    if resp.status_code != 200:
        return None, f"GET {url} returned HTTP {resp.status_code}"
    try:
        data = resp.json()
    except ValueError:
        return None, f"GET {url} did not return JSON"
    for route in _parse_routes_list(data):
        if route.get("name") == route_name:
            return route, None
    return None, None


async def verify_benchbase_speed_route(
    model_name: str,
    *,
    timeout: float = 15,
    origin: str | None = None,
) -> dict[str, Any]:
    """Check LLManifold route card for a BenchBase Speed run."""
    route, fetch_error = await fetch_manifold_route(model_name, timeout=timeout, origin=origin)
    if fetch_error:
        return {
            "model": model_name,
            "ok": False,
            "reason": "manifold_unreachable",
            "fix_hint": fetch_error,
            "allow": [],
            "clients": [],
            "procedure": PROCEDURE_DOC,
        }
    out = assess_route_card(route, model_name)
    out["procedure"] = PROCEDURE_DOC
    return out


async def verify_active_model_routes(
    model_names: list[str],
    *,
    timeout: float = 15,
) -> dict[str, Any]:
    """Batch verify; returns {results: [...], failing: n}."""
    results = []
    for name in model_names:
        results.append(await verify_benchbase_speed_route(name, timeout=timeout))
    failing = sum(1 for r in results if not r.get("ok"))
    return {"results": results, "failing": failing, "procedure": PROCEDURE_DOC}