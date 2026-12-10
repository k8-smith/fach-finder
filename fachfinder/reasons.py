"""Plain-English reason for why an aria was suggested, built from the active filters and graph facts."""


def _a(word):
    return "an" if word[:1].lower() in "aeiou" else "a"


def _or(values):
    values = list(values)
    return values[0] if len(values) == 1 else ", ".join(values[:-1]) + " or " + values[-1]


def _and(values):
    values = list(values)
    return values[0] if len(values) == 1 else ", ".join(values[:-1]) + " and " + values[-1]


def build_reason(row, facts, ctx):
    """row: a recommendation row; facts: Engine.facts(); ctx: the filters in force."""
    title = row["aria"]
    dims = []
    if ctx.get("moods"):
        dims.append(_or(ctx["moods"]))
    elif ctx.get("categories"):
        dims.append(_or(c.lower() for c in ctx["categories"]))
    if ctx.get("languages"):
        dims.append(_or(ctx["languages"]))
    if ctx.get("periods"):
        dims.append(_or(ctx["periods"]))
    who = ""
    if ctx.get("fach"):
        who = f" for {_a(ctx['fach'])} {ctx['fach']}"
    elif ctx.get("voice"):
        who = f" for {_a(ctx['voice'])} {ctx['voice'].lower()}"

    if dims or who:
        lead = ", ".join(dims)
        noun = f"{_a(lead)} {lead} aria" if lead else "an aria"
        first = f"Because you're looking for {noun}{who}, “{title}” is a great option."
    else:
        first = (f"Nothing is filtered yet, so “{title}” is simply the top of the ranking. "
                 "Add a voice, language, era or mood to narrow it down.")

    bits = []
    fach = ctx.get("fach")
    if fach and fach in facts["fachs"]:
        bits.append(f"{row['role']} fits the {fach} fach directly, and the mood is {row['mood']}.")
    elif fach and facts["fachs"]:
        bits.append(f"{row['role']} sits in {_and(facts['fachs'])}, one step from your {fach}, "
                    f"so treat it as stretch repertoire. Mood: {row['mood']}.")
    else:
        bits.append(f"The mood is {row['mood']}.")

    taste = []
    if facts["same_composer"]:
        taste.append(f"{row['composer']} also wrote {_and(facts['same_composer'][:3])}, which you already sing")
    if facts["shared_styles"]:
        taste.append(f"it shares the {_and(facts['shared_styles'][:3])} style with arias you sing")
    if row["composer"] in ctx.get("liked_composers", []):
        taste.append(f"{row['composer']} is one of your favourite composers")
    liked = [s for s in facts["styles"] if s in ctx.get("liked_styles", [])]
    if liked:
        taste.append(f"it matches your liked style {_and(liked)}")
    if taste:
        bits.append("Also: " + "; ".join(taste) + ".")
    return first + " " + " ".join(bits)


# ---- short fun note --------------------------------------------------------
import csv as _csv
import zlib as _zlib
from pathlib import Path as _Path

_TRIVIA = {}
_p = _Path(__file__).resolve().parent.parent / "data" / "trivia.csv"
if _p.exists():
    with open(_p, newline="", encoding="utf-8") as _f:
        _TRIVIA = {r["opera"]: r["note"] for r in _csv.DictReader(_f)}

# Light quips by mood, used when an opera has no trivia entry.
_QUIPS = {
    "Cantabile": ["Breath control required; show-offs welcome.", "Sing it like a long, expensive sigh."],
    "Lamento": ["Bring tissues; the audience will.", "Grief, but with excellent phrasing."],
    "Agitato": ["Don't forget to breathe somewhere in there.", "Great for people who like drama before breakfast."],
    "Patetico": ["Pathos dialled up to eleven.", "Everyone onstage is having a terrible day."],
    "Tragic": ["Nobody makes it to the final curtain.", "Check the plot before you sign up for it."],
    "Adagio": ["Slow tempo, high stakes: nowhere to hide.", "The pace is gentle, the technique is not."],
    "Scherzando": ["A playful one: keep the eyebrows busy.", "Light on its feet, mischievous at heart."],
    "Bravura": ["Fireworks in four minutes or less.", "Warm up well; this one shows off."],
    "Giocoso": ["Sing it with a grin.", "An easy way to make the audience like you."],
    "Buffa": ["Comic timing counts as much as high notes.", "Funny voices are part of the job."],
    "Allegro": ["Keep up, the tempo will not wait.", "Fast and bright: coffee optional."],
    "Cabaletta": ["Fast, flashy, and traditionally the encore moment.", "The big finish, with a lot of bravura on top."],
}


def fun_note(row):
    """One short trivia line for the aria's opera, or a mood quip when none is on file."""
    note = _TRIVIA.get(row["opera"])
    if note:
        return note
    quips = _QUIPS.get(row["mood"])
    if not quips:
        return ""
    return quips[_zlib.crc32(row["aria"].encode()) % len(quips)]
