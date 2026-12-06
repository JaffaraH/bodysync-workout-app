"""Which warm-up (or cool-down) to offer: the person's own playlist when they have one that fits, else the built-in one.

Pure functions, no Streamlit, so every rule can be tested. The rules, in order:
  1. A choice the person made before for this kind of day ("upper" warm-up) wins, if that playlist still exists.
  2. Otherwise a playlist that looks like a warm-up (its name, or the name of the folder it is in, says warm / cool / stretch)
     AND names the body area of today's workout (upper, lower, shoulder, leg...).
  3. Otherwise a warm-up playlist with no area in its name, but only when there is exactly one (then it is clearly "the" one).
  4. Otherwise nothing: the built-in list is used. Their own playlist never replaces it silently when we are unsure.
Whatever is offered, the person can switch to any playlist they have, warm-up-looking ones listed first.
"""
import re

# Words that say which body area a playlist is for. "full" also covers a playlist that names no area at all, see pick().
AREA_WORDS = {
    "upper": ("upper", "arm", "shoulder", "chest", "back", "push", "pull", "neck", "wrist", "tricep", "bicep"),
    "lower": ("lower", "leg", "glute", "hip", "squat", "quad", "hamstring", "calf", "calves", "ankle", "knee"),
    "full": ("full", "whole", "total", "all body", "everything"),
}
PHASE_WORDS = {"warmup": ("warm", "prep", "activation", "mobility"), "cooldown": ("cool", "stretch", "recovery", "relax")}


def _words(text):
    return re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())


def _has(text, words):
    t = " " + _words(text) + " "
    # whole-word starts so "arm" matches "arms" but not "warm"; multi-word entries match as phrases
    return any(re.search(r"(?<![a-z0-9])" + re.escape(w), t) for w in words)


def looks_like(playlist, folder_name, phase):
    """Does this playlist (or its folder) read as a warm-up / cool-down?"""
    return _has(playlist, PHASE_WORDS[phase]) or _has(folder_name, PHASE_WORDS[phase])


def area_of(playlist, folder_name=""):
    """The body areas a playlist's name mentions (a set; empty when it names none). Only the playlist's own name counts,
    because a folder called 'Warm-ups' says nothing about upper or lower."""
    return {a for a, ws in AREA_WORDS.items() if _has(playlist, ws)}


def candidates(playlists, folder_of, phase, area):
    """(fitting, others): playlists that look like this phase, best area match first, then every other playlist.
    folder_of(name) -> the folder's name or ''."""
    looks = [p for p in playlists if looks_like(p, folder_of(p), phase)]

    def rank(p):
        a = area_of(p)
        return (0 if area in a else 1 if not a or "full" in a else 2, playlists.index(p))
    looks.sort(key=rank)
    return looks, [p for p in playlists if p not in looks]


def pick(playlists, folder_of, phase, area, remembered=None):
    """The playlist to offer, or None to use the built-in list. See the module notes for the rules."""
    if remembered and remembered in playlists:
        return remembered
    looks, _ = candidates(playlists, folder_of, phase, area)
    if not looks:
        return None
    exact = [p for p in looks if area in area_of(p)]
    if exact:
        return exact[0]
    unnamed = [p for p in looks if not area_of(p)]
    return unnamed[0] if len(unnamed) == 1 and len(looks) == 1 else None


def minutes(items, per_set_seconds=45):
    """Rough time for a list of (sets, reps_or_seconds, is_hold): a set is its working time plus a short breather."""
    total = 0
    for sets, amount, hold in items:
        work = (amount or 30) if hold else (amount or 10) * 3
        total += max(1, int(sets or 1)) * (work + 10)
    return max(1, round(total / 60))
