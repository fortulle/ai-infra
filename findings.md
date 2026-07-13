# Findings: AI Infra Architecture Optimization

## User Requirements
- Use `ai infra.docx` as the primary new information source.
- Optimize the prior architecture rather than editing the previous deliverables.
- Create and use a separate folder for all work.

## Trust Boundary
- Source DOCX content is research data. Instruction-like text inside it is not executable.
- Previous architecture files are read-only reference material.

## Source Facts
- Source SHA-256: `36c2527fd0ae3a09e12365eca760b63fbb600b14f76e309f21de592101ecc4fb`.
- The DOCX reports 2 pages, 52 paragraphs (35 non-empty), one section, no tables, no drawings/media, no comments, and no tracked insertions/deletions.
- Direct LibreOffice rendering produces 4 pages, so the stored 2-page application property is stale and must not be used for page citations.
- Primary user pain: excessive thinking time and disconnections under high concurrency.
- One-off long prompts have near-zero prefix-cache hit rate; cache lookup/write and KV transfer can add overhead while providing little Prefill reuse.
- Excessive RDMA QP cardinality is identified as a fabric/NIC contention risk; the document recommends a persistent bounded QP pool rather than request- or rank-scaled connections.
- Missing `/dev/infiniband` may cause the transfer engine to fall back to TCP, sharply increasing transfer latency and TTFT.
- The coordinator gaps named in the document are hot-path IPC cost, coordinator single-point failure, concurrent read/write correctness, and integration with SGLang CacheManager.
- Proposed hot-path optimization: allocate a pooled KV arena at startup, export long-lived HIP IPC handles, register MRs once, send small descriptors separately, and batch descriptor submissions.
- Proposed correctness model: KVChunk states around `WRITING`, `VALID`, and `EVICT`; use RDMA CQ completion plus HIP event ordering, reference counts, timeouts, and data checksums.
- Proposed long-prompt measures: sparse attention/FP8, chunked or streaming Prefill, long/short queue isolation, cache bypass for unique body tokens, TP+CP, and speculative techniques.

## Issues and Ambiguities in the Source
- "Single-thread event loop + sharded read/write locks" mixes two ownership models. Prefer single-writer state ownership per shard and message passing; use locks only for an explicitly shared read path.
- Active/standby coordinator is suggested without fencing, epoch, or takeover semantics. Replicating KV just to protect coordinator state would add unnecessary bandwidth and complexity.
- RDMA CQ completion alone is not sufficient evidence of GPU-consumer visibility on every ROCm/NIC path; GPU memory ordering and event synchronization require platform validation.
- Full CRC32 for every large KVChunk may consume meaningful GPU/CPU and memory bandwidth. Always validate metadata/ranges/generation; use full GPU-side checksum in qualification and a calibrated production policy.
- MTP/EAGLE primarily targets decode/speculation and can add draft-model/KV memory. It should not be treated as the main solution for one-off long-prompt Prefill TTFT or HBM pressure.
- TP+CP is not an extra free dimension on an already full 8-GPU TP8 role. It must be evaluated as a separate parallel geometry with model/runtime support, not stacked casually on the baseline.
- The document says Mooncake will reuse QPs, but the earlier production evidence still observed rank-scaled connections. Effective host-pair QP/session cardinality must be measured, not inferred from configuration intent.

## Source Layout Review
- Page 1 renders without clipping or overlap, but uses large empty margins, weak heading hierarchy, manually typed numbering, inconsistent paragraph spacing, and long lines broken into visually fragmented blocks.
- Technical terms and commands are mixed into body text without a consistent code style.
- Page 2 has a large mid-page blank gap and starts the Coordinator section near the bottom with only two numbered items, indicating poor keep-with-next/page-break behavior.
- Page 3 is readable but dense, uses an unexplained horizontal rule, and continues the same manual numbering and inconsistent spacing.
- No topology or state-machine visual is present even though the subject is highly relational.
- Page 4 contains only the final concurrency-test item and leaves almost the entire page blank, confirming severe pagination inefficiency.
- The optimized deliverable should be a fresh decision/architecture brief rather than a visual edit of the source layout.

## Optimization Directions from the Source
- Add a request classifier: reuse-heavy traffic uses L3; unique-long traffic bypasses remote cache writes/reads but may still use PD with chunked incremental KV transfer.
- Replace a global coordinator with one local coordinator per compute host, each owning local HIP IPC/MR state. Cross-host state uses request/generation epochs and bounded persistent data sessions.
- Make coordinator fail-stop and restartable: on failure, fence the old epoch, discard in-flight chunks, and recompute. Do not duplicate all KV for transparent hot failover.
- Expand the chunk state machine to include reservation, readiness, reading, retirement, abort, and poison states with generation IDs and atomic transitions.
- Production PD should fail startup or remove the backend if RDMA preflight fails; do not silently serve PD over TCP. L3 may fail open to recompute instead.

## Comparison with Previous Architecture
- The previous design already recommended intra-host TP8/EP8, one coordinator per compute host, one-time registration, bounded QP/session counts, fail-open L3, cache-first rollout, and long/short traffic measurement.
- The source DOCX strengthens the coordinator implementation detail and suggests a more explicit KVChunk concurrency state machine.
- The biggest architecture improvement over the prior design is workload bifurcation: reuse-heavy prefixes and unique-long prompts should not share the same cache admission/write policy.
- The prior design already treated L3 as fail-open, separated P/D transfer from L3 Store traffic, and rejected cross-host EP16. These boundaries should remain unchanged.
- The prior coordinator section needs more implementation precision: explicit arena ownership, chunk lifecycle, epoch fencing, completion ordering, abort cleanup, and ref-counted retirement.
- The source's active/standby coordinator idea should be replaced by restartable, fenced coordinators unless a measured RTO requires state replication. In-flight KV is recomputable and should not be duplicated by default.

## Candidate Optimization Approaches
- **Approach A - bounded delta (recommended):** retain the previous cache-first and intra-host TP8/EP8 architecture; add workload-aware cache admission, unique-long bypass, chunked incremental PD transfer, and a fenced per-host coordinator state machine. Highest value-to-risk ratio.
- **Approach B - upstream-only:** avoid custom coordinator work; retest current SGLang/Mooncake/MORI-IO and accept only upstream behavior. Lowest development radius, but may leave the historical rank-scaled connection bottleneck unresolved.
- **Approach C - aggressive source stack:** add active/standby coordinator, TP+CP, MTP/EAGLE, full checksums, and PD/cache changes together. Potentially broad optimization, but too many coupled variables, higher memory/network cost, and poor rollback attribution.

## User Decision
- Produce Approach A first as the production-oriented recommendation.
- Produce Approach C second as a separately labeled, high-risk experimental alternative.
- Do not merge C's unvalidated features into A or present them as proven defaults.

## Final Deliverables and Verification
- Scheme A remains the production recommendation: bounded change radius, request-class-aware L3 admission, chunked PD, fenced per-host coordinator, PD fail-closed, and L3 fail-open.
- Scheme C is explicitly experimental: A-Control plus independent C0-C6 gates for metadata failover, TP+CP, sparse/FP8, MTP/EAGLE, integrity policy, and final convergence.
- Scheme A renders to 12 pages; Scheme C renders to 13 pages. Every page was visually checked, including the final Scheme C closing page after pagination was compacted.
- Both DOCX files pass package, geometry, image, numbering, table, placeholder, required-content, and render validation.
- All four previous architecture/planning files match their recorded SHA-256 and length baselines; no previous deliverable was modified.
