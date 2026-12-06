# YouTube talking video: which way finds the moves best?

Simulation (`trial.py`, 2000 made-up videos each: 3-8 moves of 20-60 s, 20-90 s of talking between, human tap delay):

| Method | Taps | Watch (s) | Clean demos* | Loop length |
|---|---|---|---|---|
| Paste the description's chapters | 0 | 0 | 37%** | 40 s |
| Tap start and end, 1x | 11 | 359 | 100% | 40 s |
| Tap start and end, 2x | 11 | 179 | 95% | 40 s |
| One tap, loop next 30 s, 2x | 5.5 | 179 | 78% | 30 s |
| **One tap, loop next 10 s, 2x** | **5.5** | **179** | **100%** | 10 s |
| One tap, loop next 10 s, 1x | 5.5 | 358 | 100% | 10 s |

\* a saved loop is clean when it is at least 5 s (one rep) and 90% inside the real move (no talking).
** assumes 60% of videos list chapters (an assumption, not measured: we do not read YouTube pages). Exact when present.

Why one tap wins: the saved clip loops, so a short slice of a move shows the move just as well as the whole of it, but a long
slice runs into the talking. One tap costs half the taps, and the early or late tap lands inside the move.

## Decision (mix of the best parts)
1. Paste chapters if the video has them: zero taps, exact (kept as the first, optional step).
2. Otherwise **watch at 2x and tap "Add this move"**: one tap = a silent loop of 5, 10 or 20 s (10 default).
3. "I'll mark the end" for the few moves where the person wants the exact length.
4. Every move can still be fine-tuned (start/end boxes), renamed, tagged and given the person's own sets, reps or seconds.
5. "It's all workout" keeps the whole video as one move.
In the workout the person never sees the video: only the silent loop of that move, at their own pace.
