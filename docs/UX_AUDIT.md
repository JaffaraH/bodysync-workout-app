# UX audit: every page and flow (December 2026)

Sources: the owner's own walk-through of the app on a laptop (the long audit message) plus my phone-width walks.
Ratings are out of 5 for "a new person gets it done without help". **Fixed** = changed in this round. **Open** = still to do.
Order of work is at the bottom.

## Flows

| Flow | Rating | What works | Gaps |
|---|---|---|---|
| Onboarding | 3.5 | Short, every answer says what it changes | Not re-walked this round |
| Home | 3 | Today's workout card is strong | Day circles do nothing when tapped. Cards under it ("Plan your week") are visually flat next to the hero. The title and button both say "plan my week". Whole card should be tappable, not only the button. **Open** |
| Doing a workout (reps) | 3 | Clear set, rest, up next | After "Done with set" a laptop stayed scrolled halfway down. **Fixed** (scrolls to top). Time sits left, End far left, Pause is far from sets: rearrange. **Open** |
| Doing a hold (plank, dead hang) | 2.5 → 3.5 | Clock, chime | Seconds the person set did not drive the clock. **Fixed** (a "Hold for (seconds)" box the clock follows). Skill holds use a different layout than workout holds. **Open** |
| Ending a workout | 2 → 3.5 | Saves sets | A workout left open for days was saved as 13,708 minutes with no way to change it. **Fixed** (length box; a long clock is replaced by a sensible guess and flagged) |
| Messages / pop-ups on a laptop | 2.5 → 3 | Good visuals | Toasts hugged the left corner. **Fixed** (centred on laptop). The big "workout complete" pop-up position: **Open** |
| Create a playlist | 3.5 | Pick, then edit, then create | Picker crashed for two custom exercises with the same slug ("duplicate key"). **Fixed**. Custom exercise can now switch Reps/Seconds inside the playlist editor. **Fixed** |
| Create your own exercise | 3 | Photo, GIF, tags | "Your tags" is unexplained and empty for a new person. **Open**: say "Optional labels like home or warm-up" and offer the common ones |
| Add many GIFs at once | 3 | One card at a time | Name, muscle, equipment repeat for each. Needs "same muscle / equipment for the rest". **Open** |
| Import: YouTube | 3 → 4 | Watch and tap, loops | Loop restarted the whole video, not the move. **Fixed** (plays from the move's start). Marking was a bare tap: now Start / End buttons beside editable times, per-move edit, play, remove with Undo. **Fixed** |
| Import: Pinterest / Instagram / Facebook / TikTok | 1 → n/a | none | Cannot play or cut those videos. They now get a plain "no" and the screen-recording route. **Fixed** |
| Import: own video | 3 → 3.5 | Auto cuts, exact times, progress bar | Only the first 3 minutes were analysed, so a 30-minute video was stranded. **Fixed**: "Look from (m:ss)" scans any stretch; typed times work anywhere. Still **Open**: video on top while reviewing each move, "next move" flow, editing a saved video move later keeps no link to the source |
| Import: tags | 3 → 3.5 | Each tag explains itself | "Use these for every move" button added. **Fixed** (not yet walked in a browser) |
| Warm-up / cool-down | 2 → 3.5 | Uses your own playlists, Change button | Done earlier this session |
| Skills | 3 | Ladder, drills | Warm-up rows showed an icon although the moves exist: now looks up names ignoring capitals. **Fixed**. "Dead hang" had no demo (showed a pull-up): added a Dead Hang entry using the hang pose. **Fixed**. Skill practice and workout are separate: cannot put "skill then upper body" in one session. **Open** |
| Plan your week | 2 | Saves | A long form. Walking and other extras are at the bottom, out of sight. Edit/swap links appear only for some days. Should be a week strip: tap a day, see its workout with pictures, change it. **Open** |
| Combining work in one day (leg day then treadmill, skill then workout) | 1.5 | n/a | Not possible today. **Open**, biggest gap |
| Cardio: incline walk, intervals | 2 | Walk clock | The picture should not sit in the workout screen. Needs a top timer ring, adjustable speed/incline, logged pace, and a simple walk/run interval timer (N rounds, each walk + run, current round highlighted). **Open** |
| Library | 3 | Playlists and folders | Three buttons are not grouped by importance. Section spacing. **Open** |
| Exercise library | 3 → 3.5 | 950 moves, search | Wordy intro, rare "check for updates" button above the list. **Fixed** |
| Progress | 3.5 | Clear empty state | Not checked with real history this round |
| Nutrition | 3 → 3.5 | Protein target, meals, no outside service needed | The "AI isn't set up" card filled the screen. **Fixed** (quiet optional line). Recipe search sent a wrong protein filter. **Fixed**. Not run with a real AI key |
| FitBuddy AI | 3 | Plans only from the library, checked before saving | Read, not run (no key here). Shares the same quiet AI notice now |
| You page | 2.5 → 3.5 | n/a | Progress / Library / Nutrition / FitBuddy were tiny links. **Fixed** (tap rows with a line each) |

## Principles used (what "good" means here)
1. One obvious next step per screen; the rare thing goes lower.
2. Every automatic choice has an editable twin right beside it (tap a button, or type the number).
3. Anything removed can be undone for a few seconds.
4. Say *why* (tags) and say *no* clearly (sites we cannot use) rather than doing something half-useful.
5. Same look for the same thing: picture of the move, not a stand-in image.

## Order of work (not yet done)
1. Mix and match in one day (skill + workout + walk) and a week strip for Plan your week. Same data, new layout.
2. Cardio screen: top timer ring, speed and incline you can change and save, walk/run interval timer.
3. Video review: video on top, one move at a time with Next, source link kept so a saved video move can be edited later.
4. Home: tappable days and cards, one plan-my-week prompt.
5. Workout screen: Pause beside sets, time centred, End kept apart; skill and workout holds share one layout.
