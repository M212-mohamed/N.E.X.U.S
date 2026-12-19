"""Data e ora locali del server, in italiano."""

from __future__ import annotations

from datetime import datetime

GIORNI = (
    "lunedì",
    "martedì",
    "mercoledì",
    "giovedì",
    "venerdì",
    "sabato",
    "domenica",
)

MESI = (
    "gennaio",
    "febbraio",
    "marzo",
    "aprile",
    "maggio",
    "giugno",
    "luglio",
    "agosto",
    "settembre",
    "ottobre",
    "novembre",
    "dicembre",
)


def date_text(moment: datetime | None = None) -> str:
    """«Oggi è lunedì 7 dicembre 2026.»"""
    moment = moment or datetime.now()
    return (
        f"Oggi è {GIORNI[moment.weekday()]} {moment.day} "
        f"{MESI[moment.month - 1]} {moment.year}."
    )


def time_text(moment: datetime | None = None) -> str:
    """«Sono le 14:35.»"""
    moment = moment or datetime.now()
    return f"Sono le {moment:%H:%M}."
