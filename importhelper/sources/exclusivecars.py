"""Exclusive Cars (concessionario di Emsbüren, DE, specializzato in Tesla).

La pagina exclusive-cars.net/fahrzeuge/ contiene tutto l'inventario in un JSON
({"vehicles": [...]}): basta una richiesta. Lì c'è una sola foto per auto: le
altre si leggono dalla pagina dell'annuncio, solo per le auto che interessano.
"""
from __future__ import annotations

import json
import re
from typing import Iterator, Optional

from ..http import Http
from ..models import Listing, matches
from .common import is_model, to_int

URL = "https://exclusive-cars.net/fahrzeuge/"
FUELS = {"Elektro": "Elettrica", "Benzin": "Benzina", "Hybrid (Diesel/Elektro)": "Elettrica/Diesel"}


def _embedded(html: str, key: str) -> Optional[dict | list]:
    """Il valore di "key" nel blocco Object.assign(window.EC, {"key": ...}) della pagina."""
    m = re.search(rf'window\.EC\s*,\s*\{{\s*"{key}"\s*:\s*', html)
    return json.JSONDecoder().raw_decode(html, m.end())[0] if m else None


def parse(html: str, search: dict) -> list[Listing]:
    vehicles = _embedded(html, "vehicles")
    if vehicles is None:
        raise ValueError("inventario non trovato nella pagina: il sito è cambiato?")
    out = []
    for v in vehicles:
        make, model, extra = v.get("mk") or "", v.get("mo") or "", v.get("s") or ""
        if not is_model(f"{make} {model}", search):
            continue
        url, ez, hp = v.get("href") or "", v.get("ez") or "", v.get("ps")
        out.append(Listing(
            source="exclusivecars",
            source_id=url.rstrip("/").rsplit("/", 1)[-1],
            search=search["name"],
            url=url,
            title=f"{make} {model}",
            make=make,
            model=model,
            version=extra,
            year=to_int(v.get("y")) or None,      # 0 = auto nuova, non ancora immatricolata
            first_registration=ez if re.fullmatch(r"\d\d/\d{4}", ez) else "",
            km=to_int(v.get("km")),
            price=float(v["p"]) if v.get("p") else None,
            currency="EUR",
            country="DE",
            city="Emsbüren",
            seller="Exclusive Cars GmbH",
            seller_type="dealer",
            condition="new" if ez == "neu" else "used",
            fuel=FUELS.get(v.get("fu"), v.get("fu") or ""),
            power_kw=round(hp / 1.35962) if hp else None,
            photos=[v["img"]] if v.get("img") else [],
        ))
    return out


def parse_photos(html: str) -> list[str]:
    """Tutte le foto dalla pagina di un annuncio."""
    return (_embedded(html, "vehicle") or {}).get("imgs") or []


def fetch(search: dict, cfg: dict, http: Http) -> Iterator[Listing]:
    r = http.get(URL)
    if r is None:
        return
    details = cfg.get("max_details", 40)
    for listing in parse(r.text, search):
        if details > 0 and matches(listing, search):
            details -= 1
            page = http.get(listing.url)
            listing.photos = (parse_photos(page.text) if page else []) or listing.photos
        yield listing
