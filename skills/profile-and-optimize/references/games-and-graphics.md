# Games, animation and graphics

Contents: what to measure, conditions, CPU or GPU, stutter, looks, Godot, Unity, Unreal, games in the browser, Windows frame capture.

## What to measure

An average frame rate hides stutter. A 30 ms frame every 100 frames still reads as hundreds of frames per second.

- Record the time of **every frame yourself** and work out median, 95th and 99th percentile, maximum, and hitch time: milliseconds beyond the frame budget, per second of play. Under 5 ms per second is good; from 5 to 10, players notice. Built-in counters are often averages or maximums over a second and are useless for percentiles.
- "1% low" has more than one definition. Say how you calculated it.
- Measure first-time events separately: the first rain, the first enemy, the first time a screen opens. They stutter once and hide in every average.
- Also: load time, memory after ten scene changes, draw calls, and objects created per frame.

Print these numbers from a scripted run, one per line, and let `ab.py --metric` compare the builds.

## Conditions

- Use a release export, never the editor. Same scene, camera path, random seed and resolution. A recorded input or a fixed camera path makes the best benchmark.
- Turn V-Sync and frame caps off, or keep the same cap for both builds. Under a cap the GPU slows its clock and its measured time goes *up*.
- Keep the window visible. Minimized windows may draw nothing.
- **A reading of zero usually means "not measured".** Headless runs report no draw calls and many systems have no GPU timer.
- Software rendering is fine for checking that a picture is right, not for timing.
- Phones slow down as they heat up. Run for ten minutes and compare the first with the last.

## CPU or GPU

Shrink the window to a quarter. If frames get much faster, the GPU's pixel work is the limit: overdraw, transparency, full-screen effects, resolution. If nothing changes, it is the CPU or the number of draw calls. Fix only the side that limits you; the other gives nothing.

## Stutter

Usual causes, in the order to check them:

1. Shaders compiled on first use. Draw every material and effect once, on screen, behind the loading screen.
2. Files loaded or decoded on the main thread. Load ahead, in parts.
3. Many objects created or freed at once. Reuse them, or spread the work over several frames.
4. Garbage collection. Stop allocating in per-frame code.
5. One rare event that recomputes everything. Recompute what it touched.

Moving work to another thread helps only where threads exist. Many web exports have one thread, and there the "worker" runs on the main thread. Split the work over frames instead.

## Looks

Same picture is part of same behavior. Take screenshots at fixed moments with a fixed seed. Compare two captures of the *old* build first, to learn how much it varies by itself, and set the limit just above that. Then compare old with new by the number of changed pixels, per tile as well as overall: a 64-pixel hole in a full-HD picture still scores 0.998 in SSIM. Look at the pictures yourself, at the size players see. `flip`, `odiff` and Playwright's screenshot comparison all work from the command line.

## Godot

- Time frames with `Time.get_ticks_usec()` in `_process`. `Performance.TIME_PROCESS` is the *maximum of the last second*, updated once a second, and `--print-fps` is a mean.
- Function times as text, debug build only: `godot -d --profiling --path DIR --quit-after 2000`, with input closed and a time limit, since an error opens a prompt. Each block shows one frame per second, so look at many.
- Useful flags: `--disable-vsync`, `--resolution 1280x720`, `--fixed-fps N`, `--gpu-profile`, and `--write-movie out.png` for exact frames. `--benchmark` times only the editor's startup.
- Render times: `RenderingServer.viewport_set_measure_render_time(rid, true)`, then `viewport_get_measured_render_time_cpu` and `..._gpu`. The Compatibility renderer has GPU times only on desktop OpenGL.
- `MEMORY_STATIC` and the orphan node count read 0 in release builds. Look for leaks in a debug build.
- The Compatibility renderer has no shader precompilation. Draw each material once while loading.
- Typed GDScript runs faster than untyped. Hot loops over nodes, new arrays in `_process` and redraws of an unchanged interface are frequent causes.
- A plain launch writes the player's save. Give benchmark runs their own user data folder.
- Web size: a custom export template without unused modules, and packs loaded later.

## Unity

- Profile a player, not the Editor. `-profiler-enable -profiler-log-file p.raw -profiler-capture-frame-count 600`.
- From script: `ProfilerRecorder` for main thread time, `GC Allocated In Frame` and draw calls. `FrameTimingManager` has no GPU time on the web, and release players must switch it on.
- Tests: `Unity -batchmode -runTests -projectPath P -testResults r.xml -perfTestResults p.json` with the Performance Testing package. Adding `-quit` ends it before the tests finish. `Measure.Frames()` measures half a second by default, too short for stutter.
- `-nographics` measures no rendering.
- With the SRP Batcher, use separate materials and few shader variants. `MaterialPropertyBlock` takes an object *out* of the batcher; it is meant for the built-in pipeline.

## Unreal

- Record with `-trace=cpu,frame,bookmark,loadtime`. Export with `UnrealInsights.exe -OpenTraceFile=F -NoUI -AutoQuit -ExecOnAnalysisCompleteCmd="@=export.rsp"`, where the file holds commands such as `TimingInsights.ExportTimerStatistics`. It can fail without a message, so check that the output exists.
- `stat unit` tells which of game thread, render thread and GPU is the limit.

## Games in the browser

- Headless Chrome renders in software unless you pass `--enable-gpu`. Read `UNMASKED_RENDERER_WEBGL` and report it.
- Hidden tabs stop drawing. WebGL gives no GPU times in most engines, so use the distances between `requestAnimationFrame` calls.
- Load time is part of performance: compressed size of the first download, time until the player can act on a 20 Mbit/s line, and the memory of a phone. Load later content later.
- Test in Safari and Firefox as well when a fix depends on how the browser compiles shaders.

## Windows frame capture

`presentmon --process_name game.exe --output_file f.csv --delay 5 --timed 30 --terminate_after_timed --no_console_stats`. It needs administrator rights or the "Performance Log Users" group. Column names differ between versions, so read the header.
