"""Éléments d'interface réutilisables : titres, cartes, indicateurs, pastilles de grade, graphiques."""
from __future__ import annotations
import html

import altair as alt
import pandas as pd
import streamlit as st

from frontend import theme
from frontend.components import icones, illustrations


def e(x) -> str:
    return html.escape("" if x is None else str(x))


def titre(texte: str, icone: str, sous_titre: str = ""):
    st.markdown(f'<div class="ol-titre">{icones.svg(icone, 28)}<h2>{e(texte)}</h2></div>', unsafe_allow_html=True)
    if sous_titre:
        st.caption(sous_titre)


def kpi(libelle: str, valeur, icone: str, note: str = ""):
    st.markdown(f'<div class="ol-kpi"><div class="pic">{icones.svg(icone, 24)}</div><div><div class="val">{e(valeur)}</div>'
                f'<div class="lib">{e(libelle)}</div>' + (f'<div class="ol-muted">{e(note)}</div>' if note else "") + '</div></div>',
                unsafe_allow_html=True)


def carte(contenu_html: str, titre_: str = ""):
    st.markdown(f'<div class="ol-carte">' + (f"<h4>{e(titre_)}</h4>" if titre_ else "") + contenu_html + "</div>", unsafe_allow_html=True)


def note(texte: str):
    st.markdown(f'<div class="ol-note">{e(texte)}</div>', unsafe_allow_html=True)


def grade(niveau) -> str:
    """Pastille HTML d'un grade (mot + icône + nuance de mauve)."""
    if niveau is None or pd.isna(niveau):
        return (f'<span class="ol-pastille" style="background:#fff;border:1px solid {theme.GRIS_CLAIR};color:{theme.GRIS}">'
                f'{icones.svg("horloge", 16, theme.GRIS)}Pas de suivi</span>')
    g = theme.GRADES[int(niveau)]
    return (f'<span class="ol-pastille" style="background:{g["fond"]};color:{g["texte"]}">'
            f'{icones.svg(g["icone"], 16, g["texte"])}{g["nom"]} · {g["mot"]}</span>')


def nom_grade(niveau) -> str:
    return "Pas de suivi" if niveau is None or pd.isna(niveau) else f'{theme.GRADES[int(niveau)]["nom"]} · {theme.GRADES[int(niveau)]["mot"]}'


def banniere(titre_: str, texte: str):
    st.markdown(f'<div class="ol-banniere"><div><h2>{e(titre_)}</h2><div class="ol-muted" style="color:{theme.MAUVE_FONCE}">{e(texte)}</div></div>'
                f'{illustrations.banniere()}</div>', unsafe_allow_html=True)


def legende(items: dict):
    st.markdown('<div class="ol-legende">' + "".join(f'<span style="--c:{c}">{e(k)}</span>' for k, c in items.items()) + "</div>",
                unsafe_allow_html=True)


def vide(texte: str):
    st.markdown(f'<div class="ol-carte" style="text-align:center;color:{theme.GRIS}">{e(texte)}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------- graphiques (titre, unité, dates, légende : cahier des charges §9)
def _style(ch, h=260):
    return ch.properties(height=h).configure_axis(labelColor=theme.GRIS, titleColor=theme.GRIS, gridColor=theme.GRIS_CLAIR) \
        .configure_view(strokeWidth=0).configure_legend(orient="bottom", labelColor=theme.GRIS, title=None)


def courbes(df: pd.DataFrame, x: str, y: str, serie: str, titre_y: str, domaine=None, h=260):
    sc = alt.Scale(domain=domaine) if domaine else alt.Scale(zero=False)
    couleurs = [theme.MAUVE, theme.MAUVE_FONCE, theme.MAUVE_CLAIR, theme.GRIS]
    ch = alt.Chart(df).mark_line(point=True, strokeWidth=2.4).encode(
        x=alt.X(f"{x}:T", title="Date", axis=alt.Axis(format="%d/%m")), y=alt.Y(f"{y}:Q", scale=sc, title=titre_y),
        color=alt.Color(f"{serie}:N", scale=alt.Scale(range=couleurs), legend=alt.Legend(columns=1, labelLimit=700)),
        strokeDash=alt.StrokeDash(f"{serie}:N", legend=None),
        tooltip=[alt.Tooltip(f"{x}:T", title="Date", format="%d/%m/%Y"), alt.Tooltip(f"{serie}:N", title="Série"), alt.Tooltip(f"{y}:Q", title=titre_y)])
    st.altair_chart(_style(ch, h), width="stretch")


def barres(df: pd.DataFrame, x: str, y: str, titre_x: str, titre_y: str, couleur: str = theme.MAUVE, h=240, ordre=None):
    ch = alt.Chart(df).mark_bar(color=couleur, cornerRadiusTopLeft=5, cornerRadiusTopRight=5).encode(
        x=alt.X(f"{x}:N", title=titre_x, sort=ordre, axis=alt.Axis(labelAngle=0)), y=alt.Y(f"{y}:Q", title=titre_y, axis=alt.Axis(tickMinStep=1)),
        tooltip=[alt.Tooltip(f"{x}:N", title=titre_x), alt.Tooltip(f"{y}:Q", title=titre_y)])
    st.altair_chart(_style(ch, h), width="stretch")


def repartition_grades(rep: dict, h=240):
    df = pd.DataFrame({"Grade": list(rep), "Patientes": list(rep.values())})
    cmap = {**theme.PALETTE_GRADES, "Sans suivi aujourd'hui": theme.GRIS_CLAIR}
    ch = alt.Chart(df).mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5).encode(
        x=alt.X("Grade:N", sort=list(rep), title="Grade du jour", axis=alt.Axis(labelAngle=0, labelLimit=140)),
        y=alt.Y("Patientes:Q", title="Nombre de patientes", axis=alt.Axis(tickMinStep=1)),
        color=alt.Color("Grade:N", scale=alt.Scale(domain=list(cmap), range=list(cmap.values())), legend=None),
        tooltip=["Grade:N", "Patientes:Q"])
    st.altair_chart(_style(ch, h), width="stretch")


def avatar_ligne(cle: str, nom: str, sous: str = "", taille: int = 40) -> str:
    ini = "".join(m[0] for m in nom.split()[:2])
    return (f'<div class="ol-profil">{illustrations.avatar(cle, taille, ini)}<div><div class="nom">{e(nom)}</div>'
            f'<div class="ol-muted">{e(sous)}</div></div></div>')
