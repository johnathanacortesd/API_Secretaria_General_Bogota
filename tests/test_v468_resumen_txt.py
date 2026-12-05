# -*- coding: utf-8 -*-
"""v4.68 (app v1.60): txt de resumen del boletín sobre el consolidado + las
notas nuevas, sin duplicadas. El modelo se reemplaza por una función falsa."""
import io
from datetime import datetime

import openpyxl
import pytest

import resumen_boletin as R

ENC = ["ID Noticia", "Medio", "CPE", "Tono_IA", "Subtema_IA", "texto", "FECHA INFORME",
       "HORA B", "ID duplicada"]


def _xlsx(filas):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(ENC)
    for f in filas:
        ws.append([f.get(c) for c in ENC])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _n(idn, tono, sub, cpe=100, hora="1:00 p.m.", dup=None, texto="texto"):
    return {"ID Noticia": idn, "Medio": "M", "CPE": cpe, "Tono_IA": tono, "Subtema_IA": sub,
            "texto": texto, "FECHA INFORME": datetime(2026, 12, 5), "HORA B": hora,
            "ID duplicada": dup}


CONS = _xlsx([_n(1, "Positivo", "Entrega del Bronx", texto="Recuperación de La Milla"),
              _n(2, "Positivo", "Entrega del Bronx"),
              _n(3, "Negativo", "Quejas de vecinos de Villemar"),
              _n(4, "Duplicada", "-", dup=1)])
NUEVAS = _xlsx([_n(2, "Neutro", "Otro nombre"),            # ya está en el consolidado: gana el consolidado
                _n(5, "Positivo", "Festival Salsa al Parque 2026", cpe=900),
                _n(6, "Neutro", "Pico y placa en Bogotá", cpe=50),
                _n(7, "Positivo", "Festival Salsa al Parque 2026", dup=5),
                _n(8, "Positivo", "Nota de las 6", hora="6:00 p.m.")])


def test_cuenta_consolidado_y_nuevas_sin_duplicadas():
    notas, boletin = R.notas_del_boletin(NUEVAS, CONS)
    assert boletin == "1pm"
    assert sorted(f["id"] for f in notas) == ["1", "2", "3", "5", "6"]
    assert next(f for f in notas if f["id"] == "2")["subtema"] == "Entrega del Bronx"


def test_texto_formato_y_nombre():
    r = R.generar_resumen(NUEVAS, CONS)
    assert r["nombre"] == "Resumen_Secretaria_General_20261205_1pm.txt"
    assert r["total"] == 5
    # 3 positivas de 5 = 60,0 % con coma y espacio antes de %
    assert "registró un tono positivo del 60,0 %, principalmente por las noticias sobre " \
           "entrega del Bronx." in r["texto"]
    # empate a 1 nota: gana el de mayor CPE (Salsa al Parque, 900)
    assert r["texto"].strip().endswith(
        "se centró en noticias sobre Festival Salsa al Parque 2026 y quejas de vecinos de Villemar.")
    assert "%" in r["texto"] and "60,0%" not in r["texto"]


def test_boletin_de_las_6_no_incluye_las_de_la_1():
    seis = _xlsx([_n(8, "Positivo", "Nota de las 6", hora="6:00 p.m.")])
    notas, boletin = R.notas_del_boletin(seis, CONS)
    assert boletin == "6pm" and [f["id"] for f in notas] == ["8"]


def test_frases_del_modelo_y_verificacion_de_cifras():
    def bueno(system, user, tool):
        return {"principal": "la entrega del Bronx, con la recuperación de La Milla",
                "hecho_2": "el festival Salsa al Parque 2026", "hecho_3": "el pico y placa en Bogotá"}
    r = R.generar_resumen(NUEVAS, CONS, llamar=bueno)
    assert r["redaccion"] == "modelo"
    assert "noticias sobre la entrega del Bronx, con la recuperación de La Milla." in r["texto"]

    def inventa(system, user, tool):  # cifra que no está en las notas
        return {"principal": "la entrega del Bronx con 4.000 visitantes",
                "hecho_2": "el festival", "hecho_3": "el pico y placa"}
    r = R.generar_resumen(NUEVAS, CONS, llamar=inventa)
    assert r["redaccion"] == "subtemas" and "4.000" not in r["texto"]

    def falla(system, user, tool):
        raise RuntimeError("sin red")
    assert R.generar_resumen(NUEVAS, CONS, llamar=falla)["redaccion"] == "subtemas"


def test_sin_notas_validas():
    with pytest.raises(ValueError):
        R.generar_resumen(_xlsx([_n(1, "Duplicada", "-", dup=9)]))


def test_horas_y_porcentaje():
    assert R.boletin_de("1:00 p.m.") == "1pm"
    assert R.boletin_de("6:00 p. m.") == "6pm"
    assert R.boletin_de("18:00") == "6pm"
    assert R.porcentaje(54.8) == "54,8 %"
