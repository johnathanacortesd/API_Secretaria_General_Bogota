# -*- coding: utf-8 -*-
"""v1.61: boletín en un solo comando (boletin_automatico.py) y reglas de la
skill que faltaban en la app: No aplica, Opinión sobre los subtemas fijos y
tema principal del txt coherente con el tono. El modelo es una función falsa y
las hojas de Google no se leen: no se llama a ninguna API."""
import datetime
import io
import json
import os
import re
import zipfile

import openpyxl
import pytest

import base_power_bi as A
import boletin_automatico as B
import clasificador_ia as ci
import resumen_boletin as R
from test_clasificador_ia import CLIENTE, ModeloFalso, _leer, _nota, _xlsx

AHORA = datetime.datetime(2026, 12, 31, 13, 5, 0)  # 1:05 p.m.: la app diría «6:00 p.m.»
CUERPO = ("La Alcaldía de Bogotá entregó un nuevo colegio en Bosa. El alcalde Carlos Fernando Galán "
          "dijo que beneficiará a 1.500 estudiantes. La obra costó 40.000 millones de pesos.")


class Modelo(ModeloFalso):
    """ModeloFalso que además redacta el txt."""

    def __call__(self, system, user, tool):
        if tool["name"] == "registrar_frases_resumen":
            self.llamadas.append((tool["name"], user))
            return {"principal": "la entrega del colegio", "hecho_2": "el segundo hecho", "hecho_3": "el tercer hecho"}
        return super().__call__(system, user, tool)


def _descarga(ruta, notas):
    """xlsx como el del programa: (id, título, medio, url[, menciones])."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["NoticiaId", "Fecha", "Medio", "Tipo de Medio", "Título", "CuerpoEs", "URL Nota",
               "Menciones - Empresa", "CPE"])
    for n in notas:
        idn, titulo, medio, url = n[:4]
        ws.append([idn, "31/12/2026", medio, "Internet", titulo, CUERPO, url,
                   n[4] if len(n) > 4 else "Alcaldía de Bogotá", 1000])
    ruta.parent.mkdir(parents=True, exist_ok=True)
    wb.save(ruta)
    _fechar(ruta, AHORA)
    return ruta


def _fechar(ruta, momento):
    os.utime(ruta, (momento.timestamp(), momento.timestamp()))


@pytest.fixture
def cfg(tmp_path):
    base = tmp_path / "secretaria bogota"
    base.mkdir()
    return {"carpeta": base, "entrada": tmp_path / "programa" / "Análisis", "excluir_analizadas": True,
            "base_power_bi": tmp_path / "Plantilla" / "Base, boletín SGB diario.xlsx",
            "copia_base": None, "enlace": "https://ejemplo.co/informe"}


def _procesar(cfg, nombre="1pm", modelo=None, **kw):
    kw.setdefault("ahora", AHORA)
    return B.procesar(cfg, nombre, llamar=modelo, decir=lambda _m: None, **kw)


def _tabla(ruta):
    ws, h = _leer(ruta.read_bytes())
    return [{n: ws.cell(f, c).value for n, c in h.items()} for f in range(2, ws.max_row + 1)]


NOTAS = [(101, "Colegio en Bosa", "El Tiempo", "https://a.co/colegio#fotos"),
         (102, "Colegio en Bosa", "El Tiempo", "https://a.co/colegio#fotos"),
         (103, "Partido en Europa", "Semana", "https://b.co/partido"),
         (104, "Pico y placa", "Infobae", "https://c.co/pico")]
EXTRA = {"101": {"tono": "Positivo", "subtema": "Entrega de colegio en Bosa"},
         "103": {"tono": "No aplica", "subtema": "Otro nombre", "motivo": "No hay mención"},
         "104": {"subtema": "Pico y placa en Bogotá", "dudoso": True, "motivo": "duda"}}


def test_proceso_completo(cfg):
    _descarga(cfg["entrada"] / "programa.xlsx", NOTAS)
    res = _procesar(cfg, modelo=Modelo(EXTRA))
    carpeta = cfg["carpeta"] / "31-12-2026" / "1pm"
    cons = carpeta / "Consolidado_Secretaria_General_20261231_1pm.xlsx"
    assert res["consolidado"] == cons and cons.exists()
    filas = {f["ID Noticia"]: f for f in _tabla(cons)}
    assert set(filas) == {101, 102, 103, 104}
    # El boletín pedido manda, aunque se corra a la 1:05 p.m.
    assert {f["HORA B"] for f in filas.values()} == {"1:00 p.m."}
    assert {f["FECHA INFORME"] for f in filas.values()} == {datetime.datetime(2026, 12, 31)}
    assert (filas[102]["Tono_IA"], filas[102]["ID duplicada"]) == ("Duplicada", 101)
    assert [filas[103][c] for c in B.CLASIFICACION] == ["No aplica", "Cont relacionado", "-", "-"]
    # txt con las notas que cuentan (1 positiva de 2)
    assert "tono positivo del 50,0 %" in (carpeta / "Resumen_Secretaria_General_20261231_1pm.txt").read_text("utf-8")
    # lista por revisar, fuera de la vista de la skill
    rev = _tabla_libre(res["revisar"])
    assert {(r["ID Noticia"], r["Qué revisar"]) for r in rev} == {(103, "No aplica: confirmar"), (104, "Caso dudoso")}
    ws, h = _leer(cons.read_bytes())
    for r in rev:
        assert ws.cell(r["Fila en el consolidado"], h["ID Noticia"]).value == r["ID Noticia"]
    assert res["revisar"].parent.name == "por revisar"
    # la carpeta es del programa: la descarga sigue ahí, pero no se vuelve a procesar
    assert [p.name for p in cfg["entrada"].iterdir()] == ["programa.xlsx"]
    with pytest.raises(B.ErrorBoletin, match="No hay descargas de hoy"):
        _procesar(cfg, modelo=Modelo(EXTRA))
    # la base del Power BI espera a la revisión
    assert "base" not in res and not cfg["base_power_bi"].exists()


def _tabla_libre(ruta):
    filas = list(openpyxl.load_workbook(ruta).active.iter_rows(values_only=True))
    return [dict(zip(filas[0], f)) for f in filas[1:]]


def test_enlaces_y_formatos_llegan_iguales_al_consolidado(cfg):
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    ws, h = _leer(_procesar(cfg, modelo=Modelo(EXTRA))["consolidado"].read_bytes())
    fila = next(f for f in range(2, ws.max_row + 1) if ws.cell(f, h["ID Noticia"]).value == 101)
    web = ws.cell(fila, h["Web Ext"])
    assert web.value == "https://a.co/colegio#fotos"
    assert (web.hyperlink.target, web.hyperlink.location) == ("https://a.co/colegio", "fotos")
    assert ws.cell(fila, h["FECHA INFORME"]).number_format == "dd/mm/yyyy"
    assert ws.cell(1, h["Título"]).font.bold
    assert ws.column_dimensions["S"].width == pytest.approx(55, abs=1)  # Link Ext, vecina de la R (15)


def test_segundo_archivo_agrega_al_final_y_respeta_lo_corregido(cfg):
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    res = _procesar(cfg, modelo=Modelo(EXTRA))
    wb = openpyxl.load_workbook(res["consolidado"])
    ws = wb.active
    h = {c.value: c.column for c in ws[1]}
    fila = next(f for f in range(2, ws.max_row + 1) if ws.cell(f, h["ID Noticia"]).value == 104)
    ws.cell(fila, h["Tono_IA"]).value = "Negativo"  # corrección a mano
    wb.save(res["consolidado"])
    antes = _tabla(res["consolidado"])
    _descarga(cfg["entrada"] / "b.xlsx", [NOTAS[3], (201, "A primera por título", "Caracol", "https://d.co/x")])
    modelo = Modelo()
    res = _procesar(cfg, modelo=modelo)
    despues = _tabla(res["consolidado"])
    assert despues[:4] == antes
    assert [f["ID Noticia"] for f in despues[4:]] == [201]
    assert (res["agregadas"], res["omitidas_id"]) == (1, 1)
    clasificadas = [u for n, u in modelo.llamadas if n == "registrar_clasificacion"]
    assert len(clasificadas) == 1 and "Entrega de colegio en Bosa" in clasificadas[0]
    assert "Cont relacionado" not in clasificadas[0]


def test_las_6_no_repite_la_1_y_detecta_sus_duplicadas(cfg):
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    _procesar(cfg, modelo=Modelo(EXTRA))
    _descarga(cfg["entrada"] / "b.xlsx", [NOTAS[0], (301, "Otro título", "Infobae", "https://c.co/pico/"),
                                          (302, "Nueva de la tarde", "Semana", "https://b.co/tarde")])
    res = _procesar(cfg, "6pm", modelo=Modelo(), ahora=AHORA.replace(hour=18, minute=10))
    filas = {f["ID Noticia"]: f for f in _tabla(res["consolidado"])}
    assert res["consolidado"].name == "Consolidado_Secretaria_General_20261231_6pm.xlsx"
    assert set(filas) == {301, 302}
    assert (filas[301]["Tono_IA"], filas[301]["ID duplicada"]) == ("Duplicada", 104)
    assert filas[302]["HORA B"] == "6:00 p.m."


def test_nota_con_varias_menciones_entra_una_vez(cfg):
    _descarga(cfg["entrada"] / "a.xlsx", [(101, "Nota", "El Tiempo", "https://a.co/1", "Alcaldía de Bogotá;IDU")])
    res = _procesar(cfg, modelo=Modelo())
    assert [f["ID Noticia"] for f in _tabla(res["consolidado"])] == [101]


def test_consolidado_abierto_en_excel_se_guarda_como_v2(cfg, monkeypatch):
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS[:1])
    primero = _procesar(cfg, modelo=Modelo(EXTRA))["consolidado"]
    real = os.replace

    def bloqueado(a, b):
        if str(b) == str(primero):
            raise PermissionError("abierto")
        return real(a, b)
    monkeypatch.setattr(B.os, "replace", bloqueado)
    _descarga(cfg["entrada"] / "b.xlsx", NOTAS[3:])
    res = _procesar(cfg, modelo=Modelo(EXTRA))
    assert res["consolidado"].name.endswith("_1pm_v2.xlsx")
    assert [f["ID Noticia"] for f in _tabla(res["consolidado"])] == [101, 104]
    assert len(_tabla(primero)) == 1
    assert any("abierto en Excel" in a for a in res["avisos"])
    assert not list(primero.parent.glob("~tmp_*"))


def test_nota_que_el_modelo_omite_queda_pendiente_y_se_completa(cfg):
    class Omite(Modelo):
        def __call__(self, system, user, tool):
            r = super().__call__(system, user, tool)
            if tool["name"] == "registrar_clasificacion":
                r["notas"] = [n for n in r["notas"] if n["id"] != "104"]
            return r
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    res = _procesar(cfg, modelo=Omite(EXTRA))
    assert res["pendientes"] == ["104"]
    assert 104 not in {f["ID Noticia"] for f in _tabla(res["consolidado"])}
    modelo = Modelo(EXTRA)
    res = _procesar(cfg, modelo=modelo)
    enviadas = json.loads(modelo.llamadas[0][1].split("# Notas a clasificar\n", 1)[1])
    assert [n["id"] for n in enviadas] == ["104"]
    assert res["agregadas"] == 1 and not res["pendientes"]


def test_si_falla_la_ia_no_cambia_nada(cfg):
    def falla(system, user, tool):
        raise RuntimeError("sin saldo")
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    with pytest.raises(RuntimeError):
        _procesar(cfg, modelo=falla)
    assert not list(cfg["carpeta"].iterdir())  # ni carpeta del día ni registro: se puede repetir


def test_notas_ya_analizadas_y_archivo_que_no_es_dossier(cfg):
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS[:2])
    res = _procesar(cfg, modelo=Modelo(), ids_analizados={"101", "102"})
    assert (res["ya_analizadas"], res["agregadas"]) == (2, 0)
    wb = openpyxl.Workbook()
    wb.active.append(["Factura", "Valor"])
    wb.save(cfg["entrada"] / "factura.xlsx")
    _fechar(cfg["entrada"] / "factura.xlsx", AHORA + datetime.timedelta(minutes=5))
    with pytest.raises(B.ErrorBoletin, match="no parece un dossier"):
        _procesar(cfg, modelo=Modelo())


def test_comparar_con_un_dia_revisado(cfg):
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    cons = _procesar(cfg, modelo=Modelo(EXTRA))["consolidado"]
    antes = cons.read_bytes()
    modelo = Modelo({**EXTRA, "104": {"tono": "Negativo", "subtema": "Pico y placa en Bogotá"}})
    r = B.comparar(cons, modelo, decir=lambda _m: None)
    assert r["notas"] == 3  # sin la duplicada
    assert r["pct"]["Tono_IA"] == pytest.approx(200 / 3) and r["pct"]["Subtema_IA"] == 100
    assert [(d["ID Noticia"], d["Revisado"], d["IA"]) for d in _tabla_libre(r["archivo"])] == [(104, "Neutro", "Negativo")]
    assert cons.read_bytes() == antes


def test_config_con_rutas_de_windows(tmp_path):
    base = tmp_path / "secretaria bogota"
    base.mkdir()
    ini = tmp_path / "boletin_config.ini"
    ini.write_text(f"[boletin]\ncarpeta = \"{base}\"\nentrada = C:\\programa\\Análisis\n"
                   "base_power_bi = Z:\\nuevo\\100%\\Base, boletín.xlsx\nenlace = https://x.co/-a\n"
                   "[remoto]\nenlace = otro\n",
                   encoding="utf-8-sig")
    c = B.leer_config(ini)
    assert c["carpeta"] == base and str(c["entrada"]) == "C:\\programa\\Análisis"
    assert str(c["base_power_bi"]) == "Z:\\nuevo\\100%\\Base, boletín.xlsx" and c["enlace"] == "https://x.co/-a"
    ini.write_text("[boletin]\ncarpeta = /no/existe\n", encoding="utf-8")
    with pytest.raises(B.ErrorBoletin, match="No existe la carpeta"):
        B.leer_config(ini)
    ejemplo = (B.RAIZ / "boletin_config.ejemplo.ini").read_text(encoding="utf-8")
    assert "[boletin]" in ejemplo


def test_linea_de_comandos_sin_clave(cfg, tmp_path, monkeypatch, capsys):
    ini = tmp_path / "c.ini"
    ini.write_text(f"[boletin]\ncarpeta = {cfg['carpeta']}\nentrada = {cfg['entrada']}\n"
                   "excluir_analizadas = no\n", encoding="utf-8")
    monkeypatch.setattr(B, "ahora_bogota", lambda: AHORA)
    monkeypatch.setattr(B, "leer_secretos", lambda: {"REGIONES_CSV_URL": "x", "INTERNET_CSV_URL": "x",
                                                     "ANTHROPIC_API_KEY": ""})
    monkeypatch.setattr(B, "leer_mapa", lambda url, nombre: {})
    assert B.main(["1pm", "--config", str(ini)]) == 2  # no existe la carpeta de descargas
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    assert B.main(["1pm", "--config", str(ini)]) == 0
    salida = capsys.readouterr().out
    assert "corre la skill" in salida and "Dossier limpio" in salida
    assert B.main(["1pm", "--actualizar", "--config", str(ini)]) == 2  # aún no hay consolidado


def test_configuracion_de_ejemplo_se_lee(tmp_path):
    texto = (B.RAIZ / "boletin_config.ejemplo.ini").read_text("utf-8")
    ini = tmp_path / "boletin_config.ini"
    ini.write_text(re.sub(r"(?m)^carpeta = .*$", lambda m: f"carpeta = {tmp_path}", texto), encoding="utf-8")
    c = B.leer_config(ini)
    assert c["copia_base"] and c["base_power_bi"] is None and c["entrada"] == tmp_path / "entrada"


# ---------------------------------------------------------------- descargas del programa
def test_solo_toma_la_ultima_descarga_de_hoy(cfg):
    viejo = _descarga(cfg["entrada"] / "ayer.xlsx", [(1, "Vieja", "El Tiempo", "https://a.co/v")])
    _fechar(viejo, AHORA - datetime.timedelta(days=1))
    with pytest.raises(B.ErrorBoletin, match="El último es ayer.xlsx, del 30-12-2026"):
        B.ultima_descarga(cfg, AHORA.date())
    _fechar(_descarga(cfg["entrada"] / "manana.xlsx", NOTAS[:1]), AHORA - datetime.timedelta(hours=3))
    _descarga(cfg["entrada"] / "mediodia.xlsx", NOTAS[3:])
    res = _procesar(cfg, modelo=Modelo(EXTRA))
    assert [f["ID Noticia"] for f in _tabla(res["consolidado"])] == [104]
    assert any("manana.xlsx" in a and "ayer" not in a for a in res["avisos"])
    res = _procesar(cfg, modelo=Modelo(EXTRA))  # repetir la opción toma la que faltaba
    assert [f["ID Noticia"] for f in _tabla(res["consolidado"])] == [104, 101]
    # el programa vuelve a generar un archivo con el mismo nombre: es una descarga nueva
    _fechar(_descarga(cfg["entrada"] / "mediodia.xlsx", NOTAS[2:3]), AHORA + datetime.timedelta(minutes=9))
    assert B.ultima_descarga(cfg, AHORA.date())[0].name == "mediodia.xlsx"


# ---------------------------------------------------------------- base del Power BI
CAB_BASE = ["ID", "FECHA", "NOMBRE DE MEDIO", "REGIÓN", "TIPO DE MEDIO", "SECCIÓN", "TÍTULO", " CARACTERES ",
            "CPE", " AUDIENCIA ", " TIER ", "IMPACTO", "TEMA", "TIPO", "GÉNERO", "ENLACE", "FECHA INFORME",
            "HORA B", "OBSERVACIÓN"]


def _base(ruta, dias=((29, 0), (29, 1), (30, 0), (30, 1)), hora=("1:00 p. m.", "6:00 p. m."), fecha=lambda d: d,
          enlace="Link", tabla=True, vacias=3):
    """Base como la del usuario: encabezados reales de «Base, boletín SGB», otra hoja, tabla o
    filtro, formato condicional, hipervínculos y filas vacías con formato debajo."""
    import xlsxwriter
    ruta.parent.mkdir(parents=True, exist_ok=True)
    wb = xlsxwriter.Workbook(str(ruta))
    otra = wb.add_worksheet("Tablas & notas")
    otra.write_formula("A1", "=COUNTA('Mes actual'!A:A)-1", None, 4)
    ws = wb.add_worksheet("Mes actual")
    f_fecha = wb.add_format({"num_format": "dd/mm/yyyy", "border": 1})
    f_hora = wb.add_format({"num_format": "h:mm AM/PM", "border": 1})
    f = wb.add_format({"border": 1, "font_name": "Arial"})
    for j, h in enumerate(CAB_BASE):
        ws.write(0, j, h, f)

    def pon(r, j, v):
        if isinstance(v, datetime.time):
            ws.write_datetime(r, j, v, f_hora)
        elif isinstance(v, datetime.datetime):
            ws.write_datetime(r, j, v, f_fecha)
        elif v == "Link":
            ws.write_url(r, j, f"https://viejo.co/{r}", f, "Link")
        elif isinstance(v, str):
            ws.write_string(r, j, v, f)
        else:
            ws.write(r, j, v, f)
    for i, (d, h) in enumerate(dias, start=1):
        dia = datetime.datetime(2026, 12, d)
        for j, v in enumerate([i, dia, "El Tiempo", "Bogotá", "Prensa", "Bogotá", f"Vieja {i}", 1200, 5000, 100, 1,
                               "Positivo", "Tema viejo", "Institucional", "Noticia", enlace, fecha(dia), hora[h], "a mano"]):
            pon(i, j, v)
    ult = len(dias)
    for r in range(ult + 1, ult + 1 + vacias):
        for j in range(len(CAB_BASE)):
            ws.write_blank(r, j, None, f)
    if tabla:
        ws.add_table(0, 0, max(ult, 1), len(CAB_BASE) - 1, {"name": "BaseSGB", "columns": [
            {"header": h, "header_format": f} for h in CAB_BASE]})
    else:
        ws.autofilter(0, 0, ult, len(CAB_BASE) - 1)
    ws.conditional_format("I2:I999", {"type": "data_bar", "data_bar_2010": True})
    ws.data_validation("L2:L999", {"validate": "list", "source": ["Positivo", "Neutro", "Negativo"]})
    ws.set_landscape()
    ws.set_header("Boletín")
    wb.close()
    return ruta


def _hoja(ruta, hoja="Mes actual"):
    filas = list(openpyxl.load_workbook(ruta)[hoja].iter_rows(values_only=True))
    return [dict(zip(filas[0], f)) for f in filas[1:]]


def _un_boletin(cfg, nombre="1pm", notas=NOTAS, extra=EXTRA, archivo="a.xlsx"):
    _descarga(cfg["entrada"] / archivo, notas)
    res = _procesar(cfg, nombre, modelo=Modelo(extra))
    return res["boletin"]


def _actualizar(cfg, bol):
    return B.actualizar(cfg, bol, ahora=AHORA)


def _corregir(bol, idn, **campos):
    wb = openpyxl.load_workbook(bol.consolidado())
    ws = wb.active
    h = {c.value: c.column for c in ws[1]}
    fila = next(f for f in range(2, ws.max_row + 1) if ws.cell(f, h["ID Noticia"]).value == idn)
    for c, v in campos.items():
        ws.cell(fila, h[c]).value = v
    wb.save(bol.consolidado())


def test_agrega_al_final_de_la_base_y_no_cambia_lo_demas(cfg):
    base = _base(cfg["base_power_bi"])
    antes, viejas = base.read_bytes(), _hoja(base)[:4]
    res = _actualizar(cfg, _un_boletin(cfg))
    assert (res["base"]["agregadas"], res["base"]["reemplazadas"]) == (2, 0)
    filas = _hoja(base)
    assert filas[:4] == viejas and [f["ID"] for f in filas[4:]] == [101, 104]  # sin filas vacías en medio
    n = filas[4]
    assert (n["NOMBRE DE MEDIO"], n["IMPACTO"], n["TEMA"]) == ("El Tiempo", "Positivo", "Entrega de colegio en Bosa")
    assert n["HORA B"] == "1:00 p. m."  # escrita como en la base, para no partir el segmentador en dos
    assert n["FECHA INFORME"] == datetime.datetime(2026, 12, 31) and n["OBSERVACIÓN"] is None
    assert any("OBSERVACIÓN" in a for a in res["avisos"])
    assert any("Tablas & notas" in a and "Mes actual" not in a for a in res["avisos"])  # otra hoja con fórmulas
    ws = openpyxl.load_workbook(base)["Mes actual"]
    assert ws.tables["BaseSGB"].ref == ws.tables["BaseSGB"].autoFilter.ref == "A1:S7"
    assert (ws["Q6"].number_format, ws["C6"].font.name, ws["C6"].border.left.style) == ("dd/mm/yyyy", "Arial", "thin")
    assert ws["P3"].hyperlink.target == "https://viejo.co/2"
    # solo cambian la hoja, su tabla y sus enlaces; lo demás queda byte por byte
    a, b = zipfile.ZipFile(io.BytesIO(antes)), zipfile.ZipFile(base)
    cambian = {x for x in b.namelist() if x not in a.namelist() or a.read(x) != b.read(x)}
    assert cambian <= {"xl/worksheets/sheet2.xml", "xl/worksheets/_rels/sheet2.xml.rels", "xl/tables/table1.xml"}
    xml = b.read("xl/worksheets/sheet2.xml").decode()
    assert "<dataBar" in xml and "<dataValidation " in xml and "x14:dataBar" in xml and "Boletín" in xml
    # respaldo idéntico al de antes
    (copia,) = (cfg["carpeta"] / "respaldo base Power BI").iterdir()
    assert copia.read_bytes() == antes


def test_repetir_el_paso_no_duplica_ni_reescribe(cfg):
    base = _base(cfg["base_power_bi"])
    bol = _un_boletin(cfg)
    _actualizar(cfg, bol)
    antes = base.read_bytes()
    res = _actualizar(cfg, bol)
    assert (res["base"]["agregadas"], res["base"]["reemplazadas"]) == (0, 0) and base.read_bytes() == antes


def test_corregir_el_ultimo_boletin_reemplaza_sus_filas(cfg):
    base = _base(cfg["base_power_bi"])
    bol = _un_boletin(cfg, notas=NOTAS + [(105, "Otra", "Semana", "https://b.co/otra")])
    _actualizar(cfg, bol)
    _corregir(bol, 101, Tono_IA="Neutro")
    _corregir(bol, 105, Tono_IA="No aplica", Subtema_IA="Cont relacionado")
    res = _actualizar(cfg, bol)
    filas = _hoja(base)
    assert [(f["ID"], f["IMPACTO"]) for f in filas[4:]] == [(101, "Neutro"), (104, "Neutro")]
    assert any("Se corrigieron 2 notas" in a and "101" in a and "105" in a for a in res["avisos"])
    ws = openpyxl.load_workbook(base)["Mes actual"]
    assert ws.tables["BaseSGB"].ref == "A1:S7" and ws.max_row == 7


def test_boletin_con_filas_debajo_o_notas_a_mano_no_se_reemplaza(cfg):
    base = _base(cfg["base_power_bi"])
    una = _un_boletin(cfg)
    _actualizar(cfg, una)
    seis = _un_boletin(cfg, "6pm", [(302, "Tarde", "Semana", "https://b.co/tarde")], {}, "b.xlsx")
    _actualizar(cfg, seis)
    _corregir(una, 104, Tono_IA="Negativo")
    antes = base.read_bytes()
    res = _actualizar(cfg, una)
    assert base.read_bytes() == antes and any("Corrígelas" in a and "104" in a for a in res["avisos"])
    # una nota puesta a mano al final, con el mismo boletín, tampoco se pierde
    wb = openpyxl.load_workbook(base)
    ws = wb["Mes actual"]
    ws.append([777, None, "A mano"] + [None] * 8 + ["Neutro", "X", None, None, None, datetime.datetime(2026, 12, 31), "6:00 p. m."])
    wb.save(base)
    _corregir(seis, 302, Tono_IA="Negativo")
    res = _actualizar(cfg, seis)
    assert [f["ID"] for f in _hoja(base)][-2:] == [302, 777]
    assert any("302" in a and "777" not in a for a in res["avisos"] if "Corrígelas" in a)


def test_tipos_de_dato_de_la_base(cfg):
    """Horas de Excel, fecha como texto y ENLACE con la dirección completa; hoja con filtro y sin tabla."""
    base = _base(cfg["base_power_bi"], dias=((30, 0),), hora=(datetime.time(13), datetime.time(18)),
                 fecha=lambda d: d.strftime("%d/%m/%Y"), enlace="https://x.co/1", tabla=False, vacias=0)
    _actualizar(cfg, _un_boletin(cfg, "6pm"))
    n = _hoja(base)[1]
    assert (n["FECHA INFORME"], n["HORA B"]) == ("31/12/2026", datetime.time(18))
    assert n["ENLACE"] == "https://a.co/colegio#fotos"
    wb = openpyxl.load_workbook(base)
    assert wb["Mes actual"].auto_filter.ref == "A1:S4" and wb["Mes actual"]["R3"].number_format == "h:mm AM/PM"
    libro = zipfile.ZipFile(base).read("xl/workbook.xml").decode()
    assert "$A$1:$S$4</definedName>" in libro


def test_base_recien_vaciada_solo_con_encabezado(cfg):
    base = _base(cfg["base_power_bi"], dias=(), vacias=0)
    res = _actualizar(cfg, _un_boletin(cfg))
    n = _hoja(base)[0]
    assert (n["ID"], n["FECHA INFORME"], n["HORA B"]) == (101, datetime.datetime(2026, 12, 31), "1:00 p.m.")
    assert res["base"]["agregadas"] == 2


def test_hipervinculos_nuevos_en_la_columna_enlace():
    datos = io.BytesIO()
    from pathlib import Path
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        ruta = _base(Path(d) / "b.xlsx")
        datos = ruta.read_bytes()
    nota = {"ID Noticia": 9, "Medio": "Radio & TV <1>", "Título": "=no es fórmula \x07", "CPE": 12.5,
            "Link Nota": A.Enlace("Link", "https://n.co/?a=1&b=\"2\"#z"), "Tono_IA": "Neutro", "Subtema_IA": "T",
            "FECHA INFORME": datetime.datetime(2026, 12, 31), "HORA B": "1:00 p.m."}
    r = A.agregar(datos, "b.xlsx", (datetime.date(2026, 12, 31), "1pm"), [nota], {"9"})
    ws = openpyxl.load_workbook(io.BytesIO(r.datos))["Mes actual"]
    assert (ws["P6"].value, ws["P6"].hyperlink.target) == ("Link", 'https://n.co/?a=1&b="2"#z')
    assert (ws["C6"].value, ws["G6"].value, ws["G6"].data_type, ws["I6"].value) == \
        ("Radio & TV <1>", "=no es fórmula ", "s", 12.5)
    xml = zipfile.ZipFile(io.BytesIO(r.datos)).read("xl/worksheets/sheet2.xml").decode()
    assert xml.count("<hyperlinks>") == 1 and xml.index("</dataValidations>") < xml.index("<hyperlinks>") < xml.index("<pageMargins")
    # sin hipervínculos previos se crea el bloque en el lugar correcto, no dentro del formato condicional
    sin = _base_sin_enlaces()
    r = A.agregar(sin, "b.xlsx", (datetime.date(2026, 12, 31), "1pm"),
                  [dict(nota)], {"9"})
    xml = zipfile.ZipFile(io.BytesIO(r.datos)).read("xl/worksheets/sheet2.xml").decode()
    assert xml.index("</dataValidations>") < xml.index("<hyperlinks>") < xml.index("<pageMargins")


def _base_sin_enlaces():
    from pathlib import Path
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        return _base(Path(d) / "b.xlsx", enlace="ver").read_bytes()


@pytest.mark.parametrize("caso, mensaje", [("abierto", "está abierto en Excel"), ("contenido", "debajo de la última nota"),
                                           ("otro", "no tiene ninguna hoja"), ("falta", "No se encuentra"),
                                           ("bloqueado", "está abierto en Excel"), ("cambio", "Alguien guardó")])
def test_ante_la_duda_no_toca_la_base(cfg, monkeypatch, caso, mensaje):
    base = cfg["base_power_bi"]
    _base(base)
    bol = _un_boletin(cfg)
    if caso == "abierto":
        base.with_name("~$" + base.name).write_bytes(b"x")
    elif caso == "contenido":
        wb = openpyxl.load_workbook(base)
        wb["Mes actual"]["I12"] = "=SUM(I2:I5)"
        wb.save(base)
    elif caso == "otro":
        openpyxl.Workbook().save(base)
    elif caso == "falta":
        base.rename(base.with_name("x.xlsx"))
    elif caso == "bloqueado":
        monkeypatch.setattr(B.os, "replace", lambda a, b: (_ for _ in ()).throw(PermissionError("x")))
    elif caso == "cambio":
        real = A.agregar

        def lento(*a):
            r = real(*a)
            _fechar(base, AHORA + datetime.timedelta(minutes=1))
            return r
        monkeypatch.setattr(B.base_bi, "agregar", lento)
    antes = base.read_bytes() if base.exists() else None
    with pytest.raises(B.ErrorBoletin, match=mensaje):
        _actualizar(cfg, bol)
    assert (base.read_bytes() if base.exists() else None) == antes
    assert not list(base.parent.glob("~tmp_*")) and not list(bol.carpeta.glob("Mensaje_*"))


def test_flujo_con_la_skill_y_mensaje(cfg):
    """Sin clave de API: limpia, la skill deja el consolidado y el txt, y se actualiza la base."""
    base = _base(cfg["base_power_bi"])
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    res = _procesar(cfg)
    (dossier,) = res["limpios"]
    bol = res["boletin"]
    assert dossier.parent == bol.carpeta
    assert dossier.name.startswith("Dossier_Secretaria_General_de_la_Alcaldia_de_Bogota_")
    with pytest.raises(B.ErrorBoletin, match="Primero hay que clasificar"):
        _actualizar(cfg, bol)
    clasificado, _ = ci.clasificar_xlsx(dossier.read_bytes(), CLIENTE, llamar=Modelo(EXTRA), guia="GUIA")
    bol.ruta_consolidado().write_bytes(clasificado)
    bol.txt.write_text("Un tono positivo del 50,0 %, texto de la skill.", encoding="utf-8")
    res = _actualizar(cfg, bol)
    assert [f["ID"] for f in _hoja(base)][4:] == [101, 104]
    assert "texto de la skill" in bol.txt.read_text("utf-8")
    assert res["mensaje"].read_text("utf-8") == res["texto_mensaje"]
    bol.txt.write_text("Un tono neutro del 90,0 %.", encoding="utf-8")
    assert any("no cuadra" in a for a in _actualizar(cfg, bol)["avisos"])


def test_base_en_otro_equipo_deja_filas_para_pegar(cfg, capsys):
    """La copia de la base es solo plantilla: orden de columnas, formatos e ID ya cargados."""
    copia = _base(cfg["base_power_bi"])
    cfg.update(copia_base=copia, base_power_bi=None)
    antes = copia.read_bytes()
    bol = _un_boletin(cfg, notas=NOTAS + [(2, "Ya en la base", "Semana", "https://b.co/ya"),
                                          (106, "Otra nota", "Semana", "https://b.co/f")])
    res = _actualizar(cfg, bol)
    assert copia.read_bytes() == antes and "base" not in res
    p = res["pegar"]
    assert (p["notas"], p["rango"], p["ruta"].parent.name) == (3, "A1:S3", "para pegar")
    ws = openpyxl.load_workbook(p["ruta"]).active
    # sin encabezado, en el orden del consolidado y sin duplicadas, No aplica ni notas ya cargadas
    ids = [f[0] for f in ws.iter_rows(values_only=True)]
    assert sorted(ids) == [101, 104, 106]
    assert ids == [i for i in (f["ID Noticia"] for f in _tabla(bol.consolidado())) if i in ids]
    fila = dict(zip(CAB_BASE, ws[ids.index(101) + 1]))
    assert (fila["IMPACTO"].value, fila["TEMA"].value) == ("Positivo", "Entrega de colegio en Bosa")
    assert (fila["FECHA INFORME"].value, fila["FECHA INFORME"].number_format) == \
        (datetime.datetime(2026, 12, 31), "dd/mm/yyyy")
    assert (fila["HORA B"].value, fila["TEMA"].font.name) == ("1:00 p. m.", "Arial")
    # Link Nota trae solo la palabra «Link»: la dirección sale de Web Ext
    assert (fila["ENLACE"].value, fila["ENLACE"].hyperlink.target) == ("Link", "https://a.co/colegio#fotos")
    # un título que empieza por «=» se pega como texto
    wb, n, rango, _ = A.filas_para_pegar(antes, "b.xlsx", bol.clave, [{"ID Noticia": 9, "Título": "=1+1 \x07"}])
    assert (n, rango, wb.active["G1"].value, wb.active["G1"].data_type) == (1, "A1:S1", "=1+1 ", "s")
    assert ws.sheet_view.selection[0].sqref == "A1:S3"
    assert res["texto_mensaje"] and any("ya estaban en la base" in a and "2" in a for a in res["avisos"])
    B._informe(res)
    assert "FILAS PARA PEGAR: 3 (A1:S3)" in capsys.readouterr().out
    # repetirlo avisa, porque pegar dos veces duplicaría el boletín
    assert any("borra allá" in a for a in _actualizar(cfg, bol)["avisos"])
    # a las 6 se avisa si la 1 p.m. se quedó sin preparar
    seis = _un_boletin(cfg, "6pm", [(302, "Tarde", "Semana", "https://b.co/tarde")], {}, "b.xlsx")
    assert not any("1 p.m." in a for a in _actualizar(cfg, seis)["avisos"])
    p["ruta"].unlink()
    assert any("1 p.m." in a for a in _actualizar(cfg, seis)["avisos"])


@pytest.mark.parametrize("caso, mensaje", [("sin_config", "Falta «copia_base»"), ("falta", "Copia ahí una vez"),
                                           ("otro", "no tiene ninguna hoja"), ("bloqueado", "Cierra en Excel")])
def test_filas_para_pegar_errores(cfg, monkeypatch, caso, mensaje):
    copia = _base(cfg["base_power_bi"])
    cfg.update(copia_base=None if caso == "sin_config" else copia, base_power_bi=None)
    bol = _un_boletin(cfg)
    if caso == "falta":
        copia.unlink()
    elif caso == "otro":
        openpyxl.Workbook().save(copia)
    elif caso == "bloqueado":
        monkeypatch.setattr(B.os, "replace", lambda a, b: (_ for _ in ()).throw(PermissionError("x")))
    with pytest.raises(B.ErrorBoletin, match=mensaje):
        _actualizar(cfg, bol)
    assert not B.ruta_pegar(bol).exists() and not list(bol.carpeta.glob("Mensaje_*"))


def test_carpeta_de_entrada_por_defecto_se_crea(cfg):
    cfg["entrada"] = cfg["carpeta"] / "entrada"
    with pytest.raises(B.ErrorBoletin, match="Deja ahí el xlsx"):
        B.ultima_descarga(cfg, AHORA.date())
    assert cfg["entrada"].is_dir()


def test_mensaje_igual_al_que_se_envia_hoy(tmp_path):
    bol = B.Boletin(tmp_path, datetime.date(2026, 12, 27), "1pm")
    assert B.mensaje(bol, "https://ejemplo.co/informe") == (
        "Buena tarde,\n\nCompartimos el informe del 27 de diciembre 2026, correspondiente al corte de "
        "jornada 1:00 p.m.\n\nEnlace: https://ejemplo.co/informe\n")
    assert "6:00 p.m." in B.mensaje(B.Boletin(tmp_path, datetime.date(2026, 1, 1), "6pm"), "")


# ---------------------------------------------------------------- reglas de la skill
def test_no_aplica_fuerza_los_cuatro_campos_y_no_cuenta():
    entrada = _xlsx([_nota(1, "Uno"), _nota(2, "Dos"), _nota(3, "Tres", texto="x" * 3000)])
    salida, res = ci.clasificar_xlsx(entrada, CLIENTE, guia="GUIA", llamar=ModeloFalso(respuestas_extra={
        "1": {"tono": "No aplica", "subtema": "Fútbol europeo"},
        "3": {"tono": "Neutro", "subtema": "Cont relacionado"}}))
    ws, h = _leer(salida)
    for fila in (2, 4):
        assert [ws.cell(fila, h[c]).value for c in B.CLASIFICACION] == ["No aplica", "Cont relacionado", "-", "-"]
    assert res["tonos"] == {"Neutro": 1} and res["subtemas_nuevos"] == ["Hecho 2"]
    assert [x["ID Noticia"] for x in res["no_aplica"]] == [1, 3] and not res["dudosos"]
    assert "solo leyó" in res["no_aplica"][1]["Motivo"] and "solo leyó" not in res["no_aplica"][0]["Motivo"]


def test_txt_explica_el_tono_con_un_subtema_de_ese_tono():
    def n(idn, tono, sub):
        return {"ID Noticia": idn, "CPE": 1, "Tono_IA": tono, "Subtema_IA": sub, "HORA B": "1:00 p.m."}
    notas = ([n(i, "Neutro", "Ataque y muerte del profesor") for i in range(3)]
             + [n(10 + i, "Positivo", s) for i, s in enumerate(["Salsa al Parque"] * 2 + ["Bronx", "Metro"])])
    texto = R.generar_resumen(_xlsx(notas))["texto"]
    assert "tono positivo del 57,1 %, principalmente por las noticias sobre salsa" in texto.lower()
    assert "se centró en noticias sobre ataque y muerte del profesor y " in texto


def test_guia_trae_las_reglas_de_la_skill():
    guia = ci._cargar_guia()
    for f in ("Cont relacionado", "Pronunciamiento sin gestión: Neutro", "Crítica con defensa de la Alcaldía: Neutro",
              "Campaña propia de una entidad: Positivo", "No Somos Una Cifra"):
        assert f in guia, f
