"""Read the supplied manuscript as documentary evidence, without running HTML."""
from html.parser import HTMLParser
from collections import defaultdict
from math import comb
import re

from .core import Record


class Manuscript(HTMLParser):
    def __init__(self):
        super().__init__()
        self.section = None
        self.sections = defaultdict(list)
        self.tables = {}
        self.cell = None
        self.skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip = True
        if tag in ("h2", "h3"):
            self.section = dict(attrs).get("id", "").split("-")[0]
        elif tag == "table":
            self.tables[self.section] = []
        elif tag == "tr":
            self.tables[self.section].append([])
        elif tag in ("td", "th"):
            self.cell = []

    def handle_data(self, data):
        if not self.skip:
            self.sections[self.section].append(data)
            if self.cell is not None:
                self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = False
        if tag in ("th", "td"):
            self.tables[self.section][-1].append(" ".join("".join(self.cell).split()))
            self.cell = None

    def section_text(self, key):
        return " ".join(" ".join(self.sections[key]).split())


def numbers(pattern, text):
    match = re.search(pattern, text)
    if not match:
        raise ValueError(f"Missing count in manuscript near {text[:48]}")
    return [int(n.replace(",","")) for n in match.groups()]


def parse(text):
    doc = Manuscript()
    doc.feed(text)
    doc.close()
    corpus = doc.tables["2"]
    if len(corpus)!=5 or any(len(r)!=4 for r in corpus) or corpus[0][2]!="Seed roles":
        raise ValueError("Unrecognised section 2 corpus table")
    sources = [{"source":r[0], "objects":r[1], "roles":int(r[2])} for r in corpus[1:-1]]
    total, distinct = numbers(r"(\d+) roles, (\d+) distinct values", corpus[-1][2])
    pairs, equal = numbers(r"Of ([\d,]+) seed pairs, .*?: (\d+) equal",doc.section_text("3"))
    connected, graph_total, isolated = numbers(
        r"covering (\d+) of (\d+) seed roles; (\d+) roles are isolated",doc.section_text("3"))
    names = doc.tables["31"][1:]
    if not names or any(len(row)!=3 for row in names):
        raise ValueError("Missing section 3.1 alias table")
    aliases = [dict(standard=a, challenge=b, field=c) for a,b,c in names]
    records = []
    pattern = (r"The seed ([0-9a-fA-F]+) is the curve seed of ([\w-]+) "
               r"and the point seed P of ([\w-]+)")
    for i,(value,curve,point) in enumerate(re.findall(pattern,doc.section_text("33")),1):
        if len(value)!=40:
            raise ValueError("Expected a 160-bit literal in section 3.3")
        for obj,role in [(curve,"curve E"),(point,"point P")]:
            records.append(Record("Recycled Seeds", obj, role, str(int(value,16)), value,
                                  f"manuscript.html section 3.3, statement {i}"))
    if not records:
        raise ValueError("No explicit seed pairs found in section 3.3")
    comparisons = []

    def compare(label, expression, computed, stated, where):
        comparisons.append(dict(label=label, expression=expression, computed=computed,
                                stated=stated, reference=where,
                                status="agrees" if computed==stated else "review"))

    compare("Source subtotals"," + ".join(str(x["roles"]) for x in sources),
            sum(x["roles"] for x in sources),total,"2")
    compare("Graph total",str(graph_total),graph_total,total,"2, 3")
    compare("Connected and isolated",f"{connected} + {isolated}",connected+isolated,total,"3")
    compare("Unordered pairs",f"choose({total}, 2)",comb(total,2),pairs,"2, 3")
    compare("Listed equal pairs",f"{len(aliases)} aliases + {len(records)//2} cross-role",
            len(aliases)+len(records)//2,equal,"3.1, 3.3")
    compare("Distinct if pairs are disjoint",f"{total} - {equal}",total-equal,distinct,"2, 3")
    return records, dict(sources=sources, aliases=aliases, comparisons=comparisons,
                         reported={"roles":total,"distinct":distinct,"pairs":pairs,"equal":equal})


def read(study):
    return parse((study/"manuscript.html").read_text(encoding="utf-8-sig"))
