# -*- coding: utf-8 -*-
"""Txt de resumen del boletín (Secretaría General).

Se calcula sobre el consolidado del boletín MÁS las notas nuevas del
dossier que se acaba de clasificar, sin contar duplicadas:

    En el reciente periodo, la visibilidad de la Secretaría General de la
    Alcaldía de Bogotá en medios tradicionales registró un tono <tono> del
    <57,2 %>, principalmente por las noticias sobre <subtema principal, con
    a lo sumo un dato breve de la columna texto>.

    En términos generales, la agenda mediática se centró en noticias sobre
    <hecho 2> y <hecho 3>.

- Una nota que ya está en el consolidado (mismo ID Noticia) cuenta una vez,
  con la clasificación del consolidado.
- Solo cuentan las notas del boletín de las nuevas (HORA B más frecuente):
  el txt de las 6 p.m. no incluye las de la 1 p.m.
- Subtema principal: el de más notas DEL TONO que se reporta (si el tono es
  positivo, no se explica con un caso de solo notas neutras); si hay empate,
  el de mayor CPE. Los dos hechos siguientes: los de más notas de todo el
  boletín, sin importar el tono.
- Las cifras (porcentaje, conteos) salen siempre del cálculo; el modelo, si
  hay, solo redacta las frases de los hechos, y si una frase trae una cifra
  que no está en el texto de las notas, se descarta y se usa el subtema.
"""
import io
import re
from collections import Counter, OrderedDict
from datetime import date, datetime
from typing import Callable, List, Optional, Tuple

import openpyxl

MARCA = "la Secretaría General de la Alcaldía de Bogotá"
PREFIJO_ARCHIVO = "Resumen_Secretaria_General"
NO_CUENTA = {"", "-", "duplicada", "duplicado", "no aplica", "none", "nan"}

# Primeras palabras que no se pasan a minúscula al usar el subtema en la frase.
_PROPIOS = {"alcaldía", "alcaldia", "galán", "galan", "bogotá", "bogota", "transmilenio",
            "concejo", "concejal", "concejala", "idrd", "idu", "idartes", "ipes", "fuga",
            "renobo", "eaab", "uaesp", "idiger", "sena", "metro", "petro", "peñalosa",
            "secretaría", "secretaria", "distrito", "alemania", "festival", "navidad",
            "salsa", "dimayor", "enel", "fiscalía", "fiscalia", "policía", "policia"}


def _limpio(v) -> str:
    s = "" if v is None else str(v).strip()
    return "" if s.lower() in ("none", "nan") else s


def _numero(v) -> float:
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except (TypeError, ValueError):
        return 0.0


def boletin_de(hora) -> str:
    """'1pm' / '6pm' a partir de HORA B («1:00 p.m.», «6:00 p. m.», «18:00»…); '' si no se entiende."""
    h = re.sub(r"[\s.]", "", _limpio(hora).lower())
    m = re.match(r"(\d{1,2})(?::(\d{2}))?(am|pm)?", h)
    if not m:
        return ""
    n = int(m.group(1))
    if m.group(3) == "pm" and n < 12:
        n += 12
    if m.group(3) is None and n < 8:  # «1:00» o «6:00» sin am/pm: es de la tarde
        n += 12
    return {13: "1pm", 18: "6pm"}.get(n, f"{n % 12 or 12}{'pm' if n >= 12 else 'am'}")


def _filas(xlsx_bytes: Optional[bytes]) -> List[dict]:
    if not xlsx_bytes:
        return []
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=True, read_only=True)
    try:
        ws = wb.worksheets[0]
        it = ws.iter_rows(values_only=True)
        enc = [_limpio(x) for x in next(it, [])]
        idx = {n: i for i, n in enumerate(enc)}

        def g(r, n):
            i = idx.get(n)
            return r[i] if i is not None and i < len(r) else None

        filas = []
        for r in it:
            idn = _limpio(g(r, "ID Noticia"))
            if not idn:
                continue
            filas.append({
                "id": idn, "tono": _limpio(g(r, "Tono_IA")), "subtema": _limpio(g(r, "Subtema_IA")),
                "dup": _limpio(g(r, "ID duplicada")), "cpe": _numero(g(r, "CPE")),
                "texto": _limpio(g(r, "texto")) or _limpio(g(r, "Resumen - Aclaracion")),
                "hora": _limpio(g(r, "HORA B")), "fecha": g(r, "FECHA INFORME"),
            })
        return filas
    finally:
        wb.close()


def notas_del_boletin(xlsx_bytes: bytes, consolidado_bytes: Optional[bytes] = None) -> Tuple[List[dict], str]:
    """Notas que cuentan para el txt (consolidado + nuevas, sin duplicadas) y el boletín."""
    nuevas, cons = _filas(xlsx_bytes), _filas(consolidado_bytes)
    horas = Counter(boletin_de(f["hora"]) for f in nuevas if boletin_de(f["hora"]))
    boletin = horas.most_common(1)[0][0] if horas else ""
    por_id = OrderedDict()
    for f in cons + nuevas:  # el consolidado primero: su versión ya revisada gana
        if f["id"] in por_id:
            continue
        if boletin and f["hora"] and boletin_de(f["hora"]) != boletin:
            continue
        por_id[f["id"]] = f
    validas = [f for f in por_id.values()
               if not f["dup"] and f["tono"].lower() not in NO_CUENTA
               and f["subtema"].lower() not in NO_CUENTA]
    return validas, boletin


def estadisticas(notas: List[dict]) -> dict:
    tonos = Counter(f["tono"].capitalize() for f in notas)
    total = sum(tonos.values())
    if not total:
        return {"total": 0}
    tono, n_tono = max(tonos.items(), key=lambda kv: (kv[1], kv[0] == "Positivo"))
    subtemas = OrderedDict()
    for f in notas:
        s = subtemas.setdefault(f["subtema"], {"n": 0, "cpe": 0.0, "textos": [], "tonos": Counter()})
        s["n"] += 1
        s["tonos"][f["tono"].capitalize()] += 1
        s["cpe"] += f["cpe"]
        if f["texto"] and len(s["textos"]) < 3:
            s["textos"].append(f["texto"][:600])
    orden = sorted(subtemas.items(), key=lambda kv: (-kv[1]["n"], -kv[1]["cpe"]))
    principal = max(orden, key=lambda kv: (kv[1]["tonos"][tono], kv[1]["cpe"]))
    orden = [principal] + [kv for kv in orden if kv is not principal]
    return {"total": total, "tonos": dict(tonos), "tono": tono,
            "pct": round(100.0 * n_tono / total, 1), "ranking": orden}


def porcentaje(p: float) -> str:
    """57.2 -> '57,2 %' (coma decimal y espacio antes de %)."""
    return f"{p:.1f}".replace(".", ",") + " %"


def frase_de_subtema(subtema: str) -> str:
    s = subtema.strip().rstrip(".")
    if not s:
        return s
    primera = s.split()[0]
    if primera.lower() in _PROPIOS or primera.isupper() or any(c.isdigit() for c in primera):
        return s
    return s[0].lower() + s[1:]


HERRAMIENTA_RESUMEN = {
    "name": "registrar_frases_resumen",
    "description": "Frases de los hechos para el txt de resumen del boletín.",
    "input_schema": {
        "type": "object",
        "properties": {
            "principal": {"type": "string"},
            "hecho_2": {"type": "string"},
            "hecho_3": {"type": "string"},
        },
        "required": ["principal", "hecho_2", "hecho_3"],
    },
}

SYSTEM_RESUMEN = (
    "Redactas en español de Colombia las frases de un resumen de monitoreo de medios para "
    "la Secretaría General de la Alcaldía de Bogotá. Cada frase completa la expresión "
    "«las noticias sobre …», así que empieza en minúscula con un artículo («la entrega…», "
    "«el festival…»), salvo nombres propios. Reglas:\n"
    "- principal: describe el hecho del subtema principal y, como mucho, agrega UN dato breve "
    "tomado literalmente de los textos que se te dan (por ejemplo «, con la recuperación de La "
    "Facultad, La Milla y La Flauta»). Máximo 30 palabras. Sin punto final.\n"
    "- hecho_2 y hecho_3: una frase nominal corta (máximo 15 palabras) por hecho, sin datos ni "
    "cifras (salvo las que son parte del nombre, como un año), "
    "sin «junto con» ni «así como», sin punto final.\n"
    "- Nunca inventes datos: todo dato y toda cifra debe estar en los textos.")


def _cifras(s: str) -> set:
    return set(re.findall(r"\d[\d.,]*", s or ""))


def _frases_con_modelo(llamar: Callable, top: list) -> Optional[dict]:
    partes = []
    for i, (sub, info) in enumerate(top, 1):
        partes.append(f"## Hecho {i}: {sub} ({info['n']} notas)\n" + "\n---\n".join(info["textos"]))
    salida = llamar(SYSTEM_RESUMEN, "\n\n".join(partes), HERRAMIENTA_RESUMEN) or {}
    fuente = " ".join(sub + " " + " ".join(info["textos"]) for sub, info in top)
    claves = ("principal", "hecho_2", "hecho_3")[:len(top)]
    frases = {}
    for k in claves:
        f = re.sub(r"\s+", " ", str(salida.get(k) or "")).strip().rstrip(".")
        if not f or not _cifras(f) <= _cifras(fuente):
            return None  # vacía o con una cifra que no está en las notas: no se usa
        frases[k] = f[0].lower() + f[1:] if f.split()[0].lower() in ("la", "el", "las", "los", "un", "una") else f
    return frases


def nombre_archivo(notas: List[dict], boletin: str) -> str:
    fecha = next((f["fecha"] for f in notas if f.get("fecha")), None)
    if isinstance(fecha, (datetime, date)):
        aaaammdd = fecha.strftime("%Y%m%d")
    else:
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", _limpio(fecha))
        m2 = re.match(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", _limpio(fecha))
        aaaammdd = ("".join(m.groups()) if m else
                    f"{m2.group(3)}{int(m2.group(2)):02d}{int(m2.group(1)):02d}" if m2 else
                    datetime.now().strftime("%Y%m%d"))
    return f"{PREFIJO_ARCHIVO}_{aaaammdd}" + (f"_{boletin}" if boletin else "") + ".txt"


def generar_resumen(xlsx_bytes: bytes, consolidado_bytes: Optional[bytes] = None,
                    llamar: Optional[Callable] = None) -> dict:
    """Devuelve {texto, nombre, boletin, total, tonos, redaccion} o lanza ValueError si no hay notas."""
    notas, boletin = notas_del_boletin(xlsx_bytes, consolidado_bytes)
    est = estadisticas(notas)
    if not est["total"]:
        raise ValueError("No hay notas clasificadas (sin contar duplicadas) para el resumen.")
    top = est["ranking"][:3]
    frases, redaccion = None, "subtemas"
    if llamar is not None:
        try:
            frases = _frases_con_modelo(llamar, top)
            redaccion = "modelo" if frases else "subtemas"
        except Exception:  # sin red, sin saldo, respuesta rara: el txt sale con los subtemas
            frases = None
    if not frases:
        frases = dict(zip(("principal", "hecho_2", "hecho_3"), (frase_de_subtema(s) for s, _ in top)))
    p1 = (f"En el reciente periodo, la visibilidad de {MARCA} en medios tradicionales registró "
          f"un tono {est['tono'].lower()} del {porcentaje(est['pct'])}, principalmente por las "
          f"noticias sobre {frases['principal']}.")
    hechos = [frases[k] for k in ("hecho_2", "hecho_3") if frases.get(k)]
    if hechos:
        p2 = ("En términos generales, la agenda mediática se centró en noticias sobre "
              + " y ".join(hechos) + ".")
        texto = p1 + "\n\n" + p2 + "\n"
    else:
        texto = p1 + "\n"
    return {"texto": texto, "nombre": nombre_archivo(notas, boletin), "boletin": boletin,
            "total": est["total"], "tonos": est["tonos"], "redaccion": redaccion}
