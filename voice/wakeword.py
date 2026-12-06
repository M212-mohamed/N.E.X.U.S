"""Riconoscimento della wake word nel testo trascritto.

I modelli vocali sbagliano spesso un nome inventato come "nexus": lo scrivono
"nexos", "neksus", "nexsus" e soprattutto "next". Qui si accettano le varianti
vicine alla parola attesa invece di pretendere una corrispondenza esatta.
"""

from __future__ import annotations

import re
import unicodedata

WAKE = "nexus"
MAX_DISTANCE = 2


def normalize(text: str) -> str:
    """Minuscolo, senza accenti e senza punteggiatura."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    plain = "".join(char for char in decomposed if unicodedata.category(char) != "Mn")
    # "neksus" è come i modelli scrivono spesso il suono /ks/ di nexus.
    return re.sub(r"[^a-z0-9 ]+", " ", plain).replace("ks", "x")


def distance(a: str, b: str) -> int:
    """Distanza di Levenshtein, sufficiente per parole corte."""
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (ca != cb),
                )
            )
        previous = current
    return previous[-1]


def is_wake_word(token: str, wake: str = WAKE) -> bool:
    """Vero per la parola attesa e per come i modelli la trascrivono davvero."""
    token = normalize(token).strip()
    if not token or not 4 <= len(token) <= 8:
        return False
    # Devono restare nel suono iniziale di "nexus": così "net" o "nextdoor" no.
    if not token.startswith(wake[:3]):
        return False
    return distance(token, wake) <= MAX_DISTANCE


def find(text: str, wake: str = WAKE) -> tuple[bool, str]:
    """Restituisce (wake word trovata, comando detto dopo di essa)."""
    words = text.split()
    for index, word in enumerate(words):
        if is_wake_word(word, wake):
            return True, " ".join(words[index + 1 :]).strip(" ,.!?")
    return False, ""
