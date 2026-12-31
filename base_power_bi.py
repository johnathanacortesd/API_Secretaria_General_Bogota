# -*- coding: utf-8 -*-
"""Agrega las notas de un boletín al final del Excel que alimenta el Power BI.

Ese Excel es del usuario y está en una carpeta compartida, así que no se
reconstruye: se insertan las filas dentro del archivo y todo lo demás (otras
hojas, tablas dinámicas, formatos, filtros, gráficos) queda byte por byte como
estaba. Las filas nuevas toman el formato de la última nota.

- Los encabezados del Excel mandan: los datos entran por el nombre equivalente
  (IMPACTO = Tono_IA, TEMA = Subtema_IA…) y con el mismo tipo de dato que ya
  usa cada columna.
- Un boletín (FECHA INFORME + HORA B) no se repite. Si se vuelve a enviar y
  sus filas son las últimas, se reemplazan; si ya hay otras debajo, solo se
  agregan las notas que falten y se avisa qué cambió.
- Ante cualquier cosa que no se reconozca, se detiene sin escribir.

Si el equipo no ve la carpeta compartida, `filas_para_pegar` usa una copia de la
base solo como plantilla y deja las filas en un xlsx aparte, para pegarlas a mano.
"""
from __future__ import annotations

import copy
import datetime
import io
import posixpath
import re
import zipfile
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple
from xml.etree import ElementTree
from xml.sax.saxutils import escape, quoteattr, unescape

import openpyxl
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.utils import get_column_letter
from openpyxl.utils.datetime import CALENDAR_MAC_1904, CALENDAR_WINDOWS_1900, to_excel
from unidecode import unidecode

from resumen_boletin import boletin_de

# Encabezados de la hoja «Base, boletín SGB» que se llaman distinto en la app.
EQUIVALENTES = {
    "id": "ID Noticia", "noticiaid": "ID Noticia", "nombre de medio": "Medio",
    "seccion": "Sección - Programa", "caracteres": "Duración - Nro. Caracteres",
    "impacto": "Tono_IA", "tono": "Tono_IA", "tema": "Subtema_IA", "subtema": "Subtema_IA",
    "enlace": "Link Nota", "resumen": "Resumen - Aclaracion",
}
HORAS = {"1pm": ("1:00 p.m.", datetime.time(13)), "6pm": ("6:00 p.m.", datetime.time(18))}
MAX_ENLACES = 65530  # hipervínculos que admite Excel por hoja
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"

Clave = Tuple[datetime.date, str]


class ErrorBase(Exception):
    """El Excel no se puede actualizar con seguridad. No se escribió nada."""


class Enlace(NamedTuple):
    """Celda con hipervínculo: lo que se ve («Link») y la dirección."""
    texto: object
    url: str


class Resultado(NamedTuple):
    datos: Optional[bytes]      # None: ya estaba al día, no hay nada que guardar
    agregadas: int
    reemplazadas: int
    avisos: List[str]


def _norm(s) -> str:
    return re.sub(r"[^a-z0-9]+", " ", unidecode(str(s or "")).lower()).strip()


def id_texto(v) -> str:
    s = "" if v is None else str(v).strip()
    return s[:-2] if re.fullmatch(r"\d+\.0", s) else s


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


def _direccion(v) -> Optional[str]:
    v = v.url if isinstance(v, Enlace) else v
    return v if isinstance(v, str) and v.lower().startswith("http") else None


# ----------------------------------------------------------------------
# Leer la base (valores)
# ----------------------------------------------------------------------
class _Base:
    """Hoja de la base: encabezado, notas con su número de fila y columnas clave."""

    def __init__(self, datos: bytes, nombre: str):
        try:
            wb = openpyxl.load_workbook(io.BytesIO(datos), read_only=True, data_only=True)
        except Exception as exc:
            raise ErrorBase(f"{nombre} no se pudo abrir ({exc})") from exc
        self.epoca = wb.epoch
        try:
            for i, ws in enumerate(wb.worksheets):
                ws.reset_dimensions()  # algunos programas guardan mal el tamaño de la hoja
                filas = ws.iter_rows(values_only=True)
                enc = ["" if v is None else str(v) for v in next(filas, [])]
                while enc and not enc[-1].strip():
                    enc.pop()
                norm = [_norm(h) for h in enc]

                def busca(*nombres):
                    return next((norm.index(n) for n in nombres if n in norm), None)
                self.i_id = busca("id", "id noticia", "noticiaid")
                self.i_fecha, self.i_hora = busca("fecha informe"), busca("hora b")
                if None in (self.i_id, self.i_fecha, self.i_hora):
                    continue
                self.indice, self.hoja, self.encabezado, self.norm = i, ws.title, enc, norm
                n = len(enc)
                self.filas = [(num, list(f[:n]) + [None] * (n - len(f)))
                              for num, f in enumerate(filas, start=2)
                              if any(v not in (None, "") for v in f)]
                return
        finally:
            wb.close()
        raise ErrorBase(f"{nombre} no tiene ninguna hoja con las columnas ID, FECHA INFORME y HORA B "
                        "en la primera fila")

    def ids(self) -> List[str]:
        return [id_texto(f[self.i_id]) for _, f in self.filas]

    def clave(self, fila) -> Optional[Clave]:
        return clave(fila[self.i_fecha], fila[self.i_hora])


# ----------------------------------------------------------------------
# Qué se escribe
# ----------------------------------------------------------------------
def _valor(nota: dict, columna: str, muestra):
    """Dato de la nota con el tipo que ya usa la columna: Power BI falla con tipos mezclados."""
    v = nota.get(columna)
    if columna == "Link Nota":
        # Link Nota a veces trae solo la palabra «Link», sin dirección.
        url = next((d for d in map(_direccion, map(nota.get, ("Link Nota", "Link Ext", "Web Ext"))) if d), None)
        if _direccion(muestra):
            return url  # la columna guarda la dirección completa
        if url and not isinstance(v, Enlace):
            return Enlace(url if _direccion(v) else v or "Link", url)
    if isinstance(v, Enlace):
        return v.url if _direccion(muestra) or _direccion(v.texto) else v
    if isinstance(v, (datetime.datetime, datetime.date)) and isinstance(muestra, str):
        return v.strftime("%Y-%m-%d" if re.match(r"\d{4}-", muestra.strip()) else "%d/%m/%Y")
    return v


def _filas_nuevas(base: _Base, k: Clave, notas: List[dict], avisos: List[str]) -> List[list]:
    columnas = {c for n in notas for c in n}
    por_norma = {_norm(c): c for c in columnas}
    origen = {}
    for j, h in enumerate(base.norm):
        c = por_norma.get(h) or EQUIVALENTES.get(h)
        if c in columnas:
            origen[j] = c
    # Solo se avisa de las que el usuario sí venía llenando.
    sin_dato = [h.strip() for j, h in enumerate(base.encabezado)
                if j not in origen and h.strip() and base.filas and base.filas[-1][1][j] not in (None, "")]
    if notas and sin_dato:
        avisos.append("Columnas de la base que el consolidado no trae y quedaron vacías: " + ", ".join(sin_dato))
    muestra = {j: next((f[j] for _, f in reversed(base.filas) if f[j] not in (None, "")), None) for j in origen}
    for j in origen:
        if muestra[j] is None and base.norm[j] == "enlace":
            muestra[j] = "http"  # la app escribe ENLACE con la dirección completa
    # HORA B se repite como ya está escrita («1:00 p. m.», una hora de Excel…).
    escrita = next((f[base.i_hora] for _, f in reversed(base.filas) if boletin_de(f[base.i_hora]) == k[1]), None)
    if escrita is None:
        texto, hora = HORAS[k[1]]
        escrita = hora if isinstance(muestra.get(base.i_hora), datetime.time) else texto
    filas = []
    for nota in notas:
        fila = [None] * len(base.encabezado)
        for j, c in origen.items():
            fila[j] = _valor(nota, c, muestra[j])
        fila[base.i_hora] = escrita
        filas.append(fila)
    return filas


def _sin_repetidas(base: _Base, k: Clave, notas: List[dict], avisos: List[str]) -> List[dict]:
    """Quita las notas que ya están en la base en otro boletín."""
    otras = {id_texto(f[base.i_id]) for _, f in base.filas if base.clave(f) != k}
    repetidas = [id_texto(n["ID Noticia"]) for n in notas if id_texto(n["ID Noticia"]) in otras]
    if repetidas:
        avisos.append(f"{len(repetidas)} notas ya estaban en la base en otro boletín y no se repitieron: "
                      + _lista(repetidas))
    return [n for n in notas if id_texto(n["ID Noticia"]) not in otras]


def _clasificacion(base: _Base, fila: list) -> tuple:
    return tuple(_norm(fila[j]) for j, h in enumerate(base.norm)
                 if EQUIVALENTES.get(h, h) in ("Tono_IA", "Subtema_IA", "tono ia", "subtema ia", "tipo", "genero"))


def agregar(datos: bytes, nombre: str, k: Clave, notas: List[dict], ids_consolidado: set) -> Resultado:
    """Pone las notas del boletín `k` al final de la base.

    `notas`: las que van al Power BI, {columna de la app: valor}. `ids_consolidado`: todas
    las del consolidado, también duplicadas y No aplica, para saber qué filas de la base
    salieron de él."""
    base, avisos = _Base(datos, nombre), []
    hoja = _Hoja(datos, base)
    ultima = base.filas[-1][0] if base.filas else 1
    if base.filas and not base.ids()[-1]:
        raise ErrorBase(f"la fila {ultima} de {nombre} tiene contenido pero no ID. "
                        "Borra lo que haya debajo de la última nota")
    if hoja.ultima_con_contenido() > ultima:
        raise ErrorBase(f"hay celdas con contenido o fórmulas debajo de la última nota de {nombre} "
                        f"(fila {hoja.ultima_con_contenido()}). Bórralas")

    previas = [(num, f) for num, f in base.filas if base.clave(f) == k]
    nuevas = _filas_nuevas(base, k, _sin_repetidas(base, k, notas, avisos), avisos)

    antes = {id_texto(f[base.i_id]): _clasificacion(base, f) for _, f in previas}
    despues = {id_texto(f[base.i_id]): _clasificacion(base, f) for f in nuevas}
    faltan = [f for f in nuevas if id_texto(f[base.i_id]) not in antes]
    cambian = [i for i, c in despues.items() if i in antes and antes[i] != c]
    # Una nota que no está en el consolidado la puso el usuario a mano: se respeta.
    sobran = [i for i in antes if i not in despues and i in ids_consolidado]
    if not faltan and not cambian and not sobran:
        return Resultado(None, 0, 0, avisos)

    inicio, escribir, reemplazadas = ultima + 1, faltan, 0
    if previas and (cambian or sobran):
        primera = previas[0][0]
        al_final = [num for num, _ in previas] == list(range(primera, ultima + 1))
        if al_final and set(antes) <= ids_consolidado and not hoja.tiene_formulas(primera):
            inicio, escribir, reemplazadas = primera, nuevas, len(previas)
            avisos.append(f"Se corrigieron {len(cambian + sobran)} notas de este boletín en la base: "
                          + _lista(cambian + sobran))
        else:
            avisos.append("Estas notas ya estaban en la base y no se cambiaron, porque hay otras filas debajo o "
                          "notas puestas a mano. Corrígelas o bórralas tú en la base: " + _lista(cambian + sobran))
    if not escribir and not reemplazadas:
        return Resultado(None, 0, 0, avisos)

    calculadas = hoja.otras_calculadas()
    if calculadas:
        avisos.append("Estas hojas tienen fórmulas o tablas dinámicas y se recalculan al abrir la base en Excel: "
                      + ", ".join(calculadas) + ". Si el Power BI las lee, ábrela, actualízalas y guárdala antes.")
    nuevo = hoja.con_filas(inicio, escribir, avisos)
    esperado = [id_texto(f[base.i_id]) for num, f in base.filas if num < inicio] + \
               [id_texto(f[base.i_id]) for f in escribir]
    try:
        comprobado = _Base(nuevo, nombre)
    except ErrorBase as exc:
        raise ErrorBase(f"la copia de {nombre} no pasó la comprobación ({exc})") from exc
    if comprobado.ids() != esperado or comprobado.encabezado != base.encabezado:
        raise ErrorBase(f"la copia de {nombre} no pasó la comprobación: no coinciden las notas")
    return Resultado(nuevo, len(faltan), reemplazadas, avisos)


def filas_para_pegar(datos: bytes, nombre: str, k: Clave, notas: List[dict]) -> tuple:
    """(libro con las filas del boletín, cuántas son, rango, avisos).

    `datos` es una copia de la base: da el orden de las columnas, el formato de la última
    nota y los ID ya cargados. El libro no lleva encabezado y se abre con las filas
    seleccionadas: copiar y pegar en la primera fila vacía de la base."""
    base, avisos = _Base(datos, nombre), []
    filas = _filas_nuevas(base, k, _sin_repetidas(base, k, notas, avisos), avisos)
    wb = openpyxl.Workbook()
    wb.epoch = base.epoca
    ws = wb.active
    ws.title = "Pegar al final de la base"
    if not filas:
        return wb, 0, "", avisos
    modelo = {}
    if base.filas:
        origen = openpyxl.load_workbook(io.BytesIO(datos), read_only=True)
        hoja = origen[base.hoja]
        hoja.reset_dimensions()
        ultima = base.filas[-1][0]
        modelo = {c.column: c for c in next(hoja.iter_rows(min_row=ultima, max_row=ultima), ())
                  if getattr(c, "has_style", False)}
    tiempo = (datetime.datetime, datetime.date, datetime.time)
    for i, fila in enumerate(filas, start=1):
        for j, v in enumerate(fila, start=1):
            c = ws.cell(i, j)
            texto = v.texto if isinstance(v, Enlace) else v
            c.value = ILLEGAL_CHARACTERS_RE.sub("", texto)[:32767] if isinstance(texto, str) else texto
            if isinstance(texto, str):
                c.data_type = "s"  # un título que empieza por «=» no es una fórmula
            m = modelo.get(j)
            formato = c.number_format
            if m is not None:
                c.font, c.fill, c.border = copy.copy(m.font), copy.copy(m.fill), copy.copy(m.border)
                c.alignment = copy.copy(m.alignment)
                if not isinstance(texto, tiempo) or isinstance(m.value, tiempo):
                    formato = m.number_format
            if isinstance(texto, tiempo) and formato in ("General", "yyyy-mm-dd", "yyyy-mm-dd h:mm:ss"):
                formato = "h:mm AM/PM" if isinstance(texto, datetime.time) else "dd/mm/yyyy"
            c.number_format = formato
            if isinstance(v, Enlace):
                c.hyperlink = v.url
    rango = f"A1:{get_column_letter(len(base.encabezado))}{len(filas)}"
    ws.sheet_view.selection[0].activeCell, ws.sheet_view.selection[0].sqref = "A1", rango
    return wb, len(filas), rango, avisos


def claves(ruta: Path) -> set:
    """Boletines que ya están en la base."""
    base = _Base(ruta.read_bytes(), ruta.name)
    return {base.clave(f) for _, f in base.filas} - {None}


def _lista(ids) -> str:
    ids = list(ids)
    return ", ".join(ids[:15]) + (f" y {len(ids) - 15} más" if len(ids) > 15 else "")


# ----------------------------------------------------------------------
# El archivo por dentro (xlsx = zip con un XML por hoja)
# ----------------------------------------------------------------------
_FILA = re.compile(r"<row\b[^>]*?(?:/>|>.*?</row>)", re.S)
_CELDA = re.compile(r"<c\b([^>]*?)(?:/>|>(.*?)</c>)", re.S)
# Lo que en el esquema de Excel va después de <hyperlinks>.
_TRAS_ENLACES = re.compile(r"<(?:printOptions|pageMargins|pageSetup|headerFooter|rowBreaks|colBreaks|"
                           r"mc:AlternateContent|customProperties|cellWatches|ignoredErrors|smartTags|drawing|legacyDrawing|"
                           r"legacyDrawingHF|picture|oleObjects|controls|webPublishItems|tableParts|extLst)\b"
                           r"|</worksheet>")


def _atributo(etiqueta: str, nombre: str) -> Optional[str]:
    m = re.search(rf'(?:^|\s){re.escape(nombre)}="([^"]*)"', etiqueta)
    return unescape(m.group(1), {"&quot;": '"', "&apos;": "'"}) if m else None


def _con_ultima_fila(ref: str, fila: int) -> str:
    """A1:S100 -> A1:S<fila> (también con $)."""
    return re.sub(r"(:\$?[A-Z]+\$?)\d+$", lambda m: m.group(1) + str(fila), ref)


class _Hoja:
    def __init__(self, datos: bytes, base: _Base):
        self.zip = zipfile.ZipFile(io.BytesIO(datos))
        self.base = base
        self.cambios: Dict[str, str] = {}
        libro = self._leer("xl/workbook.xml")
        hojas = re.findall(r"<sheet\b[^>]*>", libro)
        # openpyxl solo cuenta las hojas de cálculo; se busca por nombre.
        etiqueta = next((h for h in hojas if _atributo(h, "name") == base.hoja), None)
        rid = _atributo(etiqueta, "r:id") if etiqueta else None
        self.n_hoja = hojas.index(etiqueta) if etiqueta else -1
        destino = self._relaciones("xl/workbook.xml").get(rid)
        if not destino:
            raise ErrorBase("no se reconoce la estructura interna del Excel. Ábrelo, guárdalo como .xlsx y repite")
        self.ruta = destino
        self.xml = self._leer(self.ruta)
        self.filas = [(int(_atributo(m.group(0).split(">", 1)[0], "r") or 0), m) for m in _FILA.finditer(self.xml)]
        numeros = [n for n, _ in self.filas]
        if not numeros or 0 in numeros or numeros != sorted(set(numeros)):
            raise ErrorBase("no se reconoce la estructura interna del Excel. Ábrelo, guárdalo como .xlsx y repite")

    def _leer(self, parte: str) -> str:
        if parte in self.cambios:
            return self.cambios[parte]
        try:
            return self.zip.read(parte).decode("utf-8")
        except (KeyError, UnicodeDecodeError) as exc:
            raise ErrorBase(f"no se reconoce la estructura interna del Excel ({parte})") from exc

    @staticmethod
    def _ruta_rels(parte: str) -> str:
        carpeta, archivo = posixpath.split(parte)
        return f"{carpeta}/_rels/{archivo}.rels"

    def _relaciones(self, parte: str) -> Dict[str, str]:
        rels = self._ruta_rels(parte)
        if rels not in self.zip.namelist():
            return {}
        res = {}
        for r in re.findall(r"<Relationship\b[^>]*>", self._leer(rels)):
            destino = _atributo(r, "Target") or ""
            if _atributo(r, "TargetMode") != "External":
                destino = destino.lstrip("/") if destino.startswith("/") else \
                    posixpath.normpath(posixpath.join(posixpath.dirname(parte), destino))
            res[_atributo(r, "Id")] = destino
        return res

    # -- consultas -----------------------------------------------------
    def ultima_con_contenido(self) -> int:
        for n, m in reversed(self.filas):
            if re.search(r"<v>[^<]|<f\b|<is\b", m.group(0)):
                return n
        return 0

    def tiene_formulas(self, desde: int) -> bool:
        return any("<f" in m.group(0) for n, m in self.filas if n >= desde)

    def otras_calculadas(self) -> List[str]:
        """Otras hojas con fórmulas o tablas dinámicas: guardan el último valor que calculó Excel."""
        rels = self._relaciones("xl/workbook.xml")
        res = []
        for h in re.findall(r"<sheet\b[^>]*>", self._leer("xl/workbook.xml")):
            parte = rels.get(_atributo(h, "r:id"))
            if parte and parte != self.ruta and parte in self.zip.namelist():
                if re.search(rb"<f\b", self.zip.read(parte)) or \
                        any("/pivotTables/" in f"/{d}" for d in self._relaciones(parte).values()):
                    res.append(_atributo(h, "name"))
        return res

    def _estilos(self, fila: int) -> Tuple[Dict[str, str], List[str]]:
        """Estilo de cada columna en `fila`, y columnas con fórmula."""
        texto = next((m.group(0) for n, m in self.filas if n == fila), "")
        estilos, formulas = {}, []
        for m in _CELDA.finditer(texto):
            col = re.match(r"[A-Z]+", _atributo(m.group(1), "r") or "")
            if col:
                if _atributo(m.group(1), "s"):
                    estilos[col.group(0)] = _atributo(m.group(1), "s")
                if "<f" in (m.group(2) or ""):
                    formulas.append(col.group(0))
        return estilos, formulas

    def _estilo_fecha(self) -> str:
        """Agrega al libro un estilo de fecha corta y devuelve su número."""
        xml = self._leer("xl/styles.xml")
        m = re.search(r'<cellXfs count="(\d+)"([^>]*)>', xml)
        if not m:
            raise ErrorBase("no se reconocen los formatos del Excel")
        n = int(m.group(1))
        fin = xml.index("</cellXfs>")
        self.cambios["xl/styles.xml"] = (
            xml[:m.start()] + f'<cellXfs count="{n + 1}"{m.group(2)}>' + xml[m.end():fin]
            + '<xf numFmtId="14" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>' + xml[fin:])
        return str(n)

    # -- escritura -----------------------------------------------------
    def con_filas(self, inicio: int, filas: List[list], avisos: List[str]) -> bytes:
        """El archivo con `filas` a partir de la fila `inicio`; lo que hubiera desde ahí se quita."""
        estilos, formulas = self._estilos(inicio - 1) if inicio > 2 else ({}, [])
        ultimo = next((f for n, f in self.base.filas if n == inicio - 1), [None] * len(self.base.encabezado))
        if formulas:
            nombres = [self.base.encabezado[j].strip() for j in range(len(self.base.encabezado))
                       if get_column_letter(j + 1) in formulas]
            if nombres:
                avisos.append("Estas columnas tienen fórmula en la base y no se copió a las filas nuevas: "
                              + ", ".join(nombres))
        estilo_fecha = None
        epoca = CALENDAR_MAC_1904 if self.base.epoca == CALENDAR_MAC_1904 else CALENDAR_WINDOWS_1900
        salida, enlaces = [], []
        for num, fila in enumerate(filas, start=inicio):
            celdas = []
            for j, v in enumerate(fila):
                col = get_column_letter(j + 1)
                ref, s = f"{col}{num}", estilos.get(col)
                if isinstance(v, Enlace):
                    enlaces.append((ref, v.url))
                    v = v.texto
                if isinstance(v, (datetime.datetime, datetime.date, datetime.time)):
                    if not isinstance(ultimo[j], (datetime.datetime, datetime.date, datetime.time)):
                        # La última nota no tiene ahí una fecha: su formato no sirve.
                        estilo_fecha = estilo_fecha or self._estilo_fecha()
                        s = estilo_fecha
                    v = to_excel(v, epoca)
                at = f' r="{ref}"' + (f' s="{s}"' if s else "")
                if v is None or v == "":
                    if s:
                        celdas.append(f"<c{at}/>")
                elif isinstance(v, bool):
                    celdas.append(f'<c{at} t="b"><v>{int(v)}</v></c>')
                elif isinstance(v, (int, float)):
                    celdas.append(f"<c{at}><v>{v!r}</v></c>")
                else:
                    t = escape(ILLEGAL_CHARACTERS_RE.sub("", str(v))[:32767])
                    celdas.append(f'<c{at} t="inlineStr"><is><t xml:space="preserve">{t}</t></is></c>')
            salida.append(f'<row r="{num}">' + "".join(celdas) + "</row>")

        final = inicio + len(filas) - 1
        corte = next((m.start() for n, m in self.filas if n >= inicio), self.filas[-1][1].end())
        cola = self.filas[-1][1].end()
        cabeza, pie = self.xml[:corte], self.xml[cola:]
        cabeza = re.sub(r'(<dimension ref=")([^"]+)(")',
                        lambda m: m.group(1) + _con_ultima_fila(m.group(2), final) + m.group(3), cabeza, count=1)
        pie = self._pie(pie, inicio, final, enlaces, avisos)
        self.cambios[self.ruta] = cabeza + "".join(salida) + pie
        self._tablas(inicio, final, avisos)
        return self._comprimir()

    def _pie(self, pie: str, inicio: int, final: int, enlaces: list, avisos: List[str]) -> str:
        """Lo que va después de las filas: filtro de la hoja e hipervínculos."""
        m = re.search(r'<autoFilter ref="([^"]+)"', pie)
        if m:
            nuevo = _con_ultima_fila(m.group(1), final)
            pie = pie[:m.start(1)] + nuevo + pie[m.end(1):]
            libro = self._leer("xl/workbook.xml")

            def filtro(d):
                if _atributo(d.group(1), "localSheetId") != str(self.n_hoja):
                    return d.group(0)
                return d.group(1) + _con_ultima_fila(d.group(2), final) + d.group(3)
            self.cambios["xl/workbook.xml"] = re.sub(
                r'(<definedName\b[^>]*name="_xlnm\._FilterDatabase"[^>]*>)([^<]*)(</definedName>)', filtro, libro)
        # Los enlaces de filas que se reemplazan apuntarían a otra nota.
        pie = re.sub(r"<hyperlink\b[^>]*?(?:/>|></hyperlink>)",
                     lambda h: "" if int(re.search(r"(\d+)$", _atributo(h.group(0), "ref")).group(1)) >= inicio
                     else h.group(0), pie)
        pie = re.sub(r"<hyperlinks\s*>\s*</hyperlinks>|<hyperlinks\s*/>", "", pie)
        if enlaces and pie.count("<hyperlink ") + len(enlaces) > MAX_ENLACES:
            avisos.append("La base llegó al máximo de hipervínculos de Excel: las notas nuevas quedan sin ellos.")
            enlaces = []
        if enlaces:
            rels = self._ruta_rels(self.ruta)
            xml = self._leer(rels) if rels in self.zip.namelist() else \
                f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="{NS_REL}"></Relationships>'
            xml = re.sub(r"(<Relationships\b[^>]*?)\s*/>", r"\1></Relationships>", xml)
            usados = [int(x) for x in re.findall(r'\bId="rId(\d+)"', xml)]
            n = max(usados, default=0)
            nuevas, marcas = [], []
            for ref, url in enlaces:
                n += 1
                nuevas.append(f'<Relationship Id="rId{n}" Type="{NS_R}/hyperlink" Target={quoteattr(url)} '
                              'TargetMode="External"/>')
                marcas.append(f'<hyperlink xmlns:r="{NS_R}" ref="{ref}" r:id="rId{n}"/>')
            self.cambios[rels] = xml.replace("</Relationships>", "".join(nuevas) + "</Relationships>")
            if "</hyperlinks>" in pie:
                pie = pie.replace("</hyperlinks>", "".join(marcas) + "</hyperlinks>", 1)
            else:
                # Un formato condicional puede llevar dentro su propio <extLst>.
                previos = ("</customSheetViews>", "</mergeCells>", "</conditionalFormatting>", "</dataValidations>")
                desde = max(pie.rfind(t) + len(t) if t in pie else 0 for t in previos)
                i = _TRAS_ENLACES.search(pie, desde).start()
                pie = pie[:i] + "<hyperlinks>" + "".join(marcas) + "</hyperlinks>" + pie[i:]
        return pie

    def _tablas(self, inicio: int, final: int, avisos: List[str]) -> None:
        """Extiende la tabla de Excel de las notas: Power BI puede estar leyendo la tabla y no la hoja."""
        for parte in self._relaciones(self.ruta).values():
            if not re.fullmatch(r"xl/tables/[^/]+\.xml", parte):
                continue
            xml = self._leer(parte)
            ref = _atributo(re.search(r"<table\b[^>]*>", xml).group(0), "ref") or ""
            m = re.fullmatch(r"[A-Z]+(\d+):[A-Z]+(\d+)", ref)
            if not m or m.group(1) != "1":
                continue
            if re.search(r'totalsRowCount="[1-9]', xml):
                raise ErrorBase("la tabla de la base tiene fila de totales: quítala para poder agregar notas al final")
            if int(m.group(2)) < inicio - 1:
                avisos.append(f"La tabla de Excel de la base terminaba en la fila {m.group(2)}, antes de la última "
                              "nota: se extendió hasta el final.")
            self.cambios[parte] = xml.replace(f'ref="{ref}"', f'ref="{_con_ultima_fila(ref, final)}"')

    def _comprimir(self) -> bytes:
        for parte, contenido in self.cambios.items():
            try:
                ElementTree.fromstring(contenido.encode("utf-8"))
            except ElementTree.ParseError as exc:
                raise ErrorBase(f"el resultado no quedó bien formado ({parte}: {exc})") from exc
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for info in self.zip.infolist():
                contenido = self.cambios.pop(info.filename, None)
                z.writestr(info, self.zip.read(info.filename) if contenido is None else contenido.encode("utf-8"),
                           compress_type=zipfile.ZIP_DEFLATED)
            for nombre, contenido in self.cambios.items():
                z.writestr(nombre, contenido.encode("utf-8"))
        return out.getvalue()
