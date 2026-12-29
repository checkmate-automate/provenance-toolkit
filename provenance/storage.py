import csv
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def store(folder, result):
    pretty = json.dumps(result, indent=2, ensure_ascii=False)
    (folder / "evidence.json").write_text(pretty+"\n", encoding="utf8")
    for key in ("records", "review", "links"):
        items = result[key]
        fields = {"records":list(result["records"][0]), "review":["id","reason"],
                  "links":["left","right","values"]}[key]
        with (folder / (key+".csv")).open("w", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f,fieldnames=fields)
            writer.writeheader()
            writer.writerows(items)

    for key in ("comparisons","aliases","sources","reconciliation","identities","forward"):
        if result.get(key):
            with (folder/(key+".csv")).open("w", encoding="utf8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(result[key][0]))
                writer.writeheader()
                writer.writerows(result[key])
    with closing(sqlite3.connect(folder/"evidence.sqlite")) as db, db:
        db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE observations(id INTEGER PRIMARY KEY, document TEXT, location TEXT,
            role TEXT, decimal TEXT, hex TEXT, source TEXT);
        CREATE INDEX decimal_index ON observations(decimal);
        CREATE TABLE review(id INTEGER REFERENCES observations(id), reason TEXT);
        CREATE TABLE links(document_a TEXT, document_b TEXT, distinct_values INTEGER);
        CREATE TABLE metrics(name TEXT PRIMARY KEY, value INTEGER);
        CREATE TABLE checks(script TEXT PRIMARY KEY, matched_output TEXT);
        CREATE TABLE comparisons(label TEXT PRIMARY KEY, expression TEXT,
            computed INTEGER, stated INTEGER, reference TEXT, status TEXT);
        CREATE TABLE aliases(standard TEXT, challenge TEXT, field TEXT);
        CREATE TABLE sources(source TEXT, objects TEXT, roles INTEGER);
        CREATE TABLE reconciliation(source TEXT,printed INTEGER,ledger INTEGER,difference INTEGER);
        CREATE TABLE identities(first TEXT,second TEXT,relationship TEXT,first_source TEXT,second_source TEXT);
        CREATE TABLE forward(id INTEGER PRIMARY KEY REFERENCES observations(id),document TEXT,
            location TEXT,procedure TEXT,field TEXT,status TEXT,expected TEXT,actual TEXT,inputs TEXT,detail TEXT);
        CREATE TABLE metadata(name TEXT PRIMARY KEY, value TEXT);
        """)
        db.executemany("INSERT INTO reconciliation VALUES(:source,:printed,:ledger,:difference)",
                       result.get("reconciliation",[]))
        db.executemany("INSERT INTO identities VALUES(:first,:second,:relationship,:first_source,:second_source)",
                       result.get("identities",[]))
        db.executemany("INSERT INTO comparisons VALUES(:label,:expression,:computed,:stated,:reference,:status)",
                       result.get("comparisons",[]))
        db.executemany("INSERT INTO aliases VALUES(:standard,:challenge,:field)",result.get("aliases",[]))
        db.executemany("INSERT INTO sources VALUES(:source,:objects,:roles)",result.get("sources",[]))
        db.executemany("INSERT INTO observations VALUES(:id,:document,:location,:role,:decimal,:hex,:source)",
                       result["records"])
        db.executemany("INSERT INTO forward VALUES(:id,:document,:location,:procedure,:field,"
                       ":status,:expected,:actual,:inputs,:detail)", result.get("forward",[]))
        db.executemany("INSERT INTO review VALUES(:id,:reason)", result["review"])
        db.executemany("INSERT INTO links VALUES(:left,:right,:values)", result["links"])
        db.executemany("INSERT INTO metrics VALUES(?,?)", result["metrics"].items())
        db.executemany("INSERT INTO checks VALUES(?,?)", result.get("outputs",{}).items())
        db.executemany("INSERT INTO metadata VALUES(?,?)",
                       [(k,json.dumps(v)) for k,v in result["metadata"].items()])
    if "outputs" in result:
        (folder/"checks").mkdir()
        for script, output in result["outputs"].items():
            (folder/"checks"/(Path(script).stem+".txt")).write_text(output,encoding="utf8")
