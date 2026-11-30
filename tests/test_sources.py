import json
from datetime import date
from pathlib import Path

from app.sources import boe, moncloa

FIX = Path(__file__).parent / "fixtures"


def test_boe_filtra_secciones_y_normaliza():
    data = json.loads((FIX / "boe_sumario.json").read_text())
    items = boe.parsear_sumario(data, date(2026, 11, 27), ["1", "2A"])
    assert items, "debería haber items en las secciones 1 y 2A"
    assert all(i.seccion.startswith(("I.", "II.")) for i in items)
    assert len({i.id for i in items}) == len(items)
    rd = next(i for i in items if i.id == "boe:BOE-A-2026-24906")
    assert rd.titulo.startswith("Real Decreto 1034/2026")
    assert rd.url == "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-24906"
    assert rd.url_extra["PDF"].endswith(".pdf")
    assert rd.nivel == 1


def test_boe_items_sin_epigrafe():
    # La sección 5A tiene items directamente bajo el departamento
    data = json.loads((FIX / "boe_sumario.json").read_text())
    assert boe.parsear_sumario(data, date(2026, 11, 27), ["5A"])


def test_moncloa_resumenes():
    items = moncloa.parsear_feed((FIX / "moncloa_resumenes.xml").read_bytes())
    assert items
    for it in items:
        assert it.nivel == 2
        assert "qfr=" not in it.url
        assert not it.resumen.startswith("La Moncloa")
    assert any("Referencia oficial" in it.url_extra for it in items)
