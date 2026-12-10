# Fach Finder

**Repertoire finding for singers, powered by a graph in a single [Relate](https://relatedb.ai) file.**

Pick your voice type and fach, optionally narrow by language and opera period, and get ranked aria
suggestions. Click any suggestion to see **the graph path that explains it** and the **Cypher query** that
found it. A second tab lets you **ask the graph questions in plain English**.

Built for the *Relate by Neo4j Hackathon 2026* (theme: **Context, Connected**).

GitHub topic: `relate`

## Why a graph?

A repertoire question is a chain of relationships, not a row lookup:

```
"Si, mi chiamano Mimi" -[SUNG_BY]-> Mimi -[FITS]-> Lyric Soprano
"Si, mi chiamano Mimi" -> Mimi -> La boheme -[COMPOSED_BY]-> Puccini <-[COMPOSED_BY]- Manon Lescaut
                                                  ... -> "In quelle trine morbide"   (also try)
```

The app follows exactly these paths, so every suggestion can show its work.

## Graph model

| Node | Notes |
|---|---|
| `VoiceType` | Soprano, Mezzo-soprano, Contralto, Countertenor, Tenor, Baritone, Bass |
| `Fach` | 21 fachs (soubrette, lyric coloratura, spinto, Verdi baritone, basso buffo, ...) |
| `Role`, `Aria` | 368 roles, 453 arias |
| `Opera` | 139 operas, with premiere year |
| `Composer` | 61 composers |
| `Language` | Italian, French, German, English, Russian, Czech, Spanish |
| `Period` | Baroque Era (to 1750), Classical Era (1751-1830), Romantic Era (1831-1900), Modern & Contemporary Era (1901+) |
| `Mood`, `MoodCategory` | 12 dramatic moods in 2 categories: *Upbeat & Fast* (Allegro / Vivace, Buffa / Comic, Bravura, Scherzando, Giocoso, Cabaletta) and *Slow & Dramatic* (Cantabile, Lamento / Elegiac, Agitato / Tempestoso, Tragic / Serious, Patetico, Adagio / Largo) |
| `Style` | Bel canto, Verismo, Opera buffa, Wagnerian music drama, ... |

Relationships: `(Aria)-[:SUNG_BY]->(Role)-[:FITS]->(Fach)-[:IN_VOICE_TYPE]->(VoiceType)`,
`(Role)-[:APPEARS_IN]->(Opera)-[:COMPOSED_BY|SUNG_IN|IN_STYLE|IN_PERIOD]->(...)`,
`(Aria)-[:HAS_MOOD]->(Mood)-[:IN_CATEGORY]->(MoodCategory)`,
and `(Fach)-[:ADJACENT_TO]->(Fach)` for "stretch" repertoire. Stretch never leaves the voice type (a soubrette reaches for lyric roles); the one exception is the countertenor, who may borrow lighter soprano roles (`one_way` in `data/adjacent.csv`).

## Storage mode

**Persistent, single file.** The graph lives in [`repertoire.cl`](repertoire.cl), a Relate database file
committed to this repo so you can open it directly:

```python
import relate
db = relate.connect("repertoire.cl", read_only=True)
print(db.execute("MATCH (a:Aria)-[:SUNG_BY]->(r:Role) RETURN a.name AS aria, r.name AS role LIMIT 5").fetchall())
```

The app opens it **read-only**, so nothing it (or the plain-English agent) runs can modify the data.
Rebuild it any time from the CSVs in [`data/`](data) with `python -m fachfinder.loader`
(stop the app first; Relate locks the file while it is open).

## Run it

```bash
python -m venv .venv && source .venv/bin/activate     # Python 3.11+
pip install -r requirements.txt
streamlit run app.py
```

If `repertoire.cl` is missing it is built from `data/` on first launch.

### How the page works

- **It opens on everything.** All 453 arias are drawn as one graph and listed in the table. Voice type,
  fach, language, era and mood are all optional filters; as you add them, the graph and the table shrink
  together. Nothing is capped.
- **Tick rows** in the table to light them up in the graph and to open a **Check out:** panel for each one:
  the character, opera, year and composer, plus a plain-English reason that updates with your filters
  ("Because you're looking for an English, Baroque Era aria for a Lyric Soprano, ... is a great option").
- **Ranking** is the `RECOMMEND_CYPHER` query in [`fachfinder/engine.py`](fachfinder/engine.py) (also shown in
  the app): +10 if the role fits your fach (+5 for an adjacent fach when "stretch" is on), +3 if the composer
  is one you like or already sing, +2 per shared style. With no fach or taste chosen, everything scores 0 and
  is ordered by year.

### Ask in plain English

The **Ask in plain English** tab sends your question to Claude together with the graph schema. Claude
returns a read-only Cypher query, the app runs it on Relate, shows the query and the rows, and Claude
summarises them. If the query fails, Claude gets the error and retries (twice at most).

Set `ANTHROPIC_API_KEY` or paste a key into the sidebar. The model defaults to `claude-sonnet-5-5`;
override with `FACHFINDER_MODEL`. Write keywords are rejected before execution, and the read-only
connection refuses writes regardless.

## Data and its limits

- The seed set is **hand-built**: arias, roles, operas, composers and premiere years entered by hand from
  standard repertoire knowledge. It is a starting point, not a catalogue, and coverage is thin in the
  Baroque and Modern eras.
- **Fach assignments are editorial.** Casting conventions vary by singer, teacher and house. Treat "fits" as
  a reasonable starting point; many roles are tagged with two fachs.
- **Moods are one editorial tag per aria**, picked from the 12 terms above. Many arias have more than one
  mood (a slow opening and a fast close); the tag is the dominant character. Cantabile is the most common (105).
- Eras use the boundaries above by premiere year, so a work premiered in 1830 (e.g. *Anna Bolena*) falls in
  the Classical Era and one in 1831 (*Norma*) in the Romantic Era.
- Please spot-check anything before an audition, and use a licensed score source for the music itself.
  This project holds titles and relationships only, no scores or lyrics.

## Project layout

```
app.py                  Streamlit UI (finder tab + plain-English tab)
fachfinder/loader.py    CSV -> Relate file
fachfinder/engine.py    Cypher for ranking and for explanation paths
fachfinder/nl.py        Plain-English -> read-only Cypher agent
data/*.csv              Seed data (fachs, composers, operas, roles, arias, adjacency)
repertoire.cl           The Relate database (committed)
```

## License

Add a license before publishing (Apache-2.0 matches Relate).
