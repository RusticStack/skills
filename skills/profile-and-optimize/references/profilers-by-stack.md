# Profilers by stack

For each stack: how to record, and how to read the result as text. Use the project's own benchmark and profiling scripts first. Check flags with `--help`, because versions differ.

Contents: before you trust a profile, Rust, C and C++, Go, JavaScript, web pages, Python, JVM, .NET, Apple, Android, databases, whole system, builds and CI.

`hot.py` below is `scripts/hot.py` in this skill's folder. It reads `.cpuprofile`, Chrome traces, Firefox Profiler JSON, speedscope and collapsed stacks.

## Before you trust a profile

- **Samples:** under about 300, only the top one or two entries mean anything. Record longer or repeat the work.
- **End the program normally.** A killed process writes no profile. Stop a server through its own shutdown.
- **Release build with debug symbols.** Addresses instead of names mean that the symbols are missing.
- **Matching tools.** Another version of a tool may come first on the PATH, such as an old `jfr` beside a new `java`.
- **Clean up.** Profilers leave files in the working directory. `go test -cpuprofile` also leaves the test program.

## Rust

```toml
[profile.profiling]        # cargo build --profile profiling
inherits = "release"
debug = true
```

- Linux: `perf record -F 999 --call-graph dwarf -- CMD`, then `perf report --stdio --no-children --percent-limit 1`. Since Rust 1.90 the stacks are wrong without `-Clink-arg=-Wl,--no-rosegment`.
- Linux, macOS, Windows: `samply record --save-only --unstable-presymbolicate -o p.json.gz -- CMD`, then `hot.py p.json.gz`. Without the second flag there are no names. On Windows it needs `xperf` and administrator rights.
- Allocations: `dhat` in a test, `heaptrack` on Linux.
- Microbenchmarks: `criterion` or `divan` with `std::hint::black_box`. For exact instruction counts, `gungraun` (formerly `iai-callgrind`), not on Windows.

## C and C++

- `perf` and `samply` as for Rust. Build with `-O2 -g -fno-omit-frame-pointer`.
- macOS: `sample PID 10 -file out.txt` prints a call tree.
- Memory: `heaptrack CMD`, then `heaptrack --analyze FILE`.
- A project that already uses Tracy: `tracy-csvexport -e trace.tracy` lists self times.

## Go

```sh
go test -run='^$' -bench=. -benchmem -count=10 -cpuprofile=cpu.pprof -memprofile=mem.pprof ./pkg
go tool pprof -top -nodecount=25 cpu.pprof
go tool pprof -sample_index=alloc_space -top mem.pprof
```

- Waiting and scheduling: `go test -trace=t.out`, `go tool trace -pprof=sync t.out > s.pprof` (also `sched`, `syscall`, `net`), then `pprof -top`.
- Rare slow requests: `runtime/trace.FlightRecorder`. Leaks: `/debug/pprof/goroutineleak` since Go 1.27.
- Write benchmarks with `for b.Loop()`. Compare with `benchstat old.txt new.txt`; `~` means no difference shown.
- `default.pgo` in the main package turns on profile-guided optimization. Use a profile from real use.

## JavaScript: Node, Bun, Deno

- Node: `node --cpu-prof --cpu-prof-dir=prof app.js`, then `hot.py prof/*.cpuprofile`. Memory: `--heap-prof`. Prefer this to `--prof`, which collected a tenth of the samples in a test on Windows.
- Bun: `bun --cpu-prof-md --cpu-prof-dir=prof app.ts` writes Markdown; `--heap-prof-md` for memory. Inlined functions are charged to their caller.
- Deno: `deno run --cpu-prof --cpu-prof-md app.ts`. Line numbers belong to the transpiled code.

## Web pages

Measure the production build.

- With Playwright or Puppeteer in the project, record a CPU profile of a real interaction:

  ```js
  const cdp = await page.context().newCDPSession(page); // Puppeteer: page.createCDPSession()
  await cdp.send('Profiler.enable');
  await cdp.send('Profiler.start');
  await page.click('#open');
  const { profile } = await cdp.send('Profiler.stop');
  fs.writeFileSync('open.cpuprofile', JSON.stringify(profile)); // then hot.py open.cpuprofile
  ```

- Loading: `lighthouse URL --only-categories=performance --output=json --output-path=lh.json --chrome-flags="--headless" --quiet`. Run it five or more times, one after another, and use the median.
- Chrome DevTools without a window: the `chrome-devtools` command from `chrome-devtools-mcp` records traces, explains insights and compares heap snapshots. It can send the page's address to Google; pass `--no-performance-crux --no-usage-statistics` for private pages. Its own Lighthouse audit leaves performance out.
- Targets for 75% of visits: largest paint 2.5 s, interaction to next paint 200 ms, layout shift 0.1. A page load alone cannot measure interaction delay. Script the interaction, and observe `long-animation-frame` entries for the scripts to blame.
- Bundle: `esbuild --analyze` or `--metafile`, `next analyze --output`, `rollup-plugin-visualizer` with the `list` template.
- Development builds of frameworks and headless browsers without a GPU give wrong timings.

## Python

- 3.15 or newer: `python -m profiling.sampling run -a --mode cpu --limit 30 app.py` prints a table. Without `-a` it sees only the main thread. The default mode counts waiting. For callers: `--collapsed -o out.txt`, then `hot.py out.txt`.
- Older: `py-spy record -f raw -o out.txt -- python app.py`, then `hot.py out.txt`. Add `--native` for C extensions, `--subprocesses` for workers.
- `cProfile` slows down code with many small calls and so distorts their share. Use it for call counts, not for times.
- Memory: `tracemalloc` everywhere; `memray run -o m.bin app.py` and `memray summary m.bin` on Linux and macOS.

## JVM

- `java -XX:StartFlightRecording=filename=r.jfr,settings=profile -jar app.jar`, then `jfr view hot-methods r.jfr`. Also `allocation-by-site`, `gc-pauses`, `contention-by-site`, `file-reads-by-path`. A running process: `jcmd PID JFR.view hot-methods`.
- Linux and macOS: `asprof -d 30 -o collapsed -f out.txt PID`, then `hot.py out.txt`.
- Microbenchmarks: JMH with `-f 3 -prof gc -rf json`.

## .NET

- `dotnet-trace collect -- ./bin/Release/netX/App`, then `dotnet-trace report FILE.nettrace topN -n 25` (`--inclusive` for totals). The default counts waiting threads too.
- Counters: `dotnet-counters collect --format json -- CMD`.
- Microbenchmarks: BenchmarkDotNet with `-c Release -- --filter '*Name*' --memory --exporters json`.

## Apple platforms

- `xcrun xctrace record --template 'Time Profiler' --time-limit 10s --output r.trace --launch -- ./app`
- Xcode 27.3 or newer: `xcrun xctrace show r.trace --track 'Time Profiler' --calltree 'Profile' --format markdown`, and `xcrun xctrace triage r.trace --style hangs`. Older: `xctrace export` gives XML.

## Android

- Use a real device and a release build marked `profileable`.
- `simpleperf record`, then `simpleperf report --sort dso,symbol`.
- Perfetto: `trace_processor query trace.pftrace "SELECT ..."`.
- Startup and scrolling: Macrobenchmark writes `*-benchmarkData.json`.

## Databases

- PostgreSQL: `EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)`; add `IO` from version 19. It runs the statement, so wrap writes in `BEGIN` and `ROLLBACK`. Most expensive overall: `SELECT query, calls, total_exec_time, rows FROM pg_stat_statements ORDER BY total_exec_time DESC LIMIT 20`.
- MySQL: `EXPLAIN ANALYZE`, and `SELECT * FROM sys.statement_analysis LIMIT 20`.
- SQLite: `EXPLAIN QUERY PLAN`, and `.timer on` in the shell.
- Test with production-like row counts and fresh statistics. On small tables the planner picks other plans.
- A query that is fast but runs a thousand times is found by counting queries per request, not by reading plans.

## Whole system

- Windows, as administrator: `wpr -start CPU -filemode`, run the work, `wpr -stop t.etl`, then `xperf -i t.etl -o out.txt -a profile -detail`. `xperf` comes with the Windows Performance Toolkit.
- Linux: `perf` needs `perf_event_paranoid` of 1 or lower for some uses. `profile -F 99 -f -p PID 30` from BCC writes collapsed stacks for `hot.py`.
- CPU at rest: let the program settle, then read its CPU time twice, 10 seconds apart. An app that waits for input should use almost none. A game that redraws every frame will use some by design.

## Builds and CI

A build is a program: find the slowest step and the critical path before you change flags. Time a clean build, a build with nothing changed and a build after a one-line change apart; developers mostly wait for the last.

- Cargo: `cargo build --timings` writes HTML with the data in `const UNIT_DATA = [...]`; extract and sort it by duration.
- Clang: `-ftime-trace`, then `ClangBuildAnalyzer --all DIR c.bin` and `ClangBuildAnalyzer --analyze c.bin`.
- TypeScript: `tsc --extendedDiagnostics`, then `--generateTrace DIR`.
- MSBuild: `-bl` writes a binary log. Gradle: `--profile` writes a report. `--scan` uploads data to an outside service, so ask first.
- Tests: the runner's slowest-tests option, such as `pytest --durations=20`. Look for sleeps, repeated setup and work that could run in parallel.
- GitHub Actions: `gh run view ID --json jobs` for several runs, since a single run varies a lot.
