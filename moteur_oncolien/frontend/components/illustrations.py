"""Illustrations et avatars SVG originaux. Pour utiliser de vraies photos, déposez `avatar_<id>.jpg` ou `connexion.png`
dans frontend/assets/photos/ : elles remplacent automatiquement l'illustration."""
from __future__ import annotations
import base64
import hashlib
from pathlib import Path

PHOTOS = Path(__file__).resolve().parent.parent / "assets" / "photos"


def _photo(nom: str) -> str | None:
    for ext in ("jpg", "jpeg", "png", "webp"):
        p = PHOTOS / f"{nom}.{ext}"
        if p.exists():
            mime = "jpeg" if ext in ("jpg", "jpeg") else ext
            return f"data:image/{mime};base64," + base64.b64encode(p.read_bytes()).decode()
    return None


def logo(taille: int = 34) -> str:
    return (f'<svg width="{taille}" height="{taille}" viewBox="0 0 48 48" xmlns="http://www.w3.org/2000/svg" aria-label="OncoLien">'
            '<rect width="48" height="48" rx="13" fill="#7c3aad"/>'
            '<path d="M24 11c4 0 7 2.8 7 6.3 0 4.2-3.5 7-7 11.4-3.5-4.4-7-7.2-7-11.4C17 13.8 20 11 24 11z" fill="#fff"/>'
            '<path d="M18 33c2.4 2 9.6 2 12 0" stroke="#fff" stroke-width="2.4" stroke-linecap="round" fill="none"/></svg>')


def connexion() -> str:
    """Grande illustration de la page de connexion."""
    p = _photo("connexion")
    if p:
        return f'<img src="{p}" style="width:100%;border-radius:18px" alt="">'
    return ('<svg viewBox="0 0 420 460" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Illustration : suivi à distance">'
            '<rect width="420" height="460" rx="24" fill="#f4eefb"/>'
            '<circle cx="330" cy="90" r="70" fill="#e8d9f6"/><circle cx="70" cy="380" r="90" fill="#e8d9f6"/>'
            '<rect x="95" y="120" width="230" height="270" rx="26" fill="#fff" stroke="#c9a8e6" stroke-width="3"/>'
            '<rect x="170" y="108" width="80" height="22" rx="11" fill="#c9a8e6"/>'
            '<circle cx="210" cy="205" r="42" fill="#efe6f8"/><circle cx="210" cy="192" r="15" fill="#7c3aad"/>'
            '<path d="M182 232c4-16 52-16 56 0" fill="#7c3aad"/>'
            '<rect x="125" y="268" width="170" height="12" rx="6" fill="#e6e1ee"/><rect x="125" y="292" width="120" height="12" rx="6" fill="#e6e1ee"/>'
            '<polyline points="125,350 160,328 190,342 225,310 262,322 295,300" fill="none" stroke="#7c3aad" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>'
            '<path d="M330 190c14 0 24 9 24 21 0 14-12 23-24 38-12-15-24-24-24-38 0-12 10-21 24-21z" fill="#7c3aad"/>'
            '<path d="M322 208l6 6 12-12" stroke="#fff" stroke-width="4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
            '</svg>')


def banniere(largeur: int = 190) -> str:
    """Illustration décorative des bannières d'accueil (fleurs et ruban)."""
    return (f'<svg width="{largeur}" height="124" viewBox="0 -12 200 124" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
            '<circle cx="150" cy="40" r="46" fill="#d9bff0" opacity=".6"/>'
            '<g fill="#fff" stroke="#c9a8e6" stroke-width="2"><ellipse cx="120" cy="60" rx="14" ry="26" transform="rotate(-25 120 60)"/>'
            '<ellipse cx="150" cy="54" rx="14" ry="28"/><ellipse cx="180" cy="62" rx="14" ry="26" transform="rotate(25 180 62)"/></g>'
            '<circle cx="150" cy="86" r="8" fill="#7c3aad"/>'
            '<path d="M150 94c0 10-4 14-8 18M150 94c0 10 4 14 8 18" stroke="#7c3aad" stroke-width="3" fill="none" stroke-linecap="round"/></svg>')


def avatar(cle: str, taille: int = 40, initiales: str = "") -> str:
    p = _photo(f"avatar_{cle}")
    if p:
        return f'<img src="{p}" width="{taille}" height="{taille}" style="border-radius:50%;object-fit:cover" alt="">'
    h = int(hashlib.md5(cle.encode()).hexdigest()[:6], 16)
    fonds = ["#e8d9f6", "#d9bff0", "#efe6f8", "#c9a8e6"]
    fond = fonds[h % len(fonds)]
    txt = (initiales or cle[:2]).upper()[:2]
    return (f'<svg width="{taille}" height="{taille}" viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Avatar">'
            f'<circle cx="20" cy="20" r="20" fill="{fond}"/><circle cx="20" cy="15" r="6.5" fill="#7c3aad"/>'
            '<path d="M7 35c2-9 24-9 26 0" fill="#7c3aad"/>'
            f'<text x="20" y="38" text-anchor="middle" font-size="0" fill="#fff">{txt}</text></svg>')
