---
name: profile-and-optimize
description: Profile and trace a codebase to find real bottlenecks, optimize without losing features or behavior, and prove every gain with before/after measurements.
argument-hint: "[optional path or target workload]"
---

Measure where time, memory, and frame or request budget actually go, fix the real bottlenecks without removing features or changing behavior, and prove every gain against the exact same baseline.

Slow software wastes every user's time, battery, and memory on every run. The opposite mistake costs more: optimizing by intuition adds complexity that does not move wall-clock time, and "optimizations" that silently drop features, break edge cases, or degrade visual and UX quality are regressions disguised as speedups. So every change here starts with a measurement, preserves behavior and UX, and stays only if the before/after numbers prove it paid rent. A run that finds the true bottleneck in an external floor, makes one small fix, and documents the ceiling is a valid result.

**0. Set the run up**

- Work only on a clean tree. If anything is uncommitted, stop and ask.
- Identify the stack, runtime, build configurations (debug vs release, shipping vs editor, dev vs production), and the target workloads or user flows in scope.
- Run the existing build, lint, type check, and tests twice and keep the results. A test whose outcome differs between runs is flaky: note it and do not use it as proof. A failure that is already there is reported, not hidden.
- Identify the invariants that must not change: features, visual quality, UX behavior, determinism, ordering and tie-breaking, file/wire formats, error handling, and platform support.
- If a rule here conflicts with the task you were given or with the repository's instructions, stop and report the conflict. Do not choose between them.
- Ask once, before editing, what only the owner can decide: which workloads or scenes matter most, whether architectural shifts (native modules, parallelism, new dependencies, format changes) are in scope, and whether to commit and on which branch. Then run to the end without asking again.

**1. Capture a reproducible baseline**

Do not edit production code until you have a baseline you can re-run verbatim after every change. Before choosing tools, read `references/profilers-by-stack.md`.

Measure every layer that affects the user, not just one micro-benchmark:

- **Wall-clock latency and frame pacing:** cold start, warm start, worst-case scene or large-file open, interactive hot loops, and p50/p95/p99 or 1% low frame times. Use realistic stress inputs (10x-100x typical data, crowded scenes, large documents or payloads), not toy 10-item fixtures.
- **CPU profile and call trace:** self time vs inclusive time, main/UI/render thread stalls vs worker threads, and settled idle CPU when the program is doing nothing (idle CPU should be 0%).
- **Memory and allocation profile:** working set / private RSS, heap and GC allocation rate per frame or operation, peak spike during bulk operations, and whether memory returns after closing a document, scene, or view.
- **UI, scene, or render trace:** live node/entity/DOM counts, draw calls, commit or layout ops, hidden off-screen subtrees, redundant re-renders, and shader/asset creation spikes.
- **I/O, boundary, and footprint:** disk and network round-trips, subprocess spawns, FFI/IPC/bridge marshaling copies, and bundle or binary size.

Rules for a trustworthy baseline:

- **Always profile the realistic build mode.** For compiled languages (Rust, C++, C#, Go, Swift), debug builds distort inlining, bounds checks, and iterator cost by 10x-50x. Capture release/shipping numbers alongside any fast dev/test harness, and never compare a release "after" against a debug "before".
- **Separate cold and warm runs.** Cold runs expose startup, disk I/O, shader compilation, and cache misses; warm runs expose steady-state algorithmic and per-frame cost. Record both.
- **Prevent dead-code elimination.** Consume benchmark results (checksum, length, count, assertion) so the compiler or JIT cannot optimize away the work being timed.
- **Keep the harness reproducible and disposable.** Put scratch benchmark scripts and fixtures in a gitignored directory or behind an explicit manual benchmark flag so they are easy to re-run identically and never leak into the final diff.

**2. Find where the time and memory actually go**

Rank every finding by its measured share of total wall time, frame budget, or peak memory. By Amdahl's Law, a 10x speedup on 5% of runtime moves total latency by 4.5%; a 10x speedup on 80% moves it by 3.6x. Before picking fixes, read `references/optimization-playbook.md`.

Classify each real bottleneck by root cause:

**Unnecessary work on the hot path:** computing values nobody reads, recomputing unchanged derived state on every frame or keystroke, eagerly building data for off-screen items, or waking the CPU with idle timers and polls.

**Allocation and GC churn:** allocating temporary strings, arrays, boxed values, closures, or copies on every frame or loop iteration; duplicating entire datasets for search, undo, or serialization instead of borrowing slices, storing deltas, or reusing pooled buffers.

**Wrong complexity or data layout:** O(N^2) loops or scans, comparison sorts where radix/counting/bucket sort applies, regexes or per-character loops where single-pass byte or SIMD scans apply, or pointer-chasing object graphs (AoS) where flat contiguous arrays or arenas (SoA) fit in L1/L2 cache.

**Main-thread stalls and single-core bottlenecks:** synchronous disk, network, parsing, decompression, asset decoding, or serialization on the UI or render thread; independent chunks, pages, entities, or batches running sequentially on one core instead of across worker threads or jobs.

**UI, scene, and render bloat:** mounting hidden popups, menus, or deep components per row or entity; missing virtualization or frustum/occlusion culling; tearing down and remounting heavy views instead of keeping them warm; rebuilding icons, materials, or textures instead of memoizing.

**OS, FFI, IPC, and I/O boundary taxes:** spawning subprocesses in loops instead of calling OS APIs in-process; N+1 filesystem or database queries; crossing runtime or FFI boundaries per item instead of batching or owning the dataset on the native side; hitting runtime IPC or write buffer ceilings.

**Leave alone:**

- Cold setup that runs once and accounts for less than 1% of startup.
- Readable code off the hot path.
- Anything that only gets faster by removing a feature, dropping accuracy or edge-case handling, degrading visual or UX fidelity, or adding unsafe/fragile hacks the codebase forbids.

**3. Optimize in ranked, proved rounds**

Attack the highest-leverage layer first: **architecture and algorithm -> data layout and allocation elimination -> offloading and parallelism -> UI/render culling and batching -> micro-tuning**. Do not micro-tune an O(N^2) loop or a main-thread I/O stall.

- **Keep every feature, behavior, and UX invariant intact.** Verify subtle semantics: tie-breaking stability, negative zero and numeric edge cases, Unicode and escaping, multiline inputs, cancellation, error paths, empty states, and thread safety.
- **Work in small, reviewable passes.** Apply one coherent optimization (or one tightly coupled layer), run the full build, lint, type check, and test suite, then re-run the exact baseline benchmark.
- **Keep only changes that pay rent.** If an edit breaks correctness, fails to move the numbers meaningfully, or adds disproportionate complexity for a tiny gain, undo it.
- **Add tests for every new fast path.** Fast paths (parallel chunk boundaries, radix sorts, zero-copy parsers, caches, lock-free or pooled buffers, direct-to-disk writers) must have unit tests that prove exact equivalence with the reference path on edge cases.
- **Re-profile after every major win.** Cutting bottleneck #1 by 20x shifts the profile so bottleneck #2 is now 80% of runtime. Repeat in disciplined rounds until remaining cost hits the OS/framework floor or the next step requires an architectural trade-off only the owner should approve.
- **Never cheat the verifier.** Do not weaken assertions, add skip/ignore markers, disable lints or safety checks (`unsafe`, warnings), drop LTO/build guarantees, or silently change benchmark inputs to make numbers look better.

**4. Verify correctness, resources, and hygiene**

After the final optimization round:

- Run every build, lint, type check, unit test, integration/GUI test, and independent output validator (such as verifying exported files, asset integrity, or deterministic simulation state) across every configuration you can run.
- Re-run the exact baseline benchmark suite (same inputs, same build profile, cold and warm) and capture live OS process telemetry: startup/load latency, Working Set / Private RSS, boot CPU, settled idle CPU (verify zero idle wakeups or steady-state frame times), and binary/bundle size.
- Remove every temporary benchmark script, scratch fixture, and profile dump. Check `git status` and `git diff` to confirm no scratch files leaked, no sample data was dirtied, and no skip/suppression markers were introduced.

**5. Report with proof**

End with a report the owner can verify without guessing:

- **Environment and workloads:** OS, build mode (release/shipping vs debug/headless), and exact input sizes or scene counts measured.
- **Before vs after table:** strictly comparing the requested baseline against the new state on identical workloads, with exact units (`ms`, `MB`, `ops`, `nodes`, `FPS` / `1% low`, `KB`) and real measured multipliers. Never invent, extrapolate, or mix build modes in the same column.
- **Optimizations made, grouped by layer:** for each change, state the measured bottleneck, root cause, what changed (with file paths), and the measured delta.
- **Checks run before and after:** builds, linters, type checks, unit/GUI tests, and output validators.
- **Remaining ceiling and next opportunities:** where time still goes after this pass, and whether another large gain exists at a higher architectural tier (with its trade-off).

**What done looks like**

- A reproducible multi-layer baseline was captured before any optimization edit.
- Every optimization targets a measured bottleneck and is backed by before/after numbers on identical inputs and build profiles.
- Zero features were removed, zero behaviors or edge cases regressed, and UX/visual fidelity stayed intact.
- Every new fast path has tests proving equivalence on edge cases, and all builds, linters, type checks, and tests pass.
- Idle CPU at rest is verified (or steady-state frame pacing is verified for real-time loops), and memory/binary footprint did not silently regress.
- All temporary benchmark scripts, fixtures, and profile artifacts are removed from the workspace.
- Every number in the report came directly from an observed run in this session.

**Example**

```text
## Baseline (release build, 50k-row / 5.3 MB CSV + 10k-row PDF export)
- Filter 'Europe'        : 50 ms (allocates 5.3 MB lowercase haystack)
- Numeric sort (desc)    : 128 ms (comparison sort + per-cell string parse)
- Export 10k rows to PDF : 182 ms (UI thread blocked; JS string + zlib assembly)
- Initial sidebar mount  : 31 ms, 662 ops (18 hidden menu nodes per file row)

## Diagnosis
1. Filter built a full duplicate lowercase buffer even for ASCII queries -> zero-alloc streaming scan over raw row slices + parallel chunks.
2. Numeric sort ran O(N log N) comparator on 50k floats -> parallel numeric parse + stable O(N) 11-bit LSD radix sort with zero-diff pass skipping.
3. PDF export serialized and compressed 455 pages on the UI thread -> fused multi-core layout + compression in Rust off-thread, written directly to disk.
4. Sidebar mounted a hidden context-menu subtree on every file row -> native on-demand popup menu in onContextMenu (0 idle nodes).

## Proof (identical inputs and build profiles)
| Workload | Before | After | Gain |
| --- | ---: | ---: | ---: |
| Filter 50k rows | 50 ms (5.3 MB haystack) | 2 ms (0 B haystack) | 25.0x faster / -100% haystack RAM |
| Numeric sort 50k rows | 128 ms | 5 ms | 25.6x faster |
| Export 10k CSV to PDF | 182 ms (UI-blocked) | 22 ms (0 ms UI stall) | 8.3x faster / zero UI freeze |
| Initial mount | 31 ms (662 ops) | 19 ms (591 ops) | 1.6x faster / -18 nodes per file |

## Checks
- Unit tests (incl. radix vs comparison equivalence on negatives, -0, ties, empties): 22/22 passed
- Output validator (PDF xref/markers + DOCX CRC-32/XML): passed
- Live process telemetry: warm launch 214 ms, private RAM 77.1 MB, idle CPU 0.0 ms
```
