from dataclasses import dataclass, field
from datetime import date

# Nivel de firmeza del cambio (cuanto menor, más firme)
NIVELES = {
    1: ("✅", "Publicado / en vigor"),
    2: ("🟢", "Aprobado"),
    3: ("🟡", "En tramitación"),
    4: ("🟠", "Anunciado"),
    5: ("⚪", "Informado por prensa"),
}


@dataclass
class Item:
    id: str  # "<fuente>:<id externo>", estable para deduplicar
    fuente: str  # boe | moncloa
    nivel: int
    fecha: date
    titulo: str
    url: str  # enlace a la fuente original
    seccion: str = ""
    organismo: str = ""
    resumen: str = ""
    url_extra: dict[str, str] = field(default_factory=dict)  # p.ej. {"PDF": ...}
