"""Ask the repertoire graph questions in plain English.

Claude translates the question into read-only Cypher, we run it on the Relate file, and Claude
summarises the rows. The generated Cypher is always returned so it can be shown and checked.
Safety net: the app opens Relate with read_only=True, so a write cannot succeed even if one slips
past the keyword check below.
"""
import json
import os
import re

DEFAULT_MODEL = os.environ.get("FACHFINDER_MODEL", "claude-sonnet-5-5")
MAX_ROWS = 50
WRITE_WORDS = re.compile(r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD|FOREACH|CALL)\b", re.I)

SCHEMA = """\
Graph schema (Relate / openCypher). Every node has a `name` property.

Nodes
  (:VoiceType {name})            Soprano, Mezzo-soprano, Contralto, Countertenor, Tenor, Baritone, Bass
  (:Fach {name, description})    Soubrette, Lyric Coloratura, Lyric Soprano, Spinto Soprano, Dramatic Soprano,
                                 Coloratura Mezzo, Lyric Mezzo, Dramatic Mezzo, Contralto, Countertenor,
                                 Leggiero Tenor, Lyric Tenor, Spinto Tenor, Dramatic Tenor,
                                 Lyric Baritone, Verdi Baritone, Dramatic Baritone, Bass-Baritone,
                                 Basso Cantante, Basso Buffo, Basso Profondo
  (:Aria {id, name})             the aria title
  (:Role {id, name})             a character, e.g. Mimi, Figaro (the same name can appear in several operas)
  (:Opera {name, year})
  (:Composer {name, born, died, nationality})   full names, e.g. 'Giacomo Puccini', 'Wolfgang Amadeus Mozart'
  (:Language {name})             Italian, French, German, English, Russian, Czech, Spanish
  (:Style {name})                e.g. Bel canto, Verismo, Opera buffa, Opera seria, Grand opera, Operetta,
                                 Wagnerian music drama, French lyric opera, Singspiel
  (:Period {name})               Baroque Era, Classical Era, Romantic Era, Modern & Contemporary Era
  (:Mood {name, description})    each aria has one primary dramatic mood:
                                 Upbeat & Fast: Allegro / Vivace, Buffa / Comic, Bravura, Scherzando, Giocoso, Cabaletta
                                 Slow & Dramatic: Cantabile, Lamento / Elegiac, Agitato / Tempestoso,
                                                  Tragic / Serious, Patetico, Adagio / Largo
  (:MoodCategory {name})         'Upbeat & Fast' or 'Slow & Dramatic'

Relationships
  (:Fach)-[:IN_VOICE_TYPE]->(:VoiceType)
  (:Fach)-[:ADJACENT_TO]->(:Fach)          fachs a singer might stretch into, always within one voice type (Fach A may borrow Fach B's roles; most pairs exist in both directions; Countertenor may borrow Soubrette and Lyric Coloratura only)
  (:Aria)-[:SUNG_BY]->(:Role)
  (:Role)-[:FITS]->(:Fach)                 a role can fit several fachs
  (:Role)-[:APPEARS_IN]->(:Opera)
  (:Opera)-[:COMPOSED_BY]->(:Composer)
  (:Opera)-[:SUNG_IN]->(:Language)
  (:Opera)-[:IN_STYLE]->(:Style)           an opera can have several styles
  (:Opera)-[:IN_PERIOD]->(:Period)
  (:Aria)-[:HAS_MOOD]->(:Mood)-[:IN_CATEGORY]->(:MoodCategory)

Notes
  * Fach/role fit is an editorial judgement, not a rule; say so if the user asks "which fach IS X".
  * Voice types are reached through Fach: (f:Fach)-[:IN_VOICE_TYPE]->(v:VoiceType {name:'Tenor'}).
"""

EXAMPLES = """\
Q: Which Puccini arias suit a spinto soprano?
{"cypher": "MATCH (a:Aria)-[:SUNG_BY]->(r:Role)-[:FITS]->(:Fach {name:'Spinto Soprano'}), (r)-[:APPEARS_IN]->(o:Opera)-[:COMPOSED_BY]->(:Composer {name:'Giacomo Puccini'}) RETURN a.name AS aria, r.name AS role, o.name AS opera ORDER BY opera", "note": "Spinto soprano roles by Puccini"}

Q: Upbeat bravura arias for a lyric coloratura
{"cypher": "MATCH (a:Aria)-[:HAS_MOOD]->(:Mood {name:'Bravura'}), (a)-[:SUNG_BY]->(r:Role)-[:FITS]->(:Fach {name:'Lyric Coloratura'}), (r)-[:APPEARS_IN]->(o:Opera) RETURN a.name AS aria, r.name AS role, o.name AS opera ORDER BY opera", "note": "Bravura arias whose role fits lyric coloratura"}

Q: How many arias does each fach have?
{"cypher": "MATCH (a:Aria)-[:SUNG_BY]->(:Role)-[:FITS]->(f:Fach) RETURN f.name AS fach, count(DISTINCT a) AS arias ORDER BY arias DESC", "note": "Aria count per fach"}

Q: French Romantic-era arias for baritones
{"cypher": "MATCH (a:Aria)-[:SUNG_BY]->(r:Role)-[:FITS]->(:Fach)-[:IN_VOICE_TYPE]->(:VoiceType {name:'Baritone'}), (r)-[:APPEARS_IN]->(o:Opera)-[:SUNG_IN]->(:Language {name:'French'}), (o)-[:IN_PERIOD]->(:Period {name:'Romantic Era'}) RETURN DISTINCT a.name AS aria, r.name AS role, o.name AS opera", "note": "Baritone fachs, French, Romantic Era"}
"""

SYSTEM = f"""You translate questions about an opera repertoire graph into one read-only Cypher query.

{SCHEMA}
Rules
- Return ONLY a JSON object: {{"cypher": "...", "note": "one short sentence on what the query does"}}.
- Read-only: MATCH / OPTIONAL MATCH / WHERE / WITH / RETURN / ORDER BY / LIMIT only. Never CREATE, MERGE, SET, DELETE, REMOVE or CALL.
- Use only the labels, relationship types and properties above. Match names exactly as listed.
- Always alias returned columns with readable names and add a LIMIT of at most {MAX_ROWS} unless aggregating.
- If the question cannot be answered from this graph, return {{"cypher": "", "note": "why"}}.

Examples
{EXAMPLES}"""

SUMMARY_SYSTEM = (
    "You answer a singer's question about opera repertoire using ONLY the query rows provided. "
    "Be concise (2-5 sentences or a short list). Mention that fach assignments are editorial "
    "judgements when relevant. If the rows are empty, say nothing matched and suggest one way to "
    "broaden the question. Do not invent arias, composers or facts that are not in the rows."
)


def _client(api_key=None):
    import anthropic

    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("No Anthropic API key. Set ANTHROPIC_API_KEY or paste one in the sidebar.")
    return anthropic.Anthropic(api_key=key)


def _text(resp):
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def _parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("model did not return JSON")
    obj = json.loads(m.group(0))
    return (obj.get("cypher") or "").strip().rstrip(";"), obj.get("note", "")


def check_read_only(cypher):
    if WRITE_WORDS.search(re.sub(r"'[^']*'|\"[^\"]*\"", "''", cypher)):
        raise ValueError("Only read-only queries are allowed.")


def ask(question, engine, api_key=None, model=None, llm=None):
    """Return {cypher, note, rows, answer, error}. `llm(system, messages)->str` can be injected for tests."""
    model = model or DEFAULT_MODEL
    if llm is None:
        client = _client(api_key)

        def llm(system, messages, max_tokens=1024):
            return _text(client.messages.create(model=model, max_tokens=max_tokens,
                                                system=system, messages=messages))

    messages = [{"role": "user", "content": question}]
    cypher, note, rows, error = "", "", [], None
    for attempt in range(3):                      # first try + up to two repairs
        try:
            cypher, note = _parse(llm(SYSTEM, messages))
            if not cypher:
                return {"cypher": "", "note": note, "rows": [], "answer": note, "error": None}
            check_read_only(cypher)
            rows = [dict(r) for r in engine.q(cypher)][:MAX_ROWS]
            error = None
            break
        except Exception as e:                    # bad Cypher, bad JSON, blocked write
            error = f"{type(e).__name__}: {e}"
            messages = messages + [
                {"role": "assistant", "content": cypher or "(no query)"},
                {"role": "user", "content": f"That failed: {error}. Return corrected JSON only."},
            ]
    if error:
        return {"cypher": cypher, "note": note, "rows": [], "answer": "", "error": error}

    shown = json.dumps(rows, default=str)[:12000]
    answer = llm(SUMMARY_SYSTEM, [{"role": "user", "content":
                 f"Question: {question}\n\nQuery rows (JSON):\n{shown}"}])
    return {"cypher": cypher, "note": note, "rows": rows, "answer": answer.strip(), "error": None}
