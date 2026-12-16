"""Русское описание METAR. Собственный парсер сырой строки + словари SKYNAV."""

import re

# ------------------------------------------------------------
# Словари (расширенные по PDF и карте)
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

WEATHER_CODE = {
    "RA": "дождь", "SN": "снег", "DZ": "морось",
    "SG": "снежные зёрна", "GR": "град", "GS": "мелкий град / крупа",
    "FG": "туман", "BR": "дымка", "FU": "дым",
    "VA": "вулканический пепел", "HZ": "мгла", "SA": "песок",
    "DU": "пыль", "SQ": "шквал", "SS": "песчаная буря",
    "DS": "пыльная буря", "TS": "гроза", "PL": "ледяные иглы",
    "IC": "ледяные кристаллы", "SH": "ливневые", "FZ": "переохлаждённые",
    "BL": "низовая", "DR": "позёмок", "MI": "тонкий",
    "PR": "частичный", "BC": "отдельные (клочья)", "VC": "вблизи",
    "RE": "недавний",
}

INTENSITY = {"+": "сильный", "-": "слабый", "": "умеренный"}
WIND_UNIT = {"KT": "узлов", "MPS": "м/с", "KMH": "км/ч"}

RUNWAY_COVERAGE = {
    "1": "менее 10% ВПП", "2": "11–25% ВПП", "5": "26–50% ВПП",
    "9": "51–100% ВПП", "/": "нет данных",
}
RUNWAY_DEPOSIT = {
    "0": "чисто и сухо", "1": "влажно", "2": "мокрая/вода местами",
    "3": "иней или изморозь", "4": "сухой снег", "5": "мокрый снег",
    "6": "слякоть", "7": "лёд", "8": "уплотнённый снег",
    "9": "замёрзшая/неровная поверхность", "/": "тип не указан",
}
RUNWAY_FRICTION = {
    "95": "хорошая", "94": "средняя/хорошая", "93": "средняя",
    "92": "плохая/средняя", "91": "плохая", "99": "ненадёжное измерение",
}
REMARK_MT = {
    "OBSC": "закрыты",
    "CLR": "открыты",
}
TREND_DESC = {
    "NOSIG": "без существенных изменений",
    "TEMPO": "временами",
    "BECMG": "ожидаются устойчивые изменения",
}

# ------------------------------------------------------------
# Собственный парсер сырой строки
# ------------------------------------------------------------
def parse_raw_metar(text: str) -> dict:
    """Извлекает поля из сырой строки METAR/SPECI."""
    s = text.strip().upper()
    # убираем префикс METAR/SPECI/COR
    s = re.sub(r"^(METAR|SPECI)\s+", "", s)
    s = re.sub(r"\s+COR\s+", " ", s)

    tokens = s.split()
    out = {"station": None, "time": None, "wind": None,
        "visibility_m": None, "visibility_sm": None, "rvr": [],
        "weather": [], "clouds": [], "temp": None, "dewpoint": None,
        "pressure": None, "trend": None, "remarks": []}

    if tokens:
        out["station"] = tokens[0]

    for tok in tokens:
        # время YYGGggZ
        if re.fullmatch(r"\d{6}Z", tok):
            out["time"] = tok
            continue

        # ветер: dddffKT, dddffGggKT, dddffMPS, 00000KT, VRB03KT
        m = re.fullmatch(r"(\d{3}|VRB)(\d{2,3})(G\d{2,3})?(KT|MPS|KMH)", tok)
        if m:
            out["wind"] = {
                "dir": None if m.group(1) == "VRB" else int(m.group(1)),
                "speed": int(m.group(2)),
                "gust": int(m.group(3)[1:]) if m.group(3) else None,
                "unit": m.group(4),
            }
            continue

        # видимость в метрах: 9999, 5000, 0350
        if re.fullmatch(r"\d{4}", tok) and not out["visibility_m"]:
            out["visibility_m"] = 10000 if tok == "9999" else int(tok)
            continue

        # видимость в статутных милях: 10SM, 3SM, 1/2SM
        m = re.fullmatch(r"(\d+)(?:/(\d+))?SM", tok)
        if m and out["visibility_sm"] is None:
            if m.group(2):
                out["visibility_sm"] = int(m.group(1)) / int(m.group(2))
            else:
                out["visibility_sm"] = int(m.group(1))
            continue

        # RVR: R12/620142
        if tok.startswith("R") and "/" in tok:
            out["rvr"].append(tok)
            continue

        # явления погоды: -SN, BR, +TSRA, FZFG
        if re.fullmatch(r"[+-]?(?:[A-Z]{2,})", tok) and any(
            tok.lstrip("+-").startswith(k) for k in WEATHER_CODE
        ):
            out["weather"].append(tok)
            continue

        # облачность: OVC003, FEW250, SCT023CB, VV001
        m = re.fullmatch(r"(FEW|SCT|BKN|OVC|VV)(\d{3})(CB|TCU)?", tok)
        if m:
            out["clouds"].append({
                "cover": m.group(1),
                "altitude_ft": int(m.group(2)) * 100,
                "type": m.group(3),
            })
            continue

        # температура/точка росы: M00/M01, 22/18
        m = re.fullmatch(r"(M?\d{2})/(M?\d{2})", tok)
        if m:
            def cv(x): return -int(x[1:]) if x.startswith("M") else int(x)
            out["temp"] = cv(m.group(1))
            out["dewpoint"] = cv(m.group(2))
            continue

        # давление: Q1020, A2992
        m = re.fullmatch(r"([QA])(\d{4})", tok)
        if m:
            out["pressure"] = {"type": m.group(1), "value": m.group(2)}
            continue

        # тренд
        if tok in ("NOSIG", "TEMPO", "BECMG"):
            out["trend"] = tok
            continue

        # RMK — всё после RMK в remarks
        if tok == "RMK":
            idx = tokens.index("RMK")
            out["remarks"] = tokens[idx + 1:]
            break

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
        intensity = INTENSITY["+"]; code = code[1:]
    elif code.startswith("-"):
        intensity = INTENSITY["-"]; code = code[1:]
    desc = WEATHER_CODE.get(code, code)
    return f"{intensity} {desc}".strip() if intensity else desc


def fmt_visibility(v_m: int) -> str:
    if v_m >= 10000:
        return "Видимость: ≥10 км"
    return f"Видимость: {v_m} м"


def fmt_clouds(clouds) -> str:
    if not clouds:
        return ""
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
    # A2992 → 29.92 inHg
    inhg = int(p["value"]) / 100
    return f"Давление: {inhg:.2f} inHg (A{p['value']})"


def fmt_rvr(rvr_list) -> str:
    if not rvr_list:
        return ""
    out = []
    for r in rvr_list:
        # R12/620142 → R12, 6201, 42
        m = re.fullmatch(r"R(\d{2}[LCR]?)/(\d{4})(\d{2})", r)
        if m:
            out.append(f"ВПП {m.group(1)}: {m.group(2)} м")
    return "RVR: " + "; ".join(out) if out else ""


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

        # сдвиг ветра: WS RWY12, WS ALL RWY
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

        # недавние явления: RE RA, RE SN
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
def decode_to_russian(metar_text: str) -> str:
    r = parse_raw_metar(metar_text)
    lines = []

    if r["station"]:
        lines.append(f"Станция: {r['station']}")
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
        lines.append(f"Тренд: {r['trend']}")
    if r["remarks"]:
        lines.append("Ремарки: " + fmt_remarks(r["remarks"]))
    if r["trend"]:
        desc = TREND_DESC.get(r["trend"], r["trend"])
        lines.append(f"Тренд: {desc}")

    return "\n".join(lines) if lines else "METAR разобран, но полей для отображения нет."