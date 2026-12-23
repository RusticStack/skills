# Several bottlenecks at once

Use this when at least three bottlenecks don't depend on each other and you can start subagents. For one or two, working alone is faster: each lane has to learn the code, build it and measure.

**You keep** the baseline, the ranking, the reviews, the merges and the final measurements. **A lane gets** one area and its bottlenecks.

## Before you start the lanes

1. Take the baseline and rank it yourself. Lanes without a measured target go looking for something to do.
2. Divide by files, so that no two lanes edit the same one. Shared files belong to a single lane, and the others send it a patch.
3. Give each lane its own worktree, *from the commit you want*. Check with `git log -1` in each: tools often start from the remote's main branch instead of your latest local commit.
4. Give each lane its own build folder, ports, user data and scratch folder. Check disk space for all of them together.

## What every lane is told

- The bottleneck, its numbers and the exact benchmark command.
- The rules from the top of `SKILL.md`, word for word, and what must stay identical in this project.
- Which files it owns, and that it must not touch others, push, or end processes it didn't start.
- To compare against the common baseline build with `ab.py`. Other lanes are running, so only alternating runs count.
- To run only the tests for its area. You run the full suite.
- To return: each kept change as its own commit, the table of numbers, the attempts it dropped and why, and whatever it found but didn't fix.

## When a lane is done

- Read the diff before you merge it. Look first at what could break silently: caches, file formats, crash safety, locking, order of results.
- Doubt anything that a second lane contradicts. One lane may prove that a shortcut is unsafe which another one just used.
- Merge one lane, run the tests for its area, then merge the next.

## At the end

With all lanes stopped, repeat every measurement with the original and the merged build. Gains measured in separate lanes don't add up. Report the final numbers, and mark any that only a lane measured. Then run the full suite and remove the worktrees and branches.
