import pytest

from app.formato import aplicar, validar


def _archivo(**cambios):
    datos = {
        "items": {"boe:N1": {"resumen": "Regula X.", "puntos": ["Entra en vigor mañana"], "relevancia": "alta"}},
        "dia": {"titular": "Se regula X", "puntos": [{"texto": "Nueva norma sobre X.", "fuentes": ["boe:N1"]}]},
    }
    datos.update(cambios)
    return datos


def test_validar_ok_y_avisa_de_faltantes():
    errores, avisos = validar(_archivo(), {"boe:N1", "moncloa:M1"}, {"boe:N1", "moncloa:M1"})
    assert errores == []
    assert avisos == ["sin resumen individual: moncloa:M1"]


@pytest.mark.parametrize("cambio, error", [
    ({"items": {"boe:OTRO": {"resumen": "a", "puntos": [], "relevancia": "alta"}}}, "no está entre las publicaciones"),
    ({"items": {"boe:N1": {"resumen": "a", "puntos": [], "relevancia": "enorme"}}}, "relevancia"),
    ({"items": {"boe:N1": {"resumen": "palabra " * 70, "puntos": [], "relevancia": "baja"}}}, "palabras"),
    ({"dia": {"titular": "T", "puntos": [{"texto": "x", "fuentes": ["boe:INVENTADO"]}]}}, "no es un id"),
    ({"dia": {"titular": "T", "puntos": [{"texto": "x", "fuentes": []}]}}, "al menos una"),
    ({"dia": None}, 'falta "dia"'),
])
def test_validar_errores(cambio, error):
    errores, _ = validar(_archivo(**cambio), {"boe:N1"}, {"boe:N1"})
    assert any(error in e for e in errores), errores


def test_aplicar_quita_citas_inventadas_y_puntos_sin_fuente():
    archivo = _archivo(dia={"titular": " T ", "puntos": [
        {"texto": "Bueno", "fuentes": ["boe:N1", "boe:NO-EXISTE", "boe:N1"]},
        {"texto": "Sin ninguna fuente real", "fuentes": ["boe:NO-EXISTE"]},
    ]})
    items, dia = aplicar(archivo, {"boe:N1"})
    assert items["boe:N1"]["relevancia"] == "alta"
    assert dia == {"titular": "T", "puntos": [{"texto": "Bueno", "fuentes": ["boe:N1"]}]}


def test_aplicar_ignora_resumenes_de_ids_desconocidos():
    items, dia = aplicar(_archivo(), {"boe:OTRO"})
    assert items == {} and dia is None


def test_aplicar_archivo_vacio():
    assert aplicar({}, {"boe:N1"}) == ({}, None)
