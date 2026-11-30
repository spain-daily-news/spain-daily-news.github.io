"""Convierte los títulos oficiales del BOE en algo legible.

"Real Decreto 1044/2026, de 25 de noviembre, por el que se modifica el Real Decreto 579/2017..."
  -> titular: "Se modifica el Real Decreto 579/2017..."
     referencia: "Real Decreto 1044/2026 · 25 nov"
"""

import re
from typing import NamedTuple

MESES = {"enero": "ene", "febrero": "feb", "marzo": "mar", "abril": "abr", "mayo": "may", "junio": "jun",
         "julio": "jul", "agosto": "ago", "septiembre": "sep", "octubre": "oct", "noviembre": "nov",
         "diciembre": "dic"}

_FECHA = r"(?P<fecha>\d{1,2} de [a-zé]+(?: de \d{4})?)"
# Disposición con nexo: "<ref>, de <fecha>, [<emisor>, ]por el/la/los/las que[,] <resto>"
_DISPOSICION = re.compile(
    rf"^(?P<ref>.+?),? de {_FECHA}, (?:(?P<emisor>del? [^,]+(?:, [^,]+)*?), )?"
    r"(?:por (?:el|la|los|las) que|sobre|relativ[oa] a),? (?P<resto>.+)$",
    re.S,
)
# Leyes: "Ley 14/2026, de 21 de octubre, de las Cámaras Oficiales..."
_LEY = re.compile(rf"^(?P<ref>Ley(?: Orgánica| Foral)? [\d/]+), de {_FECHA}, (?P<resto>de .+)$", re.S)


class Titulo(NamedTuple):
    titular: str
    referencia: str  # vacío si no se pudo partir


def _fecha_corta(f: str) -> str:
    partes = f.split(" de ")  # ["25", "noviembre"] o ["25", "noviembre", "2026"]
    partes[1] = MESES.get(partes[1], partes[1])
    return " ".join(partes)


def _mayuscula(s: str) -> str:
    return s[:1].upper() + s[1:]


MINUSCULAS = {"de", "del", "la", "las", "el", "los", "y", "e", "a", "en", "para", "con", "por"}


def capitalizar(texto: str) -> str:
    """'MINISTERIO DE HACIENDA' -> 'Ministerio de Hacienda' (solo las palabras en mayúsculas)."""
    palabras = texto.split(" ")
    for i, w in enumerate(palabras):
        if w.isupper():
            low = w.lower()
            palabras[i] = low if i and low in MINUSCULAS else low.capitalize()
    return " ".join(palabras)


def partir_titulo(titulo: str) -> Titulo:
    if m := _LEY.match(titulo):
        tipo = m["ref"].rsplit(" ", 1)[0]  # "Ley Orgánica"
        return Titulo(f"{tipo} {m['resto']}", f"{m['ref']} · con fecha {_fecha_corta(m['fecha'])}")
    if m := _DISPOSICION.match(titulo):
        return Titulo(_mayuscula(m["resto"].strip()), f"{m['ref']} · con fecha {_fecha_corta(m['fecha'])}")
    return Titulo(titulo, "")
