#!/usr/bin/env python3
"""Compare an old and a new command on a machine that is busy with other work.

Every round runs both versions twice, in shuffled order, and compares the better run of
each, so a slow minute hits both alike and a single hiccup drops out. A change counts
only if the whole 95% interval of the per-round ratios lies on one side of 1. The noise
column is how far two runs of the same version usually differ.

It stops after 3 rounds when the result is unmistakable: in each of them both runs of one
version beat both runs of the other by 1.5x or more. Shuffling alone does that in fewer
than 1 of 100 comparisons. --full runs every round anyway.

Prints wall time, CPU time and peak memory (child processes included), and checks that
both commands print the same output. Standard library only.

  python ab.py --old "build/base/app load big.csv" --new "build/new/app load big.csv"
  python ab.py --old "..." --new "..." --prepare "python reset.py" --file out.pdf
  python ab.py --old "..." --new "..." --metric "p99 ms: ([0-9.]+)" --log runs.jsonl

Exit code: 0 compared, 1 a command failed, 2 the outputs differ.
"""
import argparse, hashlib, json, math, os, random, re, shlex, statistics, subprocess, sys, tempfile, time

WINDOWS = os.name == "nt"
if WINDOWS:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ntdll = ctypes.WinDLL("ntdll")
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel32.QueryInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]
    CREATE_SUSPENDED = 0x4

    class Accounting(ctypes.Structure):
        _fields_ = [("user", ctypes.c_int64), ("kernel", ctypes.c_int64), ("rest", ctypes.c_byte * 32)]

    class Limits(ctypes.Structure):
        _fields_ = [("basic", ctypes.c_byte * 64), ("io", ctypes.c_byte * 48), ("process_limit", ctypes.c_size_t),
                    ("job_limit", ctypes.c_size_t), ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]


def run(command, args):
    """Run one command to its end and return what it cost and what it produced."""
    argv = command if WINDOWS or args.shell else shlex.split(command)
    with tempfile.TemporaryFile() as errors:
        job = None
        flags = 0
        if WINDOWS:
            job = kernel32.CreateJobObjectW(None, None)
            flags = CREATE_SUSPENDED
        start = time.perf_counter()
        process = subprocess.Popen(argv, shell=args.shell, stdout=subprocess.PIPE, stderr=errors,
                                   stdin=subprocess.DEVNULL, creationflags=flags)
        if WINDOWS:
            handle = int(process._handle)
            in_job = kernel32.AssignProcessToJobObject(job, handle)
            ntdll.NtResumeProcess(handle)
            output = process.stdout.read()
            code = process.wait()
            wall = time.perf_counter() - start
            cpu = peak = float("nan")
            if in_job:
                used, limits = Accounting(), Limits()
                kernel32.QueryInformationJobObject(job, 1, ctypes.byref(used), ctypes.sizeof(used), None)
                kernel32.QueryInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits), None)
                cpu, peak = (used.user + used.kernel) / 1e7, limits.peak_job / 2**20
            kernel32.CloseHandle(job)
        else:
            output = process.stdout.read()
            _, status, usage = os.wait4(process.pid, 0)
            wall = time.perf_counter() - start
            code = process.returncode = os.waitstatus_to_exitcode(status)
            cpu = usage.ru_utime + usage.ru_stime
            peak = usage.ru_maxrss / (2**20 if sys.platform == "darwin" else 2**10)
        process.stdout.close()
        if code not in args.ok:
            errors.seek(0)
            tail = errors.read()[-2000:].decode("utf-8", "replace")
            sys.exit(f"FAILED with exit code {code}: {command}\n{tail}")
    result = {"wall ms": wall * 1000, "cpu ms": cpu * 1000, "peak MB": peak}
    if args.metric:
        found = re.search(args.metric.encode(), output)
        if not found:
            sys.exit(f"--metric matched nothing in the output of: {command}")
        result["metric"] = float(found.group(1))
    digest = hashlib.sha256(re.sub(args.ignore.encode(), b"", output) if args.ignore else output)
    for path in args.file:
        with open(path, "rb") as produced:
            digest.update(produced.read())
    return result, digest.hexdigest()[:12]


def median_interval(values, confidence=0.95):
    """Median with a distribution-free interval: two order statistics, exact for any noise shape."""
    ordered, n = sorted(values), len(values)
    rank, outside = 1, 2 * 0.5**n
    while rank < n // 2:
        wider = outside + 2 * math.comb(n, rank) * 0.5**n
        if wider > 1 - confidence:
            break
        rank, outside = rank + 1, wider
    return statistics.median(ordered), ordered[rank - 1], ordered[n - rank]


EARLY = 3        # rounds after which an unmistakable result ends the comparison
UNMISTAKABLE = 1.5


def separation(rounds, name, higher_is_better):
    """Smallest factor by which one version's worse run beat the other's better run in every round.

    Above 1 the new version won every round, below 1 it lost every round, 1 means the runs overlap.
    """
    gains, losses = [], []
    for r in rounds:
        old, new = r["old"][name], r["new"][name]
        if not all(value > 0 for value in old + new):
            return 1.0
        if higher_is_better:
            old, new = new, old
        gains.append(min(old) / max(new))
        losses.append(min(new) / max(old))
    if min(gains) > 1:
        return min(gains)
    return 1 / min(losses) if min(losses) > 1 else 1.0


def compare(rounds, name, min_effect, higher_is_better):
    """Judge one measurement from its per-round ratios of new to old."""
    pairs = [[r[version][name] for version in ("old", "new")] for r in rounds]
    if not all(value > 0 for pair in pairs for runs in pair for value in runs):
        return None
    best = max if higher_is_better else min
    old, new = ([best(pair[side]) for pair in pairs] for side in (0, 1))
    ratio, low, high = (math.exp(x) for x in median_interval([math.log(b / a) for a, b in zip(old, new)]))
    noise = math.exp(statistics.median(abs(math.log(a / b)) for pair in pairs for a, b in pair)) - 1
    size = max(ratio, 1 / ratio) - 1
    if len(rounds) == EARLY:
        low, high = (f(b / a for a, b in zip(old, new)) for f in (min, max))
        won = separation(rounds, name, higher_is_better)
        verdict = f"{size + 1:.2f}x {'better' if won > 1 else 'WORSE'}" if won != 1 and size >= min_effect else "not judged; use --full"
    elif low <= 1 <= high:
        verdict = f"no change shown; these rounds could miss {max(high / ratio, ratio / low) - 1:.0%}"
    elif size < min_effect:
        verdict = "too small to matter"
    else:
        better = (ratio > 1) == higher_is_better
        verdict = f"{size + 1:.2f}x {'better' if better else 'WORSE'}"
    return {"old": statistics.median(old), "new": statistics.median(new), "ratio": ratio,
            "low": low, "high": high, "noise": noise, "verdict": verdict}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--old", required=True, help="command for the version before the change")
    parser.add_argument("--new", required=True, help="command for the version after the change")
    parser.add_argument("--rounds", type=int, default=9, help="most rounds of four runs, at least 6; from 9 on, one bad round does no harm (default 9)")
    parser.add_argument("--warmup", type=int, default=1, help="runs of each version thrown away first (default 1)")
    parser.add_argument("--full", action="store_true", help="run every round, also when the result is clear after 3")
    parser.add_argument("--prepare", help="command run before every run, not timed: reset a fixture, drop a cache")
    parser.add_argument("--metric", help="regex with one group: a number the program prints about itself")
    parser.add_argument("--higher-is-better", action="store_true", help="for --metric, such as frames or requests per second")
    parser.add_argument("--file", action="append", default=[], help="file each run writes, compared as well (repeatable)")
    parser.add_argument("--ignore", help="regex removed from the output before comparing, such as printed timings")
    parser.add_argument("--min-effect", type=float, default=2.0, help="smallest change worth claiming, in percent (default 2)")
    parser.add_argument("--ok", type=int, action="append", help="exit code that counts as success (default 0, repeatable)")
    parser.add_argument("--shell", action="store_true", help="run the commands through the shell")
    parser.add_argument("--label", default="", help="name of this comparison in the log")
    parser.add_argument("--log", help="append the result to this file as one JSON line")
    args = parser.parse_args()
    args.ok = args.ok or [0]
    if args.rounds < 6:
        parser.error("fewer than 6 rounds cannot support a 95% interval")

    commands = {"old": args.old, "new": args.new}
    rounds, digests = [], {"old": set(), "new": set()}

    def measure(version):
        if args.prepare:
            subprocess.run(args.prepare, shell=True, check=True, stdout=subprocess.DEVNULL)
        result, digest = run(commands[version], args)
        digests[version].add(digest)
        return result

    for _ in range(args.warmup):
        measure("old"), measure("new")
    judged = "metric" if args.metric else "wall ms"
    began, stopped = time.perf_counter(), False
    while len(rounds) < args.rounds and not stopped:
        results = {"old": [], "new": []}
        for version in random.sample(["old", "old", "new", "new"], 4):
            results[version].append(measure(version))
        rounds.append({version: {name: [r[name] for r in runs] for name in runs[0]} for version, runs in results.items()})
        if len(rounds) == 1:
            minutes = (time.perf_counter() - began) / 60
            print(f"about {minutes * EARLY:.1f} min if the result is clear, {minutes * args.rounds:.1f} min if not", file=sys.stderr, flush=True)
        if len(rounds) == EARLY and not args.full:
            won = separation(rounds, judged, args.higher_is_better and judged == "metric")
            stopped = max(won, 1 / won) >= UNMISTAKABLE

    print(f"{args.label or 'old against new'}: {len(rounds)} rounds, both versions twice per round in shuffled order"
          + ("; stopped early, the result is clear" if stopped else ""))
    print(f"{'':9} {'old':>10} {'new':>10} {'new/old':>8} {'lowest-highest' if stopped else '95% interval':>15} {'noise':>7}  verdict")
    summary = {}
    for name in rounds[0]["old"]:  # wall, CPU, memory, then --metric
        row = compare(rounds, name, args.min_effect / 100, args.higher_is_better and name == "metric")
        if row:
            summary[name] = {key: round(value, 4) if isinstance(value, float) else value for key, value in row.items()}
            print(f"{name:9} {row['old']:10.1f} {row['new']:10.1f} {row['ratio']:8.3f} "
                  f"{row['low']:7.3f}-{row['high']:.3f} {row['noise']:6.1%}  {row['verdict']}")

    if len(digests["old"]) > 1:
        output = "UNSTABLE: the old command does not repeat its own output; use --ignore for the part that varies"
    elif digests["old"] == digests["new"]:
        output = "identical"
    else:
        output = "DIFFERENT: the new command does not print what the old one prints"
    print("output    " + output)
    if args.log:
        with open(args.log, "a", encoding="utf-8") as log:
            log.write(json.dumps({"label": args.label, "time": time.strftime("%Y-%m-%dT%H:%M:%S"), "old": args.old,
                                  "new": args.new, "rounds": len(rounds), "stopped_early": stopped, "output": output.split(":")[0],
                                  "results": summary}) + "\n")
    sys.exit(0 if output == "identical" else 2)


if __name__ == "__main__":
    main()
