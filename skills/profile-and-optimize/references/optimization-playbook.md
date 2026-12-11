# Optimization playbook

Apply optimizations from the top of the leverage pyramid downward. A higher-level win often makes lower-level tuning unnecessary; micro-tuning before fixing architecture wastes effort and complicates the code.

## Leverage hierarchy

1. **Delete work** (skip off-screen, unchanged, or idle work completely) -> **5x to infinity**
2. **Fix algorithm and data structure** (O(N^2) -> O(N log N) or O(N), spatial partitioning, radix/hash lookup) -> **10x to 500x**
3. **Fix data layout and eliminate allocations** (flat arenas, SoA, zero-copy slices, object/buffer pooling, delta patches) -> **3x to 30x + kills GC hitches**
4. **Collapse boundaries and I/O** (in-process OS APIs over subprocesses, native data ownership with windowed queries, buffered streaming to disk, batched DB/IPC calls) -> **5x to 100x**
5. **Unblock main thread and parallelize across cores** (background I/O, job systems, scoped worker threads, fused parallel pipelines) -> **2x to 12x wall-clock + 0 ms UI/frame stalls**
6. **Slim UI, scene graphs, and render passes** (virtualization/culling, on-demand popups, warm view caching, instancing/batching, memoized assets) -> **2x to 20x frame/mount speedup**
7. **Micro-optimize inner loops** (branch elimination, SIMD/auto-vectorization, avoiding UTF-8/UTF-16 conversions, pre-sized capacities) -> **1.2x to 4x**

## 1. Delete unnecessary work on the hot path

- **Dirty flags and generation counters:** recompute derived state (stats, bounding boxes, layouts, parsed headers, pathfinding grids) only when the input version actually changed.
- **Debounce non-critical derivations:** status counters, outlines, autosave, and secondary previews do not need to re-scan megabytes on every keystroke or physics tick.
- **Incremental narrowing:** when a filter query extends the previous prefix (`"e" -> "eu" -> "eur"`), scan only the previously matched indices instead of all N items.
- **Kill idle wakeups:** remove polling `setInterval` / `Update()` loops when nothing is active; switch to event-driven notifications or suspend timers when empty/hidden so idle CPU hits `0%`.
- **Gate hidden UI and systems:** do not mount closed modals, off-screen panels, or inactive systems until opened.

## 2. Fix algorithmic complexity and scanning

- **Spatial partitioning for games and geometry:** replace O(N^2) entity/collision/AI neighbor loops with uniform spatial hashes, grids, quadtrees/octrees, or BVHs.
- **Linear-time sorting on numeric keys:** for >= 256 numeric items, stable LSD radix sort (8-bit or 11-bit buckets fitting in L1 cache) on IEEE-754 order-preserving `u64` keys beats O(N log N) comparison sorts by 3x-10x. Track `diff |= key ^ first_key` during partitioning to skip any radix digit pass where all keys match.
- **Single-pass byte scans over regexes and split-join chains:** avoid `split("\n")` + `map` + `regex` pipelines on large text; scan raw bytes once and track indices/slices.
- **Zero-allocation case-insensitive ASCII search:** for ASCII letters, `(b | 0x20) == target_lower` lets compilers auto-vectorize byte scans without allocating lowercase copies.

## 3. Fix data layout and eliminate allocations (and GC hitches)

- **Flat contiguous arenas and SoA (Structure of Arrays):** store bulk records (rows, entities, particles, AST nodes) in flat `Vec`/native arrays plus compact `(offset, len)` spans instead of millions of heap-allocated objects and strings. Improves L1/L2 cache locality and slashes pointer-chasing and GC scan times.
- **Zero-copy borrowing:** slice directly into the raw input buffer whenever no unescaping or transformation is required; allocate into a small side buffer only for the rare escaped items.
- **Zero-haystack streaming search:** instead of building a multi-MB lowercase duplicate buffer for search, scan raw row/record slices directly when safe (falling back cell-by-cell only for escaped/edited rows or delimiter/quote needles).
- **Object, array, and scratch-buffer pooling:** in game loops (`Update` / `FixedUpdate` / render passes) and streaming encoders, reuse pre-allocated scratch buffers, lists, and pools so steady-state per-frame `GC.Alloc` is `0 B`.
- **Delta/patch storage instead of full snapshots:** for undo stacks, history, networking, and diffs, store compact `{ pos, removed, inserted }` or field-level deltas instead of cloning the full document or world state (100x-1000x lower RAM).
- **Bounded caches:** every memoization cache (icons, parsed shaders, thumbnails, path lookups) must have an explicit upper bound or eviction policy so long sessions cannot leak memory.

## 4. Collapse OS, FFI, IPC, and I/O boundaries

- **Own big data on the fast side of the boundary:** when a scripting/UI layer (JS, Lua, Python, C#) talks to native code (Rust, C++, Burst), keep the large dataset in a native handle/arena and cross the boundary only for the visible window (e.g. 50-100 rows or 2-4 visible pages), never the full 100k-item array.
- **Eliminate subprocess storms:** replace loops that spawn `reg.exe`, `git`, `powershell`, `ffmpeg`, or CLI tools with direct in-process OS/library APIs (`winreg`, `libgit2`, native bindings). A single subprocess spawn on Windows costs 30-60 ms.
- **Stream directly to disk with large buffers:** write large files and exports directly from native memory through a 64-256 KiB buffered writer on a background thread. Avoid serializing multi-MB output into scripting-runtime strings or byte arrays (which doubles peak RAM and hits IPC/runtime buffer ceilings).
- **Batch I/O and queries:** replace N+1 file reads, `stat` calls, or DB queries with batched calls, single recursive native directory walks, or single SQL joins/bulk inserts inside one transaction.
- **Skip redundant compression:** when archiving mixed payloads (ZIP, asset bundles, network packets), compute CRC and store already-compressed formats (`.png`, `.jpg`, `.webp`, `.ogg`, `.mp4`) uncompressed (`STORE`) instead of burning CPU trying to re-deflate them.

## 5. Unblock the main / render thread and parallelize

- **Offload all blocking I/O and heavy compute:** file loading, vault/asset scanning, parsing, image decoding, compression, and export generation belong on background threads or job workers (`blocking`, `std::thread::scope`, Unity Jobs + Burst, Worker Threads, goroutines), never on the UI or render thread.
- **Copy-on-write sharing (`Arc` / immutable snapshots):** wrap large read-mostly arenas behind reference-counted copy-on-write handles so background save/export/pathfinding workers snapshot the dataset in nanoseconds (`0 B` copied) without blocking foreground edits.
- **Fused parallel pipelines:** when generating and compressing many independent units (PDF pages, chunks, tiles, mesh LODs, texture mips), assign ranges to worker threads where each worker formats into one small thread-local scratch buffer and compresses/encodes immediately before clearing the scratch buffer. This cuts both CPU time and peak RAM together.
- **Safe parallel chunking with fallback:** when parallelizing stateful parsers (CSV with quotes, logs, text), split on safe delimiters, track whether any non-final chunk ended in an open state (e.g. inside a multiline quote), and fall back cleanly to sequential parsing only for that rare case.

## 6. Slim UI trees, scene graphs, and render passes

- **Virtualize and cull everything unbounded:** lists, tables, timelines, document pages, world chunks, and particle fields must instantiate only what is visible (plus a tiny overscan buffer). Pass lightweight integer stubs (`{ key, index }`) to virtualizers and pull payload data lazily only for mounted items.
- **Replace per-item hidden overlays with on-demand popups:** never mount a hidden context menu, tooltip tree, or modal per file row, tab, or HUD element. Dispatch a single native/shared popup on right-click or hover (`0` idle nodes per item).
- **Keep heavy views warm instead of teardown/remount:** when toggling between frequently switched modes (editor vs source, main view vs overlay/inventory), hide via visibility/layout instead of destroying and rebuilding the entire component or scene tree.
- **Batch draw calls and memoize generated visual assets:** atlas sprites/icons, memoize SVG/data-URI strings and procedural textures, reuse `MaterialPropertyBlock` / shared materials instead of cloning materials per instance (which breaks SRP Batcher / GPU instancing).
- **Coalesce startup and state commits:** overlap startup I/O with window/engine creation, commit initial UI state in a single atomic batch, and defer non-critical menus or secondary indexing until after the first interactive frame paints.

## Traps that invalidate benchmarks or cause regressions

- **Comparing mismatched profiles:** benchmarking debug Rust/C#/C++ before and release after, or un-warmed cold run before and hot-cache run after.
- **Micro-benchmark myopia:** shaving 5 ms off a helper while ignoring a 400 ms synchronous disk read or 300 ms UI remount in the same user action.
- **Dead-code elimination:** timing a loop whose output is unused so the compiler eliminates it and reports `0.001 ms`.
- **Silent semantic drift:** breaking sort stability on ties, mishandling `-0.0` / `NaN` / empty cells, corrupting non-ASCII UTF-8 bytes during ASCII fast paths, or producing invalid binary outputs (always run an independent validator).
- **Hidden memory or latency trades:** "speeding up" by caching unboundedly until RAM explodes, or deferring work into a catastrophic GC pause 30 seconds later.
- **Single-platform bias:** an optimization that uses platform-specific syscalls or assumes fast `fork` may regress on Windows, or vice versa. Verify every target platform you ship.
