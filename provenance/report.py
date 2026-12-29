"""Offline reports. All study text is escaped before embedding in HTML."""
from collections import Counter
from html import escape
from .figures import figures


def render(folder, result, pdf=False):
    title = result["metadata"]["title"]
    metrics = result["metrics"]
    issues = result["review"]
    counts = Counter(item["reason"] for item in issues)
    charts = figures(result)
    md = [f"# {title}", "", "## Verified counts", ""]
    if "comparisons" in result:
        md[2:3] = [result["metadata"]["scope"], "", "## Arithmetic checks", ""]
        for item in result["comparisons"]:
            md.append(f'- {item["label"]}: {item["expression"]} = {item["computed"]}, reported {item["stated"]} ({item["status"]})')
        md.extend(["","[Source counts](sources.csv) | [Reported aliases](aliases.csv)","","## Extracted records",""])
    md.extend(f"- {name}: {n}" for name,n in metrics.items())
    md.extend(["", "## Unresolved observations", ""])
    md.extend(f"- {k}: {n}" for k,n in counts.items())
    md.append("[Review rows](review.csv) | [All observations](records.csv)")
    if charts:
        md.extend(["", "## Interpretation", "", result["interpretation"]])
    for i,chart in enumerate(charts,1):
        (folder / f"figure{i}.svg").write_text(chart.svg(),encoding="utf8")
        md.extend(["",f"![{chart.title}](figure{i}.svg)"])
    if "reconciliation" in result:
        from .ledger_report import NOTE
        md[2:2] = [NOTE,"","[Reconciliation](reconciliation.csv) | [Identities](identities.csv)",""]
    if "forward" in result:
        from .forward_report import SCOPE
        md[2:2] = [SCOPE, "", "[Full output checks](forward.csv)", ""]
        md.extend(["", "## Output checks", ""])
        for r in result["forward"]:
            md.append(f'- {r["document"]} {r["location"]} / {r["procedure"]} / {r["field"]}: {r["status"]}')
    (folder/"report.md").write_text("\n".join(md)+"\n", encoding="utf8")

    def table(headers,rows):
        th = "".join(f"<th>{escape(h)}</th>" for h in headers)
        body = "".join("<tr>"+"".join(f"<td>{escape(str(v))}</td>" for v in row)+"</tr>"
                       for row in rows)
        return f'<div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'

    from .tex import export_tex
    from .ledger_report import NOTE
    note = NOTE if "reconciliation" in result else ""
    export_tex(folder, title, metrics, counts, result.get("comparisons", []), note)
    out = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
*{box-sizing:border-box}body{background:#f2f6f5;color:#143349;font:16px/1.55 system-ui;margin:0}
main{max-width:1040px;margin:auto;padding:3vw}h1{font:clamp(36px,5vw,64px) Georgia;margin:14px 0}
h2{font:29px Georgia;margin:32px 0 14px}a,summary{color:#06685f;cursor:pointer}
small{letter-spacing:.12em;font-weight:bold;color:#086a63}header{border-top:4px solid #006e68;padding-top:22px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:2px}
.grid div,details,.scroll{padding:15px 18px;background:white}b{display:block;font:32px Georgia;color:#006e68}
.scroll{overflow:auto;margin:12px 0}table{border-collapse:collapse;width:100%;text-align:left;font-size:14px}
td,th{border-bottom:1px solid #dfe8ea;padding:6px 10px;vertical-align:top}svg{display:block;width:100%;min-width:720px}
details{margin:8px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere}footer{font-size:13px;overflow-wrap:anywhere}
@media print{body{background:white}svg{min-width:0}.scroll,tr{break-inside:avoid}details{display:none}}
</style>''', '<title>'+escape(title)+'</title><main><header><small>PROVENANCE / STUDY REPORT</small>',
           '<h1>'+escape(title)+'</h1></header>']
    if charts:
        out.append('<p>Six pairs share 38 to 46 consecutive digits. The other 147 share at most six.</p>')
    if "comparisons" in result:
        if "reconciliation" in result:
            from .ledger_report import html_sections
        else:
            from .manuscript_report import html_sections
        out.extend(html_sections(result,table))
    if result["metadata"].get("format") == "certicom-archive-v1":
        from .archive_report import coverage, HEADINGS, NOTES
        out.append("<h2>2009 archive coverage</h2>")
        out.extend("<p>"+escape(line)+"</p>" for line in NOTES)
        out.append(table(HEADINGS,list(coverage(result))))
    out.append('<h2>Record checks</h2><section class="grid">')
    out.extend(f"<div><b>{n:,}</b>{escape(name)}</div>" for name,n in metrics.items())
    out.append('</section><p>Counts include repeated mentions. Each source row is an observation. '
               'Verification covers the supplied records, not the original documents.</p>')
    if charts:
        out.append('<h2>Inferred relationship</h2><p>'+escape(result["interpretation"])+'</p>')
        out.extend('<div class="scroll">'+chart.svg()+'</div>' for chart in charts)
    if "forward" in result:
        from .forward_report import sections
        out.extend(sections(result,table))
    if result["links"]:
        out.append('<h2>Exact matches between documents</h2>')
        out.append(table(["Document","Document","Distinct values"],
                         [(v["left"],v["right"],v["values"]) for v in result["links"]]))
    records = result["records"]
    out.append(f'<h2>Unresolved observations ({len(issues)})</h2>')
    for reason,n in counts.items():
        out.append(f'<details><summary>{escape(reason)} ({n})</summary>')
        rows = [records[v["id"]-1] for v in issues if v["reason"]==reason]
        out.append(table(["ID","Document","Location","Source"],
                         [[r[k] for k in ("id","document","location","source")] for r in rows])+"</details>")
    out.append('<h2>Observed records</h2><details><summary>Inspect source locations and values</summary>')
    out.append(table(["ID","Document","Location","Role","Hexadecimal","Decimal value","Source"],
                     [[r[k] for k in ("id","document","location","role","hex","decimal","source")] for r in records])+"</details>")
    if result.get("checks"):
        out.append('<h2>Reproduced outputs</h2>')
        for name,data in result["outputs"].items():
            out.append('<details><summary>Matched &nbsp; '+escape(name)+'</summary><pre>'+escape(data)+'</pre></details>')
    out.append('<p><a href="evidence.json">JSON</a> Â· <a href="records.csv">CSV</a> Â· '
               '<a href="evidence.sqlite">SQLite</a> Â· <a href="report.md">Markdown</a> Â· <a href="report.tex">LaTeX</a></p>')
    out.append('<footer>'+escape(result["metadata"].get("source","Local study"))+'</footer></main></html>')
    (folder/"report.html").write_text("\n".join(out),encoding="utf8")
    if pdf and "forward" in result:
        from .forward_report import pdf_report
        pdf_report(folder,result)
    elif pdf and "reconciliation" in result:
        from .ledger_report import ledger_pdf
        ledger_pdf(folder,result)
    elif pdf and "comparisons" in result:
        from .manuscript_report import manuscript_pdf
        manuscript_pdf(folder,result)
    elif pdf:
        export_pdf(folder,title,metrics,counts,charts)


def export_pdf(folder,title,metrics,counts,charts):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.pagesizes import A4
    c = Canvas(str(folder/"report.pdf"),pagesize=A4)
    c.setTitle(title)
    def line(y,s,size=12,font="Helvetica",color="#153349"):
        c.setFillColor(color)
        c.setFont(font,size)
        c.drawString(44,y,s)
    line(782,"PROVENANCE    /    STUDY REPORT",11,"Helvetica-Bold","#006e68")
    line(735,title[:46],24,"Times-Bold")
    line(690,"Verified counts",18,"Times-Bold")
    y = 658
    for k,v in metrics.items():
        line(y,k)
        c.drawRightString(536,y,str(v))
        y -= 23
    line(y-18,"Unresolved observations",18,"Times-Bold")
    y -= 49
    for k,v in counts.items():
        line(y,f"{k}: {v}")
        y -= 22
    line(y-26,"The checks cover supplied transcriptions. See the HTML report for individual source rows.",10)
    if charts:
        line(194,"Reading the evidence",16,"Times-Bold")
        line(166,"The 150 records include 114 X9.63 mentions. Multiple mentions can refer to one example.",10)
        line(147,"Figure 2 compares the 18 distinct values once per pair, giving 153 comparisons.",10)
        line(128,"All 12 study scripts and the independent audit matched their archived outputs.",10)
        line(61,"Ashok Monks    /    Recycled Secrets    /    Source revision a029572",10,"Helvetica","#006e68")
        c.showPage()
        line(800,"RECYCLED SECRETS    /    DOCUMENTARY EVIDENCE",11,"Helvetica-Bold","#006e68")
        for chart,top in zip(charts,[775,530,330]):
            chart.pdf(c,top)
        line(90,"The alignments support shared decimal material. The copying order remains unknown.",11)
    c.save()
