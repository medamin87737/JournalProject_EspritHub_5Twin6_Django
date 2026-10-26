"""Météo + géocodage 100 % gratuits via Open-Meteo — aucune clé API."""

from __future__ import annotations

import requests

USER_AGENT = 'EspritHubJournal/1.0 (educational; https://github.com/medamin87737)'
DEFAULT_PLACE = {
    'name': 'Sidi Bou Saïd',
    'lat': 36.8686,
    'lon': 10.3417,
    'country': 'Tunisie',
    'label': 'Sidi Bou Saïd, Tunisie',
}

_LAST_ERROR = ''


def last_error() -> str:
    return _LAST_ERROR or ''


def _set_error(msg: str) -> None:
    global _LAST_ERROR
    _LAST_ERROR = (msg or '').strip()


def _get_json(url: str, timeout: int = 14) -> dict | list:
    try:
        response = requests.get(
            url,
            headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'},
            timeout=timeout,
        )
    except requests.Timeout as exc:
        _set_error('Délai dépassé vers Open-Meteo. Vérifiez votre connexion Internet.')
        raise RuntimeError(_LAST_ERROR) from exc
    except requests.RequestException as exc:
        _set_error(
            'Impossible de joindre Open-Meteo (réseau / firewall). '
            'Testez : https://api.open-meteo.com/v1/forecast?latitude=36.8&longitude=10.18&current=temperature_2m'
        )
        raise RuntimeError(_LAST_ERROR) from exc
    if response.status_code >= 400:
        _set_error(f'Open-Meteo a répondu {response.status_code}.')
        raise RuntimeError(_LAST_ERROR)
    try:
        return response.json()
    except ValueError as exc:
        _set_error('Réponse Open-Meteo invalide.')
        raise RuntimeError(_LAST_ERROR) from exc


def geocode(query: str) -> dict | None:
    """Géocodage Open-Meteo (gratuit, sans clé)."""
    q = (query or '').strip()
    if not q:
        return None
    params = {
        'name': q,
        'count': 1,
        'language': 'fr',
        'format': 'json',
    }
    url = 'https://geocoding-api.open-meteo.com/v1/search'
    try:
        response = requests.get(
            url,
            params=params,
            headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'},
            timeout=14,
        )
        response.raise_for_status()
        data = response.json()
    except Exception:
        return None
    results = (data or {}).get('results') or []
    if not results:
        return None
    hit = results[0]
    name = hit.get('name') or q
    admin = hit.get('admin1') or ''
    country = hit.get('country') or ''
    parts = [p for p in (name, admin, country) if p]
    return {
        'name': name,
        'label': ', '.join(parts),
        'lat': float(hit['latitude']),
        'lon': float(hit['longitude']),
        'country': country,
    }


def fetch_weather(lat: float, lon: float) -> dict | None:
    """Prévisions Open-Meteo — https://open-meteo.com/en/docs"""
    params = {
        'latitude': lat,
        'longitude': lon,
        'current': 'temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,is_day',
        'daily': 'weather_code,temperature_2m_max,temperature_2m_min',
        'timezone': 'auto',
        'forecast_days': 3,
    }
    url = 'https://api.open-meteo.com/v1/forecast'
    try:
        response = requests.get(
            url,
            params=params,
            headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'},
            timeout=14,
        )
        response.raise_for_status()
        data = response.json()
        _set_error('')
    except requests.Timeout:
        _set_error('Délai dépassé vers Open-Meteo. Vérifiez votre connexion Internet.')
        return None
    except requests.RequestException:
        _set_error(
            'Open-Meteo inaccessible depuis ce PC (firewall / pas d’Internet). '
            'Aucune clé API n’est requise.'
        )
        return None
    except ValueError:
        _set_error('Réponse météo invalide.')
        return None

    current = data.get('current') or {}
    daily = data.get('daily') or {}
    code = int(current.get('weather_code') or 0)
    return {
        'temperature': current.get('temperature_2m'),
        'feels_like': current.get('apparent_temperature'),
        'humidity': current.get('relative_humidity_2m'),
        'wind': current.get('wind_speed_10m'),
        'is_day': bool(current.get('is_day', 1)),
        'weather_code': code,
        'label': weather_label(code),
        'icon': weather_icon(code, bool(current.get('is_day', 1))),
        'units': data.get('current_units') or {},
        'daily': [
            {
                'date': daily.get('time', [None])[i] if i < len(daily.get('time', [])) else None,
                'code': daily.get('weather_code', [None])[i] if i < len(daily.get('weather_code', [])) else None,
                'tmax': daily.get('temperature_2m_max', [None])[i] if i < len(daily.get('temperature_2m_max', [])) else None,
                'tmin': daily.get('temperature_2m_min', [None])[i] if i < len(daily.get('temperature_2m_min', [])) else None,
                'label': weather_label(int((daily.get('weather_code') or [0])[i] or 0))
                if i < len(daily.get('weather_code') or [])
                else '—',
            }
            for i in range(min(3, len(daily.get('time', []))))
        ],
    }


def weather_label(code: int) -> str:
    mapping = {
        0: 'Ciel dégagé',
        1: 'Principalement clair',
        2: 'Partiellement nuageux',
        3: 'Couvert',
        45: 'Brouillard',
        48: 'Brouillard givrant',
        51: 'Bruine légère',
        53: 'Bruine',
        55: 'Bruine dense',
        61: 'Pluie faible',
        63: 'Pluie',
        65: 'Forte pluie',
        71: 'Neige faible',
        73: 'Neige',
        75: 'Forte neige',
        80: 'Averses',
        81: 'Averses modérées',
        82: 'Fortes averses',
        95: 'Orage',
        96: 'Orage et grêle',
        99: 'Orage violent',
    }
    return mapping.get(code, 'Conditions variables')


def weather_icon(code: int, is_day: bool = True) -> str:
    if code == 0:
        return 'sun' if is_day else 'moon'
    if code in (1, 2):
        return 'cloud-sun' if is_day else 'cloud-moon'
    if code == 3:
        return 'cloud'
    if code in (45, 48):
        return 'cloud-fog'
    if code in (51, 53, 55, 61, 63, 65, 80, 81, 82):
        return 'cloud-rain'
    if code in (71, 73, 75):
        return 'snowflake'
    if code in (95, 96, 99):
        return 'cloud-lightning'
    return 'cloud-sun'


def resolve_place(query: str | None = None, lat: float | None = None, lon: float | None = None) -> dict:
    if lat is not None and lon is not None:
        return {
            'name': query or 'Ma position',
            'label': query or f'{lat:.3f}, {lon:.3f}',
            'lat': float(lat),
            'lon': float(lon),
            'country': '',
        }
    if query:
        found = geocode(query)
        if found:
            return found
    return dict(DEFAULT_PLACE)
