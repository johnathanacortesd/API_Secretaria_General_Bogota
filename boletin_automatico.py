# -*- coding: utf-8 -*-
"""Boletín de Secretaría General sin abrir la app.

Dos pasos, con la revisión en el medio:

  procesar   último xlsx del programa -> limpieza (la misma de la app)
                                      -> clasificación con IA (si hay clave de API)
                                      -> consolidado del boletín, txt y casos por revisar
  actualizar consolidado revisado     -> filas para el final de la base del Power BI,
                                         sin Duplicadas ni No aplica
                                      -> mensaje para el correo y WhatsApp

Uso:
    python boletin_automatico.py 1pm                 procesa la última descarga
    python boletin_automatico.py 6pm --sin-ia        solo limpia; clasifica la skill
    python boletin_automatico.py 1pm --actualizar    base del Power BI y mensaje
    python boletin_automatico.py --comparar revisado.xlsx
                                                     mide la IA contra un día ya revisado

Las carpetas y los nombres son los de la skill «revision-dossier-alcaldia-bogota»,
para poder pasar de una a otra. Nunca se reordena ni se corrige una fila que ya
esté en el consolidado: solo se agregan filas al final.
La configuración está explicada en AUTOMATIZACION.md.
"""
from __future__ import annotations

import argparse
import configparser
import copy
import datetime
import glob
import io
import json
import logging
import os
import re
import sys
import tempfile
from collections import OrderedDict
from pathlib import Path
from typing import Callable, List, Optional

import openpyxl
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink

import base_power_bi as base_bi
import resumen_boletin as resumen
from clasificador_ia import NO_APLICA, clasificar_xlsx, llamar_anthropic

RAIZ = Path(__file__).resolve().parent
CLIENTE_IA = "secretaria"
PERFIL = "secretaria_general_de_la_alcaldia_de_bogota"
BOLETINES = ("1pm", "6pm")
RESPALDOS = 20  # copias de la base que se conservan
CLASIFICACION = ("Tono_IA", "Subtema_IA", "TIPO", "GÉNERO")


class ErrorBoletin(Exception):
    """Problema que el usuario puede resolver; se muestra sin traza."""


# ----------------------------------------------------------------------
# Configuración
# ----------------------------------------------------------------------
def leer_config(ruta: Path) -> dict:
    if not ruta.exists():
        raise ErrorBoletin(
            f"Falta el archivo de configuración {ruta}. Copia boletin_config.ejemplo.ini, "
            "ponle el nombre boletin_config.ini y escribe la ruta de tu carpeta.")
    ini = configparser.ConfigParser(interpolation=None)
    try:
        ini.read_string(ruta.read_text(encoding="utf-8-sig"))
    except (configparser.Error, UnicodeDecodeError) as exc:
        raise ErrorBoletin(f"No se pudo leer {ruta.name}: {exc}") from exc
    d = dict(ini["boletin"]) if ini.has_section("boletin") else {}

    def carpeta(clave, defecto=None):
        v = (d.get(clave) or "").strip().strip('"')
        return Path(v).expanduser() if v else defecto

    base = carpeta("carpeta")
    if base is None:
        raise ErrorBoletin(f"En {ruta.name} falta «carpeta»: la ruta de «secretaria bogota».")
    if not base.is_dir():
        raise ErrorBoletin(f"No existe la carpeta {base} (clave «carpeta» de {ruta.name}).")
    return {
        "carpeta": base,
        "entrada": carpeta("entrada", base / "entrada"),
        "base_power_bi": carpeta("base_power_bi"),
        "copia_base": carpeta("copia_base"),
        "enlace": (d.get("enlace") or "").strip(),
        "excluir_analizadas": (d.get("excluir_analizadas") or "si").strip().lower() not in ("no", "false", "0"),
    }


def leer_secretos() -> dict:
    """Los mismos secrets de la app: .streamlit/secrets.toml o variables de entorno."""
    datos = {}
    ruta = RAIZ / ".streamlit" / "secrets.toml"
    if ruta.exists():
        import tomllib
        try:
            datos = tomllib.loads(ruta.read_text(encoding="utf-8-sig"))
        except tomllib.TOMLDecodeError as exc:
            raise ErrorBoletin(f"El archivo {ruta} tiene un error de formato: {exc}") from exc
    return {k: (os.environ.get(k) or datos.get(k) or "").strip()
            for k in ("REGIONES_CSV_URL", "INTERNET_CSV_URL", "ANTHROPIC_API_KEY")}


def leer_mapa(url: str, nombre: str) -> dict:
    """Mapa medio -> región/nombre desde Google Sheets (igual que la app)."""
    import pandas as pd
    if not url:
        raise ErrorBoletin(f"Falta {nombre} en .streamlit/secrets.toml (es el mismo valor de los secrets de la app).")
    try:
        df = pd.read_csv(url, header=None, dtype=str).dropna(how="all")
    except Exception as exc:
        raise ErrorBoletin(f"No se pudo leer {nombre} desde Google Sheets: {exc}") from exc
    claves = df.iloc[:, 0].astype(str).str.lower().str.strip()
    return {k: v for k, v in zip(claves, df.iloc[:, 1]) if k not in ("nan", "")}


def config_limpieza(ids_analizados=None) -> dict:
    """La misma configuración que arma la app con el perfil del cliente."""
    from perfil_cliente import cargar_perfil
    p = cargar_perfil(PERFIL)
    claves = ("brand", "aliases", "voceros", "clasificar_tipo_genero", "tono_distrito_positivo",
              "formato_boletin", "hora_boletin_corte_manana", "hora_boletin_corte_tarde",
              "hora_boletin_manana", "hora_boletin_tarde")
    cfg = {k: p[k] for k in claves}
    cfg.update(enabled=False, incluir_tema=False, incluir_prominencia=False, correcciones_sheets=False,
               excluir_analizados=ids_analizados is not None, ids_analizados=ids_analizados)
    return cfg


def ahora_bogota() -> datetime.datetime:
    from pipeline import _zona_bogota
    return datetime.datetime.now(_zona_bogota()).replace(tzinfo=None)


# ----------------------------------------------------------------------
# Excel: leer, copiar filas y guardar
# ----------------------------------------------------------------------
def _columnas(ws) -> "OrderedDict[str, int]":
    return OrderedDict((str(c.value).strip(), c.column) for c in ws[1] if c.value is not None)


def _id(v) -> str:
    """ID como texto, sin «.0», para comparar entre archivos."""
    s = "" if v is None else str(v).strip()
    return s[:-2] if re.fullmatch(r"\d+\.0", s) else s


def _texto(ws, fila, cols, nombre) -> str:
    v = ws.cell(fila, cols[nombre]).value if nombre in cols else None
    return "" if v is None else str(v).strip()


def _filas_con_id(ws, cols) -> List[int]:
    return [f for f in range(2, ws.max_row + 1) if _id(ws.cell(f, cols["ID Noticia"]).value)]


def _abrir(origen, nombre="el archivo"):
    try:
        wb = openpyxl.load_workbook(io.BytesIO(origen) if isinstance(origen, bytes) else origen)
    except PermissionError as exc:
        raise ErrorBoletin(f"No se puede leer {nombre}: ciérralo en Excel y vuelve a intentar.") from exc
    ws = wb.worksheets[0]
    cols = _columnas(ws)
    if "ID Noticia" not in cols:
        raise ErrorBoletin(f"{nombre} no tiene la columna «ID Noticia».")
    return wb, ws, cols


def _copiar_celda(src, dst) -> None:
    dst.value = src.value
    if isinstance(src.value, str):
        dst.data_type = src.data_type  # un título que empieza por «=» no es una fórmula
    if src.has_style:
        dst.font, dst.fill, dst.border = copy.copy(src.font), copy.copy(src.fill), copy.copy(src.border)
        dst.alignment, dst.number_format = copy.copy(src.alignment), src.number_format
    if src.hyperlink is not None:
        h = src.hyperlink
        # Excel guarda aparte lo que va después de «#»: se copian las dos partes.
        dst.hyperlink = Hyperlink(ref=dst.coordinate, target=h.target, location=h.location, tooltip=h.tooltip)


def libro_nuevo(ws_modelo):
    """Libro con la misma hoja, encabezado y anchos que `ws_modelo`, sin filas."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = ws_modelo.title
    for c in ws_modelo[1]:
        _copiar_celda(c, ws.cell(1, c.column))
    # openpyxl junta en un solo registro las columnas vecinas del mismo ancho.
    for dim in ws_modelo.column_dimensions.values():
        if dim.width and dim.min and dim.max:
            for i in range(dim.min, min(dim.max, ws_modelo.max_column) + 1):
                ws.column_dimensions[get_column_letter(i)].width = dim.width
    ws.freeze_panes = ws_modelo.freeze_panes
    return wb, ws


def copiar_filas(ws_src, filas, ws_dst) -> dict:
    """Copia filas (valores, estilos e hipervínculos) al final de `ws_dst`, por nombre
    de columna. Devuelve {ID: fila en destino}."""
    c_src, c_dst = _columnas(ws_src), _columnas(ws_dst)
    con_id = _filas_con_id(ws_dst, c_dst)
    destino = (con_id[-1] if con_id else 1) + 1
    donde = {}
    for f in filas:
        for nombre, col in c_src.items():
            if nombre in c_dst:
                _copiar_celda(ws_src.cell(f, col), ws_dst.cell(destino, c_dst[nombre]))
        donde[_id(ws_src.cell(f, c_src["ID Noticia"]).value)] = destino
        destino += 1
    return donde


def guardar(contenido, ruta: Path) -> None:
    """Guarda sin dejar nunca un archivo a medias. PermissionError si está abierto en Excel."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=ruta.parent, prefix="~tmp_", suffix=ruta.suffix)
    os.close(fd)
    try:
        if hasattr(contenido, "save"):
            contenido.save(tmp)
        elif isinstance(contenido, bytes):
            Path(tmp).write_bytes(contenido)
        else:
            Path(tmp).write_text(contenido, encoding="utf-8")
        os.replace(tmp, ruta)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


# ----------------------------------------------------------------------
# Carpetas y consolidados del día
# ----------------------------------------------------------------------
class Boletin:
    """Rutas de un boletín: DD-MM-AAAA/1pm o 6pm, con los nombres de la skill."""

    def __init__(self, base: Path, fecha: datetime.date, nombre: str):
        self.fecha, self.nombre = fecha, nombre
        self.carpeta = base / f"{fecha:%d-%m-%Y}" / nombre
        self.sufijo = f"Secretaria_General_{fecha:%Y%m%d}_{nombre}"
        self.clave = (fecha, nombre)
        self.hora = base_bi.HORAS[nombre][0]

    def consolidado(self) -> Optional[Path]:
        """El consolidado vigente: la versión más alta (_v2, _v3…) si hay varias."""
        patron = re.compile(rf"Consolidado_{self.sufijo}(?:_v(\d+))?\.xlsx", re.I)
        hallados = []
        if self.carpeta.is_dir():
            for p in self.carpeta.iterdir():
                m = patron.fullmatch(p.name)
                if m:
                    hallados.append((int(m.group(1) or 1), p))
        return max(hallados)[1] if hallados else None

    def ruta_consolidado(self, version: int = 1) -> Path:
        return self.carpeta / (f"Consolidado_{self.sufijo}" + (f"_v{version}" if version > 1 else "") + ".xlsx")

    @property
    def txt(self) -> Path:
        return self.carpeta / f"Resumen_{self.sufijo}.txt"


def guardar_consolidado(wb, bol: Boletin, avisos: list) -> Path:
    actual = bol.consolidado() or bol.ruta_consolidado()
    try:
        guardar(wb, actual)
        return actual
    except PermissionError:
        m = re.search(r"_v(\d+)$", actual.stem)
        nueva = bol.ruta_consolidado((int(m.group(1)) if m else 1) + 1)
        guardar(wb, nueva)
        avisos.append(f"{actual.name} estaba abierto en Excel: las notas quedaron en {nueva.name}. "
                      f"Cierra el anterior sin guardar y sigue trabajando en {nueva.name}.")
        return nueva


def unir_consolidados(rutas: List[Path]) -> Optional[bytes]:
    """Valores de los consolidados del día en un solo xlsx: el clasificador los usa
    para repetir subtemas y detectar duplicadas entre la 1 p.m. y las 6 p.m."""
    if not rutas:
        return None
    if len(rutas) == 1:
        return rutas[0].read_bytes()
    encabezado, filas = [], []
    for r in rutas:
        _, ws, cols = _abrir(r, r.name)
        encabezado += [c for c in cols if c not in encabezado]
        filas += [{n: ws.cell(f, c).value for n, c in cols.items()} for f in _filas_con_id(ws, cols)]
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet()
    ws.append(encabezado)
    for f in filas:
        ws.append([f.get(n) for n in encabezado])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def fijar_boletin(xlsx: bytes, fecha: datetime.date, hora: str) -> bytes:
    """Escribe FECHA INFORME y HORA B del boletín pedido. La app las deduce de la hora
    en que corre: un boletín de la 1 p.m. procesado a la 1:05 saldría como de las 6."""
    wb, ws, cols = _abrir(xlsx, "El dossier limpio")
    for f in _filas_con_id(ws, cols):
        ws.cell(f, cols["HORA B"]).value = hora
        ws.cell(f, cols["FECHA INFORME"]).value = datetime.datetime(fecha.year, fecha.month, fecha.day)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ----------------------------------------------------------------------
# Salidas: Excel del Power BI, txt y lista de revisión
# ----------------------------------------------------------------------
def cuenta(ws, fila, cols) -> bool:
    """¿La nota va al Power BI? (mismo criterio que el txt: ni duplicada, ni No aplica, ni sin tono)"""
    return (not _texto(ws, fila, cols, "ID duplicada")
            and _texto(ws, fila, cols, "Tono_IA").lower() not in resumen.NO_CUENTA)


def notas_power_bi(bol: Boletin, avisos: list) -> tuple:
    """([notas que van al Power BI], {IDs de todo el consolidado}). Nota: {columna: valor}."""
    ruta = bol.consolidado()
    _, ws, cols = _abrir(ruta, ruta.name)
    notas, vistos, sin_tono, otra_hora, todos = [], set(), [], 0, set()
    for f in _filas_con_id(ws, cols):
        idn = _id(ws.cell(f, cols["ID Noticia"]).value)
        todos.add(idn)
        if not _texto(ws, f, cols, "Tono_IA") and not _texto(ws, f, cols, "ID duplicada"):
            sin_tono.append(idn)
        if idn in vistos or not cuenta(ws, f, cols):
            continue
        vistos.add(idn)
        nota = {}
        for nombre, c in cols.items():
            celda = ws.cell(f, c)
            h = celda.hyperlink
            url = ((h.target or "") + (f"#{h.location}" if h.location else "")) if h is not None else ""
            nota[nombre] = base_bi.Enlace(celda.value, url) if url else celda.value
        k = base_bi.clave(nota.get("FECHA INFORME"), nota.get("HORA B"))
        otra_hora += k is not None and k != bol.clave
        # El boletín es el del consolidado: si no, al repetir el paso se duplicarían filas.
        nota["FECHA INFORME"] = datetime.datetime.combine(bol.fecha, datetime.time())
        nota["HORA B"] = bol.hora
        notas.append(nota)
    if sin_tono:
        avisos.append(f"{len(sin_tono)} notas de {ruta.name} no tienen tono y no van al Power BI: "
                      + ", ".join(sin_tono[:10]) + ("…" if len(sin_tono) > 10 else ""))
    if otra_hora:
        avisos.append(f"{otra_hora} notas de {ruta.name} traen otra FECHA INFORME u HORA B. En el Power BI "
                      f"quedaron en el boletín de ese consolidado ({bol.nombre} del {bol.fecha:%d-%m-%Y}).")
    return notas, todos


def _notas_de(bol: Boletin, avisos: list) -> tuple:
    notas, todos = notas_power_bi(bol, avisos)
    if not notas:
        raise ErrorBoletin(f"El consolidado {bol.nombre} del {bol.fecha:%d-%m-%Y} no tiene notas para el Power BI. "
                           "¿Ya lo clasificó la skill?")
    return notas, todos


def ruta_pegar(bol: Boletin) -> Path:
    # En su propia carpeta, para que la skill no lo tome por un dossier pendiente.
    return bol.carpeta / "para pegar" / f"Pegar_{bol.sufijo}.xlsx"


def preparar_filas(cfg: dict, bol: Boletin, avisos: list) -> dict:
    """La base está en otro equipo: deja sus filas nuevas en un xlsx para pegarlas allá."""
    copia, destino = cfg["copia_base"], ruta_pegar(bol)
    if not copia.exists():
        raise ErrorBoletin(f"No se encuentra {copia}. Copia ahí una vez la base del Power BI: "
                           "de ella se toman el orden de las columnas y los formatos.")
    notas, _ = _notas_de(bol, avisos)
    ya = destino.exists()
    try:
        wb, n, rango, nuevos = base_bi.filas_para_pegar(copia.read_bytes(), copia.name, bol.clave, notas)
        avisos += nuevos
        if not n:
            raise ErrorBoletin(f"Todas las notas de este boletín ya están en {copia.name}, en otro boletín.")
        guardar(wb, destino)
    except base_bi.ErrorBase as exc:
        raise ErrorBoletin(f"No se pudieron preparar las filas: {exc}.") from exc
    except PermissionError as exc:
        raise ErrorBoletin(f"Cierra en Excel {destino.name} y {copia.name}, y repite.") from exc
    if ya:
        avisos.append("Ya habías preparado las filas de este boletín. Si ya las pegaste en la base, "
                      "borra allá las de este boletín antes de pegar estas.")
    return {"ruta": destino, "notas": n, "rango": rango}


def actualizar_base(cfg: dict, bol: Boletin, avisos: list, ahora: datetime.datetime) -> dict:
    """Agrega el boletín al final del Excel que lee el Power BI, con copia de respaldo antes."""
    ruta = cfg["base_power_bi"]
    if not ruta.exists():
        raise ErrorBoletin(f"No se encuentra {ruta}. Revisa que la unidad esté conectada.")
    abierto = (f"{ruta.name} está abierto en Excel, aquí o en otro equipo, o no tienes permiso para escribir en "
               "esa carpeta. Ciérralo y repite. No se cambió nada.")
    if ruta.with_name("~$" + ruta.name).exists():
        raise ErrorBoletin(abierto)
    notas, todos = _notas_de(bol, avisos)
    antes = ruta.stat()
    try:
        datos = ruta.read_bytes()
        r = base_bi.agregar(datos, ruta.name, bol.clave, notas, todos)
        avisos += r.avisos
        if r.datos is not None:
            respaldos = cfg["carpeta"] / "respaldo base Power BI"
            respaldos.mkdir(exist_ok=True)
            (respaldos / f"{ruta.stem}_{ahora:%Y%m%d_%H%M%S}.xlsx").write_bytes(datos)
            viejos = sorted(respaldos.glob(f"{glob.escape(ruta.stem)}_????????_??????.xlsx"))[:-RESPALDOS]
            for v in viejos:
                v.unlink()
            ahora_mismo = ruta.stat()
            if (ahora_mismo.st_mtime_ns, ahora_mismo.st_size) != (antes.st_mtime_ns, antes.st_size):
                raise ErrorBoletin(f"Alguien guardó {ruta.name} mientras se preparaba. Repite el paso. No se cambió nada.")
            guardar(r.datos, ruta)
    except base_bi.ErrorBase as exc:
        raise ErrorBoletin(f"No se cambió la base del Power BI: {exc}.") from exc
    except PermissionError as exc:
        raise ErrorBoletin(abierto) from exc
    return {"ruta": ruta, "notas": len(notas), "agregadas": r.agregadas, "reemplazadas": r.reemplazadas}


MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")


def mensaje(bol: Boletin, enlace: str) -> str:
    """Texto que se envía por correo y WhatsApp."""
    fecha = f"{bol.fecha.day} de {MESES[bol.fecha.month - 1]} {bol.fecha.year}"
    texto = ("Buena tarde,\n\n"
             f"Compartimos el informe del {fecha}, correspondiente al corte de jornada {bol.hora}\n")
    return texto + (f"\nEnlace: {enlace}\n" if enlace else "")


def escribir_txt(consolidado: Path, bol: Boletin, llamar: Optional[Callable], avisos: list) -> Optional[Path]:
    datos = consolidado.read_bytes()
    try:
        notas, _ = resumen.notas_del_boletin(datos)
        est = resumen.estadisticas(notas)
        if not est["total"]:
            raise ValueError("no hay notas clasificadas")
        if llamar is None and bol.txt.exists():
            # El txt que ya está lo redactó la skill o el modelo: no se cambia por
            # uno armado con los subtemas; solo se avisa si ya no cuadra.
            previo = bol.txt.read_text(encoding="utf-8-sig", errors="replace")
            frase = f"{est['tono'].lower()} del {resumen.porcentaje(est['pct'])}"
            if frase not in previo.replace("\u00a0", " "):
                avisos.append(f"El txt no cuadra con el consolidado: ahora el tono es {frase}. "
                              "Corrígelo o pídele a la skill que lo regenere.")
            return bol.txt
        r = resumen.generar_resumen(datos, llamar=llamar)
        guardar(r["texto"], bol.txt)
        if r["redaccion"] != "modelo":
            avisos.append("El txt usa los nombres de los subtemas tal cual: revisa la redacción antes de enviarlo.")
        return bol.txt
    except ValueError as exc:
        avisos.append(f"No se generó el txt: {exc}")
    except PermissionError:
        avisos.append(f"{bol.txt.name} está abierto y no se actualizó.")
    return None


def lista_revision(bol: Boletin, filas: List[dict], momento: datetime.datetime) -> Optional[Path]:
    if not filas:
        return None
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Revisar"
    enc = ["Qué revisar", "Fila en el consolidado", "ID Noticia", "Título", "Tono", "Subtema", "Motivo"]
    ws.append(enc)
    for f in filas:
        ws.append([f.get(c) for c in enc])
        for c in ws[ws.max_row]:
            if c.data_type == "f":
                c.data_type = "s"
    for col, ancho in zip("ABCDEFG", (24, 12, 14, 60, 12, 40, 80)):
        ws.column_dimensions[col].width = ancho
    ws.freeze_panes = "A2"
    # En su propia carpeta, para que la skill no la tome por un dossier pendiente.
    ruta = bol.carpeta / "por revisar" / f"Revisar_{bol.sufijo}_{momento:%H%M%S}.xlsx"
    guardar(wb, ruta)
    return ruta


# ----------------------------------------------------------------------
# Procesos
# ----------------------------------------------------------------------
class Registro:
    """Descargas ya procesadas. La carpeta de entrada es del programa de monitoreo:
    no se mueve ni se borra nada de ahí, solo se anota lo que ya se usó."""

    def __init__(self, cfg: dict):
        self.ruta = cfg["carpeta"] / "descargas_procesadas.json"
        try:
            self.datos = json.loads(self.ruta.read_text(encoding="utf-8")) if self.ruta.exists() else {}
        except ValueError:
            self.datos = {}

    @staticmethod
    def _clave(p: Path) -> str:
        e = p.stat()
        return f"{p.name}|{e.st_size}|{e.st_mtime_ns}"

    def __contains__(self, p: Path) -> bool:
        return self._clave(p) in self.datos

    def anotar(self, p: Path, bol: Boletin) -> None:
        self.datos[self._clave(p)] = f"{bol.fecha:%d-%m-%Y} {bol.nombre}"
        guardar(json.dumps(self.datos, ensure_ascii=False, indent=1), self.ruta)


def ultima_descarga(cfg: dict, hoy: datetime.date) -> tuple:
    """(el xlsx más reciente de hoy sin procesar, los demás de hoy sin procesar)."""
    carpeta = cfg["entrada"]
    if carpeta == cfg["carpeta"] / "entrada":
        carpeta.mkdir(exist_ok=True)
    if not carpeta.is_dir():
        raise ErrorBoletin(f"No se encuentra la carpeta de descargas {carpeta}. ¿Es el equipo correcto?")
    registro = Registro(cfg)

    def dia(p):
        return datetime.date.fromtimestamp(p.stat().st_mtime)
    todos = sorted((p for p in carpeta.glob("*.xlsx") if p.is_file() and not p.name.startswith("~")),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    nuevos = [p for p in todos if dia(p) == hoy and p not in registro]
    if not nuevos:
        ultimo = f" El último es {todos[0].name}, del {dia(todos[0]):%d-%m-%Y}." if todos else ""
        raise ErrorBoletin(f"No hay descargas de hoy sin procesar en {carpeta}.{ultimo} "
                           "Deja ahí el xlsx del programa y repite.")
    return nuevos[0], nuevos[1:]


def _leer_entrada(ruta: Path) -> bytes:
    from pipeline import leer_columnas_xlsx
    try:
        datos = ruta.read_bytes()
    except PermissionError as exc:
        raise ErrorBoletin(f"No se puede leer {ruta.name}: ciérralo en Excel y vuelve a intentar.") from exc
    columnas = {c for c, _ in leer_columnas_xlsx(datos)}
    if not columnas & {"NoticiaId", "ID Noticia"} or not {"Título", "Medio"} <= columnas:
        raise ErrorBoletin(f"{ruta.name} no parece un dossier del programa de monitoreo (faltan NoticiaId, "
                           "Título o Medio), o la descarga quedó incompleta. No se procesó nada de este archivo.")
    return datos


def procesar(cfg: dict, nombre: str, *, entradas: Optional[List[Path]] = None, llamar: Optional[Callable] = None,
             mapas=({}, {}), ids_analizados=None, ahora: Optional[datetime.datetime] = None,
             decir: Callable[[str], None] = print) -> dict:
    """Procesa la última descarga del programa en el boletín `nombre` (1pm/6pm) de hoy.

    Con `llamar` (modelo) clasifica y consolida. Sin él, deja el dossier limpio en la
    carpeta del boletín para que lo clasifique la skill."""
    from pipeline import process_dossier
    ahora = ahora or ahora_bogota()
    bol = Boletin(cfg["carpeta"], ahora.date(), nombre)
    otro = Boletin(cfg["carpeta"], ahora.date(), "6pm" if nombre == "1pm" else "1pm")
    limpieza = config_limpieza(ids_analizados)
    hora = limpieza["hora_boletin_manana" if nombre == "1pm" else "hora_boletin_tarde"]
    res = {"boletin": bol, "avisos": [], "agregadas": 0, "omitidas_id": 0, "ya_analizadas": 0,
           "duplicadas": 0, "no_aplica": 0, "dudosas": 0, "limpios": [], "pendientes": []}
    avisos, revisar, registro = res["avisos"], [], Registro(cfg)
    if not entradas:
        ultima, otras = ultima_descarga(cfg, ahora.date())
        entradas = [ultima]
        if otras:
            avisos.append("Hay otras descargas de hoy sin procesar: " + ", ".join(p.name for p in otras)
                          + ". Si también son de este boletín, repite la misma opción.")

    try:
        for ruta in entradas:
            decir(f"\n{ruta.name}: limpiando…")
            limpio = process_dossier(io.BytesIO(_leer_entrada(ruta)), *mapas, ai_config=limpieza)
            res["ya_analizadas"] += limpio["omitidas_analizadas"]
            if limpio["medios_sin_mapear"]:
                avisos.append("Medios sin región en la hoja de Google: " + ", ".join(limpio["medios_sin_mapear"]))
            if not limpio["total_rows"]:
                decir("  Todas sus notas ya estaban analizadas.")
                registro.anotar(ruta, bol)
                continue
            datos = fijar_boletin(limpio["output_data"], bol.fecha, hora)

            if llamar is None:
                destino = bol.carpeta / limpio["output_filename"]
                n = 2
                while destino.exists():
                    destino = bol.carpeta / f"{Path(limpio['output_filename']).stem}_{n}.xlsx"
                    n += 1
                guardar(datos, destino)
                res["limpios"].append(destino)
                registro.anotar(ruta, bol)
                continue

            del_dia = [p for p in (otro.consolidado(), bol.consolidado()) if p]
            clasificado, r = clasificar_xlsx(datos, CLIENTE_IA, consolidado_bytes=unir_consolidados(del_dia),
                                             llamar=llamar, progreso=lambda _p, m: decir("  " + m))
            ya = set()
            for p in del_dia:
                _, ws, cols = _abrir(p, p.name)
                ya |= {_id(ws.cell(f, cols["ID Noticia"]).value) for f in _filas_con_id(ws, cols)}

            _, ws_new, cols = _abrir(clasificado)
            nuevas, sin_clasificar = [], []
            for f in _filas_con_id(ws_new, cols):
                idn = _id(ws_new.cell(f, cols["ID Noticia"]).value)
                if idn in ya:
                    res["omitidas_id"] += 1
                elif not _texto(ws_new, f, cols, "Tono_IA"):
                    sin_clasificar.append(idn)
                else:
                    nuevas.append(f)
                    ya.add(idn)  # una nota con varias menciones sale repetida del programa
            if nuevas:
                actual = bol.consolidado()
                if actual:
                    wb, ws, c_dst = _abrir(actual, actual.name)
                    faltan = [c for c in cols if c not in c_dst]
                    if faltan:
                        avisos.append(f"{actual.name} no tiene estas columnas y su contenido no se copió: "
                                      + ", ".join(faltan))
                else:
                    wb, ws = libro_nuevo(ws_new)
                donde = copiar_filas(ws_new, nuevas, ws)
                guardar_consolidado(wb, bol, avisos)
                res["agregadas"] += len(nuevas)
                res["duplicadas"] += sum(_texto(ws_new, f, cols, "Tono_IA") == "Duplicada" for f in nuevas)
                for que, lista in (("Caso dudoso", r["dudosos"]), ("No aplica: confirmar", r["no_aplica"])):
                    for x in lista:
                        fila = donde.get(_id(x["ID Noticia"]))
                        if fila:
                            revisar.append({"Qué revisar": que, "Fila en el consolidado": fila,
                                            "Tono": x.get("Tono", NO_APLICA),
                                            "Subtema": x.get("Subtema", "Cont relacionado"),
                                            **{k: x[k] for k in ("ID Noticia", "Título", "Motivo")}})
            if sin_clasificar:
                res["pendientes"] += sin_clasificar
                avisos.append(f"El modelo no devolvió {len(sin_clasificar)} notas de {ruta.name} "
                              f"({', '.join(sin_clasificar[:10])}). Repite la misma opción y solo se "
                              "clasificarán esas.")
            else:
                registro.anotar(ruta, bol)
    finally:
        # Aunque falle un archivo, queda la lista de lo que ya entró al consolidado.
        res["no_aplica"] = sum(x["Qué revisar"].startswith("No aplica") for x in revisar)
        res["dudosas"] = len(revisar) - res["no_aplica"]
        res["revisar"] = lista_revision(bol, revisar, ahora)
    if llamar is not None and bol.consolidado():
        res["consolidado"] = bol.consolidado()
        res["txt"] = escribir_txt(bol.consolidado(), bol, llamar, avisos)
    return res


def actualizar(cfg: dict, bol: Boletin, llamar: Optional[Callable] = None,
               ahora: Optional[datetime.datetime] = None) -> dict:
    """Lleva el consolidado ya revisado a la base del Power BI y prepara el mensaje."""
    ahora = ahora or ahora_bogota()
    res = {"boletin": bol, "avisos": [], "limpios": []}
    avisos = res["avisos"]
    if bol.consolidado() is None:
        raise ErrorBoletin(f"No hay consolidado en {bol.carpeta}. Primero hay que clasificar el boletín.")
    res["consolidado"] = bol.consolidado()
    otro = Boletin(cfg["carpeta"], bol.fecha, "1pm")
    falta = bol.nombre == "6pm" and otro.consolidado() is not None  # ¿la 1 p.m. se quedó sin pasar?
    if cfg["base_power_bi"]:
        res["base"] = actualizar_base(cfg, bol, avisos, ahora)
        falta = falta and otro.clave not in base_bi.claves(cfg["base_power_bi"])
    elif cfg["copia_base"]:
        res["pegar"] = preparar_filas(cfg, bol, avisos)
        falta = falta and not ruta_pegar(otro).exists()
    else:
        raise ErrorBoletin("Falta «copia_base» en boletin_config.ini: la ruta de tu copia de la base del Power BI.")
    if falta:
        avisos.append("El boletín de la 1 p.m. de este día tiene consolidado, pero no se ha pasado a la base.")
    res["txt"] = escribir_txt(bol.consolidado(), bol, llamar, avisos)
    if not cfg["enlace"]:
        avisos.append("Falta «enlace» en boletin_config.ini: el mensaje sale sin el enlace del informe.")
    res["mensaje"] = bol.carpeta / f"Mensaje_{bol.sufijo}.txt"
    res["texto_mensaje"] = mensaje(bol, cfg["enlace"])
    guardar(res["texto_mensaje"], res["mensaje"])
    return res


def comparar(revisado: Path, llamar: Callable, decir: Callable[[str], None] = print) -> dict:
    """Vuelve a clasificar con IA un consolidado ya revisado y mide las diferencias.

    El revisado no se toca: se clasifica una copia con las columnas vacías."""
    _, ws_ok, cols = _abrir(revisado, revisado.name)
    wb, ws, _ = _abrir(revisado, revisado.name)
    for f in _filas_con_id(ws, cols):
        for c in CLASIFICACION:
            ws.cell(f, cols[c]).value = None
    out = io.BytesIO()
    wb.save(out)
    nuevo, _ = clasificar_xlsx(out.getvalue(), CLIENTE_IA, llamar=llamar, progreso=lambda _p, m: decir("  " + m))
    _, ws_ia, _ = _abrir(nuevo)

    filas = [f for f in _filas_con_id(ws_ok, cols) if _texto(ws_ok, f, cols, "Tono_IA") not in ("", "Duplicada")]
    if not filas:
        raise ErrorBoletin(f"{revisado.name} no tiene notas clasificadas para comparar.")
    iguales = {c: 0 for c in CLASIFICACION}
    wb_dif = openpyxl.Workbook()
    ws_dif = wb_dif.active
    ws_dif.title = "Diferencias"
    ws_dif.append(["ID Noticia", "Título", "Columna", "Revisado", "IA"])
    for f in filas:
        for c in CLASIFICACION:
            a, b = _texto(ws_ok, f, cols, c), _texto(ws_ia, f, cols, c)
            if a.lower() == b.lower():
                iguales[c] += 1
            else:
                ws_dif.append([ws_ok.cell(f, cols["ID Noticia"]).value, _texto(ws_ok, f, cols, "Título")[:150], c, a, b])
                for celda in ws_dif[ws_dif.max_row]:
                    if celda.data_type == "f":
                        celda.data_type = "s"
    for col, ancho in zip("ABCDE", (14, 70, 14, 45, 45)):
        ws_dif.column_dimensions[col].width = ancho
    ruta = revisado.parent / "por revisar" / f"Comparacion_IA_{revisado.stem}.xlsx"
    guardar(wb_dif, ruta)
    return {"notas": len(filas), "pct": {c: 100.0 * n / len(filas) for c, n in iguales.items()}, "archivo": ruta}


# ----------------------------------------------------------------------
# Línea de comandos
# ----------------------------------------------------------------------
def _informe(res: dict) -> None:
    bol = res["boletin"]
    print(f"\n===== Boletín {bol.nombre} del {bol.fecha:%d-%m-%Y} =====")
    if "agregadas" in res and not res["limpios"]:
        print(f"Notas agregadas: {res['agregadas']} (duplicadas: {res['duplicadas']}, no aplica: {res['no_aplica']})")
        print(f"Omitidas: {res['omitidas_id']} ya estaban en el consolidado, {res['ya_analizadas']} en la hoja de Google")
    if res.get("consolidado"):
        print(f"Consolidado: {res['consolidado']}")
    if res.get("base"):
        bi = res["base"]
        hecho = (f"{bi['agregadas']} notas agregadas al final" + (" y el boletín corregido" if bi["reemplazadas"] else "")
                 if bi["agregadas"] or bi["reemplazadas"] else "ya estaba al día")
        print(f"Base del Power BI: {hecho} ({bi['notas']} notas en este boletín): {bi['ruta']}")
    if res.get("txt"):
        print(f"Resumen: {res['txt']}")
    if res.get("revisar"):
        print(f"\nPOR REVISAR ({res['dudosas']} dudosas, {res['no_aplica']} no aplica): {res['revisar']}")
        print("Corrige en el consolidado y guárdalo.")
    if "agregadas" in res and res.get("consolidado"):
        print("\nCuando esté revisado, elige la opción 3 o 4 para llevarlo al Power BI.")
    for p in res["limpios"]:
        print(f"Dossier limpio: {p}")
    if res["limpios"]:
        print("Falta clasificar: corre la skill de Secretaría y después elige la opción 3 o 4.")
    for a in res["avisos"]:
        print(f"AVISO: {a}")
    if res.get("pegar"):
        p = res["pegar"]
        print(f"\nFILAS PARA PEGAR: {p['notas']} ({p['rango']}): {p['ruta']}")
        print("Copia ese archivo al equipo de la base y ábrelo allá. Pulsa Ctrl+C (las filas ya vienen "
              "seleccionadas), pégalas en la columna A de la primera fila vacía de la base y guárdala.")
    if res.get("mensaje"):
        print("\nFalta en Power BI: Actualizar, exportar el PDF y Publicar (reemplazar el que ya existe).")
        print(f"Mensaje para el correo y WhatsApp ({res['mensaje']}):\n\n{res['texto_mensaje']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Boletín de Secretaría General en un solo paso.")
    ap.add_argument("boletin", nargs="?", choices=BOLETINES)
    ap.add_argument("--sin-ia", action="store_true", help="solo limpia; la clasificación la hace la skill")
    ap.add_argument("--actualizar", action="store_true", help="prepara las filas para la base del Power BI y el mensaje")
    ap.add_argument("--fecha", help="con --actualizar: día del boletín, DD-MM-AAAA (por defecto, hoy)")
    ap.add_argument("--archivo", nargs="+", type=Path, help="xlsx a procesar, en vez de la última descarga")
    ap.add_argument("--comparar", type=Path, metavar="REVISADO", help="mide la IA contra un consolidado revisado")
    ap.add_argument("--config", type=Path, default=RAIZ / "boletin_config.ini")
    a = ap.parse_args(argv)
    if not a.comparar and not a.boletin:
        ap.error("indica el boletín: 1pm o 6pm")
    if a.fecha and not a.actualizar:
        ap.error("--fecha solo se usa con --actualizar")

    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    logging.getLogger().setLevel(logging.ERROR)
    try:
        secretos = leer_secretos()
        clave = secretos["ANTHROPIC_API_KEY"]
        llamar = llamar_anthropic(clave) if clave and not a.sin_ia else None
        if a.comparar:
            if llamar is None:
                raise ErrorBoletin("Para comparar hace falta ANTHROPIC_API_KEY en .streamlit/secrets.toml.")
            if not a.comparar.exists():
                raise ErrorBoletin(f"No existe {a.comparar}.")
            r = comparar(a.comparar, llamar)
            print(f"\n{r['notas']} notas comparadas. Coincidencia con lo revisado:")
            for c, p in r["pct"].items():
                print(f"  {c}: {resumen.porcentaje(p)}")
            print(f"(Subtema_IA cuenta solo nombres idénticos.)\nDiferencias: {r['archivo']}")
            return 0

        cfg = leer_config(a.config)
        if a.actualizar:
            try:
                fecha = (datetime.datetime.strptime(a.fecha, "%d-%m-%Y") if a.fecha else ahora_bogota()).date()
            except ValueError as exc:
                raise ErrorBoletin("La fecha va como DD-MM-AAAA, por ejemplo 31-12-2026.") from exc
            res = actualizar(cfg, Boletin(cfg["carpeta"], fecha, a.boletin), llamar)
        else:
            for p in a.archivo or []:
                if not p.exists():
                    raise ErrorBoletin(f"No existe {p}.")
            if not a.archivo:
                ultima_descarga(cfg, ahora_bogota().date())  # si no hay nada nuevo, avisa antes de leer Google
            if llamar is None and not a.sin_ia:
                print("Sin ANTHROPIC_API_KEY: solo se hace la limpieza; la clasificación queda para la skill.")
            mapas = (leer_mapa(secretos["REGIONES_CSV_URL"], "REGIONES_CSV_URL"),
                     leer_mapa(secretos["INTERNET_CSV_URL"], "INTERNET_CSV_URL"))
            ids = None
            if cfg["excluir_analizadas"]:
                from pipeline import cargar_ids_analizados_desde_sheets
                ids = cargar_ids_analizados_desde_sheets()
            res = procesar(cfg, a.boletin, entradas=a.archivo, llamar=llamar, mapas=mapas, ids_analizados=ids)
        _informe(res)
        return 1 if res.get("pendientes") else 0
    except ErrorBoletin as exc:
        print(f"\nERROR: {exc}")
        return 2
    except Exception as exc:
        print(f"\nERROR: {type(exc).__name__}: {exc}")
        print("Ningún archivo quedó a medias: puedes repetir la misma opción.")
        return 3


if __name__ == "__main__":
    sys.exit(main())
