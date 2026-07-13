# A/C AI Infra Architecture Deliverables Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce Scheme A first and Scheme C second as independent, visually verified DOCX architecture briefs without modifying any previous-task file.

**Architecture:** Scheme A preserves the prior two-node TP8/EP8 and Mooncake L3 foundation while adding workload-aware cache admission, incremental PD transfer, and a fenced per-host coordinator lifecycle. Scheme C is a feature-gated experimental branch that evaluates coordinator HA, TP+CP, MTP/EAGLE, and stronger integrity checks without presenting those items as production defaults.

**Tech Stack:** Python 3, python-docx, Graphviz or code-native PNG diagrams, LibreOffice headless rendering, Poppler PNG rendering.

## Global Constraints

- All new artifacts must remain under `E:\codex代码\work\2026-07-10-ai-infra-architecture-optimization`.
- Files under `E:\codex代码\outputs` and `E:\codex代码\.planning\2026-07-10-mi308x-pd-ep-mooncake-design` are read-only references.
- Build Scheme A completely before Scheme C.
- Use the `decision_memo` alias of `standard_business_brief` with an Arial base font and `memo_masthead` opening pattern.
- Render every final DOCX page to PNG and inspect it at 100 percent before delivery.

---

### Task 1: Freeze Inputs and File Boundaries

**Files:**
- Create: `baseline_hashes.json`
- Modify: `task_plan.md`
- Modify: `progress.md`

- [ ] **Step 1:** Save SHA-256, byte length, and modification time for all previous-task reference files.
- [ ] **Step 2:** Record the user decision: Scheme A first, Scheme C second.
- [ ] **Step 3:** Confirm that all output paths are inside the isolated work directory.

### Task 2: Build Scheme A Content and Visuals

**Files:**
- Create: `scheme-a-bounded-delta/architecture.md`
- Create: `scheme-a-bounded-delta/topology.dot`
- Create: `scheme-a-bounded-delta/topology.png`
- Create: `scheme-a-bounded-delta/state-machine.dot`
- Create: `scheme-a-bounded-delta/state-machine.png`

- [ ] **Step 1:** Write the decision, assumptions, request classes, component topology, data/control paths, coordinator lifecycle, failure policy, SLOs, rollout gates, pros/cons, and development radius.
- [ ] **Step 2:** Draw a topology that keeps TP8/EP8 within each MI308X host, separates PD transfer from L3 cache traffic, and marks RDMA fail-closed versus L3 fail-open behavior.
- [ ] **Step 3:** Draw the fenced KVChunk state machine with `FREE`, `RESERVED`, `WRITING`, `READY`, `READING`, `RETIRING`, `ABORTED`, and `POISONED` states.
- [ ] **Step 4:** Verify the diagrams are readable at document width and contain no overlapping labels.

### Task 3: Produce and Verify Scheme A DOCX

**Files:**
- Create: `tools/build_architecture_docs.py`
- Create: `scheme-a-bounded-delta/MI308X-SGLang-PD-EP-Mooncake-Scheme-A.docx`
- Create: `renders/scheme-a/page-*.png`

- [ ] **Step 1:** Implement explicit Word styles, real lists, fixed table geometry, headers, footers, image captions, and page numbering.
- [ ] **Step 2:** Generate the Scheme A DOCX from the approved architecture content.
- [ ] **Step 3:** Render the DOCX through an isolated LibreOffice profile and Poppler.
- [ ] **Step 4:** Inspect every page for clipping, overlap, broken tables, bad page breaks, and font substitution; revise and rerender until clean.

### Task 4: Build Scheme C as an Experimental Alternative

**Files:**
- Create: `scheme-c-aggressive-experiment/architecture.md`
- Create: `scheme-c-aggressive-experiment/topology.dot`
- Create: `scheme-c-aggressive-experiment/topology.png`
- Create: `scheme-c-aggressive-experiment/experiment-gates.dot`
- Create: `scheme-c-aggressive-experiment/experiment-gates.png`

- [ ] **Step 1:** Define Scheme C as an experimental superset with independent feature flags and reversible gates.
- [ ] **Step 2:** Specify metadata-only active/standby coordinator replication with epoch fencing; keep KV replication disabled by default.
- [ ] **Step 3:** Isolate TP+CP, MTP/EAGLE, checksum, and cache/PD experiments so each has a measurable hypothesis and rollback path.
- [ ] **Step 4:** Document the larger development radius, operational costs, and promotion criteria relative to Scheme A.

### Task 5: Produce and Verify Scheme C DOCX

**Files:**
- Create: `scheme-c-aggressive-experiment/MI308X-SGLang-PD-EP-Mooncake-Scheme-C.docx`
- Create: `renders/scheme-c/page-*.png`

- [ ] **Step 1:** Generate Scheme C with the same design system as Scheme A and a clear experimental-status banner.
- [ ] **Step 2:** Render and inspect every page using the same visual gate as Scheme A.
- [ ] **Step 3:** Confirm the document never presents unvalidated ROCm/NIC ordering, TP+CP support, or MTP/EAGLE gains as established facts.

### Task 6: Final Structural and Isolation Verification

**Files:**
- Create: `verification_report.md`
- Modify: `task_plan.md`
- Modify: `progress.md`

- [ ] **Step 1:** Open both DOCX files with python-docx and verify headings, lists, tables, embedded images, page geometry, and absence of placeholders.
- [ ] **Step 2:** Confirm final PNG page counts and non-empty image dimensions.
- [ ] **Step 3:** Recompute all baseline hashes and require exact equality.
- [ ] **Step 4:** Record final artifacts and verification evidence in `verification_report.md`.

