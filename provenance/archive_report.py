"""Coverage summary for the historical archive."""
from collections import defaultdict

HEADINGS = ["Challenge", "Seeds", "Cofactor", "Prime rule", "Order check", "Answer reported"]
LABELS = ["Seed replay", "Cofactor", "Prime relation", "Published n", "Published answer"]
NOTES = [
    "The 2009 report gives ten answers. A dash means no answer listed or a check does not apply.",
    "Dates come from section 6.1. They describe the archive and make no claim about current status.",
    "Eight prime x values use the point seed throughout, following Recycled Seeds footnote 1.",
    "ECC2K-163 lists a twice. We read the second entry as b = 1. Binary points use published starting y.",
    "The order check verifies nP and nQ equal infinity. It does not determine the full curve order.",
    "The 48 infinity encodings account for every repeated output pair in the generic record statistics.",
]


def coverage(result):
    cases = defaultdict(lambda: defaultdict(list))
    for item in result["forward"]:
        cases[item["location"]][item["procedure"]].append(item)
    for name, groups in cases.items():
        row = [name]
        for label in LABELS:
            entries = groups[label]
            passed = sum(e["status"] == "Reproduced" for e in entries)
            if not entries:
                row.append("-")
            elif label == "Published answer":
                row.append(entries[0]["detail"].split(", ")[-1] if passed else "Mismatch")
            else:
                row.append(f"{passed}/{len(entries)}")
        yield row


def cover(result, c, text):
    text(41,796,"PROVENANCE    /    CASE STUDY 03                                   HISTORICAL SNAPSHOT    /    2009",10)
    text(41,757,"Certicom ECC Challenge archive",26,font="Times-Bold")
    m = result["metrics"]
    text(41,730,f"{m['Cases']} challenges     /     {m['Reproduced']} of {len(result['forward'])} checks passed"
         f"     /     {m.get('Published answer',0)} published answers matched",12)
    for i,row in enumerate([HEADINGS, *coverage(result)]):
        y = 691 - i*18
        if i%2 == 0:
            c.setFillColor("#daeeea" if not i else "#f0f4f6")
            c.rect(41,y-5,512,18,stroke=0,fill=1)
        for x,value in zip((47,139,193,254,327,420),row):
            text(x,y,value,10,font="Helvetica" if i else "Helvetica-Bold")
    text(41,218,"Scope and sources",16,font="Times-Bold")
    for i,line in enumerate(NOTES):
        text(41,195-i*16,line,9)
    for i,(doc,url) in enumerate(result["metadata"]["documents"].items()):
        text(41,80-i*16,doc+"   /   "+url,8)
    c.showPage()
