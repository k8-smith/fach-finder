"""Load the CSV seed data into a persistent Relate database file."""
import csv
import os
import sys
from pathlib import Path

import relate

DATA = Path(__file__).resolve().parent.parent / "data"
DEFAULT_DB = Path(__file__).resolve().parent.parent / "repertoire.cl"


PERIODS = [
    ("Baroque Era", 1750),          # c. 1600-1750
    ("Classical Era", 1830),        # c. 1750-1830
    ("Romantic Era", 1900),         # c. 1830-1900
    ("Modern & Contemporary Era", 9999),  # 1900-present
]


def period_for(year: int) -> str:
    for name, last_year in PERIODS:
        if year <= last_year:
            return name
    return PERIODS[-1][0]


def read(name):
    with open(DATA / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load(db_path=DEFAULT_DB, reset=True):
    db_path = str(db_path)
    if reset and os.path.exists(db_path):
        os.remove(db_path)
    db = relate.connect(db_path)

    fachs, adjacent = read("fachs.csv"), read("adjacent.csv")
    composers, operas = read("composers.csv"), read("operas.csv")
    roles, arias = read("roles.csv"), read("arias.csv")

    # --- nodes -----------------------------------------------------------
    db.execute(
        "UNWIND $rows AS r MERGE (v:VoiceType {name: r.voice_type})",
        {"rows": fachs},
    )
    for i, f in enumerate(fachs):
        f["rank"] = i                      # keep the light-to-heavy order from fachs.csv
    db.execute(
        "UNWIND $rows AS r MERGE (f:Fach {name: r.fach}) "
        "SET f.description = r.description, f.rank = r.rank",
        {"rows": fachs},
    )
    db.execute(
        "UNWIND $rows AS r MATCH (f:Fach {name: r.fach}) MATCH (v:VoiceType {name: r.voice_type}) "
        "MERGE (f)-[:IN_VOICE_TYPE]->(v)",
        {"rows": fachs},
    )
    # Stretch stays inside one voice type. Rows are two-way unless one_way = yes
    # (the countertenor may borrow lighter soprano repertoire, not the other way round).
    adj_rows = []
    for r in adjacent:
        adj_rows.append({"fach_a": r["fach_a"], "fach_b": r["fach_b"]})
        if (r.get("one_way") or "").strip().lower() != "yes":
            adj_rows.append({"fach_a": r["fach_b"], "fach_b": r["fach_a"]})
    db.execute(
        "UNWIND $rows AS r MATCH (a:Fach {name: r.fach_a}) MATCH (b:Fach {name: r.fach_b}) "
        "MERGE (a)-[:ADJACENT_TO]->(b)",
        {"rows": adj_rows},
    )
    db.execute(
        "UNWIND $rows AS r MERGE (c:Composer {name: r.composer}) "
        "SET c.born = toInteger(r.born), c.died = toInteger(r.died), c.nationality = r.nationality",
        {"rows": composers},
    )

    op_rows = []
    for o in operas:
        op_rows.append(
            {
                "opera": o["opera"],
                "composer": o["composer"],
                "year": int(o["year"]),
                "language": o["language"],
                "period": period_for(int(o["year"])),
            }
        )
    db.execute(
        "UNWIND $rows AS r MERGE (o:Opera {name: r.opera}) SET o.year = r.year",
        {"rows": op_rows},
    )
    db.execute(
        "UNWIND $rows AS r MATCH (o:Opera {name: r.opera}) MATCH (c:Composer {name: r.composer}) "
        "MERGE (o)-[:COMPOSED_BY]->(c)",
        {"rows": op_rows},
    )
    db.execute(
        "UNWIND $rows AS r MATCH (o:Opera {name: r.opera}) MERGE (l:Language {name: r.language}) "
        "MERGE (o)-[:SUNG_IN]->(l)",
        {"rows": op_rows},
    )
    db.execute(
        "UNWIND $rows AS r MATCH (o:Opera {name: r.opera}) MERGE (p:Period {name: r.period}) "
        "MERGE (o)-[:IN_PERIOD]->(p)",
        {"rows": op_rows},
    )
    style_rows = [
        {"opera": o["opera"], "style": s.strip()}
        for o in operas
        for s in o["styles"].split(";")
    ]
    db.execute(
        "UNWIND $rows AS r MATCH (o:Opera {name: r.opera}) MERGE (s:Style {name: r.style}) "
        "MERGE (o)-[:IN_STYLE]->(s)",
        {"rows": style_rows},
    )

    role_rows = [
        {"id": f"{r['role']}|{r['opera']}", "role": r["role"], "opera": r["opera"]}
        for r in roles
    ]
    db.execute(
        "UNWIND $rows AS r MERGE (x:Role {id: r.id}) SET x.name = r.role",
        {"rows": role_rows},
    )
    db.execute(
        "UNWIND $rows AS r MATCH (x:Role {id: r.id}) MATCH (o:Opera {name: r.opera}) "
        "MERGE (x)-[:APPEARS_IN]->(o)",
        {"rows": role_rows},
    )
    fit_rows = [
        {"id": f"{r['role']}|{r['opera']}", "fach": f}
        for r in roles
        for f in r["fachs"].split(";")
    ]
    db.execute(
        "UNWIND $rows AS r MATCH (x:Role {id: r.id}) MATCH (f:Fach {name: r.fach}) "
        "MERGE (x)-[:FITS]->(f)",
        {"rows": fit_rows},
    )

    moods = read("moods.csv")
    db.execute(
        "UNWIND $rows AS r MERGE (c:MoodCategory {name: r.category}) "
        "MERGE (m:Mood {name: r.mood}) SET m.description = r.description "
        "MERGE (m)-[:IN_CATEGORY]->(c)",
        {"rows": moods},
    )

    aria_rows = [
        {
            "id": f"{a['aria']}|{a['role']}|{a['opera']}",
            "title": a["aria"],
            "role": f"{a['role']}|{a['opera']}",
            "mood": a["mood"],
        }
        for a in arias
    ]
    db.execute(
        "UNWIND $rows AS r MERGE (a:Aria {id: r.id}) SET a.name = r.title",
        {"rows": aria_rows},
    )
    db.execute(
        "UNWIND $rows AS r MATCH (a:Aria {id: r.id}) MATCH (x:Role {id: r.role}) "
        "MERGE (a)-[:SUNG_BY]->(x)",
        {"rows": aria_rows},
    )
    db.execute(
        "UNWIND $rows AS r MATCH (a:Aria {id: r.id}) MATCH (m:Mood {name: r.mood}) "
        "MERGE (a)-[:HAS_MOOD]->(m)",
        {"rows": aria_rows},
    )
    db.commit()
    return db


def summary(db):
    out = {}
    for label in ["VoiceType", "Fach", "Aria", "Role", "Opera", "Composer", "Language", "Style", "Period", "Mood", "MoodCategory"]:
        out[label] = db.execute(f"MATCH (n:{label}) RETURN count(n) AS n").fetchone()["n"]
    out["relationships"] = db.execute("MATCH ()-[r]->() RETURN count(r) AS n").fetchone()["n"]
    return out


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DB
    d = load(target)
    for k, v in summary(d).items():
        print(f"{k:14s}{v}")
    d.close()
    print(f"Wrote {target}")
