"""Query layer: every suggestion is a Cypher query over the Relate graph.

The Cypher strings are module-level constants so the app can show them verbatim.
"""
from pathlib import Path

import relate

from .loader import DEFAULT_DB, load

PERIOD_ORDER = ["Baroque Era", "Classical Era", "Romantic Era", "Modern & Contemporary Era"]
VOICE_ORDER = ["Soprano", "Mezzo-soprano", "Contralto", "Countertenor", "Tenor", "Baritone", "Bass"]

# --------------------------------------------------------------------------
# Cypher shown to the user
# --------------------------------------------------------------------------
TASTE_CYPHER = """\
// What do the arias you already sing have in common?
MATCH (k:Aria)-[:SUNG_BY]->(:Role)-[:APPEARS_IN]->(o:Opera)
WHERE k.id IN $known
OPTIONAL MATCH (o)-[:COMPOSED_BY]->(c:Composer)
OPTIONAL MATCH (o)-[:IN_STYLE]->(s:Style)
RETURN collect(DISTINCT c.name) AS composers, collect(DISTINCT s.name) AS styles"""

RECOMMEND_CYPHER = """\
// every aria that passes your filters, ranked. Leave a filter empty to keep everything.
MATCH (a:Aria)-[:SUNG_BY]->(r:Role)-[:FITS]->(g:Fach)-[:IN_VOICE_TYPE]->(v:VoiceType)
MATCH (a)-[:HAS_MOOD]->(m:Mood)-[:IN_CATEGORY]->(mc:MoodCategory)
MATCH (r)-[:APPEARS_IN]->(o:Opera)-[:COMPOSED_BY]->(c:Composer)
MATCH (o)-[:SUNG_IN]->(l:Language)
MATCH (o)-[:IN_PERIOD]->(p:Period)
WHERE ($voice = '' OR v.name = $voice)
  AND (size($direct) = 0 OR g.name IN $direct OR g.name IN $adjacent)   // fach (+ optional stretch)
  AND (size($languages)  = 0 OR l.name  IN $languages)
  AND (size($periods)    = 0 OR p.name  IN $periods)
  AND (size($moods)      = 0 OR m.name  IN $moods)
  AND (size($categories) = 0 OR mc.name IN $categories)
  AND NOT a.id IN $known
WITH a, r, o, c, l, p, m, mc,
     max(CASE WHEN g.name IN $direct THEN 10 WHEN g.name IN $adjacent THEN 5 ELSE 0 END) AS fach_score
WITH a, r, o, c, l, p, m, mc, fach_score,
     CASE WHEN c.name IN $composers THEN 3 ELSE 0 END AS composer_bonus,
     size([s IN [(o)-[:IN_STYLE]->(s2:Style) | s2.name] WHERE s IN $styles]) AS style_hits
RETURN a.id AS id, a.name AS aria, r.name AS role, o.name AS opera, c.name AS composer,
       l.name AS language, p.name AS period, o.year AS year, m.name AS mood, mc.name AS mood_category,
       fach_score, fach_score + composer_bonus + 2 * style_hits AS score
ORDER BY score DESC, year, aria"""

ADJACENT_CYPHER = """\
MATCH (f:Fach {name: $fach})-[:ADJACENT_TO]->(g:Fach) RETURN g.name AS name"""

PATH_MOOD = """\
MATCH p = (a:Aria {id: $id})-[:HAS_MOOD]->(m:Mood)-[:IN_CATEGORY]->(c:MoodCategory)
RETURN p"""

GRAPH_QUERIES = {
    "aria -> role": """MATCH (a:Aria)-[:SUNG_BY]->(r:Role) WHERE a.id IN $ids
RETURN a.id AS ak, a.name AS an, r.id AS rk, r.name AS rn""",
    "role -> opera": """MATCH (a:Aria)-[:SUNG_BY]->(r:Role)-[:APPEARS_IN]->(o:Opera) WHERE a.id IN $ids
RETURN DISTINCT r.id AS rk, o.name AS ok""",
    "opera -> composer, language, period, style": """MATCH (a:Aria)-[:SUNG_BY]->(:Role)-[:APPEARS_IN]->(o:Opera) WHERE a.id IN $ids
WITH DISTINCT o
MATCH (o)-[rel:COMPOSED_BY|SUNG_IN|IN_PERIOD|IN_STYLE]->(x)
RETURN o.name AS ok, type(rel) AS rel, labels(x)[0] AS xl, x.name AS xn""",
    "aria -> mood -> category": """MATCH (a:Aria)-[:HAS_MOOD]->(m:Mood)-[:IN_CATEGORY]->(c:MoodCategory) WHERE a.id IN $ids
RETURN DISTINCT a.id AS ak, m.name AS mn, c.name AS cn""",
    "role -> fach": """MATCH (a:Aria)-[:SUNG_BY]->(r:Role)-[:FITS]->(g:Fach)
WHERE a.id IN $ids AND (size($fachs) = 0 OR g.name IN $fachs)
RETURN DISTINCT r.id AS rk, g.name AS gn""",
}

PATH_FACH_DIRECT = """\
MATCH p = (a:Aria {id: $id})-[:SUNG_BY]->(r:Role)-[:FITS]->(f:Fach {name: $fach})
RETURN p"""

PATH_FACH_STRETCH = """\
MATCH p = (a:Aria {id: $id})-[:SUNG_BY]->(r:Role)-[:FITS]->(g:Fach)<-[:ADJACENT_TO]-(f:Fach {name: $fach})
RETURN p LIMIT 1"""

PATH_CONTEXT = """\
MATCH p = (a:Aria {id: $id})-[:SUNG_BY]->(r:Role)-[:APPEARS_IN]->(o:Opera)
          -[:COMPOSED_BY|SUNG_IN|IN_PERIOD|IN_STYLE]->(x)
RETURN p"""

PATH_KNOWN_SHARED = """\
// how does this connect to something you already sing?
MATCH p = (a:Aria {id: $id})-[:SUNG_BY]->(:Role)-[:APPEARS_IN]->(o:Opera)
          -[:COMPOSED_BY|IN_STYLE]->(shared)<-[:COMPOSED_BY|IN_STYLE]-(o2:Opera)
          <-[:APPEARS_IN]-(:Role)<-[:SUNG_BY]-(k:Aria)
WHERE k.id IN $known AND o <> o2
RETURN p LIMIT 3"""

PATH_KNOWN_SAME_OPERA = """\
MATCH p = (a:Aria {id: $id})-[:SUNG_BY]->(:Role)-[:APPEARS_IN]->(o:Opera)
          <-[:APPEARS_IN]-(:Role)<-[:SUNG_BY]-(k:Aria)
WHERE k.id IN $known AND k <> a
RETURN p LIMIT 2"""


PATH_SAME_OPERA_ALL = """\
// every aria from the chosen opera(s), whatever the voice
MATCH p = (a:Aria)-[:SUNG_BY]->(:Role)-[:APPEARS_IN]->(o:Opera)
WHERE o.name IN $operas
RETURN p"""


class Engine:
    def __init__(self, db_path=DEFAULT_DB):
        db_path = Path(db_path)
        if not db_path.exists():
            load(db_path).close()
        # Read-only: the app never writes, and read-only opens can run side by side
        # (Streamlit reruns on different threads; Relate connections are thread-affine,
        # so the app opens one per run and closes it).
        self.db = relate.connect(str(db_path), read_only=True)
        self.db_path = db_path

    def close(self):
        self.db.close()

    # ---- helpers -------------------------------------------------------
    def q(self, cypher, params=None):
        cur = self.db.execute(cypher, params or {})
        return cur.fetchall()

    # ---- menu data -----------------------------------------------------
    def fach_tree(self):
        rows = self.q(
            "MATCH (v:VoiceType)<-[:IN_VOICE_TYPE]-(f:Fach) "
            "RETURN v.name AS voice, f.name AS fach, f.description AS description "
            "ORDER BY f.rank"
        )
        tree = {}
        for r in rows:
            tree.setdefault(r["voice"], []).append((r["fach"], r["description"]))
        order = {v: i for i, v in enumerate(VOICE_ORDER)}
        return {v: tree[v] for v in sorted(tree, key=lambda v: order.get(v, 99))}

    def names(self, label):
        return [r["n"] for r in self.q(f"MATCH (x:{label}) RETURN x.name AS n ORDER BY n")]

    def periods(self):
        have = set(self.names("Period"))
        return [p for p in PERIOD_ORDER if p in have]

    def arias_for_picker(self):
        rows = self.q(
            "MATCH (a:Aria)-[:SUNG_BY]->(r:Role)-[:APPEARS_IN]->(o:Opera) "
            "RETURN a.id AS id, a.name AS aria, r.name AS role, o.name AS opera ORDER BY opera, aria"
        )
        return {r["id"]: f"{r['aria']}  -  {r['role']}, {r['opera']}" for r in rows}

    def stats(self):
        out = {}
        for label in ["Aria", "Role", "Opera", "Composer", "Fach"]:
            out[label] = self.q(f"MATCH (n:{label}) RETURN count(n) AS n")[0]["n"]
        out["Relationships"] = self.q("MATCH ()-[r]->() RETURN count(r) AS n")[0]["n"]
        return out

    # ---- recommend -----------------------------------------------------
    def taste(self, known_ids):
        if not known_ids:
            return {"composers": [], "styles": []}
        row = self.q(TASTE_CYPHER, {"known": list(known_ids)})[0]
        return {"composers": row["composers"], "styles": row["styles"]}

    def fach_voice(self, fach):
        r = self.q("MATCH (f:Fach {name: $f})-[:IN_VOICE_TYPE]->(v:VoiceType) RETURN v.name AS v", {"f": fach})
        return r[0]["v"] if r else ""

    def adjacent(self, fach):
        return [r["name"] for r in self.q(ADJACENT_CYPHER, {"fach": fach})]

    def moods_by_category(self):
        rows = self.q("MATCH (m:Mood)-[:IN_CATEGORY]->(c:MoodCategory) "
                      "RETURN c.name AS cat, m.name AS mood, m.description AS d ORDER BY cat, mood")
        out = {}
        for r in rows:
            out.setdefault(r["cat"], []).append((r["mood"], r["d"]))
        return out

    def recommend(self, voice="", fach="", stretch=False, languages=(), periods=(), moods=(),
                  categories=(), known_ids=(), liked_composers=(), liked_styles=()):
        """Every aria that passes the filters, best first. Voice and fach are both optional."""
        t = self.taste(known_ids)
        composers = sorted(set(t["composers"]) | set(liked_composers))
        styles = sorted(set(t["styles"]) | set(liked_styles))
        direct = [fach] if fach else []
        adjacent = self.adjacent(fach) if (fach and stretch) else []
        params = {
            "voice": "" if fach else (voice or ""), "direct": direct, "adjacent": adjacent,
            "languages": list(languages), "periods": list(periods), "moods": list(moods),
            "categories": list(categories), "known": list(known_ids),
            "composers": composers, "styles": styles,
        }
        return self.q(RECOMMEND_CYPHER, params), params

    # ---- graph of a set of arias ---------------------------------------
    def graph_for(self, aria_ids, fachs=()):
        """Nodes and edges for the given arias, built from flat Cypher results."""
        ids = list(aria_ids)
        nodes, edges = {}, {}

        def node(label, key, name, title=None):
            nid = f"{label}:{key}"
            if nid not in nodes:
                nodes[nid] = {"id": nid, "label": name, "group": label, "key": key, "title": title or f"{label}: {name}"}
            return nid

        def edge(a, b, rel):
            edges[(a, b, rel)] = {"from": a, "to": b, "label": rel}

        if not ids:
            return [], []
        P = {"ids": ids, "fachs": list(fachs)}
        for r in self.q(GRAPH_QUERIES["aria -> role"], P):
            a, ro = node("Aria", r["ak"], r["an"]), node("Role", r["rk"], r["rn"])
            edge(a, ro, "SUNG_BY")
        for r in self.q(GRAPH_QUERIES["role -> opera"], P):
            edge(f"Role:{r['rk']}", node("Opera", r["ok"], r["ok"]), "APPEARS_IN")
        for r in self.q(GRAPH_QUERIES["opera -> composer, language, period, style"], P):
            edge(f"Opera:{r['ok']}", node(r["xl"], r["xn"], r["xn"]), r["rel"])
        for r in self.q(GRAPH_QUERIES["aria -> mood -> category"], P):
            m, c = node("Mood", r["mn"], r["mn"]), node("MoodCategory", r["cn"], r["cn"])
            edge(f"Aria:{r['ak']}", m, "HAS_MOOD"); edge(m, c, "IN_CATEGORY")
        for r in self.q(GRAPH_QUERIES["role -> fach"], P):
            edge(f"Role:{r['rk']}", node("Fach", r["gn"], r["gn"]), "FITS")
        return list(nodes.values()), list(edges.values())

    # ---- facts used to explain a suggestion -----------------------------
    def facts(self, aria_id, composer, known_ids=(), styles_pref=()):
        base = {"id": aria_id}
        fachs = [r["g"] for r in self.q(
            "MATCH (a:Aria {id: $id})-[:SUNG_BY]->(:Role)-[:FITS]->(g:Fach) RETURN g.name AS g", base)]
        styles = [r["s"] for r in self.q(
            "MATCH (a:Aria {id: $id})-[:SUNG_BY]->(:Role)-[:APPEARS_IN]->(:Opera)-[:IN_STYLE]->(s:Style) "
            "RETURN s.name AS s", base)]
        same_composer, shared_styles = [], []
        if known_ids:
            same_composer = [r["k"] for r in self.q(
                "MATCH (k:Aria)-[:SUNG_BY]->(:Role)-[:APPEARS_IN]->(:Opera)-[:COMPOSED_BY]->(c:Composer {name: $c}) "
                "WHERE k.id IN $known RETURN DISTINCT k.name AS k", {"c": composer, "known": list(known_ids)})]
            if styles:
                shared_styles = [r["s"] for r in self.q(
                    "MATCH (k:Aria)-[:SUNG_BY]->(:Role)-[:APPEARS_IN]->(:Opera)-[:IN_STYLE]->(s:Style) "
                    "WHERE k.id IN $known AND s.name IN $styles RETURN DISTINCT s.name AS s",
                    {"known": list(known_ids), "styles": styles})]
        return {"fachs": fachs, "styles": styles, "same_composer": same_composer, "shared_styles": shared_styles}

    def opera_arias_paths(self, opera_names):
        """Paths for every aria in the given operas (used to fill out a shared-opera graph)."""
        return [r["p"] for r in self.q(PATH_SAME_OPERA_ALL, {"operas": list(opera_names)})]

    # ---- explain -------------------------------------------------------
    def explain(self, aria_id, fach, known_ids=()):
        """Return a list of (label, cypher, [Path]) for the chosen suggestion."""
        base = {"id": aria_id, "fach": fach, "known": list(known_ids)}
        sections = []
        direct = [r["p"] for r in self.q(PATH_FACH_DIRECT, base)]
        if direct:
            sections.append(("Fach fit", PATH_FACH_DIRECT, direct))
        else:
            sections.append(("Fach fit (adjacent fach)", PATH_FACH_STRETCH,
                             [r["p"] for r in self.q(PATH_FACH_STRETCH, base)]))
        sections.append(("Opera context", PATH_CONTEXT, [r["p"] for r in self.q(PATH_CONTEXT, base)]))
        sections.append(("Dramatic mood", PATH_MOOD, [r["p"] for r in self.q(PATH_MOOD, base)]))
        if known_ids:
            shared = [r["p"] for r in self.q(PATH_KNOWN_SHARED, base)]
            same = [r["p"] for r in self.q(PATH_KNOWN_SAME_OPERA, base)]
            if same:
                sections.append(("Same opera as something you sing", PATH_KNOWN_SAME_OPERA, same))
            if shared:
                sections.append(("Shared composer or style with something you sing", PATH_KNOWN_SHARED, shared))
        return sections


def path_to_graph(paths):
    """Merge Paths into (nodes, edges) dicts for rendering."""
    nodes, edges = {}, {}
    for p in paths:
        for n in p.nodes:
            lab = n.labels[0]
            nodes[n.id] = {"id": n.id, "label": n.properties.get("name", lab), "group": lab}
        for r in p.relationships:
            edges[r.id] = {"from": r.start_node, "to": r.end_node, "label": r.type}
    return list(nodes.values()), list(edges.values())


def breadcrumb(path):
    """One-line version of a Path, walking its nodes in order using ids (names can repeat)."""
    nodes, rels = path.nodes, path.relationships
    parts = [nodes[0].properties.get("name", nodes[0].labels[0])]
    for i, r in enumerate(rels):
        cur, nxt = nodes[i], nodes[i + 1]
        name = nxt.properties.get("name", nxt.labels[0])
        arrow = f"-[{r.type}]->" if r.start_node == cur.id else f"<-[{r.type}]-"
        parts.append(f"{arrow} {name}")
    return " ".join(parts)
