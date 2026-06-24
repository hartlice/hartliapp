"""Build a multi-calc workbook: a Register summary sheet + one detail sheet per calc."""
import io, re
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from calc import compute, FIELDS, GROUPS

A = "Arial"
HF = Font(name=A, size=12, bold=True, color="FFFFFF"); HFILL = PatternFill("solid", fgColor="1F4E78")
SF = Font(name=A, size=10, bold=True, color="FFFFFF"); SFILL = PatternFill("solid", fgColor="4472C4")
LB = Font(name=A, size=10, bold=True); LF = Font(name=A, size=10)
IF_ = Font(name=A, size=10, bold=True, color="0000FF"); IFILL = PatternFill("solid", fgColor="FFF2CC")
RF = Font(name=A, size=10, bold=True); RFILL = PatternFill("solid", fgColor="E2EFDA")
OKF = Font(name=A, size=10, bold=True, color="00B050"); BADF = Font(name=A, size=10, bold=True, color="C00000")
WARNF = Font(name=A, size=10, bold=True, color="C55A11")
thin = Side(style="thin", color="BFBFBF"); BOX = Border(thin, thin, thin, thin)
META = {k: (l, u, g) for (k, l, u, d, g) in FIELDS}

def _status_font(s):
    return OKF if s == "OK" else (BADF if s == "FAIL" else WARNF)

def _safe_sheet_name(name, used):
    n = re.sub(r'[\\/?*\[\]:]', '-', str(name))[:28] or "Calc"
    base = n; i = 2
    while n in used:
        n = f"{base[:26]}_{i}"; i += 1
    used.add(n); return n

def _detail_sheet(wb, used, idx, rec):
    inp = rec["inputs"]; o = compute(inp)
    title = f"{idx:02d} {inp.get('ref','')}"
    ws = wb.create_sheet(_safe_sheet_name(title, used))
    ws.sheet_view.showGridLines = False
    for col, w in {"A": 30, "B": 12, "C": 9, "D": 22, "E": 12}.items():
        ws.column_dimensions[col].width = w
    ws.merge_cells("A1:E1"); ws["A1"] = "HARTLI CONSULTING ENGINEERS"; ws["A1"].font = HF; ws["A1"].fill = HFILL
    ws.merge_cells("A2:E2")
    ws["A2"] = f"Timber Floor Beam — {inp.get('ref','')}  ({inp.get('desc','')})"
    ws["A2"].font = SF; ws["A2"].fill = SFILL
    r = 4
    def row(lbl, val, unit="", style="calc"):
        nonlocal r
        ws.cell(r, 1, lbl).font = LF
        c = ws.cell(r, 2, val)
        c.alignment = Alignment(horizontal="center")
        if isinstance(val, (int, float)):
            c.number_format = "#,##0" if abs(val) >= 1000 else "0.00"
        if style == "input": c.font = IF_; c.fill = IFILL
        elif style == "res": c.font = RF; c.fill = RFILL
        else: c.font = LF
        c.border = BOX
        ws.cell(r, 3, unit).font = LF
        r += 1
    def header(t):
        nonlocal r
        ws.merge_cells(f"A{r}:E{r}"); ws.cell(r, 1, t).font = SF; ws.cell(r, 1).fill = SFILL; r += 1
    # inputs grouped
    for grp in GROUPS:
        if grp == "ID":
            continue
        header(grp)
        for (k, l, u, d, g2) in FIELDS:
            if g2 == grp:
                v = inp.get(k, d)
                row(l, v, u, "input")
        r += 1
    # results
    header("RESULTS")
    row("Σ Dead load  wdl", o["Swdl"], "kN/m", "res")
    row("Σ Live (moment eq)  wll", o["Swll"], "kN/m", "res")
    row("Design UDL  w*", o["wstar"], "kN/m")
    row("M*  /  øM", o["Mstar"], "kNm", "res"); ws.cell(r-1,4,o["phiM"]).font=LF; ws.cell(r-1,4).number_format="0.00"; ws.cell(r-1,5,"kNm").font=LF
    row("V*  /  øV", o["Vstar"], "kN", "res"); ws.cell(r-1,4,o["phiV"]).font=LF; ws.cell(r-1,4).number_format="0.00"; ws.cell(r-1,5,"kN").font=LF
    row("M(dl)* / øM(dl)", o["Mdl"], "kNm"); ws.cell(r-1,4,o["phiMdl"]).font=LF; ws.cell(r-1,4).number_format="0.00"
    row("V(dl)* / øV(dl)", o["Vdl"], "kN"); ws.cell(r-1,4,o["phiVdl"]).font=LF; ws.cell(r-1,4).number_format="0.00"
    row("Reaction Rdl / Rll", o["Rdl"], "kN"); ws.cell(r-1,4,o["Rll"]).font=LF; ws.cell(r-1,4).number_format="0.00"
    row("δ long-term / limit", o["dLT"], "mm", "res"); ws.cell(r-1,4,o["limLT"]).font=LF; ws.cell(r-1,4).number_format="0.00"
    row("δ short-term LL / limit", o["dSLL"], "mm"); ws.cell(r-1,4,o["limSLL"]).font=LF; ws.cell(r-1,4).number_format="0.00"
    row("δ Total / limit", o["dTot"], "mm", "res"); ws.cell(r-1,4,o["limTot"]).font=LF; ws.cell(r-1,4).number_format="0.00"
    row("1 kN midspan δ / limit", o["d1kN"], "mm"); ws.cell(r-1,4,o["vib_lim"]).font=LF; ws.cell(r-1,4).number_format="0.00"
    r += 1
    header("CHECKS")
    def chkrow(lbl, ratio, status):
        nonlocal r
        ws.cell(r, 1, lbl).font = LF; ws.cell(r,1).border=BOX
        c = ws.cell(r, 2, ratio); c.number_format = "0.00"; c.alignment = Alignment(horizontal="center"); c.font=LF; c.border=BOX
        s = ws.cell(r, 3, status); s.font = _status_font(status); s.alignment = Alignment(horizontal="center"); s.border=BOX
        r += 1
    chkrow("Bending long-term", o["r_Mdl"], o["s_Mdl"])
    chkrow("Bending strength", o["r_M"], o["s_M"])
    chkrow("Shear long-term", o["r_Vdl"], o["s_Vdl"])
    chkrow("Shear strength", o["r_V"], o["s_V"])
    chkrow("Deflection long-term", o["r_dLT"], o["s_dLT"])
    chkrow("Deflection short-term LL", o["r_dSLL"], o["s_dSLL"])
    chkrow("Deflection total", o["r_dTot"], o["s_dTot"])
    chkrow("Vibration (1 kN)", o["d1kN"]/o["vib_lim"], "OK" if o["vib_ok"] else "Warning")
    r += 1
    ws.merge_cells(f"A{r}:E{r}")
    c = ws.cell(r, 1, f"OVERALL:  {o['overall']}   (governing utilisation {o['governing_ratio']:.2f})")
    c.font = Font(name=A, size=11, bold=True, color="FFFFFF"); c.fill = HFILL

def build_register(calcs):
    """calcs: list of {'inputs': {...}}.  Returns xlsx bytes."""
    wb = Workbook(); reg = wb.active; reg.title = "Register"
    reg.sheet_view.showGridLines = False
    cols = ["#", "Reference", "Description", "Span L", "Centres", "Section dD×dW",
            "M* (kNm)", "øM (kNm)", "Bend util", "V* (kN)", "øV (kN)", "Shear util",
            "δTotal (mm)", "δlim (mm)", "Defl util", "Gov. util", "Status"]
    for j, h in enumerate(cols, 1):
        c = reg.cell(1, j, h); c.font = SF; c.fill = SFILL
        c.alignment = Alignment(horizontal="center", wrap_text=True); c.border = BOX
    reg.row_dimensions[1].height = 30
    for i, rec in enumerate(calcs, 1):
        inp = rec["inputs"]; o = compute(inp)
        bend = max(o["r_Mdl"], o["r_M"]); shear = max(o["r_Vdl"], o["r_V"])
        defl = max(o["r_dLT"], o["r_dSLL"], o["r_dTot"])
        vals = [i, inp.get("ref",""), inp.get("desc",""), inp.get("L"), inp.get("cts"),
                f"{int(inp.get('dD'))}×{int(inp.get('dW'))}",
                o["Mstar"], o["phiM"], bend, o["Vstar"], o["phiV"], shear,
                o["dTot"], o["limTot"], defl, o["governing_ratio"], o["overall"]]
        for j, v in enumerate(vals, 1):
            c = reg.cell(i+1, j, v); c.border = BOX; c.font = LF
            c.alignment = Alignment(horizontal="center")
            if isinstance(v, float):
                c.number_format = "0.00"
            if j == 17:  # status
                c.font = OKF if v == "PASS" else (BADF if v.startswith("FAIL") else WARNF)
            if j == 16:  # gov util
                c.font = BADF if v > 1.0 else LF
    widths = [4,14,22,9,9,14,10,10,9,9,10,9,11,10,9,9,24]
    from openpyxl.utils import get_column_letter
    for j, w in enumerate(widths, 1):
        reg.column_dimensions[get_column_letter(j)].width = w
    reg.freeze_panes = "A2"
    used = set()
    for i, rec in enumerate(calcs, 1):
        _detail_sheet(wb, used, i, rec)
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()
