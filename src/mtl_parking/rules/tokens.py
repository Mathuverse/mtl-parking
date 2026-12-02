"""Hand-written tokenizer: sign text -> typed tokens for the grammar.

The tokenizer owns the vocabulary (days, months, times, user classes and fixed phrases); the
grammar owns the structure. Any word outside the vocabulary becomes an ``UNKNOWN`` token, and the
grammar has no rule that accepts one, so a sign with an unknown word is left unparsed rather than
guessed at.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from mtl_parking.rules.model import Day, Side, UserClass, Vehicle

DAYS: dict[str, Day] = {
    **dict.fromkeys(("LUN", "LUNDI"), Day.MON),
    **dict.fromkeys(("MAR", "MARDI"), Day.TUE),
    **dict.fromkeys(("MER", "MERCREDI"), Day.WED),
    **dict.fromkeys(("JEU", "JEUDI"), Day.THU),
    **dict.fromkeys(("VEN", "VENDREDI"), Day.FRI),
    **dict.fromkeys(("SAM", "SAMEDI"), Day.SAT),
    **dict.fromkeys(("DIM", "DIMANCHE"), Day.SUN),
}
MONTHS: dict[str, int] = {
    **dict.fromkeys(("JAN", "JANV", "JANVIER"), 1),
    **dict.fromkeys(("FEV", "FEVR", "FEVRIER"), 2),
    "MARS": 3,
    **dict.fromkeys(("AVR", "AVRIL"), 4),
    "MAI": 5,
    "JUIN": 6,
    **dict.fromkeys(("JUIL", "JUILLET"), 7),
    "AOUT": 8,
    **dict.fromkeys(("SEPT", "SEPTEMBRE"), 9),
    **dict.fromkeys(("OCT", "OCTOBRE"), 10),
    **dict.fromkeys(("NOV", "NOVEMBRE"), 11),
    **dict.fromkeys(("DEC", "DECEMBRE"), 12),
}
SINGLE: dict[str, tuple[str, Any]] = {
    "\\P": ("HEAD_P", None),
    "\\A": ("HEAD_A", None),
    "P": ("P", None),
    "PARCOMETRE": ("PAID", None),
    "PANONCEAU": ("PANONCEAU", None),
    "EXCEPTE": ("EXCEPT", None),
    "SAUF": ("EXCEPT", None),
    "EXEPTE": ("EXCEPT", None),  # sic, on a few plates
    "RESERVE": ("RESERVE", None),
    "SEULEMENT": ("SEULEMENT", None),
    "SEUL": ("SEULEMENT", None),
    "A": ("RANGE", None),
    "AU": ("RANGE", None),
    "@": ("RANGE", None),
    "-": ("DASH", None),
    "ET": ("AND", None),
    ",": ("AND", None),
    "DU": ("DU", None),
    "DE": ("DE", None),
    "MIN": ("MIN", None),
}
NOISE = frozenset({"PICTO", "PICTOGRAMMES", "PARCOJOUR", "SILHOUETTE", "MAXIMUM"})


def _cls(c: UserClass) -> tuple[str, Any]:
    return ("CLASS", c)


# Multi-word phrases, matched longest first. Each maps to one or more tokens.
PHRASES: dict[tuple[str, ...], tuple[tuple[str, Any], ...]] = {
    tuple(k.split()): v
    for k, v in {
        "ARRET INTERDIT": (("HEAD_A", None),),
        "STATIONNEMENT TARIFE": (("PAID", None),),
        "HORAIRE DE STATIONNEMENT TARIFE": (("PAID", None),),
        "EN TOUT TEMPS": (("ALWAYS", None),),
        "RESERVE AUX": (("RESERVE", None),),
        "S3R": (_cls(UserClass.RESIDENT_PERMIT),),
        "S3R 2 SECTEURS": (_cls(UserClass.RESIDENT_PERMIT),),
        "HANDICAPES": (_cls(UserClass.DISABLED),),
        "HANDICAPE": (_cls(UserClass.DISABLED),),
        "HANDICAPES DEBARCADERE SEULEMENT": (_cls(UserClass.DISABLED_DROP_OFF),),
        "LIVRAISON": (_cls(UserClass.DELIVERY),),
        "LIVRAISONS": (_cls(UserClass.DELIVERY),),
        "TAXI": (_cls(UserClass.TAXI),),
        "TAXIS": (_cls(UserClass.TAXI),),
        "VOITURE ELECTRIQUE": (_cls(UserClass.EV_CHARGING),),
        "PICTOGRAMME VOITURE ELECTRIQUE": (_cls(UserClass.EV_CHARGING),),
        "PICTOGRAMME VOITURE ELECTRIQUE - EN RECHARGE": (_cls(UserClass.EV_CHARGING),),
        "VOITURE ELECTRIQUE - EN RECHARGE": (_cls(UserClass.EV_CHARGING),),
        "AUTOBUS SCOLAIRE": (_cls(UserClass.SCHOOL_BUS),),
        "AUTOBUS SCOLAIRES": (_cls(UserClass.SCHOOL_BUS),),
        "PICTOGRAMME AUTOBUS SCOLAIRE": (_cls(UserClass.SCHOOL_BUS),),
        "AUTOBUS": (_cls(UserClass.BUS),),
        "ZONE D'AUTOBUS": (_cls(UserClass.BUS),),
        "AUTOBUS TOURISTIQUE": (_cls(UserClass.TOUR_BUS),),
        "AUTOBUS TOURISTIQUES": (_cls(UserClass.TOUR_BUS),),
        "GARDERIE": (_cls(UserClass.DAYCARE),),
        "DEBARCADERE": (_cls(UserClass.DROP_OFF),),
        "VEHICULES AUTORISES": (_cls(UserClass.AUTHORIZED_VEHICLES),),
        "COMMUNAUTO": (_cls(UserClass.CAR_SHARING),),
        "VEHICULES COMMUNAUTO": (_cls(UserClass.CAR_SHARING),),
        "VEHICULES DE LA VILLE": (_cls(UserClass.CITY_VEHICLES),),
        "VEHICULES DU SERVICE DE LA POLICE": (_cls(UserClass.POLICE),),
        "MOTOS": (_cls(UserClass.MOTORCYCLE),),
        "MOTOS - MOTOCYCLES": (_cls(UserClass.MOTORCYCLE),),
        "CORPS CONSULAIRES ET DIPLOMATIQUES": (_cls(UserClass.DIPLOMATIC),),
        "HOTEL": (_cls(UserClass.HOTEL),),
        "VIGNETTE": (("EXCEPT", None), _cls(UserClass.PERMIT_HOLDER)),
        "DEUX COTES": (("SIDE", Side.BOTH),),
        "DES DEUX COTES": (("SIDE", Side.BOTH),),
        "DU COTE DROIT": (("SIDE", Side.RIGHT),),
        "DU COTE GAUCHE": (("SIDE", Side.LEFT),),
        "AUX CAMIONS": (("VEHICLE", Vehicle.TRUCK),),
        "JOURS D'ECOLE": (("SCHOOL", None),),
        "JOURS DE CLASSE": (("SCHOOL", None),),
        "JOURS DE CLASSES": (("SCHOOL", None),),
        "A ANGLE": (),  # angled parking: no effect on the rule
        # Sub-plates from the road-sign file (docs/data-gaps.md)
        "EXCEPTE PERIODE INTERDITE": (("INFO", None),),  # paid, except while banned: no change
        "ZONE DE REMORQUAGE": (("INFO", None),),  # towing zone: the ban itself is unchanged
        "TAXIS INCLUS": (("INFO", None),),  # taxis are not exempt: no change
        "PARCOMETRES INCLUS": (("INFO", None),),
        "STAT A ANGLE - LIGNE AU SOL A RESPECTER": (("INFO", None),),
        "2 SECTEURS": (),  # after a permit phrase: the sector numbers are not in the text
        "BUS": (_cls(UserClass.BUS),),
        "VEHICULE DE LA STM": (_cls(UserClass.BUS),),
        "VEHICULES DU SERVICE DE POLICE": (_cls(UserClass.POLICE),),
        "TRANSPORT SCOLAIRE": (_cls(UserClass.SCHOOL_BUS),),
        "DEBAR AUTOBUS SCOLAIRE": (_cls(UserClass.SCHOOL_BUS),),
        "DEBARCADERE RESERVE HANDICAPE": (_cls(UserClass.DISABLED_DROP_OFF),),
        "VEHICULE MUNIS D'UN PERMIS HANDICAPE": (_cls(UserClass.DISABLED),),
        "CAMIONS": (("VEHICLE", Vehicle.TRUCK),),
    }.items()
}
PERMIT_PHRASES = frozenset(
    tuple(p.split())
    for p in (
        "TITULAIRES DE PERMIS",
        "TITULAIRE DE PERMIS",
        "DETENTEURS DE PERMIS",
        "DETENTEUR DE PERMIS",
        "VEHICULES MUNIS D'UN PERMIS",
        "VEHICULES MUNIS D'IN PERMIS",  # sic
        "TITUL PERMIS",
    )
)
MAX_PHRASE = max(len(p) for p in [*PHRASES, *PERMIT_PHRASES])

WORD = re.compile(r"\\[PA]|\d{1,2}H\d{0,2}H?|\d+|[A-Z0-9']+|[-@,#]")
TIME = re.compile(r"^(\d{1,2})H(\d{2})?H?$")


@dataclass(frozen=True, slots=True)
class Tok:
    type: str
    value: Any = None
    text: str = ""


def normalize(text: str) -> str:
    """Uppercase, no accents, one spelling for the common variants."""
    t = unicodedata.normalize("NFKD", text)
    t = "".join(ch for ch in t if not unicodedata.combining(ch)).upper()
    t = t.replace("`", "'").replace("\u2019", "'")
    t = t.replace("(", " ").replace(")", " ").replace(".", " ").strip()
    t = re.sub(r"^\s*(?:[\\/]\s*)+", "\\\\", t)  # \\P, /P, \ P -> \P
    t = re.sub(r"^\\ARRET\b", "ARRET", t)
    t = re.sub(r"^\\([PA])(?=[\dA-Z])", r"\\\1 ", t)  # \P9H30 -> \P 9H30
    t = re.sub(r"^P(?=\d)", "P ", t)
    t = re.sub(r"\b(\d{1,2})ER\b", r"\1", t)  # 1ER AVRIL
    t = re.sub(r"(\d)(?=(?:JANV|FEV|MARS|AVR|MAI|JUIN|JUIL|AOUT|SEPT|OCT|NOV|DEC))", r"\1 ", t)
    t = re.sub(r"(\d)MIN\b", r"\1 MIN", t)
    t = re.sub(r"(\d)SECTEURS\b", r"\1 SECTEURS", t)
    t = re.sub(r"\bET(?=\d)", "ET ", t)
    return " ".join(t.split())


def _time(word: str) -> int | None:
    m = TIME.match(word)
    if not m:
        return None
    hours, minutes = int(m.group(1)), int(m.group(2) or 0)
    if hours > 24 or minutes > 59 or (hours == 24 and minutes):
        return -1  # looks like a time but is not one: rejected by the parser
    return hours * 60 + minutes


def _permit_zone(words: list[str], i: int) -> tuple[str | None, int]:
    """After a permit phrase: ``SECTEUR 527``, ``#11``, ``#`` or ``SECTEUR XX``."""
    if i < len(words) and words[i] in ("SECTEUR", "#"):
        if i + 1 < len(words) and re.fullmatch(r"\d+|[A-Z]?\d+[A-Z]?", words[i + 1]):
            return words[i + 1], i + 2
        if i + 1 < len(words) and words[i + 1] == "XX":
            return None, i + 2
        return None, i + 1
    return None, i


def tokenize(text: str) -> list[Tok]:  # noqa: PLR0912 - one branch per word kind
    words = WORD.findall(normalize(text))
    out: list[Tok] = []
    i = 0
    while i < len(words):
        matched = False
        for n in range(min(MAX_PHRASE, len(words) - i), 0, -1):
            key = tuple(words[i : i + n])
            if key in PERMIT_PHRASES:
                zone, i = _permit_zone(words, i + n)
                out.append(Tok("CLASS", UserClass.PERMIT_HOLDER, " ".join(key)))
                if zone:
                    out.append(Tok("ZONE", zone, zone))
                matched = True
                break
            if key in PHRASES:
                out.extend(Tok(t, v, " ".join(key)) for t, v in PHRASES[key])
                i += n
                matched = True
                break
        if matched:
            continue
        w = words[i]
        i += 1
        if w in NOISE:
            continue
        if w in SINGLE:
            t, v = SINGLE[w]
            out.append(Tok(t, v, w))
        elif w in DAYS:
            out.append(Tok("DAY", DAYS[w], w))
        elif w in MONTHS:
            out.append(Tok("MONTH", MONTHS[w], w))
        elif (minutes := _time(w)) is not None:
            out.append(Tok("TIME", minutes, w) if minutes >= 0 else Tok("UNKNOWN", w, w))
        elif w.isdigit():
            out.append(Tok("NUMBER", int(w), w))
        else:
            out.append(Tok("UNKNOWN", w, w))
    return _post(out)


def _post(toks: list[Tok]) -> list[Tok]:
    """Context fixes the grammar should not have to care about."""
    out = list(toks)
    # "15 MIN" -> a duration
    i = 0
    while i < len(out) - 1:
        if out[i].type == "NUMBER" and out[i + 1].type == "MIN":
            out[i : i + 2] = [Tok("DURATION", out[i].value, f"{out[i].text} MIN")]
        i += 1
    # "9-23H", "18 @ 8H", "9H-23": a bare hour next to a range and a time is a time
    for i, t in enumerate(out):
        if t.type != "NUMBER" or t.value > 24:
            continue
        after = out[i + 1 : i + 3]
        before = out[max(0, i - 2) : i]
        nxt = out[i + 1] if i + 1 < len(out) else None
        if (len(after) == 2 and after[0].type in ("RANGE", "DASH") and after[1].type == "TIME") or (
            len(before) == 2
            and before[1].type in ("RANGE", "DASH")
            and before[0].type == "TIME"
            and (nxt is None or nxt.type != "MONTH")
        ):
            out[i] = Tok("TIME", t.value * 60, t.text)
    # "P 2H 8H-22H", "P 03H": a lone time right after P is a duration in hours
    if len(out) >= 2 and out[0].type == "P" and out[1].type == "TIME":
        nxt = out[2] if len(out) > 2 else None
        if nxt is None or nxt.type not in ("RANGE", "DASH", "DAY"):
            out[1] = Tok("DURATION", out[1].value, out[1].text)
    return out
