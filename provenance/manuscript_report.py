"""Presentation of reported claims and checked counts."""
from html import escape


def html_sections(result, table):
    items = result["comparisons"]
    out = ['<p>'+escape(result["metadata"]["scope"])+'</p>']
    for v in items:
        if v["status"]=="review":
            out.append('<aside style="border-left:4px solid #b55316;padding:16px;background:#fff1df">'
                       f'<strong>Review section {escape(v["reference"])} · {escape(v["label"])}</strong>'
                       f'<br>{escape(v["expression"])} = {v["computed"]}. The manuscript reports {v["stated"]}. '
                       'Check the source counts and any exclusions before changing the total.</aside>')
    out.append('<h2>Counts reported in the manuscript</h2>')
    out.append(table(["Source","Objects","Roles"],[(r["source"],r["objects"],r["roles"]) for r in result["sources"]]))
    out.append('<h2>Arithmetic checks</h2>')
    out.append(table(["Check","Expression","Computed","Reported","Section","Status"],
                     [[v[k] for k in ("label","expression","computed","stated","reference","status")] for v in items]))
    out.append('<p>Agreement checks the arithmetic of the claims. It does not establish corpus completeness.</p>')
    out.append('<h2>Reported aliases · section 3.1</h2>')
    out.append(table(["X9.62","Challenge","Field"], [[x["standard"],x["challenge"],x["field"]] for x in result["aliases"]]))
    out.append('<p>The alias table gives names and fields. The four corresponding pairs of seed literals are absent.</p>')
    out.append('<h2>Printed role assignments · section 3.3</h2>')
    out.append(table(["Object","Role","Hexadecimal literal"],[(r["location"],r["role"],r["hex"]) for r in result["records"]]))
    out.append('<p><a href="comparisons.csv">Count checks</a> · <a href="aliases.csv">Aliases</a> · '
               '<a href="sources.csv">Source counts</a></p>')
    return out


def manuscript_pdf(folder, result):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.pagesizes import A4
    c = Canvas(str(folder/"report.pdf"),pagesize=A4)
    c.setTitle(result["metadata"]["title"] + " - manuscript audit")
    ink, green, muted, amber = "#153349","#006e68","#495d70","#974616"

    def text(x,y,label,size=10,font="Helvetica",color=ink):
        c.setFont(font,size)
        c.setFillColor(color)
        c.drawString(x,y,str(label))

    def heading(y,title):
        text(40,y,title,17,"Times-Bold")

    def row(y,values,positions,head=False,warning=False):
        if head or warning:
            c.setFillColor("#ffefd9" if warning else "#e8f2f1")
            c.rect(40,y-6,515,19,stroke=0,fill=1)
        for x,v in zip(positions,values,strict=True):
            text(x,y,v,9.2,"Helvetica-Bold" if head else "Helvetica",amber if warning else ink)

    text(40,794,"PROVENANCE    /    STUDY 02    /    MANUSCRIPT AUDIT",10,"Helvetica-Bold",green)
    text(40,748,result["metadata"]["title"],31,"Times-Bold")
    text(40,724,"Ashok Monks   /   21 December 2026   /   Author-supplied HTML",10,"Helvetica",muted)
    text(40,694,"Scope: internal consistency and printed role assignments. The full dataset was unavailable.")
    c.setFillColor("#ffefd9")
    c.rect(40,620,515,54,stroke=0,fill=1)
    v = result["comparisons"][0]
    text(52,651,f'Section 2   /   {v["expression"]} = {v["computed"]} roles. The total row reports {v["stated"]}.',
         12,"Helvetica-Bold",amber)
    text(52,632,"Check for overlap or exclusions in the source rows before revising the total.",10,"Helvetica",amber)
    heading(590,"Source counts as printed")
    pos=[47,292,509]
    row(565,["Source","Objects","Roles"],pos,True)
    for i,s in enumerate(result["sources"]):
        row(544-19*i,[s["source"],s["objects"],s["roles"]],pos)
    heading(470,"Consistency of reported counts")
    pos=[47,187,327,389,444,505]
    row(446,["Check","Expression","Computed","Reported","Section","Status"],pos,True)
    for i,v in enumerate(result["comparisons"]):
        row(425-19*i,list(v.values()),pos,warning=v["status"]=="review")
    heading(299,"Two printed values across four roles")
    pos=[47,166,260]
    row(274,["Object","Role","Hexadecimal literal, 20 bytes"],pos,True)
    for i,r in enumerate(result["records"]):
        y=251-i*19
        text(47,y,r["location"])
        text(166,y,r["role"])
        text(260,y,r["hex"],10,"Courier")
    text(40,155,"Section 3.3 assigns each printed value to both a curve and a point. The four additional")
    text(40,141,"alias pairs in section 3.1 are listed by name only. Their values require source confirmation.")
    heading(107,"Evidence still needed")
    text(40,85,"Reconcile the source rows with the role ledger and document how aliases are counted.")
    text(40,60,"Source SHA-256   "+result["metadata"]["sha256"],8,"Courier",muted)
    c.save()
