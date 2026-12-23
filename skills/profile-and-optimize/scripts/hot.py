#!/usr/bin/env python3
"""Print the hottest functions of a CPU profile as text, so nobody has to open a viewer.

Reads .cpuprofile (Node, Bun, Deno, Chrome), Chrome traces with CPU samples, Firefox
Profiler JSON (samply, Python --gecko), speedscope JSON (py-spy, dotnet-trace) and
collapsed stacks (perf, async-profiler, bcc, Python --collapsed). Plain or gzipped.
Standard library only.

  python hot.py app.cpuprofile                 top functions by self time, with callers
  python hot.py out.txt --under handleRequest  only stacks that contain this function
  python hot.py out.txt --callers malloc       who asks for the time spent in it

self  = time in the function itself. total = that plus everything it called.
A function with high total and low self is the place to do less work.
"""
import argparse, collections, gzip, json, os, re, sys

IDLE = {"(idle)", "(root)", "(program)"}


def place(name, url, line):
    where = os.path.basename((url or "").split("?")[0])
    return f"{name or '(anonymous)'}  {where}:{line}" if where else name or "(anonymous)"


def from_nodes(nodes, samples, deltas):
    """V8 profile: a call tree and the node seen at each sample."""
    names, parents = {}, {}
    for node in nodes:
        frame = node["callFrame"]
        names[node["id"]] = place(frame.get("functionName"), frame.get("url"), frame.get("lineNumber", -1) + 1)
        if "parent" in node:
            parents[node["id"]] = node["parent"]
        for child in node.get("children", ()):
            parents[child] = node["id"]
    for index, leaf in enumerate(samples):
        weight = max(0, deltas[index + 1]) if index + 1 < len(deltas) else 0
        yield walk(leaf, parents, names), weight / 1000


def walk(leaf, parents, names):
    stack = []
    while leaf is not None:
        stack.append(names[leaf])
        leaf = parents.get(leaf)
    return tuple(name for name in reversed(stack) if name != "(root)")


def from_chrome_trace(events):
    chunks = collections.defaultdict(lambda: ([], [], []))
    for event in events:
        if event.get("name") == "ProfileChunk":
            data = event["args"]["data"]
            nodes, samples, deltas = chunks[event.get("pid"), event.get("id")]
            profile = data.get("cpuProfile", {})
            nodes += profile.get("nodes", [])
            samples += profile.get("samples", [])
            deltas += data.get("timeDeltas", [])
    if not chunks:
        sys.exit("This trace holds no CPU samples. Record it with the disabled-by-default-v8.cpu_profiler category.")
    for nodes, samples, deltas in chunks.values():
        yield from from_nodes(nodes, samples, deltas)


def from_firefox(profile, path, thread_filter):
    symbols = load_samply_symbols(path)
    shared = profile.get("shared", {})
    interval = profile["meta"].get("interval", 1)
    for thread in profile["threads"]:
        if thread_filter and thread_filter.lower() not in str(thread.get("name", "")).lower():
            continue
        strings = thread.get("stringArray") or shared.get("stringArray")
        stacks, frames, funcs, resources = (
            thread.get(table) or shared[table] for table in ("stackTable", "frameTable", "funcTable", "resourceTable"))

        def name_of(stack):
            frame = stacks["frame"][stack]
            func = frames["func"][frame]
            resource = funcs["resource"][func]
            if symbols and resource is not None and resource >= 0 and resources["lib"][resource] is not None:
                library = profile["libs"][resources["lib"][resource]]["debugName"]
                known = symbols.get(library, {}).get(frames["address"][frame])
                if known:
                    return known
            return strings[funcs["name"][func]]

        names = {stack: name_of(stack) for stack in range(len(stacks["frame"]))}
        parents = {stack: prefix for stack, prefix in enumerate(stacks["prefix"]) if prefix is not None}
        samples = thread["samples"]
        cpu = samples.get("threadCPUDelta")
        weights = samples.get("weight")
        for index, leaf in enumerate(samples["stack"]):
            if leaf is None:
                continue
            if cpu and any(cpu):
                weight = (cpu[index] or 0) / 1000
            else:
                weight = (weights[index] if weights else 1) * interval
            yield walk(leaf, parents, names), weight


def load_samply_symbols(path):
    """samply writes names to a file beside the profile: x.json.gz has x.json.syms.json or x.syms.json."""
    base = re.sub(r"(\.json)?(\.gz)?$", "", path)
    for candidate in (base + ".syms.json", base + ".json.syms.json"):
        if os.path.exists(candidate):
            with open(candidate, encoding="utf-8") as file:
                sidecar = json.load(file)
            strings = sidecar["string_table"]
            return {library["debug_name"]: {address: strings[library["symbol_table"][index]["symbol"]]
                                            for address, index in library["known_addresses"]}
                    for library in sidecar["data"]}
    return {}


def from_speedscope(profile):
    frames = [place(frame["name"], frame.get("file"), frame.get("line", "?")) for frame in profile["shared"]["frames"]]
    scale = {"nanoseconds": 1e-6, "microseconds": 1e-3, "milliseconds": 1, "seconds": 1000}
    for part in profile["profiles"]:
        factor = scale.get(part.get("unit"), 1)
        if part["type"] == "sampled":
            for stack, weight in zip(part["samples"], part["weights"]):
                yield tuple(frames[index] for index in stack), weight * factor
        else:
            stack, last = [], None
            for event in part["events"]:
                if stack and event["at"] > last:
                    yield tuple(stack), (event["at"] - last) * factor
                last = event["at"]
                if event["type"] == "O":
                    stack.append(frames[event["frame"]])
                else:
                    stack.pop()


def from_collapsed(text):
    for line in text.splitlines():
        stack, _, count = line.rstrip().rpartition(" ")
        if stack and count.isdigit():
            yield tuple(stack.split(";")), int(count)


def read(path, thread):
    try:
        with open(path, "rb") as file:
            data = file.read()
    except OSError as error:
        sys.exit(f"Cannot read the profile: {error}")
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    text = data.decode("utf-8", "replace")
    if text.lstrip()[:1] not in ("{", "["):
        return "samples", from_collapsed(text)
    profile = json.loads(text)
    if isinstance(profile, list) or "traceEvents" in profile:
        return "ms", from_chrome_trace(profile if isinstance(profile, list) else profile["traceEvents"])
    if "nodes" in profile and "samples" in profile:
        return "ms", from_nodes(profile["nodes"], profile["samples"], profile["timeDeltas"])
    if "threads" in profile:
        return "ms", from_firefox(profile, path, thread)
    if "profiles" in profile:
        return "ms", from_speedscope(profile)
    sys.exit("Unknown profile format. Supported: " + __doc__.split("Reads ")[1].split(". Plain")[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("profile")
    parser.add_argument("--top", type=int, default=15, help="functions to list (default 15)")
    parser.add_argument("--under", help="count only stacks with a function whose name contains this")
    parser.add_argument("--callers", help="list who calls the functions whose name contains this")
    parser.add_argument("--thread", help="only threads whose name contains this (Firefox Profiler format)")
    args = parser.parse_args()

    unit, stacks = read(args.profile, args.thread)
    own, total, callers = collections.Counter(), collections.Counter(), collections.defaultdict(collections.Counter)
    count = everything = idle = 0
    for stack, weight in stacks:
        if not stack or stack[-1] in IDLE:
            idle += weight
            continue
        if args.under and not any(args.under in frame for frame in stack):
            continue
        count += 1 if unit == "ms" else weight
        everything += weight
        own[stack[-1]] += weight
        for frame in set(stack):
            total[frame] += weight
        for frame in {stack[-1]} if not args.callers else {f for f in stack if args.callers in f}:
            first = stack.index(frame)
            callers[frame][stack[first - 1] if first else "(top)"] += weight
    if not everything:
        sys.exit("No samples left. Check --under and --thread, or record for longer.")

    print(f"{count:.0f} samples, {everything:.0f} {unit} busy" + (f", {idle:.0f} {unit} idle" if idle else ""))
    if count < 300:
        print("WARNING: too few samples to rank anything but the top one or two. Record for longer or repeat the work.")
    if args.callers:
        if not callers:
            sys.exit(f"No function contains '{args.callers}'. Built-ins are often charged to the function that calls them.")
        for frame, by in sorted(callers.items(), key=lambda item: -sum(item[1].values()))[:args.top]:
            print(f"\n{100 * sum(by.values()) / everything:5.1f}%  {frame}")
            for caller, weight in by.most_common(8):
                print(f"   {100 * weight / everything:5.1f}%  from {caller}")
        return
    print("\n self%  total%  function")
    for frame, weight in own.most_common(args.top):
        main_caller = callers[frame].most_common(1)[0][0]
        print(f"{100 * weight / everything:6.1f} {100 * total[frame] / everything:7.1f}  {frame}   <- {main_caller}")
    outer = [(frame, weight) for frame, weight in total.most_common() if own[frame] < 0.1 * weight and weight < 0.98 * everything]
    if outer:
        print("\ntotal%  functions that mostly wait for what they call")
    for frame, weight in outer[:args.top // 2]:
        print(f"{100 * weight / everything:6.1f}  {frame}")


if __name__ == "__main__":
    main()
