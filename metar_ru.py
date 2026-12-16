"""Русское описание METAR/SPECI/TAF.
Справочник: SKYNAV (METAR.pdf) + схема состояния ВПП (R12/620142).
"""

import html as html_lib
import re
from datetime import datetime, timezone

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

MONTHS_RU = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]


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
        "trend_details": [],
        "remarks": [],
        "qbb_m": None,
    }

    if tokens:
        out["station"] = tokens[0]

    i = 0
    while i < len(tokens):
        tok = tokens[i]

        if re.fullmatch(r"\d{6}Z", tok):
            out["time"] = tok
            i += 1
            continue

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

        if re.fullmatch(r"\d{4}", tok) and out["visibility_m"] is None:
            out["visibility_m"] = 10000 if tok == "9999" else int(tok)
            i += 1
            continue

        m = re.fullmatch(r"(\d+)(?:/(\d+))?SM", tok)
        if m and out["visibility_sm"] is None:
            if m.group(2):
                out["visibility_sm"] = int(m.group(1)) / int(m.group(2))
            else:
                out["visibility_sm"] = int(m.group(1))
            i += 1
            continue

        if tok.startswith("R") and "/" in tok:
            after = tok.split("/", 1)[1]
            if len(after) == 6 and after.isdigit():
                out["runway_state"].append(tok)
            else:
                out["rvr"].append(tok)
            i += 1
            continue

        if re.fullmatch(r"[+-]?[A-Z]{2,}", tok):
            base = tok.lstrip("+-")
            if base in COMPOUND_WEATHER or any(base.startswith(k) for k in WEATHER_CODE):
                out["weather"].append(tok)
                i += 1
                continue

        if tok == "VV///":
            out["clouds"].append({"cover": "VV", "altitude_ft": None, "type": None})
            i += 1
            continue

        if tok == "...///":
            out["clouds"].append({"cover": "...", "altitude_ft": None, "type": None})
            i += 1
            continue

        m = re.fullmatch(r"(FEW|SCT|BKN|OVC|VV)(\d{3})(CB|TCU)?", tok)
        if m:
            out["clouds"].append({
                "cover": m.group(1),
                "altitude_ft": int(m.group(2)) * 100,
                "type": m.group(3),
            })
            i += 1
            continue

        m = re.fullmatch(r"(M?\d{2})/(M?\d{2})", tok)
        if m:
            def cv(x):
                return -int(x[1:]) if x.startswith("M") else int(x)

            out["temp"] = cv(m.group(1))
            out["dewpoint"] = cv(m.group(2))
            i += 1
            continue

        m = re.fullmatch(r"([QA])(\d{4})", tok)
        if m:
            out["pressure"] = {"type": m.group(1), "value": m.group(2)}
            i += 1
            continue

        if tok in TREND_DESC:
            out["trend"] = tok
            rest = []
            j = i + 1
            while j < len(tokens) and tokens[j] != "RMK":
                rest.append(tokens[j])
                j += 1
            out["trend_details"] = rest
            i = j
            continue

        if tok == "RMK":
            out["remarks"] = tokens[i + 1:]
            break

        i += 1

    for tok in out["remarks"]:
        m = re.fullmatch(r"QBB(\d{3})", tok)
        if m:
            out["qbb_m"] = int(m.group(1))
            break

    return out


# ------------------------------------------------------------
# Дата и время
# ------------------------------------------------------------
def _fmt_dt(day: int, hh: int, mm: int, now: datetime) -> str:
    year, month = now.year, now.month
    if day > now.day + 2:
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    try:
        datetime(year, month, day, hh, mm, tzinfo=timezone.utc)
    except ValueError:
        return f"{day:02d}.{month:02d} {hh:02d}:{mm:02d} UTC"
    return f"{day} {MONTHS_RU[month - 1]} {hh:02d}:{mm:02d} UTC"


def fmt_obs_time(time_str: str | None) -> str:
    if not time_str:
        return ""
    m = re.fullmatch(r"(\d{2})(\d{2})(\d{2})Z", time_str)
    if not m:
        return time_str
    day, hh, mm = map(int, m.groups())
    now = datetime.now(timezone.utc)
    return _fmt_dt(day, hh, mm, now)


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


def fmt_clouds(clouds, qbb_m: int | None = None) -> str:
    parts = []
    for c in clouds:
        if c["altitude_ft"] is None:
            if c["cover"] == "VV":
                parts.append("вертикальная видимость не определена")
            elif c["cover"] == "...":
                parts.append("нижняя граница ниже уровня аэродрома")
            else:
                parts.append(c["cover"])
            continue

        cover = CLOUD_COVER.get(c["cover"], c["cover"])
        alt_ft = c["altitude_ft"]
        alt_m = alt_ft * 0.3048

        if qbb_m is not None and c["cover"] in ("BKN", "OVC", "VV"):
            text = f"{cover}, высота {qbb_m} м (QBB)"
        else:
            text = f"{cover}, высота {alt_ft} футов ({alt_m:.0f} м)"

        ctype = CLOUD_TYPE.get(c["type"], "") if c["type"] else ""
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


def fmt_trend(trend: str, details: list[str]) -> str:
    if not trend:
        return ""
    desc = TREND_DESC.get(trend, trend)
    if not details:
        return f"Тренд: {desc}"

    time_part = ""
    rest = []
    i = 0
    while i < len(details):
        d = details[i]
        if d in ("FM", "TL", "AT") and i + 1 < len(details):
            time_part = f"{d} {details[i + 1]}"
            i += 2
            continue
        rest.append(d)
        i += 1

    sub = parse_raw_metar(" ".join(rest)) if rest else None
    sub_parts = []
    if sub:
        if sub["wind"]:
            sub_parts.append(fmt_wind(sub["wind"]))
        if sub["visibility_m"] is not None:
            sub_parts.append(fmt_visibility(sub["visibility_m"]))
        elif sub["visibility_sm"] is not None:
            sub_parts.append(f"Видимость: {sub['visibility_sm']} миль")
        if sub["weather"]:
            sub_parts.append("Явления: " + ", ".join(fmt_weather(w) for w in sub["weather"]))
        if sub["clouds"]:
            sub_parts.append(fmt_clouds(sub["clouds"], sub["qbb_m"]))

    line = f"Тренд: {desc}"
    if time_part:
        line += f" ({time_part})"
    if sub_parts:
        line += " — " + "; ".join(sub_parts)
    return line


# ------------------------------------------------------------
# Обратить внимание
# ------------------------------------------------------------
def check_hazards(r: dict) -> list[str]:
    warnings = []

    if r["temp"] is not None and r["dewpoint"] is not None:
        spread = r["temp"] - r["dewpoint"]
        if spread < 3:
            warnings.append("⚠️ Риск обледенения")

    for w in r["weather"]:
        base = w.lstrip("+-")
        if base.startswith("TS") or base.startswith("VCTS"):
            warnings.append(f"⛈️ Гроза: {w}")

    if r["wind"]:
        w = r["wind"]
        speed = w["speed"]
        gust = w["gust"]
        if w["unit"] == "KT":
            speed_ms = speed * 0.514444
            gust_ms = gust * 0.514444 if gust else None
        elif w["unit"] == "KMH":
            speed_ms = speed / 3.6
            gust_ms = gust / 3.6 if gust else None
        else:
            speed_ms = speed
            gust_ms = gust
        if gust_ms and gust_ms >= 15:
            warnings.append(
                f"💨 Сильные порывы ветра: до {gust} {WIND_UNIT.get(w['unit'], w['unit'])}"
            )
        elif speed_ms >= 12:
            warnings.append(
                f"💨 Сильный ветер: {speed} {WIND_UNIT.get(w['unit'], w['unit'])}"
            )

    if r["visibility_m"] is not None and r["visibility_m"] < 1000:
        warnings.append(f"👁️ Низкая видимость: {r['visibility_m']} м (< 1000 м)")
    elif r["visibility_sm"] is not None and r["visibility_sm"] < 0.5:
        warnings.append(f"👁️ Низкая видимость: {r['visibility_sm']} миль")

    for w in r["weather"]:
        if w.startswith("+"):
            warnings.append(f"🌧️ Сильные осадки: {fmt_weather(w)}")

    for rm in r["remarks"]:
        if rm == "WS":
            warnings.append("✈️ В ремарках указан сдвиг ветра (WS)")

    for rm in r["remarks"]:
        if rm == "MT" and "OBSC" in r["remarks"]:
            warnings.append("🏔️ Горы закрыты (MT OBSC)")
        if rm == "OBST" and "OBSC" in r["remarks"]:
            warnings.append("🚧 Препятствия закрыты (OBST OBSC)")

    return warnings


# ------------------------------------------------------------
# Текстовый вывод METAR (для тестов / inline)
# ------------------------------------------------------------
def decode_to_russian(metar_text: str, station_name: str | None = None) -> str:
    r = parse_raw_metar(metar_text)
    lines = []

    if r["station"]:
        title = f"Станция: {r['station']}"
        if station_name:
            title += f" — {station_name}"
        lines.append(title)

    if r["time"]:
        lines.append(f"Время: {fmt_obs_time(r['time'])}")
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
        lines.append(fmt_clouds(r["clouds"], r["qbb_m"]))
    if r["temp"] is not None:
        t = f"Температура: {r['temp']}°C"
        if r["dewpoint"] is not None:
            t += f", точка росы: {r['dewpoint']}°C"
        lines.append(t)
    if r["pressure"]:
        lines.append(fmt_pressure(r["pressure"]))
    if r["trend"]:
        lines.append(fmt_trend(r["trend"], r["trend_details"]))
    if r["remarks"]:
        lines.append("Ремарки: " + fmt_remarks(r["remarks"]))

    warnings = check_hazards(r)
    if warnings:
        lines.append("")
        lines.append("Обратить внимание:")
        lines.extend(warnings)

    return "\n".join(lines) if lines else "METAR разобран, но полей для отображения нет."


# ------------------------------------------------------------
# HTML-вывод METAR (для Telegram)
# ------------------------------------------------------------
def decode_to_html(metar_text: str, station_name: str | None = None) -> str:
    r = parse_raw_metar(metar_text)
    esc = html_lib.escape

    lines = []

    if r["station"]:
        title = f"🛫 <b>{esc(r['station'])}</b>"
        if station_name:
            title += f" — {esc(station_name)}"
        lines.append(title)

    if r["time"]:
        lines.append(f"🕐 Время: {esc(fmt_obs_time(r['time']))}")

    body = []
    if r["wind"]:
        body.append(f"💨 {esc(fmt_wind(r['wind']))}")
    if r["visibility_m"] is not None:
        body.append(f"👁️ {esc(fmt_visibility(r['visibility_m']))}")
    elif r["visibility_sm"] is not None:
        body.append(f"👁️ Видимость: {r['visibility_sm']} миль")
    if r["rvr"]:
        v = fmt_rvr(r["rvr"])
        if v:
            body.append(f"🛬 {esc(v)}")
    if r["runway_state"]:
        for rs in r["runway_state"]:
            body.append(f"🛣️ {esc(fmt_runway_state(rs))}")
    if r["weather"]:
        body.append(
            "🌦️ Явления: " + ", ".join(esc(fmt_weather(w)) for w in r["weather"])
        )
    if r["clouds"]:
        body.append(f"☁️ {esc(fmt_clouds(r['clouds'], r['qbb_m']))}")
    if r["temp"] is not None:
        t = f"🌡️ Температура: {r['temp']}°C"
        if r["dewpoint"] is not None:
            t += f", точка росы: {r['dewpoint']}°C"
        body.append(esc(t))
    if r["pressure"]:
        body.append(f"🧭 {esc(fmt_pressure(r['pressure']))}")
    if r["trend"]:
        body.append(f"📈 {esc(fmt_trend(r['trend'], r['trend_details']))}")
    if r["remarks"]:
        body.append(f"📝 Ремарки: {esc(fmt_remarks(r['remarks']))}")

    if body:
        lines.append("")
        lines.extend(body)

    warnings = check_hazards(r)
    if warnings:
        lines.append("")
        lines.append("🚨 <b>Обратить внимание:</b>")
        lines.extend(esc(w) for w in warnings)

    return "\n".join(lines) if lines else "METAR разобран, но полей для отображения нет."


# ------------------------------------------------------------
# TAF: парсер, форматтер, запрос
# ------------------------------------------------------------
def _parse_ddhhmm(tok: str, base_day: int) -> tuple[int, int, int] | None:
    if re.fullmatch(r"\d{6}", tok):
        return int(tok[0:2]), int(tok[2:4]), int(tok[4:6])
    if re.fullmatch(r"\d{4}", tok):
        return base_day, int(tok[0:2]), int(tok[2:4])
    return None


def _fmt_taf_bound(tok: str, now: datetime) -> str:
    # tok: DDhh (1606) или DDhhmm (170300)
    if len(tok) == 6:
        day, hh, mm = int(tok[0:2]), int(tok[2:4]), int(tok[4:6])
    else:
        day, hh, mm = int(tok[0:2]), int(tok[2:4]), 0
    return _fmt_dt(day, hh, mm, now)


def parse_taf(text: str) -> dict:
    s = text.strip().upper()
    s = re.sub(r"^TAF\s+(AMD\s+|COR\s+)?", "", s)
    tokens = s.split()

    out = {
        "station": None,
        "issue_time": None,
        "period": None,
        "base": [],
        "groups": [],
    }
    if not tokens:
        return out

    out["station"] = tokens[0]
    idx = 1

    if idx < len(tokens) and re.fullmatch(r"\d{6}Z", tokens[idx]):
        out["issue_time"] = tokens[idx]
        idx += 1

    if idx < len(tokens) and re.fullmatch(r"\d{4}/\d{4}", tokens[idx]):
        out["period"] = tokens[idx]
        idx += 1

    cur_kind = None
    cur_prob = None
    cur_period = None
    cur_details = []

    def flush():
        nonlocal cur_kind, cur_prob, cur_period, cur_details
        if cur_kind is not None:
            out["groups"].append({
                "kind": cur_kind,
                "prob": cur_prob,
                "period": cur_period,
                "details": cur_details,
            })
        cur_kind = None
        cur_prob = None
        cur_period = None
        cur_details = []

    i = idx
    while i < len(tokens):
        tok = tokens[i]

        if tok in ("TEMPO", "BECMG"):
            flush()
            cur_kind = tok
            if i + 1 < len(tokens) and re.fullmatch(r"\d{4}/\d{4}", tokens[i + 1]):
                cur_period = tokens[i + 1]
                i += 2
            else:
                i += 1
            continue

        if tok in ("PROB30", "PROB40"):
            flush()
            cur_kind = "PROB"
            cur_prob = tok
            if i + 1 < len(tokens) and re.fullmatch(r"\d{4}/\d{4}", tokens[i + 1]):
                cur_period = tokens[i + 1]
                i += 2
            else:
                i += 1
            continue

        if tok.startswith("PROB") and i + 1 < len(tokens) and tokens[i + 1] in ("TEMPO", "BECMG"):
            flush()
            cur_prob = tok
            cur_kind = tokens[i + 1]
            i += 2
            if i < len(tokens) and re.fullmatch(r"\d{4}/\d{4}", tokens[i]):
                cur_period = tokens[i]
                i += 1
            continue

        if re.fullmatch(r"FM\d{6}", tok):
            flush()
            cur_kind = "FM"
            cur_period = tok[2:]
            i += 1
            continue

        if cur_kind is None:
            out["base"].append(tok)
        else:
            cur_details.append(tok)
        i += 1

    flush()
    return out


def _fmt_taf_block(details: list[str], title: str) -> list[str]:
    lines = [title]
    if not details:
        return lines
    sub = parse_raw_metar(" ".join(details))
    if sub["wind"]:
        lines.append(f"  💨 {fmt_wind(sub['wind'])}")
    if sub["visibility_m"] is not None:
        lines.append(f"  👁️ {fmt_visibility(sub['visibility_m'])}")
    elif sub["visibility_sm"] is not None:
        lines.append(f"  👁️ Видимость: {sub['visibility_sm']} миль")
    if sub["weather"]:
        lines.append("  🌦️ Явления: " + ", ".join(fmt_weather(w) for w in sub["weather"]))
    if sub["clouds"]:
        lines.append(f"  ☁️ {fmt_clouds(sub['clouds'], sub['qbb_m'])}")
    for w in check_hazards(sub):
        lines.append(f"  {w}")
    return lines


def format_taf_html(taf_text: str, station_name: str | None = None) -> str:
    esc = html_lib.escape
    t = parse_taf(taf_text)
    now = datetime.now(timezone.utc)
    lines = []

    if t["station"]:
        title = f"🛫 <b>{esc(t['station'])}</b>"
        if station_name:
            title += f" — {esc(station_name)}"
        lines.append(title)

    if t["issue_time"]:
        lines.append(f"🕐 Выдан: {esc(fmt_obs_time(t['issue_time']))}")

    if t["period"]:
        a, b = t["period"].split("/")
        lines.append(
            f"📅 Период: {esc(_fmt_taf_bound(a, now))} – {esc(_fmt_taf_bound(b, now))}"
        )

    lines.append("")
    lines.append("<b>Основной прогноз:</b>")
    for ln in _fmt_taf_block(t["base"], "  (базовый)"):
        lines.append(esc(ln) if not ln.startswith("<b>") else ln)

    for g in t["groups"]:
        lines.append("")
        header_parts = []
        if g["prob"]:
            header_parts.append(g["prob"])
        if g["kind"] == "FM":
            header_parts.append(f"FM {_fmt_taf_bound(g['period'], now)}")
        else:
            if g["period"]:
                a, b = g["period"].split("/")
                header_parts.append(
                    f"{g['kind']} {_fmt_taf_bound(a, now)} – {_fmt_taf_bound(b, now)}"
                )
            else:
                header_parts.append(g["kind"])
        header = " ".join(header_parts)
        for ln in _fmt_taf_block(g["details"], f"<b>{esc(header)}</b>"):
            if ln.startswith("<b>") and ln.endswith("</b>"):
                lines.append(ln)
            else:
                lines.append(esc(ln))

    return "\n".join(lines) if lines else "TAF разобран, но полей для отображения нет."


# ------------------------------------------------------------
# Запрос METAR / TAF из Aviation Weather Center
# ------------------------------------------------------------
async def fetch_metar(icao: str) -> tuple[str | None, str | None, str | None]:
    url = "https://aviationweather.gov/api/data/metar"
    params = {"ids": icao, "format": "json"}
    headers = {"User-Agent": "metar-bot/1.0 (personal project)"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code == 204:
                return None, None, "Нет данных METAR для этого аэродрома."
            if resp.status_code == 404:
                return None, None, "Аэродром не найден."
            if resp.status_code == 429:
                return None, None, "Слишком много запросов. Попробуйте позже."
            resp.raise_for_status()
            data = resp.json()
            if not data:
                return None, None, "Нет данных METAR для этого аэродрома."
            item = data[0]
            return item.get("rawOb"), item.get("name"), None
    except httpx.TimeoutException:
        return None, None, "Превышено время ожидания ответа сервиса."
    except httpx.HTTPError:
        return None, None, "Сервис погоды временно недоступен."
    except Exception:
        return None, None, "Не удалось получить METAR."


async def fetch_taf(icao: str) -> tuple[str | None, str | None, str | None]:
    url = "https://aviationweather.gov/api/data/taf"
    params = {"ids": icao, "format": "json"}
    headers = {"User-Agent": "metar-bot/1.0 (personal project)"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code == 204:
                return None, None, "Нет данных TAF для этого аэродрома."
            if resp.status_code == 404:
                return None, None, "Аэродром не найден."
            if resp.status_code == 429:
                return None, None, "Слишком много запросов. Попробуйте позже."
            resp.raise_for_status()
            data = resp.json()
            if not data:
                return None, None, "Нет данных TAF для этого аэродрома."
            item = data[0]
            raw = item.get("rawTAF") or item.get("rawOb")
            return raw, item.get("name"), None
    except httpx.TimeoutException:
        return None, None, "Превышено время ожидания ответа сервиса."
    except httpx.HTTPError:
        return None, None, "Сервис погоды временно недоступен."
    except Exception:
        return None, None, "Не удалось получить TAF."