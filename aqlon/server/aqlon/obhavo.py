"""Ob-havo (Open-Meteo, kalitsiz): hozirgi holat va 3 kunlik prognoz. Standart shahar — Namangan (Sozlamalarda o'zgaradi)."""
import httpx

from . import db

WMO = {0: "ochiq osmon", 1: "asosan ochiq", 2: "biroz bulutli", 3: "bulutli", 45: "tuman", 48: "qirov tumani",
       51: "mayda yomg'ir", 53: "mayda yomg'ir", 55: "kuchli mayda yomg'ir", 61: "yengil yomg'ir", 63: "yomg'ir",
       65: "kuchli yomg'ir", 71: "yengil qor", 73: "qor", 75: "kuchli qor", 77: "qor donalari", 80: "jala",
       81: "kuchli jala", 82: "juda kuchli jala", 85: "qor yog'ishi", 86: "kuchli qor yog'ishi", 95: "momaqaldiroq",
       96: "do'l bilan momaqaldiroq", 99: "kuchli do'l"}


async def weather(city: str = "") -> dict:
    city = (city or (db.kv_get("conn:shahar") or "Namangan")).strip()
    try:
        async with httpx.AsyncClient(timeout=12) as c:
            g = (await c.get("https://geocoding-api.open-meteo.com/v1/search",
                             params={"name": city, "count": 1, "language": "uz"})).json()
            if not g.get("results"):
                return {"ok": False, "error": f"'{city}' shahri topilmadi"}
            loc = g["results"][0]
            w = (await c.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": loc["latitude"], "longitude": loc["longitude"], "timezone": "auto", "forecast_days": 3,
                "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"})).json()
    except Exception as e:  # noqa
        return {"ok": False, "error": f"Ob-havo xizmati javob bermadi: {type(e).__name__}"}
    cur, d = w.get("current", {}), w.get("daily", {})
    days = [{"sana": d["time"][i], "holat": WMO.get(d["weather_code"][i], "—"),
             "min": round(d["temperature_2m_min"][i]), "max": round(d["temperature_2m_max"][i]),
             "yogingarchilik_ehtimoli_foiz": d.get("precipitation_probability_max", [None] * 3)[i]}
            for i in range(len(d.get("time", [])))]
    return {"ok": True, "manba": "Open-Meteo", "shahar": loc.get("name", city),
            "hozir": {"harorat": round(cur.get("temperature_2m", 0)), "his_qilinadi": round(cur.get("apparent_temperature", 0)),
                      "holat": WMO.get(cur.get("weather_code"), "—"), "shamol_kmh": cur.get("wind_speed_10m"),
                      "namlik_foiz": cur.get("relative_humidity_2m")},
            "kunlar": days}


