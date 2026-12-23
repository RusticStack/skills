---
name: profile-and-optimize
description: Profile a program to find what really makes it slow, fix that without changing behavior, and prove every gain against the old build. Use when something is slow, stutters, starts or builds slowly, downloads too much, or uses too much CPU, memory, battery or disk, and when asked to optimize, speed up or profile an app, game, website, query, test suite or build, even when the fix looks obvious.
argument-hint: "[optional path, workload or symptom]"
metadata:
  version: "2.0"
---

Find what the program really spends its time and memory on, fix that without changing what it does, and prove each gain against the old build on the same machine.

Guessing from the code fails more often than it feels like it does. In published tests, most of what experts gained sat in functions the agents never touched, and more than half of the agents' working "optimizations" showed no measurable speedup. So measure first, and keep a change only when a measurement says so. Finding out that the time goes somewhere you cannot change is a valid result, if you measured it.

**Rules for the whole run**

1. **Keep the old build and run old and new against each other, alternating.** Numbers from an hour ago prove nothing on a machine that also does other work.
2. **Behavior stays identical:** output, order, ties, precision, error handling, visual quality, security checks, and what is still there after a crash or power cut. Doing less of what the user gets is a regression, even when the report mentions it.
3. **No gain that exists only in the benchmark:** no branch for its input, no result kept between repeats, no weakened test, lint or safety flag, no changed input.
4. **A cache needs a complete key, a way to go stale and a size limit.** Equal size and timestamp do not prove that a file is unchanged. A failed read is not an empty result.
5. **Keep a run log** in your scratch folder, outside the repository: decisions, benchmark commands, and each attempt with its result or "do not retry X, because Y". Write the attempt down before you edit. Read the log first after any interruption.
6. **The first gain is not the end.** Go on until a stop condition in section 3 is met.

**0. Set the run up**

- Uncommitted changes belong to the user. Leave them alone and work in a separate worktree. If they touch the code in question, ask.
- Run the build, lint and tests, and repeat the tests to see which ones are flaky. Report failures that were already there.
- See which profilers are installed. Ask before you install anything, need administrator rights, or change power or antivirus settings.
- Ask once, before editing, and only what you cannot find out: which workloads matter, and whether new dependencies, threads or format changes are allowed. If the user has already told you to go ahead, take the careful option, say which, and go on.

**1. Build a benchmark that deserves trust**

- Run what the user runs, on the shipping build, with input of realistic size and shape. Use a small, a typical and a large input, because a change can help one and hurt another. Put one more input aside for section 4.
- Keep it short. For daily use, choose an input that the old build finishes in one to three seconds and that has the same hot functions as the large one. Run the large one at the start, when a change is meant for it, and at the end.
- Measure what the user feels: time to finish, startup, the slowest frames, peak memory, size. Keep the first run apart from repeated runs.
- Compare the old build with itself: `python scripts/ab.py --old "CMD" --new "CMD"` (in this skill's folder). It must find no change. If the gains you hope for are smaller than its noise, give each run more work, add rounds, or count something the clock cannot blur: instructions, allocations, queries, draw calls, bytes.
- Check that the hot functions in the benchmark are the ones that are hot in real use.

`references/measuring.md` covers noisy machines, first runs, warm-up, compiler settings and Windows.

**2. Find the bottleneck**

- Record a profile of the benchmark. The commands are in `references/profilers-by-stack.md`; for games and anything with frames, in `references/games-and-graphics.md`.
- Read a digest, never the raw file: `python scripts/hot.py PROFILE` lists the hottest functions and their callers for most formats.
- Check that the profile is real: enough samples, the right process, readable names, not mostly startup.
- When CPU time is far below elapsed time, the program is waiting on disk, network, locks or child processes. A CPU profile will not show it; trace the waiting.
- Rank by share of the total. Something that takes 5% can never give back more than 5%. Write that ceiling next to each item.
- For each top item, name at least two fixes at different levels: not doing the work, or doing it once, higher up; a better algorithm or data layout; cheaper code at the bottom. Take the highest one that keeps behavior. `references/optimization-playbook.md` lists fixes by cause.

**3. Change, prove, keep or undo**

For one change at a time:

1. Log the idea, the expected gain and the files.
2. Find the tests that run those lines. If there are none, first write one that compares old and new results on ordinary and odd input: empty, single, huge, ties, duplicates, Unicode, negative zero, errors, cancellation. Save the old build's results once and compare with the saved copy, in one process where you can.
3. Make the smallest change that tests the idea.
4. Run those tests, then `ab.py` with the last build you kept as old. The original is for section 4: comparing every step with it takes longest and hides what this step did. Make sure the new code really ran.
5. Keep it if the whole interval shows a gain that is worth the added complexity. Otherwise undo it and log why. After two failed attempts at the same bottleneck, move on.
6. Save each kept change on its own: a commit if the user allows commits, otherwise a patch file.
7. Profile again, because the shares have moved. Log the new top item, its ceiling and what you would try.

Stop when what is left sits in code you cannot change and you have measured that, when the next step needs the owner's decision, or when two bottlenecks in a row gave nothing. Until then, take the next item.

With three or more independent bottlenecks and subagents available, read `references/parallel-lanes.md`.

**4. Prove the result**

- Run the full checks in every configuration you can.
- Compare the original build with the final one on every workload, including the input you put aside and the ones you did not try to improve. Look at time, peak memory, size, startup, and CPU use at rest.
- If the change can be seen, compare images. If it writes files, compare them.
- Remove what you made: scratch files, fixtures, worktrees, processes you started. Ask before you delete anything else.

**5. Report**

Lead with the before and after table: workload, old, new, gain with its interval, measured on which build and machine, and whether the machine was busy. Then, briefly:

- What changed and why, with files.
- What got worse, such as memory, size or complexity.
- What you tried and dropped, and why.
- What you could not measure.
- What is left, with its ceiling, and what it would take.
- Bugs you found and did not fix.

Every number comes from a run in this session. An estimate is called an estimate.
