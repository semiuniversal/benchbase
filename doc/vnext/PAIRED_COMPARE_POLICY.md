# Paired compare (McNemar) policy

**Axes:** Six **RADAR** quality axes only (`knowledge` … `instruction`). **Gate** axes (`structured`, `long_context`) are excluded from paired matrix API.

**Items:** Only `ResultItem` rows with non-null `passed` enter the pair maps. Shared `item_id` on the **current suite version** is required.

**Suite content:** Responses include `suite_content_hash` from `benchmark_suites.content_hash` for the axis. Mismatched corpus hashes between models are an operator concern; API does not merge across suite versions.

**Verdicts:**

| Verdict | Meaning |
|---------|---------|
| `A > B (p<0.05)` | More discordant pairs favor A |
| `B > A (p<0.05)` | More discordant pairs favor B |
| `no detectable difference` | **Not equivalence** — discordants below α after continuity correction |
| `insufficient data` | Fewer than 5 shared scored items or missing runs |

**Limitations:** One axis per call; no multiple-comparison correction across six axes. Exploratory only; Borda fleet rank unchanged.