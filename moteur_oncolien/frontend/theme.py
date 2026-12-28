"""Thème OncoLien : mauve, blanc, gris (trois couleurs principales, cahier des charges §9)."""
import streamlit as st

MAUVE = "#7c3aad"
MAUVE_FONCE = "#4c1d77"
MAUVE_CLAIR = "#c9a8e6"
LAVANDE = "#f4eefb"
GRIS = "#6b6577"
GRIS_CLAIR = "#e6e1ee"
TEXTE = "#241b33"

# Grade 1/2/3 = niveaux 0/1/2 du moteur. Nuances de mauve + mot + icône : la couleur n'est jamais le seul indicateur.
GRADES = {0: {"nom": "Grade 1", "mot": "Stable", "fond": "#efe6f8", "texte": "#4c1d77", "icone": "check"},
          1: {"nom": "Grade 2", "mot": "À surveiller", "fond": "#d9bff0", "texte": "#3b1259", "icone": "alerte"},
          2: {"nom": "Grade 3", "mot": "Prioritaire", "fond": MAUVE_FONCE, "texte": "#ffffff", "icone": "urgence"}}
PALETTE_GRADES = {"Grade 1": MAUVE_CLAIR, "Grade 2": MAUVE, "Grade 3": MAUVE_FONCE}

CSS = f"""
<style>
:root {{ --mauve:{MAUVE}; --fonce:{MAUVE_FONCE}; --clair:{MAUVE_CLAIR}; --lav:{LAVANDE}; --gris:{GRIS}; --bord:{GRIS_CLAIR}; }}
#MainMenu, footer, [data-testid="stToolbarActions"], [data-testid="stAppDeployButton"] {{ visibility:hidden; }}
[data-testid="stHeader"] {{ background:transparent; }}
.block-container {{ padding-top:2.2rem; padding-bottom:3rem; max-width:1180px; }}
h1,h2,h3,h4 {{ color:var(--fonce); letter-spacing:-.01em; }}
/* barre latérale */
[data-testid="stSidebar"] {{ background:#ffffff; border-right:1px solid var(--bord); }}
[data-testid="stPageLink-NavLink"] {{ border-radius:10px; margin:2px 0; padding:.45rem .7rem; color:{TEXTE}; }}
[data-testid="stPageLink-NavLink"]:hover {{ background:var(--lav); }}
[data-testid="stPageLink-NavLink"][aria-current="page"] {{ background:var(--lav); color:var(--fonce); font-weight:600; border-left:3px solid var(--mauve); }}
/* cartes */
.ol-carte {{ background:#fff; border:1px solid var(--bord); border-radius:16px; padding:1.1rem 1.25rem;
   box-shadow:0 1px 3px rgba(76,29,119,.06); height:100%; }}
.ol-carte h4 {{ margin:0 0 .5rem; font-size:1.02rem; }}
.ol-kpi {{ display:flex; align-items:center; gap:.9rem; background:#fff; border:1px solid var(--bord); border-radius:16px;
   padding:1rem 1.15rem; box-shadow:0 1px 3px rgba(76,29,119,.06); }}
.ol-kpi .pic {{ width:46px; height:46px; border-radius:12px; background:var(--lav); display:flex; align-items:center; justify-content:center; flex:none; }}
.ol-kpi .val {{ font-size:1.65rem; font-weight:700; color:var(--fonce); line-height:1.1; }}
.ol-kpi .lib {{ color:var(--gris); font-size:.85rem; }}
.ol-pastille {{ display:inline-flex; align-items:center; gap:.35rem; border-radius:999px; padding:.18rem .7rem .18rem .5rem; font-weight:600; font-size:.85rem; }}
.ol-muted {{ color:var(--gris); font-size:.88rem; }}
.ol-note {{ background:var(--lav); border-left:3px solid var(--mauve); border-radius:8px; padding:.65rem .9rem; color:var(--fonce); font-size:.9rem; margin:.4rem 0 .8rem; }}
.ol-banniere {{ background:linear-gradient(120deg,var(--lav),#e8d9f6); border-radius:18px; padding:1.4rem 1.6rem; display:flex;
   align-items:center; justify-content:space-between; gap:1rem; margin-bottom:1rem; overflow:hidden; }}
.ol-banniere h2 {{ margin:0 0 .25rem; }}
.ol-titre {{ display:flex; align-items:center; gap:.6rem; margin-bottom:.2rem; }}
.ol-titre h2 {{ margin:0; }}
.ol-marque {{ display:flex; align-items:center; gap:.6rem; font-weight:700; color:var(--fonce); font-size:1.15rem; padding:.2rem .3rem .8rem; }}
.ol-profil {{ display:flex; align-items:center; gap:.7rem; padding:.6rem .3rem; }}
.ol-profil .nom {{ font-weight:600; color:var(--fonce); line-height:1.15; }}
.ol-legende {{ display:flex; gap:1rem; flex-wrap:wrap; font-size:.85rem; color:var(--gris); margin:.2rem 0 .6rem; }}
.ol-legende span::before {{ content:""; display:inline-block; width:12px; height:12px; border-radius:3px; margin-right:.35rem; vertical-align:-1px; background:var(--c); }}
[data-testid="stMain"] [data-testid="stPageLink-NavLink"] {{ background:#fff; border:1px solid var(--clair); justify-content:center; padding:.6rem 1rem; font-weight:600; color:var(--fonce); }}
[data-testid="stMain"] [data-testid="stPageLink-NavLink"]:hover {{ background:var(--lav); border-color:var(--mauve); }}
/* boutons */
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primaryFormSubmit"] {{ background:var(--mauve); border:none; border-radius:10px; font-weight:600; }}
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primaryFormSubmit"]:hover {{ background:var(--fonce); }}
.stButton > button, .stFormSubmitButton > button {{ border-radius:10px; }}
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input {{ border-radius:10px; }}
.ol-liens {{ text-align:center; margin-top:.4rem; font-size:.9rem; color:var(--gris); }}
@media (max-width: 700px) {{ .ol-banniere svg {{ display:none; }} .block-container {{ padding:1.2rem .8rem 2rem; }} }}
</style>
"""


def appliquer():
    st.markdown(CSS, unsafe_allow_html=True)
