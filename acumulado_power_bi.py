# -*- coding: utf-8 -*-
"""Excel acumulado que lee el Power BI de Secretaría.

Guarda las notas de todos los boletines y marca las del más reciente en la
columna «Boletín actual» (Sí/No), para que el informe abra en el día y la hora
del boletín sin mover filtros.

- La unidad es el boletín: FECHA INFORME + HORA B. Al actualizar uno se
  reemplazan sus filas; las de los demás no se tocan. Por eso se puede correr
  varias veces sin repetir notas.
- Si ya existía un Excel acumulado, se conservan sus filas, sus encabezados
  (con sus espacios: Power BI los usa como nombre de columna), su hoja y el
  nombre de su tabla. Los datos nuevos entran por el nombre equivalente
  (IMPACTO = Tono_IA, TEMA = Subtema_IA…) y con el mismo tipo de dato.
- Solo se guardan valores: Power BI no lee los hipervínculos, y Excel admite
  65.530 por hoja, menos de los que junta el acumulado.
"""
from __future__ import annotations

import datetime
import io
import re
import zipfile
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

import openpyxl
import xlsxwriter
from unidecode import unidecode

from resumen_boletin import boletin_de

AUTOR = "boletin_automatico"  # marca de los Excel hechos por el script
COL_ACTUAL = "Boletín actual"
HOJA = "Resultado"
ORDEN = {"1pm": 13, "6pm": 18}

# Encabezados de la hoja «Base, boletín SGB» que se llaman distinto en la app.
EQUIVALENTES = {
    "id": "ID Noticia", "noticiaid": "ID Noticia", "nombre de medio": "Medio",
    "seccion": "Sección - Programa", "caracteres": "Duración - Nro. Caracteres",
    "impacto": "Tono_IA", "tono": "Tono_IA", "tema": "Subtema_IA", "subtema": "Subtema_IA",
    "enlace": "Link Nota", "resumen": "Resumen - Aclaracion",
}

Clave = Tuple[datetime.date, str]


class ErrorAcumulado(Exception):
    pass


class Enlace(NamedTuple):
    """Celda con hipervínculo: lo que se ve («Link») y la dirección."""
    texto: object
    url: str


class Base(NamedTuple):
    encabezado: List[str]
    filas: List[list]
    hoja: str
    tabla: Optional[str]
    formatos: Dict[str, str]


def _norm(s) -> str:
    return re.sub(r"[^a-z0-9]+", " ", unidecode(str(s or "")).lower()).strip()


def _fecha(v) -> Optional[datetime.date]:
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    s = str(v or "").strip()
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    partes = m.groups() if m else None
    if not partes:
        m = re.match(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", s)
        partes = m.groups()[::-1] if m else None
    try:
        return datetime.date(*map(int, partes)) if partes else None
    except ValueError:
        return None


def clave(fecha, hora) -> Optional[Clave]:
    """(día, '1pm'/'6pm'), o None si no se entiende."""
    f, b = _fecha(fecha), boletin_de(hora)
    return (f, b) if f and b else None


def _orden(k: Clave):
    return k[0], ORDEN.get(k[1], 0)


# ----------------------------------------------------------------------
# Leer el acumulado que ya existe
# ----------------------------------------------------------------------
def es_propio(ruta: Path) -> bool:
    try:
        wb = openpyxl.load_workbook(ruta, read_only=True)
        try:
            return wb.properties.creator == AUTOR
        finally:
            wb.close()
    except Exception:
        return False


def _tabla(ruta: Path) -> Optional[str]:
    """Nombre de la tabla de Excel, si el libro tiene exactamente una."""
    with zipfile.ZipFile(ruta) as z:
        tablas = [n for n in z.namelist() if re.fullmatch(r"xl/tables/[^/]+\.xml", n)]
        if len(tablas) != 1:
            return None
        m = re.search(r'displayName="([^"]+)"', z.read(tablas[0]).decode("utf-8"))
        return m.group(1) if m else None


def _indices(encabezado) -> dict:
    """Posición de las columnas clave en un encabezado, con sus dos nombres posibles."""
    norm = [_norm(h) for h in encabezado]

    def busca(*nombres):
        return next((norm.index(n) for n in nombres if n in norm), None)
    return {"id": busca("id", "id noticia", "noticiaid"), "fecha": busca("fecha informe"), "hora": busca("hora b")}


def leer_base(ruta: Path) -> Base:
    try:
        wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    except PermissionError as exc:
        raise ErrorAcumulado(f"no se puede leer {ruta.name}: ciérralo en Excel") from exc
    except Exception as exc:
        raise ErrorAcumulado(f"{ruta.name} no se pudo abrir ({exc})") from exc
    try:
        for ws in wb.worksheets:
            ws.reset_dimensions()  # algunos programas guardan mal el tamaño de la hoja
            it = ws.iter_rows()
            encabezado = ["" if c.value is None else str(c.value) for c in next(it, [])]
            while encabezado and not encabezado[-1].strip():
                encabezado.pop()
            if None in _indices(encabezado).values():
                continue
            n, filas, formatos = len(encabezado), [], {}
            for celdas in it:
                fila = [c.value for c in celdas[:n]]
                if all(v is None or v == "" for v in fila):
                    continue
                if len(filas) < 50:
                    for h, c in zip(encabezado, celdas):
                        if c.value is not None and c.number_format not in (None, "General"):
                            formatos.setdefault(h, c.number_format)
                filas.append(fila + [None] * (n - len(fila)))
            return Base(encabezado, filas, ws.title, _tabla(ruta), formatos)
    finally:
        wb.close()
    raise ErrorAcumulado(f"{ruta.name} no tiene ninguna hoja con las columnas ID, FECHA INFORME y HORA B "
                         "en la primera fila")


def claves(base: Optional[Base]) -> set:
    if base is None:
        return set()
    i = _indices(base.encabezado)
    return {clave(f[i["fecha"]], f[i["hora"]]) for f in base.filas} - {None}


# ----------------------------------------------------------------------
# Unir
# ----------------------------------------------------------------------
def _direccion(v) -> Optional[str]:
    v = v.url if isinstance(v, Enlace) else v
    return v if isinstance(v, str) and v.lower().startswith("http") else None


def _como_la_base(nota, columna, muestra):
    """Adapta el dato al tipo que ya usa la columna: Power BI falla con tipos mezclados."""
    valor = nota.get(columna)
    if columna == "Link Nota" and _direccion(muestra):
        # La columna guarda direcciones: Link Nota a veces solo trae la palabra «Link».
        return next((d for d in map(_direccion, map(nota.get, ("Link Nota", "Link Ext", "Web Ext"))) if d), None)
    if isinstance(valor, Enlace):
        return valor.url if _direccion(muestra) else valor.texto
    if isinstance(valor, (datetime.datetime, datetime.date)) and isinstance(muestra, str):
        return valor.strftime("%Y-%m-%d" if re.match(r"\d{4}-", muestra.strip()) else "%d/%m/%Y")
    return valor


def unir(base: Optional[Base], bloques: Dict[Clave, List[dict]], columnas: List[str], hasta: datetime.date):
    """Reemplaza en `base` los boletines de `bloques` y marca el más reciente.

    `bloques`: {(día, boletín): [fila {columna de la app: valor}]}; `columnas`: las de
    la app, que se usan si todavía no hay acumulado. Un boletín con fecha posterior a
    `hasta` es un error de digitación de la base y nunca se marca como el actual.
    Devuelve (Base nueva, clave del boletín actual, columnas sin dato equivalente)."""
    if base is None:
        base = Base(list(columnas), [], HOJA, None, {})
    encabezado = list(base.encabezado)
    if _norm(COL_ACTUAL) not in map(_norm, encabezado):
        encabezado.append(COL_ACTUAL)
    i = _indices(encabezado)
    i_actual = [_norm(h) for h in encabezado].index(_norm(COL_ACTUAL))
    ancho = len(encabezado)
    filas = [f + [None] * (ancho - len(f)) for f in base.filas]

    por_norma = {_norm(c): c for c in columnas}
    origen = {}
    for j, h in enumerate(encabezado):
        c = por_norma.get(_norm(h)) or EQUIVALENTES.get(_norm(h))
        if j != i_actual and c in columnas:
            origen[j] = c
    sin_dato = [h.strip() for j, h in enumerate(encabezado) if j != i_actual and j not in origen and h.strip()]

    muestra = {j: next((f[j] for f in reversed(filas) if f[j] not in (None, "")), None) for j in origen}
    for j in origen:
        if muestra[j] is None and _norm(encabezado[j]) == "enlace":
            muestra[j] = "http"  # la app escribe ENLACE con la dirección completa
    # HORA B se repite tal como ya está escrita («1:00 p.m.», una hora de Excel…).
    escrita = {}
    for f in filas:
        b = boletin_de(f[i["hora"]])
        if b:
            escrita[b] = f[i["hora"]]

    filas = [f for f in filas if clave(f[i["fecha"]], f[i["hora"]]) not in bloques]
    for k in sorted(bloques, key=_orden):
        for nota in bloques[k]:
            fila = [None] * ancho
            for j, c in origen.items():
                fila[j] = _como_la_base(nota, c, muestra[j])
            fila[i["hora"]] = escrita.get(k[1], fila[i["hora"]])
            filas.append(fila)

    ks = [clave(f[i["fecha"]], f[i["hora"]]) for f in filas]
    actual = max((k for k in ks if k and k[0] <= hasta), key=_orden, default=None)
    for f, k in zip(filas, ks):
        f[i_actual] = "Sí" if k is not None and k == actual else "No"
    return Base(encabezado, filas, base.hoja, base.tabla, base.formatos), actual, sin_dato


# ----------------------------------------------------------------------
# Escribir
# ----------------------------------------------------------------------
def a_xlsx(base: Base) -> bytes:
    out = io.BytesIO()
    # Las tablas de Excel no se pueden escribir en modo de memoria constante.
    wb = xlsxwriter.Workbook(out, {"constant_memory": base.tabla is None})
    wb.set_properties({"author": AUTOR})
    ws = wb.add_worksheet(base.hoja)
    negrita = wb.add_format({"bold": True})
    cache = {}

    def fmt(patron):
        if patron not in cache:
            cache[patron] = wb.add_format({"num_format": patron})
        return cache[patron]

    formatos = [base.formatos.get(h) for h in base.encabezado]
    for j, h in enumerate(base.encabezado):
        ws.set_column(j, j, 50 if _norm(h) in ("titulo", "resumen aclaracion", "texto") else 18)
        ws.write_string(0, j, h, negrita)
    for r, fila in enumerate(base.filas, start=1):
        for j, v in enumerate(fila):
            f = formatos[j]
            if v is None or v == "":
                continue
            if isinstance(v, bool):
                ws.write_boolean(r, j, v)
            elif isinstance(v, (int, float)):
                ws.write_number(r, j, v, fmt(f) if f else None)
            elif isinstance(v, (datetime.datetime, datetime.date)):
                ws.write_datetime(r, j, v, fmt(f or "dd/mm/yyyy"))
            elif isinstance(v, (datetime.time, datetime.timedelta)):
                ws.write_datetime(r, j, v, fmt(f or "h:mm AM/PM"))
            else:
                ws.write_string(r, j, str(v))
    if base.tabla and base.filas:
        ws.add_table(0, 0, len(base.filas), len(base.encabezado) - 1,
                     {"name": base.tabla, "columns": [{"header": h} for h in base.encabezado]})
    else:
        ws.freeze_panes(1, 0)
    wb.close()
    return out.getvalue()
