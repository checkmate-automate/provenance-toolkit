"""Standalone LaTeX summary of study counts and open review items."""


def clean(value):
    escapes = {"\\":r"\textbackslash{}", "~":r"\textasciitilde{}", "^":r"\textasciicircum{}"}
    escapes.update({c:"\\"+c for c in "#%$&_{}"})
    return "".join(escapes.get(c,c) for c in str(value))


def export_tex(folder,title,metrics,issues,comparisons=(),note=""):
    lines = [r"\documentclass{article}", r"\begin{document}",
             r"\section*{"+clean(title)+"}"]
    if comparisons:
        lines.append(clean(note) if note else "Manuscript checks only. The original dataset was unavailable.")
        for row in comparisons:
            lines.append(r"\par " + clean(f'{row["label"]}: {row["expression"]} = {row["computed"]}, reported {row["stated"]} ({row["status"]})'))
    for heading, items in [("Verified counts",metrics),("Unresolved observations",issues)]:
        lines.extend([r"\subsection*{"+heading+"}", r"\begin{tabular}{lr}"])
        lines.extend(clean(k)+" & "+str(v)+r" \\" for k,v in items.items())
        lines.append(r"\end{tabular}")
    lines.append(r"\end{document}")
    (folder/"report.tex").write_text("\n".join(lines)+"\n",encoding="utf8")
