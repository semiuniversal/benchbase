# Mastiff handoff: Qwen4 35B-A3B — MC format / “careless” bench scores

**From:** Revenant (BenchBase lab, 2026-12-13)  
**For:** Mastiff Cursor session (GPU seat + local template authority)  
**Status:** Investigation complete — implementation requested on Mastiff + coordinated Manifold tweak  
**Do not treat as:** evidence the quant is “8% reasoning”; treat as **instruction-format + scorer** mismatch.

---

## Executive summary

Two LLManifold routes point at **the same Mastiff upstream** for Qwen4 35B-A3B (GSQ RCO IQ3XXS):

| Route | Manifold name |
|--------|----------------|
| Thinking (default template) | `qwen4-35b-a3b-gsq-rco-iq3xxs-mastiff` |
| Nothink | `qwen4-35b-a3b-gsq-rco-iq3xxs-mastiff-nothink` |

**Speed:** ~430–440 tok/s decode (standard tier) — seat is fast.  
**Problem:** On **multiple-choice** Bench suites (tinyARC / tinyMMLU), **nothink** mostly ignores “Answer with A, B, C, or D only” and replies with `**A**` plus paragraphs. Bench’s letter extractor marks **84/100** reasoning items **unparseable** → headline **8%** (run `#4543`). **Thinking** on the same weights scores **62%** with **35/100** unparseable (run `#4523`). Math/structured/long-context are fine (nothink math **99%**, structured **100%**).

**Root cause:** Model **misbehaves on output contract** for MC prompts, not necessarily lack of knowledge. Nothink route policy (`reasoning_effort: off` + open sampling defaults) correlates with **more** chatty markdown answers.

---

## Evidence (Revenant BenchBase DB)

| Model | Standard reasoning run | Score | Correct | Wrong letter | Unparseable |
|--------|------------------------|-------|---------|--------------|-------------|
| `…-mastiff` | #4523 | 62% | 62 | 2 | 35 |
| `…-mastiff-nothink` | #4543 | 8% | 8 | 7 | 84 |

Typical nothink failure (correct letter on line 1, scorer says unparseable):

```text
**A**

Air is a poor conductor of heat, ...
```

Re-scoring with “trust first-line `**A**` / `**B) …**`” as a **what-if** on #4543 → ~**87%** parsed correct (Revenant analysis only — not official fleet numbers).

Knowledge (same pattern): thinking **53%** (36 unp) vs nothink **26%** (67 unp) — runs #4522 / #4542.

**Manifold today (Revenant LLManifold):**

- `qwen4-35b-a3b-gsq-rco-iq3xxs-mastiff`: `fixed: {}`, `defaults: {}`
- `qwen4-35b-a3b-gsq-rco-iq3xxs-mastiff-nothink`: `fixed.chat_template_kwargs.reasoning_effort: "off"`, `defaults`: temperature **0.7**, top_p 0.8, top_k 20, …

Bench MC runners call chat at **temperature 0** per request, but **chat template + habit** still dominate format.

---

## Goal

Improve **instruction-following on letter-only MC** for the nothink seat (and optionally align thinking) **without** sacrificing speed for normal chat — or accept a **bench-specific** policy on the nothink route.

---

## Implementation plan (Mastiff-local authority)

### A. Chat template / engine (Mastiff — primary)

You own the deployed Qwen4 chat template and inference server on Mastiff. Inspect and adjust:

1. **Find the running seat** serving `qwen4-35b-a3b-gsq-rco-iq3xxs-mastiff` (same process for both Manifold aliases unless you split seats).
2. **Read the chat template** (Jinja / `chat_template.jinja` / vLLM `--chat-template` / llama.cpp template).
3. **Add or strengthen MC behavior**, e.g. system or template instructions:
   - “For multiple-choice questions that ask for A, B, C, or D only: output **exactly one** character: `A`, `B`, `C`, or `D`. No markdown, no explanation, no punctuation.”
4. **Optional engine knobs** (if supported):
   - Lower default entropy for eval-like prompts (see Manifold section).
   - Very low `max_tokens` when the user message contains “Answer with A, B, C, or D only” (template- or server-side if available).

**Success criterion:** Raw completion to a tinyARC-style prompt is literally `B` or `D`, not `**B)**\n\n…`.

### B. Manifold route policy (coordinate with Revenant — or Mastiff MCP to Revenant LLManifold)

Do **not** duplicate routes without justification. Adjust **existing** nothink card:

| Change | Rationale |
|--------|-----------|
| `defaults.temperature: 0` (or `0.1`) | Match Bench MC; reduce rambling |
| Tighter `top_p` / `top_k` optional | Less mid-answer letter changes |
| `fixed` system message or template kwargs **only if verified** on this seat | Enforce single-letter MC |

**Do not** put `min_tokens` / `ignore_eos` on the route (BenchBase Speed uses request-scoped bench params only).

Thinking route (`…-mastiff`): consider whether to leave empty `fixed` or add the **same** MC system policy for consistency — thinking already scores better but still has 35 unparseable markdown leads.

### C. Verification (Mastiff can run before fleet re-bench)

1. **Smoke chat** via Manifold (Tailscale `http://100.88.17.92:20004` or LAN per fleet README):

```bash
# Replace key; model id = route name
curl -s "http://<llmanifold>/v1/chat/completions" \
  -H "Authorization: Bearer <key>" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "qwen4-35b-a3b-gsq-rco-iq3xxs-mastiff-nothink",
    "temperature": 0,
    "max_tokens": 16,
    "messages": [{
      "role": "user",
      "content": "Which is a nonrenewable resource?\nA) coal\nB) trees\nC) water\nD) wind\nAnswer with A, B, C, or D only."
    }]
  }' | jq -r '.choices[0].message.content'
```

**Pass:** output is one of `A` `B` `C` `D` (trimmed).  
**Fail:** `**A**`, explanation, multiple lines.

2. Repeat for `qwen4-35b-a3b-gsq-rco-iq3xxs-mastiff` (thinking route).

3. **Optional:** 5-item reasoning smoke on Revenant BenchBase after deploy — operator triggers from UI or asks Revenant to run tier smoke.

### D. Re-benchmark (Revenant operator)

After Mastiff + Manifold changes are live:

- Revenant: standard-tier **reasoning** + **knowledge** only for both routes (or full standard tier).
- Compare unparseable counts on runs; expect nothink unparseable **84 → well below ~40** if template/policy worked.

---

## Out of scope on Mastiff (already handled on Revenant)

- BenchBase **deployment fingerprint drift** false positives on tier batches (Compare “PARTIAL” / empty speed) — fixed on Revenant 2026-12-13; not a Mastiff inference bug.
- Changing Bench letter parser — Revenant product decision; Mastiff should still fix template first.

---

## Suggested Cursor prompt (paste on Mastiff)

```text
Implement MC output discipline for Qwen4 35B-A3B on Mastiff (upstream for
qwen4-35b-a3b-gsq-rco-iq3xxs-mastiff and -nothink via LLManifold on Revenant).

Read: doc/vnext/MASTIFF_HANDOFF_QWEN4_35B_MC_FORMAT.md in benchbase repo (or the
handoff block provided in chat).

Tasks:
1. Locate the inference process and chat template for this model on Mastiff.
2. Ensure responses to "Answer with A, B, C, or D only" are a single letter.
3. Coordinate Manifold nothink defaults (temperature 0) if template alone is insufficient.
4. Run the curl smoke test in the handoff for both routes; paste before/after outputs.
5. Report what changed (template path, compose service, Manifold publish diff).
```

---

## References

- Manifold routes: upstream `mastiff`, context 131072, port via Revenant `…:20004`
- Bench runners: `src/benchbase/runners/knowledge.py` → `extract_mc_letter` in `quality_common.py`
- Corpus prompts: `corpus/suites/reasoning/v2/items.json`