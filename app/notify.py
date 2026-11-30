"""Aviso opcional por Telegram de los elementos nuevos."""

import html
import logging

import httpx

from . import config
from .models import NIVELES, Item

log = logging.getLogger(__name__)
MAX_MENSAJE = 4000  # límite de Telegram: 4096


def _linea(it: Item) -> str:
    icono = NIVELES[it.nivel][0]
    return f'{icono} <a href="{html.escape(it.url)}">{html.escape(it.titulo)}</a>'


def telegram(client: httpx.Client, items: list[Item]) -> None:
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID):
        return
    items = [i for i in items if i.nivel <= config.TELEGRAM_NIVEL_MAX]
    if not items:
        return
    mensajes, actual = [], f"<b>{len(items)} novedades</b>"
    for it in items:
        linea = _linea(it)
        if len(actual) + len(linea) + 1 > MAX_MENSAJE:
            mensajes.append(actual)
            actual = ""
        actual += "\n" + linea
    mensajes.append(actual)
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    for texto in mensajes:
        r = client.post(url, json={
            "chat_id": config.TELEGRAM_CHAT_ID,
            "text": texto,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        })
        if r.is_error:
            log.error("Telegram respondió %s: %s", r.status_code, r.text[:200])
