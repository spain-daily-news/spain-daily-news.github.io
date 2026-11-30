DATOS ?= ../rama-datos/datos
RESUMENES ?= ../rama-resumenes/resumenes

.PHONY: venv test recoger sitio servir

venv:
	python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt pytest

test:
	.venv/bin/pytest -q

# Descarga las publicaciones de los últimos días a $(DATOS)
recoger:
	.venv/bin/python -m app.recoger --datos $(DATOS)

# Genera la web estática en _site
sitio:
	.venv/bin/python -m app.sitio --datos $(DATOS) --resumenes $(RESUMENES) --salida _site

servir: sitio
	cd _site && python3 -m http.server 8000
