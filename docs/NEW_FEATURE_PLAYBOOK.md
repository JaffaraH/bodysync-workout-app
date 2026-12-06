# Playbook: how we add or change anything

Written because the same loop kept paying off: **research, try several ways on throw-away data, pick (or mix) the best, build it
on the shared templates, then try to break it before showing it.** Follow it in this order.

## 1. Before coding
1. **Say what the person does in taps.** "Paste link, Save, Start" is a design; "a form with six fields" is not. If it can't be
   done in a couple of taps, it isn't ready (owner's rule).
2. **Search first.** Official docs, then forum threads and reviews of people who struggled with the same thing. Write the
   finding (and the link) in `PROJECT_STATE.md` DECISIONS. Never code by trial and error against the real app.
3. **Look for something that already exists** in this repo (table below) before writing anything.

## 2. Try it: a simulation, not a guess
- Make 2 to 4 candidate methods (or invent your own) and a small **trial** under `experiments/<name>/` with data that has a known
  right answer (made-up videos with known cut times, saved HTML, real pasted links).
- Tune on some examples, **score on held-out ones**, and report precision and recall, not "it looked fine".
  Example: `experiments/segment_trial/` (6 methods, the winner mixed two ideas).
- Mix and match is allowed and expected. Keep the table of what lost, and why, in the trial's README.

## 3. Build on the templates (one way to do each thing)
| Need | Use | Where |
|---|---|---|
| Any exercise the person adds, from any source | `make_custom(...)`: library muscle + equipment, personal `tags`, `source`, optional `link` | `exercise_data.py` |
| Tags for an imported move | `tagger.tag(name, hint, library)`: copies a lookalike, else keywords, else asks | `tagger.py` |
| Search / filter exercises | `exercise_picker.search` (Muscle, Body area, Equipment, Your tags...) | `exercise_picker.py` |
| Classify and sanitise a pasted address | `video_links.classify`, `link_meta.canonical` | `video_links.py`, `link_meta.py` |
| Fetch anything from the internet | `page_import.fetch` (public hosts only, every redirect re-checked, size caps) | `page_import.py` |
| Two buttons side by side | `ui.pair` | `ui.py` |
| Ask for a name / confirm a removal | `ui.name_dialog`, `ui.confirm_dialog` | `ui.py` |
| **Any removal** | `ui.offer_undo(label, restore)` + `ui.undo_bar()` (30 s to bring it back) | `ui.py` |
| Show a move's media | `ui.link_demo(ex)` first (other site's player), else `ui.demo(...)` | `ui.py` |
| Text typed by a person shown as Markdown | `ui.md_escape` | `ui.py` |

If you write the same thing twice, stop and turn it into a template (a function with a docstring showing how to call it), then add
a row above.

## 4. Code style (so anyone can read it)
- Every module starts with a docstring saying **what it is for and what it must never do**. Every non-obvious function has a
  docstring and the *why* in a comment, not the *what*.
- Pure logic (no Streamlit, no network) in its own module so it can be tested; screens only call it.
- Plain-language messages for every failure. No raw exceptions on screen. Never block a person on a name: suggest one.

## 5. Try to break it (before the owner sees it)
- Add the new input path to `tests/test_crack_it.py`: hostile, huge, random and empty input must never raise and never get through.
- Network code gets a **fake session** test (no internet in tests). Check redirect-to-private, wrong content type, huge body, loops.
- Damaged saved data must never crash a workout (see `link_meta._int`).
- Run `.venv/bin/python tests/run_all.py`. It must print **ALL CLEAN**.

## 6. Check the flow and the design in a browser (phone width, 375 px)
Follow `docs/DESIGN.md` Design check, then walk the real path with the real examples the owner gave:
- Count the taps from "I have a link/video" to "I'm doing the workout". More than ~4? Simplify.
- Does every Back/Cancel land where the person expects? Is there an Undo for anything destructive?
- Empty, loading, error and "too many" states all say something kind and clear.
- Fixed bottom bars: the hosted app has an overlay at the bottom (NAV-01), keep key actions in the page, not pinned.

## 7. Finish
Update the row in `PROJECT_STATE.md`, add one LOG line (what was verified, what was not), tell the owner what is not covered.
Never commit unless asked.
