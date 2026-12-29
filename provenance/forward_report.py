"""Reports for declared public test vectors."""
from html import escape
from .forward import STATES

SCOPE = ("A match confirms the declared transformation for the supplied bytes. "
         "It cannot establish how the source chose those inputs.")


def sections(result, table):
    checks = result["forward"]
    rows = [[r[k] for k in ("document","location","procedure","field","status","detail")]
            for r in checks]
    out = ["<p>"+SCOPE+"</p>", "<h2>Output checks</h2>",
           table(["Source","Case","Procedure","Field","Status","Evidence"],rows),
           '<p><a href="forward.csv">Download complete comparisons</a></p>']
    for row in checks:
        ident = " / ".join(row[k] for k in ("document","location","field","status"))
        out.append("<details><summary>"+escape(ident)+"</summary>")
        for key in ("inputs","expected","actual"):
            out.append(f'<strong>{key.title()}</strong><pre>{escape(row[key] or "Unavailable")}</pre>')
        out.append("</details>")
    for doc, source in result["metadata"].get("documents",{}).items():
        out.append(f"<p>{escape(doc)} &nbsp; {escape(str(source))}</p>")
    return out


def pdf_report(folder,result):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.pagesizes import A4
    c = Canvas(str(folder/"report.pdf"), pagesize=A4)
    c.setTitle(result["metadata"]["title"])
    ink, green, muted = "#153349", "#006e68", "#425969"

    def text(x,y,value,size=10,color=ink,font="Helvetica",width=495):
        value = str(value)
        if c.stringWidth(value,font,size)>width:
            while value and c.stringWidth(value+"...",font,size)>width:
                value = value[:-1]
            value += "..."
        c.setFont(font,size)
        c.setFillColor(color)
        c.drawString(x,y,value)

    checks = result["forward"]
    archive = result["metadata"].get("format") == "certicom-archive-v1"
    if archive:
        from .archive_report import cover
        cover(result, c, text)
    for start in range(0,len(checks),20):
        text(41,796,"PROVENANCE    /    PUBLIC TEST VECTORS",10,green,"Helvetica-Bold")
        text(41,756,result["metadata"]["title"],26,ink,"Times-Bold")
        text(41,730,f'{result["metrics"]["Cases"]} cases    /    {len(checks)} output checks    /    '
                    f'{result["metrics"]["Distinct values"]} distinct expected values',11,muted)
        for j,state in enumerate(STATES):
            x = 41+j*130
            text(x,692,result["metrics"][state],23,green,"Times-Bold")
            text(x,677,state,10,muted)
        xs = (47,139,226,350,413)
        widths = (86,82,119,57,127)
        text(41,638,"Results by source",17,ink,"Times-Bold")
        for i,r in enumerate([None]+checks[start:start+20]):
            y = 610-i*21
            if i%2==0:
                c.setFillColor("#dfeeea" if not i else "#f0f4f6")
                c.rect(41,y-6,512,20,stroke=0,fill=1)
            values = (["Document","Location","Procedure","Field","Result"] if not r
                      else [r[k] for k in ("document","location","procedure","field","status")])
            for x,v,w in zip(xs,values,widths):
                text(x,y,v,10,"#96430a" if i and v in STATES[1:] else ink,
                     "Helvetica" if i else "Helvetica-Bold",w)
        text(41,151,"Scope and evidence",16,ink,"Times-Bold")
        text(41,127,"Each row compares a declared output with bytes computed from the supplied public inputs.")
        text(41,111,"Agreement does not establish how those inputs were chosen. See forward.csv for complete values.")
        text(41,82,"Input SHA-256    "+result["metadata"]["sha256"],8,muted,"Courier")
        text(41,53,f'Provenance {result["metadata"]["version"]}   /   Python {result["metadata"]["python"]}   /   Page {start//20+1+int(archive)}',9,muted)
        c.showPage()
    c.save()
