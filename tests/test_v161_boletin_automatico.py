# -*- coding: utf-8 -*-
"""v1.61: boletín en un solo comando (boletin_automatico.py) y reglas de la
skill que faltaban en la app: No aplica, Opinión sobre los subtemas fijos y
tema principal del txt coherente con el tono. El modelo es una función falsa y
las hojas de Google no se leen: no se llama a ninguna API."""
import datetime
import io
import json
import os

import openpyxl
import pytest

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
    return ruta


@pytest.fixture
def cfg(tmp_path):
    base = tmp_path / "secretaria bogota"
    base.mkdir()
    return {"carpeta": base, "entrada": base / "entrada", "patron": "*.xlsx", "excluir_analizadas": True,
            "excel_power_bi": base / "Power BI" / "Base_PowerBI_Secretaria.xlsx"}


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
    # Power BI: sin duplicadas ni No aplica, con las mismas columnas
    bi = _tabla(cfg["excel_power_bi"])
    assert sorted(f["ID Noticia"] for f in bi) == [101, 104]
    assert list(bi[0]) == list(filas[101])
    # txt con las notas que cuentan (1 positiva de 2)
    assert "tono positivo del 50,0 %" in (carpeta / "Resumen_Secretaria_General_20261231_1pm.txt").read_text("utf-8")
    # lista por revisar, fuera de la vista de la skill
    rev = _tabla_libre(res["revisar"])
    assert {(r["ID Noticia"], r["Qué revisar"]) for r in rev} == {(103, "No aplica: confirmar"), (104, "Caso dudoso")}
    ws, h = _leer(cons.read_bytes())
    for r in rev:
        assert ws.cell(r["Fila en el consolidado"], h["ID Noticia"]).value == r["ID Noticia"]
    assert res["revisar"].parent.name == "por revisar"
    # la descarga se conserva en procesados
    assert not list(cfg["entrada"].glob("*.xlsx")) and (cfg["entrada"] / "procesados" / "programa.xlsx").exists()


def _tabla_libre(ruta):
    filas = list(openpyxl.load_workbook(ruta).active.iter_rows(values_only=True))
    return [dict(zip(filas[0], f)) for f in filas[1:]]


def test_enlaces_y_formatos_llegan_iguales_al_power_bi(cfg):
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    _procesar(cfg, modelo=Modelo(EXTRA))
    ws, h = _leer(cfg["excel_power_bi"].read_bytes())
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
    assert [f["ID Noticia"] for f in _tabla(cfg["excel_power_bi"])] == [302]  # solo el boletín actual


def test_nota_con_varias_menciones_entra_una_vez(cfg):
    _descarga(cfg["entrada"] / "a.xlsx", [(101, "Nota", "El Tiempo", "https://a.co/1", "Alcaldía de Bogotá;IDU")])
    res = _procesar(cfg, modelo=Modelo())
    assert [f["ID Noticia"] for f in _tabla(res["consolidado"])] == [101]


def test_sin_modelo_deja_el_dossier_para_la_skill_y_luego_actualiza(cfg):
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    res = _procesar(cfg)
    (dossier,) = res["limpios"]
    assert dossier.parent == cfg["carpeta"] / "31-12-2026" / "1pm"
    assert dossier.name.startswith("Dossier_Secretaria_General_de_la_Alcaldia_de_Bogota_")
    assert not cfg["excel_power_bi"].exists() and "consolidado" not in res
    # la skill deja su consolidado y su txt; actualizar solo hace el Excel
    bol = res["boletin"]
    clasificado, _ = ci.clasificar_xlsx(dossier.read_bytes(), CLIENTE, llamar=Modelo(EXTRA), guia="GUIA")
    bol.ruta_consolidado().write_bytes(clasificado)
    bol.txt.write_text("Un tono positivo del 50,0 %, texto de la skill.", encoding="utf-8")
    avisos = []
    B.generar_salidas(cfg, bol, None, avisos)
    assert sorted(f["ID Noticia"] for f in _tabla(cfg["excel_power_bi"])) == [101, 104]
    assert "texto de la skill" in bol.txt.read_text("utf-8") and avisos == []
    bol.txt.write_text("Un tono neutro del 90,0 %.", encoding="utf-8")
    B.generar_salidas(cfg, bol, None, avisos)
    assert "no cuadra" in avisos[0] and "90,0" in bol.txt.read_text("utf-8")


def test_no_sobrescribe_un_excel_del_usuario(cfg):
    cfg["excel_power_bi"].parent.mkdir()
    wb = openpyxl.Workbook()
    wb.active["A1"] = "mi histórico"
    wb.save(cfg["excel_power_bi"])
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    res = _procesar(cfg, modelo=Modelo(EXTRA))
    assert openpyxl.load_workbook(cfg["excel_power_bi"]).active["A1"].value == "mi histórico"
    assert res["power_bi"][0].name == "Base_PowerBI_Secretaria_automatico.xlsx"
    assert any("no se tocó" in a for a in res["avisos"])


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


def test_power_bi_abierto_en_excel_avisa(cfg, monkeypatch):
    real = os.replace
    monkeypatch.setattr(B.os, "replace", lambda a, b: (_ for _ in ()).throw(PermissionError("x"))
                        if "PowerBI" in str(b) else real(a, b))
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    res = _procesar(cfg, modelo=Modelo(EXTRA))
    assert res["power_bi"] is None and res["consolidado"].exists()
    assert any("NO se actualizó" in a for a in res["avisos"])


def test_nota_que_el_modelo_omite_queda_pendiente_y_se_completa(cfg):
    class Omite(Modelo):
        def __call__(self, system, user, tool):
            r = super().__call__(system, user, tool)
            if tool["name"] == "registrar_clasificacion":
                r["notas"] = [n for n in r["notas"] if n["id"] != "104"]
            return r
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    res = _procesar(cfg, modelo=Omite(EXTRA))
    assert res["pendientes"] == ["104"] and (cfg["entrada"] / "a.xlsx").exists()
    assert 104 not in {f["ID Noticia"] for f in _tabla(res["consolidado"])}
    modelo = Modelo(EXTRA)
    res = _procesar(cfg, modelo=modelo)
    enviadas = json.loads(modelo.llamadas[0][1].split("# Notas a clasificar\n", 1)[1])
    assert [n["id"] for n in enviadas] == ["104"]
    assert res["agregadas"] == 1 and not res["pendientes"] and not (cfg["entrada"] / "a.xlsx").exists()


def test_si_falla_la_ia_no_cambia_nada(cfg):
    def falla(system, user, tool):
        raise RuntimeError("sin saldo")
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    with pytest.raises(RuntimeError):
        _procesar(cfg, modelo=falla)
    assert (cfg["entrada"] / "a.xlsx").exists()
    assert not (cfg["carpeta"] / "31-12-2026").exists()


def test_notas_ya_analizadas_y_archivo_que_no_es_dossier(cfg):
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS[:2])
    res = _procesar(cfg, modelo=Modelo(), ids_analizados={"101", "102"})
    assert (res["ya_analizadas"], res["agregadas"]) == (2, 0)
    wb = openpyxl.Workbook()
    wb.active.append(["Factura", "Valor"])
    wb.save(cfg["entrada"] / "factura.xlsx")
    with pytest.raises(B.ErrorBoletin, match="no parece un dossier"):
        _procesar(cfg, modelo=Modelo())
    assert (cfg["entrada"] / "factura.xlsx").exists()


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
    ini.write_text(f"[boletin]\ncarpeta = \"{base}\"\nexcel_power_bi = C:\\Users\\nuevo\\100%\\bi.xlsx\n",
                   encoding="utf-8-sig")
    c = B.leer_config(ini)
    assert c["carpeta"] == base and c["entrada"] == base / "entrada"
    assert str(c["excel_power_bi"]) == "C:\\Users\\nuevo\\100%\\bi.xlsx"
    ini.write_text("[boletin]\ncarpeta = /no/existe\n", encoding="utf-8")
    with pytest.raises(B.ErrorBoletin, match="No existe la carpeta"):
        B.leer_config(ini)
    ejemplo = (B.RAIZ / "boletin_config.ejemplo.ini").read_text(encoding="utf-8")
    assert "[boletin]" in ejemplo


def test_linea_de_comandos_sin_clave(cfg, tmp_path, monkeypatch, capsys):
    ini = tmp_path / "c.ini"
    ini.write_text(f"[boletin]\ncarpeta = {cfg['carpeta']}\nexcluir_analizadas = no\n", encoding="utf-8")
    monkeypatch.setattr(B, "leer_secretos", lambda: {"REGIONES_CSV_URL": "x", "INTERNET_CSV_URL": "x",
                                                     "ANTHROPIC_API_KEY": ""})
    monkeypatch.setattr(B, "leer_mapa", lambda url, nombre: {})
    assert B.main(["1pm", "--config", str(ini)]) == 2  # sin archivos en entrada
    _descarga(cfg["entrada"] / "a.xlsx", NOTAS)
    assert B.main(["1pm", "--config", str(ini)]) == 0
    salida = capsys.readouterr().out
    assert "corre la skill" in salida and "Dossier limpio" in salida
    assert B.main(["1pm", "--actualizar", "--config", str(ini)]) == 2  # aún no hay consolidado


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
