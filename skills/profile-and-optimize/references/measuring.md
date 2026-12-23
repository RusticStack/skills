# Measuring on a real machine

Contents: comparing two builds, reading ab.py, when the clock is too noisy, first runs and warm-up, memory and size, waiting, compiler settings, Windows.

## Comparing two builds

A developer's machine does other work, and its speed drifts. On one developer PC, an unchanged command went from a 714 ms median to 415 ms within ten minutes. Measuring all of "before" and then all of "after" would have reported a 40% gain from nothing. So:

- Keep the old build in its own folder and run both, alternating, in random order. hyperfine and Criterion don't do this: hyperfine finishes one command before it starts the next, and Criterion compares with a saved earlier run.
- Settle the number of rounds before you look at results. Repeating until the result looks good finds gains that are not there.
- Accept three answers: better, worse, not shown. "Not shown" means undo the change or measure better, not "probably fine".
- Ratios from the same round are what count. An average over everything mixes in the drift.

`scripts/ab.py` does all of this with plain Python 3.9 or newer:

```sh
python scripts/ab.py --old "old/app load big.csv" --new "new/app load big.csv" --log runs.jsonl --label "stream rows"
```

- `--metric "p99 ms: ([0-9.]+)"` judges a number the program prints about itself, such as frame time or requests per second (with `--higher-is-better`). Use it to leave startup out of the timing.
- `--prepare CMD` runs before every run, untimed: restore a fixture, delete output, drop a cache.
- `--file PATH` also compares a file each run writes. `--ignore REGEX` skips output that always varies, such as timings.
- It stops after 3 rounds when the result is unmistakable: 1.5x or more with no overlap in any round. `--full` runs all rounds, for when you need the exact size of a gain or a verdict on a second measurement such as memory.
- `--rounds` is 9 by default, four runs each. Six is the fewest that can support the interval. After the first round it prints how long the rest will take, so give the tool call a long enough limit.
- Slow commands are the main cost of a run. Shrink the input before you cut rounds.

It prints, per measurement, the medians, the new/old ratio with its 95% interval, how much two runs of the same build usually differ, and a verdict. When it says "these rounds could miss 30%", a smaller gain may still be real, but you can't claim it. It exits with 2 when the outputs differ: treat that as a broken change until you can explain it.

Without Python, alternate the runs in a shell loop with 10 or more pairs, and use the median of the per-pair ratios. Where the ecosystem has its own comparison (`benchstat` for Go with `-count=10` or more, Google Benchmark's `compare.py` with `--benchmark_enable_random_interleaving=true`), use that and still alternate builds.

## When the clock is too noisy

First give each run more work, at least half a second. Then count something that does not depend on load:

| Count | How |
| --- | --- |
| Instructions | Linux: `perf stat -r 5 -x , -e instructions:u CMD`, or `valgrind --tool=callgrind CMD` and `callgrind_annotate` |
| Allocations | Rust `dhat` in testing mode, Go `testing.AllocsPerRun`, JFR `allocation-by-site`, `GC.GetAllocatedBytesForCurrentThread` in .NET |
| Queries, requests, file opens | Count them in a test, for example Django's `assertNumQueries`; `strace -c -f` |
| Work items | Draw calls, nodes, rows read, bytes sent |

Counts are good evidence for *why* something is faster, and they make good permanent tests. They don't replace elapsed time: a version that uses two threads can run more instructions and still finish sooner.

A gain of a few percent in elapsed time can come from the compiler placing code differently. Claim it only with a count that agrees.

## First runs and warm-up

- First and repeated runs are two different workloads. Users of a command-line tool mostly see the first; a server mostly runs warm. Report the one that matters, or both.
- Dropping the operating system's file cache needs administrator rights almost everywhere. Without them, use a fresh copy of the data or a set of files larger than memory, and check free disk space before you make one.
- Don't assume that a JIT settles. Print the times of successive iterations and compare the first half with the second.
- After a change that caches something, measure the first run too, in a new process.

## Memory and size

- Measure the peak of the whole process tree, not the language's heap alone. `ab.py` does.
- Check that memory comes back after closing the document, scene or session, by repeating the action ten times.
- Look at program size and download size after adding a dependency or generic code.

## Waiting

CPU time far below elapsed time means waiting. Useful views: `strace -c -f` or `perf trace -s` for system calls, `perf record --off-cpu` and `perf lock contention -b` on Linux, `go tool trace -pprof=sync` in Go, `jfr view contention-by-site` on the JVM, a query log for databases. Without any of these, put temporary timers around each phase, including every wait. A disk that serves one request at a time can be the limit while the CPU looks idle: solid-state drives want many requests in flight, hard disks few.

## Compiler and build settings

Link-time optimization, one codegen unit, profile-guided optimization, a different allocator and a newer CPU target can help without code changes. Treat each as one ordinary change:

- One setting at a time, and check that the program file really differs.
- Train profile-guided optimization on real work, never on the microbenchmark.
- A newer CPU target breaks older machines. That is the owner's decision.
- Report the build time and size it costs.

## Windows

- CPU time moves in steps of 15.6 ms, so give each run at least 0.3 seconds.
- Native CPU profilers need administrator rights. Ask, or use timers and counts instead.
- Antivirus scanning can dominate file work. Report whether the test folder is excluded, since users' folders are not. Don't change the exclusions.
- On battery, Windows slows programs in the background. Note power source and power plan (`powercfg /getactivescheme`); don't change them.
- A running program locks its own files. Build old and new into different folders.
