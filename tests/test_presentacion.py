from app.presentacion import partir_titulo
from app.presentacion import capitalizar


def test_real_decreto():
    t = partir_titulo("Real Decreto 1044/2026, de 25 de noviembre, por el que se modifica el Real Decreto 579/2017.")
    assert t.titular == "Se modifica el Real Decreto 579/2017."
    assert t.referencia == "Real Decreto 1044/2026 · con fecha 25 nov"


def test_resolucion_con_emisor_y_coma():
    t = partir_titulo(
        "Resolución de 26 de noviembre de 2026, de la Secretaría de Estado de Función Pública, "
        "por la que, en estimación de recurso, se nombra funcionaria de carrera."
    )
    assert t.titular == "En estimación de recurso, se nombra funcionaria de carrera."
    assert t.referencia == "Resolución · con fecha 26 nov 2026"


def test_ley():
    t = partir_titulo("Ley Foral 16/2026, de 5 de noviembre, de Juventud y Justicia Intergeneracional.")
    assert t.titular == "Ley Foral de Juventud y Justicia Intergeneracional."
    assert t.referencia == "Ley Foral 16/2026 · con fecha 5 nov"


def test_sin_patron_devuelve_original():
    titulo = "Cuestión de inconstitucionalidad n.º 5770-2026, en relación con el apartado 6."
    assert partir_titulo(titulo) == (titulo, "")


def test_capitalizar():
    assert capitalizar("MINISTERIO DE DERECHOS SOCIALES, CONSUMO Y AGENDA 2030 · Nombramientos") == \
        "Ministerio de Derechos Sociales, Consumo y Agenda 2030 · Nombramientos"
