# -*- coding: utf-8 -*-
"""v4.67: correcciones del dossier de la 1 p.m. del 2026-12-05.

1. Editorial y Opinión => TIPO Opinión de terceros, aunque el modelo diga
   Institucional por una cita del alcalde (editorial de El Tiempo «Bogotá,
   por buen camino»). No toca Ranking ni los subtemas fijos.
2. La guía trae los casos reales del día como ejemplos de referencia.
El modelo se reemplaza por una función falsa: no se llama a ninguna API.
"""
import pipeline
import clasificador_ia as ci
from test_clasificador_ia import CLIENTE, ModeloFalso, _leer, _nota, _xlsx


def _clasificar(extra):
    filas = [_nota(int(k), "Nota " + k) for k in extra]
    salida, _ = ci.clasificar_xlsx(_xlsx(filas), CLIENTE, guia="GUIA",
                                   llamar=ModeloFalso(respuestas_extra=extra))
    ws, h = _leer(salida)
    return {str(ws.cell(r, h["ID Noticia"]).value): (ws.cell(r, h["TIPO"]).value,
                                                     ws.cell(r, h["GÉNERO"]).value)
            for r in range(2, ws.max_row + 1)}


def test_editorial_y_opinion_van_como_opinion_de_terceros():
    out = _clasificar({
        "1": {"tipo": "Institucional", "genero": "Editorial"},
        "2": {"tipo": "Información general", "genero": "Opinión"},
        "3": {"tipo": "Institucional", "genero": "Noticia"},
    })
    assert out["1"] == ("Opinión de terceros", "Editorial")
    assert out["2"] == ("Opinión de terceros", "Opinión")
    assert out["3"] == ("Institucional", "Noticia")


def test_ranking_y_subtemas_fijos_conservan_tipo():
    out = _clasificar({
        "1": {"tipo": "Ranking", "genero": "Editorial"},
        "2": {"subtema": "Entorno Gustavo Petro", "tipo": "Institucional", "genero": "Noticia"},
        # v1.61: la skill pide Opinión de terceros en toda columna de opinión,
        # aunque sea Foto, Entorno Gustavo Petro o Aspirantes Alcaldía.
        "3": {"subtema": "Entorno Gustavo Petro", "tipo": "Información general", "genero": "Opinión"},
        "4": {"subtema": "Foto", "tipo": "Información general", "genero": "Opinión"},
    })
    assert out["1"][0] == "Ranking"
    assert out["2"][0] == "Información general"
    assert out["3"] == out["4"] == ("Opinión de terceros", "Opinión")


def test_regla_haiku_editorial_tambien_es_opinion_de_terceros():
    r = {"Tipo de Medio": "Internet", "Web Ext": "https://www.eltiempo.com/opinion/editorial/x",
         "URL Nota": "https://www.eltiempo.com/opinion/editorial/x",
         "Sección - Programa": "Editorial", "GÉNERO": "Noticia", "TIPO": "Institucional",
         "Autor - Conductor": ""}
    pipeline.aplicar_opinion_haiku([r], "Secretaría General")
    assert (r["GÉNERO"], r["TIPO"]) == ("Editorial", "Opinión de terceros")


def test_guia_trae_los_casos_del_dia():
    guia = ci._cargar_guia()
    for fragmento in ("instruyó a la Policía de Bogotá priorizar",
                      "Puesto de Mando Unificado",
                      "Bogotá, por buen camino",
                      "La crítica va contra Enel",
                      "Alcaldía y Dimayor denuncian a hincha racista",
                      "Pico y placa en Bogotá durante diciembre"):
        assert fragmento in guia, fragmento
