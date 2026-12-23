# Optimization playbook

Fixes by cause. Find your measured bottleneck in the first table, then read that section. Nothing here is a reason to change code that isn't hot.

| The profile shows | Read |
| --- | --- |
| The same function called very often, or results nobody uses | 1 |
| Time grows faster than the input | 2 |
| Allocation, copying or garbage collection near the top | 3 |
| Little CPU use, much waiting; many small reads, queries or processes | 4 |
| One core busy, the rest idle; the window freezes | 5 |
| Layout, rendering, draw calls, many nodes | 6 |
| One tight loop with nothing left to remove | 7 |

Work from the top: a fix in section 1 often makes the lower ones unnecessary.

## 1. Do less

- **Recompute only what changed.** Give inputs a version number and compare it, or update just the part that was touched. One purchase, keystroke or message rarely changes everything.
- **Don't produce what nobody reads:** names that are never printed, columns that are never shown, rows off screen, logs that are switched off.
- **Lift work out of the loop:** compile the pattern, open the file, look up the setting once.
- **Stop early** when the answer is known.
- **Wait for events instead of polling.** Stop timers when nothing is active or visible.
- **Cache last,** and only with a complete key, a way to go stale, and a limit. Content decides whether something is unchanged: a write through a memory map can leave size and timestamp as they were. Where that is too slow, say what could go wrong and let the owner decide. Never cache a failure as an empty answer.

## 2. Better algorithm

- Replace a search inside a loop with a map or a set, or sort once and walk both lists together.
- Look for hidden quadratic work: adding to a string or the front of an array, `contains` on a list, removing from the middle, a growing regular expression, counting all children for every node.
- Neighbors in space: a grid or a tree instead of all pairs.
- Only the largest few: a heap or a partial selection instead of a full sort. Mind how ties are ordered.
- Radix or counting sort can win for many numeric keys. Prove order on ties, negative zero and NaN.
- Read a large text once and keep offsets, instead of splitting it into many strings.

## 3. Less memory traffic

- Add up while reading instead of building a list and then adding it up.
- Reuse a buffer across iterations. Reserve the size when it is known.
- Borrow a slice instead of copying. Copy only the few items that need unescaping or changing.
- Keep what the loop reads side by side: arrays of numbers instead of objects full of pointers.
- For undo and history, store the difference instead of a copy.
- In per-frame code, aim for no allocation at all.

## 4. Fewer trips

- **One transaction for many writes.** A durable write per row is a very common reason for a "slow database". But a single commit at the end loses everything when the program is killed halfway, where the old one kept the rows so far. Commit every second or so: that keeps nearly all of the gain and loses at most a second of work. Also commit when an error or a cancellation ends the loop. Check it by killing the program halfway.
- One query for many rows instead of one per row. Add the index the plan asks for, and check what it costs on writes.
- Call the library instead of starting a program per item. Starting a process takes tens of milliseconds on Windows.
- Cross language or process borders with whole blocks, not single items.
- Buffer small reads and writes. Write large output straight to its file.
- **Match the number of parallel requests to the device.** A solid-state drive or a remote service serves many at once, a hard disk doesn't. Measure on each kind.
- Don't compress data again that is already compressed.
- Return large results in pages, with the total and a way to ask for the rest. Never cut them silently.

## 5. More cores

- First remove waste. Eight cores doing useless work are still wasteful, and they use more power.
- Move file reading, decoding and long calculations off the thread that draws. Some platforms have no other thread; there, split the work into short steps.
- Give each worker its own totals and join them at the end. Shared counters and locks eat the gain.
- Keep the order of results and of errors the same as before. Test with one worker, with many, and with more items than workers.
- Split text only where a record really ends. A quote or a comment can run across the split.
- Measure total CPU time too, and test on a machine with few cores if users have them.

## 6. Interfaces and rendering

- Build only the rows, pages or cells on screen, plus a few.
- One shared menu, tooltip or dialog, created when it opens, not one hidden copy per row.
- Read all layout values first, then write. Alternating between them forces a new layout each time.
- Keep heavy views alive when users switch back and forth, and watch the memory.
- Redraw the parts that changed.
- Fewer materials and textures, atlases, and instances of the same mesh reduce draw calls. What breaks batching depends on the engine: see `games-and-graphics.md`.
- Show something useful first and load the rest afterwards. Don't let it move under the user's finger.

## 7. Tight loops

- Look at what the compiler could not do: bounds checks, calls through pointers, conversions between text encodings, slow division.
- Prefer code that the compiler can vectorize by itself to hand-written vector code. If you write it by hand, keep a plain version, test one against the other, and check at run time what the CPU supports.
- Compiler settings are in `measuring.md`.

## What goes wrong

- **Different results in rare cases:** order of ties, rounding, `-0.0`, NaN, empty input, non-ASCII text, very large input, errors halfway.
- **The gain moved somewhere else:** faster now, but with a long pause later, more memory, a slower first run or slower writes.
- **Faster at one size only.** Setup costs can make small inputs slower. Check all three sizes.
- **The new code never ran,** because of an old build, a flag that was off or a cache. An unchanged program file is a sign.
- **A lock or safety copy ate the gain.** Measure the finished change, not the prototype.
- **Fast here, slow there.** File systems, process start and memory differ between systems. Test each one you ship for, or say that you didn't.
