"""Hartli Timber Floor Beam — batch design tool (Streamlit).

Run, save, copy and iterate timber floor-beam designs (50-100+), then export
every iteration to one Excel workbook (Register + per-member detail sheets).
"""
import io, json, datetime
import streamlit as st
import pandas as pd
from calc import compute, FIELDS, DEFAULTS, GROUPS
from export_excel import build_register

META = {k: (l, u, g, d) for (k, l, u, d, g) in FIELDS}
st.set_page_config(page_title="Hartli Timber Beam — Batch", layout="wide")

# ---------- session state ----------
if "calcs" not in st.session_state:
    st.session_state.calcs = []            # list of {"inputs": {...}, "saved": iso}
if "cur" not in st.session_state:
    st.session_state.cur = dict(DEFAULTS)  # current form values
if "edit_index" not in st.session_state:
    st.session_state.edit_index = None     # None = new; int = editing saved row
if "pending" not in st.session_state:
    st.session_state.pending = None        # values to load into widgets next run

# apply a pending load (copy / edit) before widgets are built
if st.session_state.pending is not None:
    for k, v in st.session_state.pending.items():
        st.session_state[f"w_{k}"] = v
    st.session_state.pending = None

def read_form():
    return {k: st.session_state.get(f"w_{k}", DEFAULTS[k]) for k in DEFAULTS}

# ---------- header ----------
st.title("🪵 Hartli Timber Floor Beam — Batch Designer")
st.caption("AS/NZS 1720.1 single-span floor beam. Run a calc, save it, copy it as a "
           "starting point for the next member, repeat — then export every iteration to Excel.")

left, right = st.columns([1.05, 1.0], gap="large")

# ---------- INPUT FORM ----------
with left:
    st.subheader("Inputs")
    for grp in GROUPS:
        keys = [k for (k, l, u, d, g) in FIELDS if g == grp]
        with st.expander(grp, expanded=grp in ("ID", "Geometry", "Section")):
            cols = st.columns(2)
            for i, k in enumerate(keys):
                label, unit, _g, dflt = META[k]
                wk = f"w_{k}"
                if wk not in st.session_state:
                    st.session_state[wk] = st.session_state.cur.get(k, dflt)
                lab = f"{label}" + (f" [{unit}]" if unit else "")
                c = cols[i % 2]
                if isinstance(dflt, bool):
                    c.checkbox(lab, key=wk)
                elif isinstance(dflt, int) and not isinstance(dflt, bool):
                    c.number_input(lab, key=wk, step=1, format="%d")
                elif isinstance(dflt, float):
                    c.number_input(lab, key=wk, step=0.01, format="%.3f")
                else:
                    c.text_input(lab, key=wk)

# ---------- LIVE RESULTS ----------
with right:
    st.subheader("Results (live)")
    inp = read_form()
    o = compute(inp)

    badge = {"PASS": "✅", "FAIL": "❌"}.get(o["overall"], "⚠️")
    st.markdown(f"### {badge} **{o['overall']}** — governing utilisation **{o['governing_ratio']:.2f}**")

    m1, m2, m3 = st.columns(3)
    m1.metric("M*  (kNm)", f"{o['Mstar']:.2f}", f"øM {o['phiM']:.2f}")
    m2.metric("V*  (kN)", f"{o['Vstar']:.2f}", f"øV {o['phiV']:.2f}")
    m3.metric("δ Total (mm)", f"{o['dTot']:.1f}", f"limit {o['limTot']:.1f}")
    m4, m5, m6 = st.columns(3)
    m4.metric("Σ dead (kN/m)", f"{o['Swdl']:.2f}")
    m5.metric("Σ live (kN/m)", f"{o['Swll']:.2f}")
    m6.metric("1 kN δ (mm)", f"{o['d1kN']:.2f}", "OK" if o["vib_ok"] else "vibr!")

    checks = [
        ("Bending — long term", o["r_Mdl"], o["s_Mdl"]),
        ("Bending — strength",  o["r_M"],   o["s_M"]),
        ("Shear — long term",   o["r_Vdl"], o["s_Vdl"]),
        ("Shear — strength",    o["r_V"],   o["s_V"]),
        ("Deflection — long term", o["r_dLT"], o["s_dLT"]),
        ("Deflection — short-term LL", o["r_dSLL"], o["s_dSLL"]),
        ("Deflection — total",  o["r_dTot"], o["s_dTot"]),
        ("Vibration — 1 kN", o["d1kN"]/o["vib_lim"], "OK" if o["vib_ok"] else "Warning"),
    ]
    dfc = pd.DataFrame(checks, columns=["Check", "Utilisation", "Status"])
    st.dataframe(dfc.style.format({"Utilisation": "{:.2f}"}), use_container_width=True, hide_index=True)

    st.divider()
    editing = st.session_state.edit_index is not None
    b1, b2, b3 = st.columns(3)
    if not editing:
        if b1.button("💾 Save as new calc", type="primary", use_container_width=True):
            st.session_state.calcs.append(
                {"inputs": read_form(), "saved": datetime.datetime.now().isoformat(timespec="seconds")})
            st.session_state.pending = dict(DEFAULTS)   # reset form for next member
            st.rerun()
    else:
        if b1.button("✅ Update calc", type="primary", use_container_width=True):
            st.session_state.calcs[st.session_state.edit_index]["inputs"] = read_form()
            st.session_state.edit_index = None
            st.success("Updated."); st.rerun()
        if b2.button("Cancel edit", use_container_width=True):
            st.session_state.edit_index = None; st.rerun()
    if b3.button("↺ Reset form", use_container_width=True):
        st.session_state.pending = dict(DEFAULTS); st.session_state.edit_index = None; st.rerun()

# ---------- SAVED CALCS REGISTER ----------
st.divider()
n = len(st.session_state.calcs)
st.subheader(f"Saved calculations  ({n})")

if n == 0:
    st.info("No calcs saved yet. Set your inputs above and click **Save as new calc**. "
            "Use **Copy** on any saved row to start the next member from that one.")
else:
    rows = []
    for i, rec in enumerate(st.session_state.calcs):
        cc = compute(rec["inputs"])
        rows.append({
            "#": i + 1, "Reference": rec["inputs"].get("ref", ""),
            "Description": rec["inputs"].get("desc", ""),
            "Span": rec["inputs"].get("L"), "Section": f"{int(rec['inputs'].get('dD'))}×{int(rec['inputs'].get('dW'))}",
            "M*": round(cc["Mstar"], 2), "øM": round(cc["phiM"], 2),
            "δTot": round(cc["dTot"], 1), "Gov.util": round(cc["governing_ratio"], 2),
            "Status": cc["overall"],
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.write("**Row actions**")
    sel = st.selectbox("Select a saved calc",
                       options=list(range(n)),
                       format_func=lambda i: f"#{i+1} — {st.session_state.calcs[i]['inputs'].get('ref','')}")
    a1, a2, a3, a4 = st.columns(4)
    if a1.button("📋 Copy → new", use_container_width=True,
                 help="Load this calc's inputs into the form as the start of a NEW member"):
        cp = dict(st.session_state.calcs[sel]["inputs"])
        cp["ref"] = str(cp.get("ref", "FB")) + "-copy"
        st.session_state.pending = cp
        st.session_state.edit_index = None
        st.rerun()
    if a2.button("✏️ Edit in place", use_container_width=True):
        st.session_state.pending = dict(st.session_state.calcs[sel]["inputs"])
        st.session_state.edit_index = sel
        st.rerun()
    if a3.button("⧉ Duplicate row", use_container_width=True,
                 help="Append an identical copy to the register"):
        import copy
        dup = copy.deepcopy(st.session_state.calcs[sel])
        dup["inputs"]["ref"] = str(dup["inputs"].get("ref", "FB")) + "-dup"
        st.session_state.calcs.insert(sel + 1, dup); st.rerun()
    if a4.button("🗑 Delete row", use_container_width=True):
        st.session_state.calcs.pop(sel)
        if st.session_state.edit_index == sel:
            st.session_state.edit_index = None
        st.rerun()

# ---------- EXPORT ----------
st.divider()
st.subheader("Export")
e1, e2, e3 = st.columns([1, 1, 2])
stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
if n > 0:
    xls = build_register(st.session_state.calcs)
    e1.download_button("📊 Download all (Excel)", data=xls,
                       file_name=f"timber_calcs_{stamp}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       type="primary", use_container_width=True)
    # CSV summary
    csv = pd.DataFrame([{**{"ref": r["inputs"].get("ref")}, **compute(r["inputs"])}
                        for r in st.session_state.calcs]).to_csv(index=False).encode()
    e2.download_button("⬇️ Summary CSV", data=csv,
                       file_name=f"timber_summary_{stamp}.csv", mime="text/csv",
                       use_container_width=True)
else:
    e1.button("📊 Download all (Excel)", disabled=True, use_container_width=True)

# save / load the whole session as JSON so a run of 50-100 can be resumed
e3.download_button("💾 Save session (.json)",
                   data=json.dumps(st.session_state.calcs, indent=2).encode(),
                   file_name=f"timber_session_{stamp}.json", mime="application/json",
                   use_container_width=True)
up = st.file_uploader("Resume a saved session (.json)", type="json")
if up is not None:
    try:
        data = json.load(up)
        if st.button("Load this session"):
            st.session_state.calcs = data; st.rerun()
    except Exception as ex:
        st.error(f"Could not read session file: {ex}")
