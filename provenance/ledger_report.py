"""Render source reconciliation and the six exact documentary identities."""
from html import escape

NOTE = ("Section 2 should list 38 OpenSSL and supplemental SEC 2 roles. "
        "The four normal-basis roles bring the standards subtotal to 42. "
        "The 66 challenge roles bring the total to 108.")


def html_sections(result,table):
    return [
        '<p>'+escape(result["metadata"]["scope"])+'</p>',
        '<aside style="border-left:4px solid #b55316;padding:16px;background:#fff1df">'
        '<strong>One table correction</strong><br>'+NOTE+'</aside>',
        '<h2>Manuscript and ledger</h2>',
        table(["Source","Printed","Ledger","Printed minus ledger"],
              [list(r.values()) for r in result["reconciliation"]]+[["Source row sum",112,108,4]]),
        '<p>The total row already says 108. The 65 selected OpenSSL names describe 57 domains. '
        'Only 38 contribute a seed role, including sect163r2 from '
        '<a href="https://www.secg.org/SEC2-Ver-1.0.pdf#page=34">SEC 2 v1.0 §3.4.3</a>.</p>',
        '<h2>Exact identities</h2>',
        table(["First assignment","Second assignment","Role comparison","First reference","Second reference"],
              [list(r.values()) for r in result["identities"]]),
        '<p>The four section 3.1 pairs agree on the printed seed field. This check does not establish '
        'that all domain parameters match. The two section 3.3 statements also agree with the ledger.</p>',
        '<h2>Count reconciliation</h2>',
        table(["Check","Basis","Computed","Stated","Section","Status"],
              [list(r.values()) for r in result["comparisons"]]),
        '<p><a href="reconciliation.csv">Source totals</a> · <a href="identities.csv">Identity pairs</a> · '
        '<a href="comparisons.csv">Arithmetic checks</a></p>',
    ]


def ledger_pdf(folder,result):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.pagesizes import A4
    c=Canvas(str(folder/"report.pdf"),pagesize=A4)
    c.setTitle("Recycled Seeds | Source reconciliation")
    ink,green,gray,amber="#143349","#00675f","#445d70","#954409"

    def text(x,y,s,size=10,font="Helvetica",color=ink):
        c.setFont(font,size)
        c.setFillColor(color)
        c.drawString(x,y,str(s))

    def box(x,y,w,h,color):
        c.setFillColor(color)
        c.rect(x,y,w,h,fill=1,stroke=0)

    def row(y,cells,columns,head=False):
        if head:
            box(40,y-6,515,20,"#e6f2ef")
        for x,s in zip(columns,cells,strict=True):
            text(x,y,s,9.6,"Helvetica-Bold" if head else "Helvetica",green if head else ink)

    text(40,792,"PROVENANCE    /    STUDY 02    /    SOURCE RECONCILIATION",10,"Helvetica-Bold",green)
    text(40,749,"Recycled Seeds",31,"Times-Bold")
    text(40,725,"Ashok Monks   /   21 December 2026   /   Manuscript and archived role ledger",10,"Helvetica",gray)
    for i,name in enumerate(["Source matches","Distinct values","Unordered pairs","Equal pairs of occurrences"]):
        x=40+130*i
        text(x,683,f'{result["metrics"][name]:,}',23,"Times-Bold",green)
        text(x,665,name,9,"Helvetica",gray)
    box(40,581,515,64,"#fff0dc")
    text(52,622,"Section 2   /   Change the first source count from 42 to 38.",13,"Helvetica-Bold",amber)
    text(52,602,"The figure 42 includes the four normal-basis roles. The printed total of 108 is correct.",10)
    text(40,549,"Source counts",17,"Times-Bold")
    pos=[47,340,413,484]
    row(524,["Source","Printed","Ledger","Excess"],pos,True)
    for i,r in enumerate(result["reconciliation"]):
        row(502-i*19,list(r.values()),pos)
    row(444,["Sum of source rows",sum(x["printed"] for x in result["reconciliation"]),
             sum(x["ledger"] for x in result["reconciliation"]),4],pos,True)
    text(40,412,"The selected OpenSSL records contain 65 names for 57 distinct domains. Of the 38 roles,")
    text(40,398,"37 have explicit OpenSSL seed records. SEC 2 v1.0 section 3.4.3 supplies sect163r2.")
    text(40,361,"Six exact matches across 108 roles",17,"Times-Bold")
    pos=[47,180,313,445]
    row(336,["First assignment","Second assignment","Roles","Ledger rows"],pos,True)
    for i,r in enumerate(result["identities"]):
        lines=[r[k].split(":")[1].split()[0] for k in ("first_source","second_source")]
        row(314-i*19,[r["first"],r["second"],r["relationship"]," / ".join(lines)],pos)
    text(40,188,"The four same-role pairs match the names in section 3.1. The other two pairs agree with")
    text(40,174,"the printed assignments in section 3.3. Each repeated value occurs twice.")
    text(40,137,"Scope",17,"Times-Bold")
    text(40,113,"These checks compare exact 20-byte values and source counts. They do not establish full")
    text(40,99,"parameter equivalence, editing history or the paper's other experimental conclusions.")
    text(40,58,"Ledger SHA-256   "+result["metadata"]["input_digests"]["seeds.csv"],8,"Courier",gray)
    c.save()
