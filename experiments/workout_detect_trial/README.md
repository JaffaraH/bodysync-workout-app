# Trial: workout parts vs talking parts (no AI)

Question: in a talking-heavy video, can the app tell which parts are real workout moves, so they come pre-ticked?
Method: SIGNAL-LEVEL simulation (motion energy per frame built from labelled parts: talk, reps with a steady beat, a held
pose, b-roll, one demo rep). 200 made-up videos per world. Not pixels, not real footage: it shows which idea survives
harder conditions, not real accuracy.

Research behind the idea: RepNet (Google, 2020) counts repeats from how a video repeats itself; a motion-type paper puts
push-ups and exercise under "periodic" and talking under "local" motion; frame-difference peaks are used for sports phases.
No published benchmark for this exact combination was found.

Methods: A energy only; B steady beat only (autocorrelation of motion energy, 0.8-4 s lag); C beat + energy;
D beat + energy + at least 2 s long; E/F/G relative-to-the-video variants.

| method | easy world prec / recall | hard world prec / recall (camera shake, big gestures, weaker reps) |
|---|---|---|
| A energy only | 0.70 / 0.90 | 0.29 / 0.60 |
| B beat only | 0.61 / 0.68 | 0.51 / 0.68 |
| C beat + energy | 0.74 / 0.68 | 0.54 / 0.66 |
| D beat + energy + length | 0.77 / 0.61 | 0.63 / 0.61 |
| G beat OR strong energy | not run | 0.64 / 0.57 |

Reading: energy alone looks fine only when talking is calm; it collapses when it is not. The steady-beat check is what holds up.
D is the pick: best precision in both worlds. Even so about 1 in 3 suggested parts is wrong and about 4 in 10 real moves are
missed in the hard world, and a held pose (plank) or a single shown rep can never be found by motion. So it can only SUGGEST:
every part stays visible, one tap to tick/untick, nothing is thrown away.
Unproven: real footage. Needs a real recording to confirm before shipping.

## Second round: real pixels (pixel_trial.py)
Workout parts = 57 REAL exercise GIFs (the owner's own saved clips, read locally, not copied); talking parts = synthetic
talking heads (no real talking footage was available). Thresholds tuned on half the clips, scored on the other half.
Result: precision 0.55 / 0.43 (easy / hard), recall 0.30 / 0.33, whole moves found only 15-22%.
The signal-level numbers above did NOT survive real pixels (real reps move a small part of the picture, GIFs have few reps).
DECISION: not shipped, not wired into the app (workout_hint.py lives here). It would pre-untick real moves. Manual times
(and the person's screen recording) stay the way; revisit only with real talking-heavy footage.
