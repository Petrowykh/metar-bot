"""Русское описание METAR/SPECI.
Справочник: SKYNAV (METAR.pdf) + схема состояния ВПП (R12/620142).
"""

import re
import httpx


# ------------------------------------------------------------
# 1. Облачность
# ------------------------------------------------------------
CLOUD_COVER = {
    "FEW": "незначительно (1–2 октанта)",
    "SCT": "рассеянная (3–4 октанта)",
    "BKN": "значительная (5–7 октантов)",
    "OVC": "сплошная (8 октантов)",
    "NSC": "нет существенной облачности",
    "NCD": "облачность не обнаружена",
    "SKC": "ясно",
    "CAVOK": "CAVOK (видимость ≥10 км, облаков ниже 1500 м нет)",
}

CLOUD_TYPE = {
    "CB": "кучево-дождевые",
    "TCU": "мощно-кучевые",
}


# ------------------------------------------------------------
# 2. Явления погоды
# ------------------------------------------------------------
WEATHER_CODE = {
    "RA": "дождь",
    "SN": "снег",
    "DZ": "морось",
    "SG": "снежные зёрна",
    "GR": "град",
    "GS": "мелкий град / снежная крупа",
    "FG": "туман",
    "BR": "дымка",
    "FU": "дым",
    "VA": "вулканический пепел",
    "HZ": "мгла",
    "SA": "песок",
    "DU": "пыль",
    "SQ": "шквал",
    "SS": "песчаная буря",
    "DS": "пыльная буря",
    "TS": "гроза",
    "PL": "ледяные иглы",
    "IC": "ледяные кристаллы (алмазная пыль)",
    "SH": "ливневые",
    "FZ": "переохлаждённые",
    "BL": "низовая",
    "DR": "позёмок",
    "MI": "тонкий / низкий",
    "PR": "частичный",
    "BC": "отдельные (клочья)",
    "VC": "вблизи",
    "RE": "недавний",
}

COMPOUND_WEATHER = {
    "FZDZ": "переохлаждённая морось",
    "FZRA": "переохлаждённый дождь",
    "FZFG": "переохлаждённый туман",
    "TSRA": "гроза с дождём",
    "TSSN": "гроза со снегом",
    "TSGR": "гроза с градом",
    "TSGS": "гроза с мелким градом",
    "SHRA": "ливневой дождь",
    "SHSN": "ливневой снег",
    "SHGR": "ливневой град",
    "SHGS": "ливневой мелкий град",
    "BLSN": "низовая метель",
    "BLSA": "низовая песчаная буря",
    "BLDU": "низовая пыльная буря",
    "DRSN": "позёмок снежный",
    "DRSA": "позёмок песчаный",
    "DRDU": "позёмок пыльный",
    "VCSH": "ливневые вблизи",
    "VCTS": "гроза вблизи",
}

INTENSITY = {
    "+": "сильный",
    "-": "слабый",
    "": "умеренный",
}

WIND_UNIT = {
    "KT": "узлов",
    "MPS": "м/с",
    "KMH": "км/ч",
}

TREND_DESC = {
    "NOSIG": "без существенных изменений",
    "TEMPO": "временами",
    "BECMG": "ожидаются устойчивые изменения",
}


# ------------------------------------------------------------
# 3. Состояние ВПП
# ------------------------------------------------------------
RUNWAY_COVERAGE = {
    "1": "менее 10% ВПП покрыто",
    "2": "11–25% ВПП покрыто",
    "5": "26–50% ВПП покрыто",
    "9": "51–100% ВПП покрыто",
    "/": "нет данных",
}

RUNWAY_DEPOSIT = {
    "0": "чисто и сухо",
    "1": "влажно",
    "2": "мокрая или вода местами",
    "3": "иней или изморозь",
    "4": "сухой снег",
    "5": "мокрый снег",
    "6": "слякоть",
    "7": "лёд",
    "8": "уплотнённый или укатанный снег",
    "9": "замёрзшая или неровная поверхность",
    "/": "тип отложений не указан",
}


# ------------------------------------------------------------
# 4. Ремарки
# ------------------------------------------------------------
REMARK_MT = {
    "OBSC": "закрыты",
    "CLR": "открыты",
}


# ------------------------------------------------------------
# Парсер сырой строки METAR/SPECI
# ------------------------------------------------------------
def parse_raw_metar(text: str) -> dict:
    s = text.strip().upper()
    s = re.sub(r"^(METAR|SPECI)\s+", "", s)
    s = re.sub(r"\s+COR\s+", " ", s)

    tokens = s.split()
    out = {
        "station": None,
        "time": None,
        "wind": None,
        "visibility_m": None,
        "visibility_sm": None,
        "rvr": [],
        "runway_state": [],
        "weather": [],
        "clouds": [],
        "temp": None,
        "dewpoint": None,
        "pressure": None,
        "trend": None,
        "remarks": [],
    }

    if tokens:
        out["station"] = tokens[0]

    i = 0
    while i < len(tokens):
        tok = tokens[i]

        # Время YYGGggZ
        if re.fullmatch(r"\d{6}Z", tok):
            out["time"] = tok
            i += 1
            continue

        # Ветер
        m = re.fullmatch(r"(\d{3}|VRB)(\d{2,3})(G\d{2,3})?(KT|MPS|KMH)", tok)
        if m:
            out["wind"] = {
                "dir": None if m.group(1) == "VRB" else int(m.group(1)),
                "speed": int(m.group(2)),
                "gust": int(m.group(3)[1:]) if m.group(3) else None,
                "unit": m.group(4),
            }
            i += 1
            continue

        # Видимость в метрах
        if re.fullmatch(r"\d{4}", tok) and out["visibility_m"] is None:
            out["visibility_m"] = 10000 if tok == "9999" else int(tok)
            i += 1
            continue

        # Видимость в милях: 10SM, 3SM, 1/2SM
        m = re.fullmatch(r"(\d+)(?:/(\d+))?SM", tok)
        if m and out["visibility_sm"] is None:
            if m.group(2):
                out["visibility_sm"] = int(m.group(1)) / int(m.group(2))
            else:
                out["visibility_sm"] = int(m.group(1))
            i += 1
            continue

        # RVR или состояние ВПП
        if tok.startswith("R") and "/" in tok:
            after = tok.split("/", 1)[1]
            if len(after) == 6 and after.isdigit():
                out["runway_state"].append(tok)
            else:
                out["rvr"].append(tok)
            i += 1
            continue

        # Явления погоды
        if re.fullmatch(r"[+-]?[A-Z]{2,}", tok):
            base = tok.lstrip("+-")
            if base in COMPOUND_WEATHER or any(base.startswith(k) for k in WEATHER_CODE):
                out["weather"].append(tok)
                i += 1
                continue

        # Облачность
        m = re.fullmatch(r"(FEW|SCT|BKN|OVC|VV)(\d{3})(CB|TCU)?", tok)
        if m:
            out["clouds"].append({
                "cover": m.group(1),
                "altitude_ft": int(m.group(2)) * 100,
                "type": m.group(3),
            })
            i += 1
            continue

        # Температура/точка росы
        m = re.fullmatch(r"(M?\d{2})/(M?\d{2})", tok)
        if m:
            def cv(x):
                return -int(x[1:]) if x.startswith("M") else int(x)

            out["temp"] = cv(m.group(1))
            out["dewpoint"] = cv(m.group(2))
            i += 1
            continue

        # Давление
        m = re.fullmatch(r"([QA])(\d{4})", tok)
        if m:
            out["pressure"] = {"type": m.group(1), "value": m.group(2)}
            i += 1
            continue

        # Тренд
        if tok in TREND_DESC:
            out["trend"] = tok
            i += 1
            continue

        # RMK
        if tok == "RMK":
            out["remarks"] = tokens[i + 1:]
            break

        i += 1

    return out


# ------------------------------------------------------------
# Форматирование
# ------------------------------------------------------------
def fmt_wind(w) -> str:
    if not w:
        return "Ветер: не передан"
    u = WIND_UNIT.get(w["unit"], w["unit"])
    if w["speed"] == 0:
        return "Ветер: штиль"
    if w["dir"] is None:
        return f"Ветер: переменный, {w['speed']} {u}"
    text = f"Ветер: {w['dir']}°, {w['speed']} {u}"
    if w["gust"]:
        text += f", порывы до {w['gust']} {u}"
    return text


def fmt_weather(code: str) -> str:
    intensity = ""
    if code.startswith("+"):
        intensity = INTENSITY["+"]
        code = code[1:]
    elif code.startswith("-"):
        intensity = INTENSITY["-"]
        code = code[1:]

    if code in COMPOUND_WEATHER:
        desc = COMPOUND_WEATHER[code]
    else:
        # составное из двухбуквенных кодов
        parts = []
        rest = code
        while rest:
            two = rest[:2]
            if two in WEATHER_CODE:
                parts.append(WEATHER_CODE[two])
                rest = rest[2:]
            else:
                parts.append(rest)
                break
        desc = " ".join(parts) if parts else code

    return f"{intensity} {desc}".strip() if intensity else desc


def fmt_visibility(v_m: int) -> str:
    if v_m >= 10000:
        return "Видимость: ≥10 км"
    return f"Видимость: {v_m} м"


def fmt_clouds(clouds) -> str:
    parts = []
    for c in clouds:
        cover = CLOUD_COVER.get(c["cover"], c["cover"])
        alt = c["altitude_ft"]
        ctype = CLOUD_TYPE.get(c["type"], "") if c["type"] else ""
        text = f"{cover}, высота {alt} футов"
        if ctype:
            text += f" ({ctype})"
        parts.append(text)
    return "Облачность: " + "; ".join(parts)


def fmt_pressure(p) -> str:
    if not p:
        return ""
    if p["type"] == "Q":
        return f"Давление: Q{p['value']} hPa"
    inhg = int(p["value"]) / 100
    return f"Давление: {inhg:.2f} inHg (A{p['value']})"


def fmt_rvr(rvr_list) -> str:
    out = []
    for r in rvr_list:
        m = re.fullmatch(r"R(\d{2}[LCR]?)/([MP])?(\d{4})([UDN])?", r)
        if not m:
            out.append(r)
            continue
        rwy, prefix, val, trend = m.groups()
        val_m = int(val)
        desc = f"ВПП {rwy}: {val_m} м"
        if prefix == "M":
            desc += " (менее)"
        elif prefix == "P":
            desc += " (более)"
        if trend == "U":
            desc += ", улучшается"
        elif trend == "D":
            desc += ", ухудшается"
        elif trend == "N":
            desc += ", без изменений"
        out.append(desc)
    return "RVR: " + "; ".join(out) if out else ""


def fmt_runway_depth(code: str) -> str:
    if code == "//":
        return "нет данных / незначительно"
    if code == "00":
        return "менее 1 мм"
    if code == "99":
        return "ВПП не работает"
    n = int(code)
    if 1 <= n <= 90:
        return f"{n} мм"
    if 92 <= n <= 98:
        return f"{(n - 90) * 5} см"
    return f"код {code} (нестандартно)"


def fmt_friction(code: str) -> str:
    if code == "//":
        return "нет данных или ВПП не работает"
    if code == "99":
        return "ненадёжные данные"
    n = int(code)
    if 0 <= n <= 90:
        return f"коэффициент сцепления {n / 100:.2f}"
    braking = {
        91: "плохая (poor)",
        92: "плохая/средняя (medium to poor)",
        93: "средняя (medium)",
        94: "средняя/хорошая (medium to good)",
        95: "хорошая (good)",
    }
    if n in braking:
        return f"эффективность торможения: {braking[n]}"
    return f"код {code} (нестандартно)"


def fmt_runway_state(token: str) -> str:
    m = re.fullmatch(
        r"R(\d{2}[LCR]?|\d{2})/([0-9/])([0-9/])([0-9/]{2})([0-9/]{2})",
        token,
    )
    if not m:
        return token
    rwy, deposit, coverage, depth, friction = m.groups()
    if rwy == "88":
        rwy_desc = "все ВПП"
    elif rwy == "99":
        rwy_desc = "повтор из последнего сообщения"
    else:
        rwy_desc = f"ВПП {rwy}"

    parts = [
        rwy_desc,
        f"отложения: {RUNWAY_DEPOSIT.get(deposit, deposit)}",
        f"покрытие: {RUNWAY_COVERAGE.get(coverage, coverage)}",
        f"толщина: {fmt_runway_depth(depth)}",
        fmt_friction(friction),
    ]
    return "Состояние ВПП: " + ", ".join(parts)


def fmt_remarks(tokens) -> str:
    if not tokens:
        return ""
    out = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]

        m = re.fullmatch(r"QBB(\d{3})", tok)
        if m:
            out.append(f"QBB: давление на уровне ВПП {m.group(1)}")
            i += 1
            continue

        m = re.fullmatch(r"QFE(\d{3})/(\d{4})", tok)
        if m:
            out.append(f"QFE: {m.group(1)} мм рт. ст. / {m.group(2)} hPa")
            i += 1
            continue

        if tok == "MT" and i + 1 < len(tokens):
            desc = REMARK_MT.get(tokens[i + 1], tokens[i + 1])
            out.append(f"Горы: {desc}")
            i += 2
            continue

        if tok == "OBST" and i + 1 < len(tokens) and tokens[i + 1] == "OBSC":
            out.append("Препятствия закрыты")
            i += 2
            continue

        if tok == "WS" and i + 1 < len(tokens):
            nxt = tokens[i + 1]
            if nxt == "ALL" and i + 2 < len(tokens) and tokens[i + 2] == "RWY":
                out.append("Сдвиг ветра: на всех ВПП")
                i += 3
                continue
            m = re.fullmatch(r"RWY(\d{2}[LCR]?)", nxt)
            if m:
                out.append(f"Сдвиг ветра: ВПП {m.group(1)}")
                i += 2
                continue

        if tok == "RE" and i + 1 < len(tokens):
            code = tokens[i + 1]
            out.append(f"Недавние явления: {WEATHER_CODE.get(code, code)}")
            i += 2
            continue

        out.append(tok)
        i += 1

    return "; ".join(out)


# ------------------------------------------------------------
# Главная функция
# ------------------------------------------------------------
def decode_to_russian(metar_text: str, station_name: str | None = None) -> str:
    r = parse_raw_metar(metar_text)
    lines = []

    if r["station"]:
        title = f"Станция: {r['station']}"
        if station_name:
            title += f" — {station_name}"
        lines.append(title)

    if r["wind"]:
        lines.append(fmt_wind(r["wind"]))
    if r["visibility_m"] is not None:
        lines.append(fmt_visibility(r["visibility_m"]))
    elif r["visibility_sm"] is not None:
        lines.append(f"Видимость: {r['visibility_sm']} миль")
    if r["rvr"]:
        v = fmt_rvr(r["rvr"])
        if v:
            lines.append(v)
    if r["runway_state"]:
        for rs in r["runway_state"]:
            lines.append(fmt_runway_state(rs))
    if r["weather"]:
        lines.append("Погодные явления: " + ", ".join(fmt_weather(w) for w in r["weather"]))
    if r["clouds"]:
        lines.append(fmt_clouds(r["clouds"]))
    if r["temp"] is not None:
        t = f"Температура: {r['temp']}°C"
        if r["dewpoint"] is not None:
            t += f", точка росы: {r['dewpoint']}°C"
        lines.append(t)
    if r["pressure"]:
        lines.append(fmt_pressure(r["pressure"]))
    if r["trend"]:
        lines.append(f"Тренд: {TREND_DESC.get(r['trend'], r['trend'])}")
    if r["remarks"]:
        lines.append("Ремарки: " + fmt_remarks(r["remarks"]))

    return "\n".join(lines) if lines else "METAR разобран, но полей для отображения нет."


# ------------------------------------------------------------
# Запрос METAR из Aviation Weather Center
# ------------------------------------------------------------
async def fetch_metar(icao: str) -> tuple[str | None, str | None]:
    """Возвращает (raw METAR, название станции)."""
    url = "https://aviationweather.gov/api/data/metar"
    params = {"ids": icao, "format": "json"}
    headers = {"User-Agent": "metar-bot/1.0 (personal project)"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code == 204:
                return None, None
            resp.raise_for_status()
            data = resp.json()
            if not data:
                return None, None
            item = data[0]
            return item.get("rawOb"), item.get("name")
    except Exception:
        return None, None