"""AS/NZS 1720.1 timber floor beam design engine.

Pure-python port of the verified Hartli timber floor-beam spreadsheet.
compute(inp) -> dict of all derived actions, capacities, deflections and checks.
Single simply-supported span. The alternate point live load is converted to an
equivalent UDL: 2P/L for moment/shear, 1.6P/L for deflection.
"""
from dataclasses import dataclass, field, asdict

# ---- field metadata: (key, label, unit, default, group) ----
FIELDS = [
    ("ref",          "Member reference",        "",      "FB01",  "ID"),
    ("desc",         "Description",             "",      "240x45 F17 KD HW", "ID"),

    ("L",            "Span  L",                 "mm",    3600.0,  "Geometry"),
    ("cts",          "Joist centres  cts",      "mm",    450.0,   "Geometry"),
    ("Layt",         "Top restraint  Lay.t",    "mm",    600.0,   "Geometry"),
    ("category",     "Importance category",     "",      2,       "Geometry"),

    ("floor_dl",     "Floor dead load",         "kPa",   0.50,    "Dead loads"),
    ("floor_dl_w",   "  tributary width",       "mm",    450.0,   "Dead loads"),
    ("wall_dl",      "Wall dead load",          "kPa",   0.0,     "Dead loads"),
    ("wall_dl_w",    "  tributary width",       "mm",    450.0,   "Dead loads"),
    ("other_dl",     "Other dead load",         "kPa",   0.0,     "Dead loads"),
    ("other_dl_w",   "  tributary width",       "mm",    0.0,     "Dead loads"),
    ("include_sw",   "Include self-weight",     "",      True,    "Dead loads"),
    ("density",      "Timber density",          "kN/m³", 6.5,     "Dead loads"),

    ("floor_ll",     "Floor live load",         "kPa",   1.50,    "Live loads"),
    ("floor_ll_w",   "  tributary width",       "mm",    450.0,   "Live loads"),
    ("part_ll",      "Partition live load",     "kPa",   0.0,     "Live loads"),
    ("part_ll_w",    "  tributary width",       "mm",    450.0,   "Live loads"),
    ("point_ll",     "Alternate point live  P", "kN",    1.80,    "Live loads"),
    ("n_members",    "  distributed to N mbrs", "",      1,       "Live loads"),

    ("pdl",          "Extra point dead  pdl",   "kN",    0.0,     "Point loads"),
    ("pll",          "Extra point live  pll",   "kN",    0.0,     "Point loads"),
    ("p_pos",        "  position from LHS",      "mm",    1800.0,  "Point loads"),

    ("psi_l",        "Long-term LL factor  ψl", "",      0.60,    "Combination factors"),
    ("psi_s",        "Short-term LL factor  ψs","",      0.70,    "Combination factors"),

    ("dD",           "Design depth  dD",        "mm",    240.0,   "Section"),
    ("dW",           "Design width  dW",        "mm",    45.0,    "Section"),
    ("E",            "Modulus E",               "MPa",   14000.0, "Section"),
    ("fb",           "Char. bending  f'b",      "MPa",   42.0,    "Section"),
    ("fs",           "Char. shear  f's",        "MPa",   3.6,     "Section"),

    ("phi",          "Capacity factor  ø",      "",      0.85,    "Strength factors"),
    ("k1_long",      "Duration k1 (long)",      "",      0.57,    "Strength factors"),
    ("k1_short",     "Duration k1 (short)",     "",      0.80,    "Strength factors"),
    ("k4",           "Moisture  k4",            "",      1.00,    "Strength factors"),
    ("k6",           "Temperature  k6",         "",      1.00,    "Strength factors"),
    ("k9",           "Sharing  k9",             "",      1.00,    "Strength factors"),
    ("pbd",          "Material const  ρbd",     "",      0.98,    "Strength factors"),
    ("pb",           "Material const  ρb",      "",      0.92,    "Strength factors"),

    ("j2",           "Creep factor  j2",        "",      2.0,     "Deflection"),
    ("lt_div",       "Long-term limit  L/",     "",      300,     "Deflection"),
    ("lt_abs",       "Long-term abs. limit",    "mm",    16.0,    "Deflection"),
    ("sll_div",      "Short-term LL limit  L/", "",      300,     "Deflection"),
    ("sll_abs",      "Short-term abs. limit",   "mm",    12.0,    "Deflection"),
    ("tot_div",      "Total limit  L/",         "",      250,     "Deflection"),
    ("vib_lim",      "1 kN vibration limit",    "mm",    1.0,     "Deflection"),
]

DEFAULTS = {k: d for (k, _l, _u, d, _g) in FIELDS}
GROUPS = []
for (_k, _l, _u, _d, g) in FIELDS:
    if g not in GROUPS:
        GROUPS.append(g)


def _k12(rho, S1):
    x = rho * S1
    if x <= 10:
        return 1.0
    if x < 20:
        return 1.5 - 0.05 * x
    return 200.0 / x**2


def compute(inp):
    g = lambda k: inp.get(k, DEFAULTS[k])
    L = float(g("L")); Lm = L / 1000.0
    cts = float(g("cts"))

    # --- section ---
    dD = float(g("dD")); dW = float(g("dW"))
    A = dD * dW
    Zx = dW * dD**2 / 6.0
    Ix = dW * dD**3 / 12.0
    E = float(g("E"))

    # --- dead load (kN/m) ---
    line = lambda kpa, w: float(kpa) * float(w) / 1000.0
    SWt = (float(g("density")) * A / 1e6) if g("include_sw") else 0.0
    Swdl = line(g("floor_dl"), g("floor_dl_w")) + line(g("wall_dl"), g("wall_dl_w")) \
        + line(g("other_dl"), g("other_dl_w")) + SWt

    # --- live load (kN/m), point load converted to equivalent UDL ---
    udl_ll = line(g("floor_ll"), g("floor_ll_w")) + line(g("part_ll"), g("part_ll_w"))
    P = float(g("point_ll")); n = max(1.0, float(g("n_members")))
    pt_moment_eq = 2.0 * (P / n) / Lm if Lm else 0.0
    pt_defl_eq = 1.6 * (P / n) / Lm if Lm else 0.0
    Swll = max(udl_ll, pt_moment_eq)        # for moment / shear / reaction
    Swll_def = max(udl_ll, pt_defl_eq)      # for deflection

    # --- discrete point loads ---
    pdl = float(g("pdl")); pll = float(g("pll")); pos = float(g("p_pos"))
    a = pos / 1000.0; b = Lm - a
    ab = (a * b / Lm) if Lm else 0.0
    bovl = (b / Lm) if Lm else 0.0

    psi_l = float(g("psi_l"))
    wdlstar = 1.2 * Swdl + 1.5 * psi_l * Swll
    wstar = 1.2 * Swdl + 1.5 * Swll
    pdlstar = 1.2 * pdl + 1.5 * psi_l * pll
    pstar = 1.2 * pdl + 1.5 * pll

    Mdl = wdlstar * Lm**2 / 8.0 + pdlstar * ab
    Mstar = wstar * Lm**2 / 8.0 + pstar * ab
    Vdl = wdlstar * Lm / 2.0 + pdlstar * bovl
    Vstar = wstar * Lm / 2.0 + pstar * bovl
    Rdl = Swdl * Lm / 2.0 + pdl * bovl
    Rll = Swll * Lm / 2.0 + pll * bovl

    # --- stability & capacity ---
    S1 = 1.25 * (dD / dW) * (float(g("Layt")) / dD) ** 0.5
    k12d = _k12(float(g("pbd")), S1)
    k12 = _k12(float(g("pb")), S1)
    phi = float(g("phi")); k4 = float(g("k4")); k6 = float(g("k6")); k9 = float(g("k9"))
    fb = float(g("fb")); fs = float(g("fs"))
    k1L = float(g("k1_long")); k1S = float(g("k1_short"))
    phiMdl = phi * k1L * k4 * k6 * k9 * k12d * fb * Zx / 1e6
    phiM = phi * k1S * k4 * k6 * k9 * k12 * fb * Zx / 1e6
    phiVdl = phi * k1L * k4 * k6 * fs * (2.0 / 3.0 * A) / 1e3
    phiV = phi * k1S * k4 * k6 * fs * (2.0 / 3.0 * A) / 1e3

    # --- deflection ---
    udl_defl = lambda w: 5.0 * w * L**4 / (384.0 * E * Ix)
    dDLi = udl_defl(Swdl)
    dLLi = udl_defl(Swll_def)
    j2 = float(g("j2"))
    dLT = j2 * (dDLi + psi_l * dLLi)
    dSLL = dLLi
    dTot = dLT + dSLL
    d1kN = 1000.0 * L**3 / (48.0 * E * Ix)

    limLT = min(L / float(g("lt_div")), float(g("lt_abs")))
    limSLL = min(L / float(g("sll_div")), float(g("sll_abs")))
    limTot = L / float(g("tot_div"))
    vib_lim = float(g("vib_lim"))

    def chk(act, cap):
        r = act / cap if cap else float("inf")
        return r, ("OK" if r <= 1.0 else "FAIL")

    r_Mdl, s_Mdl = chk(Mdl, phiMdl)
    r_M, s_M = chk(Mstar, phiM)
    r_Vdl, s_Vdl = chk(Vdl, phiVdl)
    r_V, s_V = chk(Vstar, phiV)
    r_dLT, s_dLT = chk(dLT, limLT)
    r_dSLL, s_dSLL = chk(dSLL, limSLL)
    r_dTot, s_dTot = chk(dTot, limTot)
    vib_ok = d1kN <= vib_lim
    strength_ok = all(s == "OK" for s in (s_Mdl, s_M, s_Vdl, s_V, s_dLT, s_dSLL, s_dTot))
    if strength_ok and vib_ok:
        overall = "PASS"
    elif strength_ok:
        overall = "PASS (vibration warning)"
    else:
        overall = "FAIL"

    gov = max(r_Mdl, r_M, r_Vdl, r_V, r_dLT, r_dSLL, r_dTot)

    return dict(
        floor_area=cts / 1000.0 * Lm, SWt=SWt, Swdl=Swdl, Swll=Swll, Swll_def=Swll_def,
        wdlstar=wdlstar, wstar=wstar, pdlstar=pdlstar, pstar=pstar,
        Mdl=Mdl, Mstar=Mstar, Vdl=Vdl, Vstar=Vstar, Rdl=Rdl, Rll=Rll, Rstar=Vstar,
        A=A, Zx=Zx, Ix=Ix, S1=S1, k12d=k12d, k12=k12,
        phiMdl=phiMdl, phiM=phiM, phiVdl=phiVdl, phiV=phiV,
        dDLi=dDLi, dLLi=dLLi, dLT=dLT, dSLL=dSLL, dTot=dTot, d1kN=d1kN,
        limLT=limLT, limSLL=limSLL, limTot=limTot, vib_lim=vib_lim,
        r_Mdl=r_Mdl, r_M=r_M, r_Vdl=r_Vdl, r_V=r_V,
        r_dLT=r_dLT, r_dSLL=r_dSLL, r_dTot=r_dTot,
        s_Mdl=s_Mdl, s_M=s_M, s_Vdl=s_Vdl, s_V=s_V,
        s_dLT=s_dLT, s_dSLL=s_dSLL, s_dTot=s_dTot,
        vib_ok=vib_ok, governing_ratio=gov, overall=overall,
    )
