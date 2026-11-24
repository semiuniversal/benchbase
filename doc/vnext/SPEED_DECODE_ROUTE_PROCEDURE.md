# Speed uses the same route

Standard Speed (`decode-4k-natural-c1-v1`) measures decode on the route BenchBase already calls. It does not send `min_tokens` or `ignore_eos`, and it does not need an LLManifold allow list.

There is no bench route and no chat twin. Tick BenchBase on the existing route when that model should appear in BenchBase.

Speed (exact) is an optional diagnostic. When it runs, it sends its own request fields. LLManifold forwards those fields and does not keep them for the next caller.
