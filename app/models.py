from dataclasses import asdict, dataclass, field
from datetime import date

# Nivel de firmeza del cambio (cuanto menor, más firme)
NIVELES = {
    1: "En vigor",
    2: "Aprobado",
    3: "En tramitación",
    4: "Anunciado",
    5: "Prensa",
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

    def a_dict(self) -> dict:
        d = asdict(self)
        d["fecha"] = self.fecha.isoformat()
        return d

    @classmethod
    def de_dict(cls, d: dict) -> "Item":
        return cls(**{**d, "fecha": date.fromisoformat(d["fecha"])})


def tipo_de(fuente: str, seccion: str) -> str:
    """normas | nombramientos | consejo | parlamento"""
    if fuente == "moncloa":
        return "consejo"
    if fuente == "senado":
        return "parlamento"
    if fuente == "boe":
        return "nombramientos" if seccion.startswith("II.") else "normas"
    return fuente
