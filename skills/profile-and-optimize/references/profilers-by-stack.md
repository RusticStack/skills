# Profiling and tracing tools by stack

Use the repository's own benchmark and profiler scripts first; these are the underlying commands when none exist. Check flags against `--help` since tool versions differ.

## Universal measurement rules

1. **Match build profiles.** Never compare a debug baseline to a release result. In Rust, C++, C#, and Go, always capture release/optimized numbers (`--release`, `-O2`/`-O3`, `Release` / `IL2CPP`), because debug builds invert which functions look hot.
2. **Measure percentiles and spikes, not only averages.** For games and interactive apps, 99th-percentile frame time (`p99` / `1% low`) and GC/shader hitch spikes matter far more than mean FPS.
3. **Measure idle cost.** Let an interactive app settle for 2-3 seconds after load and sample CPU time over the next 3 seconds. Any non-zero idle CPU means a runaway timer, animation loop, file watcher, or polling thread.
4. **Separate CPU-bound from GPU-bound, memory-bound, and I/O-bound.** Optimizing CPU logic while GPU-bound (or optimizing parsing while disk-bound) produces zero wall-clock change.
5. **Warm up JITs and disk caches deliberately.** Record cold run #1 separately from warm steady-state runs (median of 5+ iterations).
6. **Verify output size and validity alongside speed.** Faster code that writes corrupt archives, skips frames, or drops data is a bug.

## OS process telemetry (stack-agnostic)

Measures real end-to-end startup, memory footprint, boot CPU, and idle CPU on the actual built executable.

| OS | What to measure | Command / tool |
| --- | --- | --- |
| Windows | Window-ready time, Working Set, Private Bytes, Boot CPU, 3s Idle CPU | PowerShell `Start-Process` + `Stopwatch` polling `MainWindowHandle`, reading `WorkingSet64`, `PrivateMemorySize64`, and delta `TotalProcessorTime` after settle |
| Windows | Kernel + user-mode CPU/allocation/disk ETW trace | `wpr -start GeneralProfile` / `wpr -stop trace.etl` (inspect with Windows Performance Analyzer) |
| macOS | Peak RSS, user/sys CPU, page faults | `/usr/bin/time -l <cmd>` |
| macOS | CPU & allocation sampling | `xctrace record --template 'Time Profiler' --launch -- <cmd>` or `sample <pid> 5` |
| Linux | Peak RSS, user/sys CPU, context switches | `/usr/bin/time -v <cmd>` |
| Linux | Hardware CPU flamegraph & cache misses | `perf record -g --call-graph dwarf <cmd>` / `perf stat -d <cmd>` |

## Games and real-time engines

| Engine / stack | CPU & frame trace | Memory & GC | GPU / render | Common traps |
| --- | --- | --- | --- | --- |
| **Unity (C# / IL2CPP / Burst)** | Unity Profiler (`ProfilerMarker`, Deep Profile only to locate, never for timings), `ProfilerRecorder` for automated frame-time & GC capture, Project Auditor | Unity Memory Profiler (`TakeSnapshot`), `GC.Alloc` per frame (target `0 B/frame` in hot loops), Managed Heap & Native textures/meshes | Frame Debugger, RenderDoc, GPU Profiler (`UnityStats`, draw calls, SetPass calls, batching breaks) | Profiling inside the Unity Editor instead of a Development/Release standalone player (Editor overhead and Mono vs IL2CPP skew timings heavily); leaving Deep Profile on while reading millisecond totals |
| **Godot (GDScript / C# / GDExtension)** | Built-in Profiler + Visual Profiler, `Time.get_ticks_usec()` around hot paths, `Performance.get_monitor(...)` | Monitors (`MEMORY_STATIC`, `OBJECT_COUNT`, `OBJECT_ORPHAN_NODE_COUNT`) | Frame Profiler, RenderingServer draw calls / primitives / shader changes, RenderDoc | Profiling unexported debug builds; ignoring orphan nodes or per-frame `StringName`/array allocations in `_process` |
| **Unreal Engine (C++ / Blueprints)** | Unreal Insights (`-trace=cpu,frame,bookmark,memory,loadtime`), `stat game`, `stat unit` | `stat memory`, LLM (`-llm`), Unreal Insights Memory trace | `stat gpu`, `ProfileGPU`, RenderDoc | Measuring with Blueprints or Editor viewports active; confusing Game thread, Render thread, RHI thread, and GPU bottlenecks |

## Systems and native languages

| Ecosystem | CPU & micro-benchmarks | Memory & allocations | Common traps |
| --- | --- | --- | --- |
| **Rust** | `cargo test --release <bench> -- --ignored --nocapture`, `criterion` / `divan`, `cargo flamegraph` (`samply` / `perf` / `dtrace`) | `dhat` (`dhat-rs`), `heaptrack` (Linux), `Instruments Allocations` (macOS), `std::alloc` counting wrapper | Timing `cargo test` without `--release`; forgetting `std::hint::black_box` so LLVM deletes the loop; missing LTO/codegen-unit differences vs shipping binary |
| **C / C++** | Google Benchmark, Tracy, `perf` / `samply` / VTune / Superluminal | `heaptrack`, Valgrind `massif`, ASan/LSan, custom allocator counters | Measuring `-O0` builds; missing `-g` symbols (`-fno-omit-frame-pointer`) causing broken call stacks |
| **Go** | `go test -bench=. -benchmem -cpuprofile=cpu.prof -memprofile=mem.prof ./...` then `go tool pprof -top` / `-http` | `pprof -alloc_space`, `pprof -inuse_space`, `go build -gcflags='-m'` (escape analysis) | Ignoring `B/op` and `allocs/op`; running benchmarks shorter than `-benchtime=2s` on noisy laptops |

## Managed, scripting, and UI runtimes

| Ecosystem | CPU & trace | Memory & GC | UI / render trace | Common traps |
| --- | --- | --- | --- | --- |
| **TypeScript / JS (Node, Bun, Deno)** | `node --cpu-prof`, `node --prof`, `0x` / `clinic`, `performance.now()` | `node --heap-prof`, `--expose-gc` + `process.memoryUsage()` (`heapUsed`, `external`, `rss`) | — | Measuring un-warmed V8/QuickJS/JSC tiers; measuring async I/O latency as CPU cost; ignoring serialized JSON/IPC bridge payloads |
| **Browser / Web (React, Vue, Solid, Canvas/WebGL)** | Chrome DevTools Performance trace (CPU + Long Tasks), `performance.mark` / `measure` | DevTools Memory Heap Snapshot (3-snapshot leak diff), Allocation Timeline | Layout/Paint flashing, DOM node count, React Profiler, `requestAnimationFrame` delta histogram | Profiling with DevTools React/Vue dev-mode assertions enabled instead of production bundle; missing forced synchronous layouts (reading `offsetHeight` after DOM writes) |
| **Native Shell (NSH)** | `nsh test <file> --trace` (ops, mount items, live node count, `list js` time, first-frame eval), Rust `--release` benchmarks for `nshm` crates | Live OS `WorkingSet64` / `PrivateMemorySize64`, JS bundle + bytecode size from `nsh build` / `nsh package` | Commit ops, mount items, live nodes per interaction from `--trace` | Treating headless debug `nshm` timings as shipping `--release` timings; measuring without verifying real packaged `.exe`/app launch |
| **Python** | `py-spy top` / `record` (sampling, low overhead), `cProfile` + `pstats`, `scalene` (CPU + GPU + memory + native) | `tracemalloc`, `memray` (exact native + Python flamegraphs) | — | Using `cProfile` on tight Python loops where tracing overhead distorts relative cost; missing C-extension / NumPy GIL or copy overhead |
| **C# / .NET (non-Unity)** | `BenchmarkDotNet` (`[MemoryDiagnoser]`), `dotnet-trace`, PerfView | `dotnet-gcdump`, `dotnet-counters`, `GC.GetAllocatedBytesForCurrentThread()` | — | Running `Debug` configuration or attached debugger; measuring first JITted call instead of steady-state iterations |

## Databases and I/O

| Layer | Diagnostic command / tool | What to look for |
| --- | --- | --- |
| **SQL (Postgres, SQLite, MySQL)** | `EXPLAIN (ANALYZE, BUFFERS)` / `EXPLAIN QUERY PLAN`, slow query log | Sequential scans on large tables, missing composite/covering indexes, N+1 query loops, unbatched per-row commits |
| **Filesystem / Network** | `strace -c` / `dtruss` / Process Monitor (Windows `ProcMon`), HTTP timing breakdown (DNS/TLS/TTFB/transfer) | Per-file synchronous `stat`/`open` storms, unbuffered tiny writes, spawning external shell commands in loops, uncompressed payloads |
