IMAGE     ?= ghcr.io/r-dvl/daily-news
TAG       ?= $(shell date +%Y%m%d)-$(shell git rev-parse --short HEAD 2>/dev/null || echo dev)
PLATFORMS ?= linux/amd64

.PHONY: venv test ingest web push

venv:
	python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt pytest

test:
	.venv/bin/pytest -q

ingest:
	.venv/bin/python -m app.ingest

web:
	.venv/bin/uvicorn app.web:app --reload

# Construye y sube la imagen multi-arquitectura (requiere `docker login ghcr.io`)
push:
	docker buildx build --platform $(PLATFORMS) -t $(IMAGE):$(TAG) -t $(IMAGE):latest --push .
	@echo "Imagen: $(IMAGE):$(TAG)"
