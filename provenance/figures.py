"""A small shared drawing model for SVG and optional PDF output."""
from html import escape

INK, TEAL, MUTED, GOLD = "#153349", "#006e68", "#52687b", "#9d4b08"


class Chart:
    width = 960

    def __init__(self, title, height):
        self.title, self.height = title, height
        self.marks = []
        self.rect(0, 0, self.width, height, "#ffffff")
        self.text(20, 32, title, 21)

    def text(self, x, y, label, size=16, color=INK, anchor="start", mono=False):
        self.marks.append(("text", x, y, str(label), size, color, anchor, mono))

    def rect(self, x, y, w, h, color):
        self.marks.append(("rect", x, y, w, h, color))

    def svg(self):
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 {self.height}" '
               f'role="img"><title>{escape(self.title)}</title>']
        for kind, x, y, *args in self.marks:
            if kind == "rect":
                w, h, color = args
                out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}"/>')
            else:
                label, size, color, anchor, mono = args
                font = "monospace" if mono else "Arial,sans-serif"
                out.append(f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" '
                           f'fill="{color}" text-anchor="{anchor}">{escape(label)}</text>')
        return "".join(out) + "</svg>"

    def pdf(self, canvas, top):
        canvas.saveState()
        canvas.translate(34, top - self.height * .55)
        canvas.scale(.55,.55)
        for kind, x, y, *args in self.marks:
            if kind == "rect":
                w,h,color = args
                canvas.setFillColor(color)
                canvas.rect(x,self.height-y-h,w,h,stroke=0,fill=1)
            else:
                label,size,color,anchor,mono = args
                canvas.setFillColor(color)
                canvas.setFont("Courier" if mono else "Helvetica",size)
                draw = {"middle":canvas.drawCentredString,"start":canvas.drawString,
                        "end":canvas.drawRightString}[anchor]
                draw(x,self.height-y,label)
        canvas.restoreState()


def figures(result):
    if "distribution" not in result:
        return []
    a = Chart("01   Shared decimal blocks", 405)
    for j, family in enumerate(result["alignments"]):
        y = 76 + j*157
        a.text(20,y,["Private keys  /  46 shared digits","Ephemeral scalars  /  45 shared digits"][j],18,TEAL)
        for i, row in enumerate(family):
            yy = y + 34 + i*34
            a.text(20,yy,["X9.62 J.2.1","X9.62 J.2.2","GEC 2"][i],15)
            x = (362 if not j else 294) - len(row[0])*10.5
            for k, part in enumerate(row):
                color = [MUTED,TEAL,GOLD if i==1 else MUTED,TEAL,MUTED][k]
                if k in (1,3) or (k==2 and i==1):
                    a.rect(x, yy-17, len(part)*10.5,23,"#fff0cf" if k==2 else "#def2ed")
                for digit in part:
                    a.text(x+5.25,yy,digit,16,color,"middle",True)
                    x += 10.5
            a.text(939, yy, sum(len(p.strip("-")) for p in row),15,MUTED,"end")
    a.text(20,388,"Teal marks shared digits. Amber marks insertions. Dashes align the rows. Lengths appear at right.",15,MUTED)

    b = Chart("02   Longest shared decimal run across 153 pairs",320)
    b.rect(25,245,910,1,MUTED)
    for n,count in result["distribution"]:
        x = 17 + 19.5*n
        h = count*2.4
        color = TEAL if n>6 else MUTED
        b.rect(x-6,245-h,12,h,color)
        b.text(x,237-h,count,14,color,"middle")
        b.text(x,266,n,14,INK,"middle")
    b.text(445,144,"No pair has a longest match of 7 to 37 digits",18,INK,"middle")
    b.text(480,302,"Consecutive decimal digits  /  Labels above bars give pair counts",16,MUTED,"middle")
    c = Chart("03   Shared material across four publications",318)
    for y, left, right in [(93,"X9.62","ISO 14888-3"),(252,"GEC 2","X9.63")]:
        link = next(v for v in result["links"] if {v["left"],v["right"]}=={left,right})
        c.rect(242,y,476,2,MUTED)
        c.text(480,y-13,f'{link["values"]} identical values',18,INK,"middle")
        for x,name in [(20,left),(718,right)]:
            c.rect(x,y-30,222,60,"#eaf1f5")
            c.text(x+111,y+7,name,20,INK,"middle")
    c.rect(130,123,2,99,TEAL)
    c.text(155,179,"Shared blocks of 46 and 45 decimal digits",18,TEAL)
    c.text(480,305,"Lines indicate relationships. The direction of transfer is unknown.",15,MUTED,"middle")
    return [a,b,c]
