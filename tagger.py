"""Give every imported move the same tags the rest of the app uses, whatever it came from.

The app's own vocabulary (from the exercise library) is the only vocabulary: a main muscle from the 17 library
muscles, an equipment value from the library's list, and a body region (upper / lower / core) derived from the muscle.
A move from YouTube, Pinterest, a brand's web page or your own video ends up as the same kind of record, so search,
the body summary ("Works chest, triceps") and filters treat it exactly like a library exercise.

No AI. Three steps, strongest first; each says where the answer came from so the person can trust or change it:
  1. "like"    : the move's name is very close to a library exercise ("Seated Cable Row" ~ "Seated cable rows") -> copy its muscle
                 and equipment.
  2. "keyword" : words in the name or the source's own label ("Lower body/Calves", a video title, a hashtag) map to a muscle
                 (calf -> calves, crunch -> abs, curl -> biceps...) and to equipment (band, dumbbell, machine...).
  3. nothing   : muscle stays empty (shown as "Pick a muscle"), equipment defaults to "body only". The person picks in one tap.
"""
import re

# word (after simple singularizing) -> library muscle. Order does not matter; the most specific hit wins by position.
MUSCLE_WORDS = {
    "calf": "calves", "calves": "calves", "soleus": "calves",
    "squat": "quadriceps", "lunge": "quadriceps", "quad": "quadriceps", "quadricep": "quadriceps", "quadriceps": "quadriceps",
    "leg": "quadriceps", "step": "quadriceps", "thigh": "quadriceps",
    "hamstring": "hamstrings", "deadlift": "hamstrings", "curl leg": "hamstrings",
    "glute": "glutes", "bridge": "glutes", "thrust": "glutes", "kickback": "glutes", "hip": "glutes", "butt": "glutes",
    "abductor": "abductors", "adductor": "adductors",
    "crunch": "abdominals", "plank": "abdominals", "sit-up": "abdominals", "situp": "abdominals", "ab": "abdominals",
    "abs": "abdominals", "core": "abdominals", "abdominal": "abdominals", "twist": "abdominals", "oblique": "abdominals",
    "climber": "abdominals", "leg raise": "abdominals", "v-up": "abdominals", "hollow": "abdominals",
    "bicep": "biceps", "biceps": "biceps", "curl": "biceps",
    "tricep": "triceps", "triceps": "triceps", "dip": "triceps", "pushdown": "triceps", "skullcrusher": "triceps",
    "kickbacks": "triceps", "extension": "triceps",
    "chest": "chest", "pec": "chest", "push-up": "chest", "pushup": "chest", "push": "chest", "bench": "chest", "fly": "chest",
    "flye": "chest",
    "shoulder": "shoulders", "deltoid": "shoulders", "delt": "shoulders", "lateral": "shoulders", "overhead": "shoulders",
    "arnold": "shoulders", "raise": "shoulders", "press": "shoulders",
    "lat": "lats", "pulldown": "lats", "pull-up": "lats", "pullup": "lats", "chin-up": "lats", "chinup": "lats",
    "row": "middle back", "rhomboid": "middle back", "back": "middle back", "face pull": "middle back",
    "shrug": "traps", "trap": "traps", "trapezius": "traps",
    "forearm": "forearms", "wrist": "forearms", "grip": "forearms",
    "hyperextension": "lower back", "superman": "lower back", "good morning": "lower back", "lower back": "lower back",
    "neck": "neck",
}
# a general label from a page or title that names only a region, not a muscle
REGION_WORDS = {"lower body": "quadriceps", "legs": "quadriceps", "upper body": "chest", "arms": "biceps"}

EQUIPMENT_WORDS = {
    "dumbbell": "dumbbell", "barbell": "barbell", "kettlebell": "kettlebells", "band": "bands", "resistance band": "bands",
    "cable": "cable", "machine": "machine", "total gym": "machine", "smith": "machine", "lever": "machine", "pulley": "cable",
    "medicine ball": "medicine ball", "exercise ball": "exercise ball", "stability ball": "exercise ball", "swiss ball": "exercise ball",
    "foam roll": "foam roll", "ez bar": "e-z curl bar", "e-z": "e-z curl bar", "bodyweight": "body only", "no equipment": "body only",
}

REGION_OF = {
    "chest": "upper", "shoulders": "upper", "biceps": "upper", "triceps": "upper", "lats": "upper", "middle back": "upper",
    "traps": "upper", "forearms": "upper", "neck": "upper",
    "abdominals": "core", "lower back": "core",
    "quadriceps": "lower", "hamstrings": "lower", "glutes": "lower", "calves": "lower", "adductors": "lower", "abductors": "lower",
}
_STOP = {"the", "a", "an", "with", "on", "to", "of", "and", "for", "your", "my", "move", "exercise", "workout", "x", "vs"}


def _words(text):
    """Lower-case words, 'rows' -> 'row', 'raises' -> 'raise', numbers and 'step 3' style noise dropped."""
    out = []
    for w in re.findall(r"[a-z][a-z\-]*", (text or "").lower()):
        w = w[:-2] if w.endswith("es") and w[:-2] + "e" not in ("raise",) and len(w) > 4 and w[-3] in "shxz" else (
            w[:-1] if w.endswith("s") and len(w) > 3 and not w.endswith("ss") else w)
        if w not in _STOP:
            out.append(w)
    return out


def region(muscle):
    """'upper', 'lower' or 'core' for a library muscle ('' when unknown)."""
    return REGION_OF.get(muscle or "", "")


def _closest(words, library):
    """(exercise, score) of the library exercise whose name shares the most words (Jaccard), or (None, 0)."""
    ws = set(words)
    if not ws:
        return None, 0.0
    best, score = None, 0.0
    for e in library:
        ev = set(_words(e.get("name", "")))
        if not ev:
            continue
        s = len(ws & ev) / len(ws | ev)
        if s > score:
            best, score = e, s
    return best, score


def tag(name, hint="", library=()):
    """Tags for one move. name: what the person sees; hint: any label the source gave (page category, video title).
    library: the exercise list (dicts with name, primaryMuscles, equipment). Returns
    {'muscle', 'equipment', 'region', 'how': 'like'|'keyword'|'none', 'like': library name or ''}."""
    nw = _words(name)
    text = f"{name} {hint}".lower()
    eq_hit = next(((k, v) for k, v in sorted(EQUIPMENT_WORDS.items(), key=lambda kv: -len(kv[0])) if re.search(rf"\b{re.escape(k)}", text)), ("", ""))
    equip = eq_hit[1]
    match, score = _closest(nw, library)
    if match and score >= 0.6 and match.get("primaryMuscles"):
        m = match["primaryMuscles"][0]
        return {"muscle": m, "equipment": equip or (match.get("equipment") if score >= 0.8 else "") or "body only", "region": region(m),
                "how": "like", "like": match["name"], "equip_word": eq_hit[0], "muscle_word": "", "muscle_from": ""}
    muscle, word, origin = "", "", ""
    for label, source in (("name", nw), ("label", _words(hint))):   # the move's own name beats the source's general label
        for i, w in enumerate(source):
            pair = f"{w} {source[i + 1]}" if i + 1 < len(source) else ""
            word = pair if MUSCLE_WORDS.get(pair) else w
            muscle = MUSCLE_WORDS.get(pair) or MUSCLE_WORDS.get(w) or ""
            if muscle:
                break
        if muscle:
            origin = label
            break
    if not muscle:
        hit = next(((k, v) for k, v in REGION_WORDS.items() if k in text), ("", ""))
        word, muscle = hit
        if muscle and not hint:
            word, muscle = "", ""
        origin = "region" if muscle else ""
    return {"muscle": muscle, "equipment": equip or "body only", "region": region(muscle),
            "how": "keyword" if muscle else "none", "like": "", "equip_word": eq_hit[0],
            "muscle_word": word if muscle else "", "muscle_from": origin}


def why(t):
    """Plain-words reasons for a tag() result, one short sentence each: (muscle line, equipment line). Shown under 'Tags'
    so the person can see why it was filled in, and trust or change it."""
    if t["how"] == "like":
        m = f"It matches the library move {t['like']}, so it takes its muscle ({t['muscle']})."
    elif t["how"] == "keyword":
        src = {"name": "the name", "label": "the page or video label", "region": "the page or video label"}[t["muscle_from"]]
        m = f"\"{t['muscle_word']}\" in {src} points to {t['muscle']}."
    else:
        m = "Nothing in the name says which muscle, so it is left for you to pick."
    e = (f"\"{t['equip_word']}\" in the name means {t['equipment']}." if t["equip_word"]
         else f"It matches the library move {t['like']}, so it takes its equipment." if t["how"] == "like" and t["equipment"] != "body only"
         else "No equipment is named, so it is body only.")
    return m, e


# --- timed moves (held, not repeated) ------------------------------------------------------------------------
_HOLD = re.compile(r"\b(hold|holds|wall[- ]?sit|isometric|dead[- ]?hang|l[- ]?sit|static|plank)\b", re.I)
_MOVING = re.compile(r"\b(jacks?|taps?|walks?|up|ups|to|row|rows|reach|climbers?|rotation|twist|dips?|knee|raise)\b", re.I)


def is_hold(name):
    """True when the name is a held position, counted in seconds not reps: 'plank hold', 'Wall sit', 'Dead hang'. A plank that
    moves ('plank jacks', 'plank to push-up', 'plank shoulder taps') is not a hold unless the name also says hold."""
    n = name or ""
    if not _HOLD.search(n):
        return False
    word_hold = re.search(r"(?i)\b(hold|holds|wall[- ]?sit|isometric|dead[- ]?hang|l[- ]?sit|static)\b", n) is not None
    return word_hold or not _MOVING.search(n)      # only "plank" is left here: a plain plank is a hold, a moving one is not


# --- searching by tags (used by exercise_picker) -----------------------------------------------------------
REGIONS = ["upper", "lower", "core"]
REGION_NAMES = {"upper": "Upper body", "lower": "Lower body", "core": "Core"}


def regions_of(exercise):
    """The body regions an exercise works (from its primary muscles): a subset of REGIONS."""
    return {region(m) for m in exercise.get("primaryMuscles") or []} - {""}


def match(exercise, words, regions=(), tags=()):
    """True when the exercise fits the search words, one of the chosen regions and one of the chosen personal tags.
    Words match the name or any personal tag (so typing 'warm' finds a move tagged 'warm-up'); every word must match.
    Empty regions / tags mean 'any'."""
    hay = f"{exercise.get('name', '')} {' '.join(exercise.get('tags') or [])}".lower()
    if not all(w in hay for w in words):
        return False
    if regions and not (set(regions) & regions_of(exercise)):
        return False
    mine = {t.lower() for t in exercise.get("tags") or []}
    return not tags or bool({t.lower() for t in tags} & mine)
