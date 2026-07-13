# Task Plan: AI Infra Architecture Optimization from DOCX

## Goal
Read `C:\Users\tulle\Downloads\ai infra.docx`, identify new constraints and evidence, compare them with the previous MI308X SGLang PD/EP/Mooncake design without modifying any previous files, and produce an optimized architecture in this isolated folder after design approval.

## Isolation Boundary
- All new files must stay under `E:\codex代码\work\2026-07-10-ai-infra-architecture-optimization`.
- Previous deliverables under `E:\codex代码\outputs` and the previous planning directory are read-only references.
- Record hashes before and after the task to verify that prior files were not changed.

## Current Phase
Complete: Scheme A and Scheme C are separate, verified deliverables and prior files remain unchanged.

## Phases

### Phase 0: Source Inspection and Isolation
- [x] Confirm the source DOCX is readable.
- [x] Extract text, tables, images, comments, and tracked-change state.
- [x] Render and inspect every source page.
- [x] Record the previous architecture's hash baseline.
- **Status:** complete

### Phase 1: Requirement and Evidence Map
- [x] Summarize the document's hardware, topology, software, cache, network, SLO, and rollout constraints.
- [x] Separate verified facts, document assumptions, contradictions, and missing inputs.
- [x] Compare with the previous architecture without editing it.
- **Status:** complete

### Phase 2: Architecture Options
- [x] Develop 2-3 optimization approaches.
- [x] Compare performance, reliability, implementation radius, and rollback behavior.
- [x] Recommend one approach with explicit decision boundaries.
- **Status:** complete

### Phase 3: Design Review
- [x] Present the optimized architecture and deltas for user review.
- [x] Obtain approval before creating final deliverables.
- **Status:** complete; user requested Scheme A first, then Scheme C

### Phase 4: Final Deliverables
- [x] Complete Scheme A Markdown, visuals, and polished DOCX.
- [x] Complete Scheme C Markdown, visuals, and polished DOCX.
- [x] Include readable topology/state or gate visuals and source-to-decision traceability.
- **Status:** complete

### Phase 5: Verification and Handoff
- [x] Render the final DOCX to PNGs and inspect every page.
- [x] Run structural, placeholder, and consistency checks.
- [x] Recompute previous-file hashes and confirm no change.
- [x] Deliver only files from this isolated folder.
- **Status:** complete

## Errors Encountered
| Error | Attempt | Resolution |
|---|---:|---|
| Packaged DOCX renderer timed out after 120 seconds and produced no files. | 1 | Do not repeat unchanged. Inspect the DOCX structurally first, then retry with a diagnostic/isolated LibreOffice path or record a renderer limitation. |
| `pandoc` is not available in the workspace runtime. | 1 | Use the bundled DOCX unpacker plus Python/OOXML extraction from the configured workspace dependencies. |
| Bundled `unpack.py` failed because `defusedxml` is not installed in the configured Python runtime. | 1 | Do not install dependencies; use available `python-docx`, `lxml`, `zipfile`, and PIL for read-only extraction. |
