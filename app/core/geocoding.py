from __future__ import annotations

import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

YANDEX_GEOCODER_URL = "https://geocode-maps.yandex.ru/1.x/"


async def geocode_address(city: str, address_line: str) -> tuple[float, float] | None:
    city = (city or "").strip()
    address_line = (address_line or "").strip()
    if not city or not address_line:
        return None

    api_key = settings.yandex_geocoder_api_key.strip()
    if not api_key:
        logger.warning("YANDEX_GEOCODER_API_KEY не задан — координаты не определены")
        return None

    query = f"{city}, {address_line}"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                YANDEX_GEOCODER_URL,
                params={
                    "apikey": api_key,
                    "geocode": query,
                    "format": "json",
                    "results": 1,
                    "lang": "ru_RU",
                },
            )
            response.raise_for_status()
            payload = response.json()
    except Exception:
        logger.exception("Не удалось геокодировать адрес: %s", query)
        return None

    return _extract_coordinates(payload)


def _extract_coordinates(payload: dict) -> tuple[float, float] | None:
    try:
        members = payload["response"]["GeoObjectCollection"]["featureMember"]
        if not members:
            return None
        pos = members[0]["GeoObject"]["Point"]["pos"]
        lon_str, lat_str = pos.split()
        return float(lat_str), float(lon_str)
    except (KeyError, IndexError, TypeError, ValueError):
        logger.warning("Ответ геокодера не содержит координат")
        return None
