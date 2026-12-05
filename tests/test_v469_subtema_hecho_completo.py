# -*- coding: utf-8 -*-
"""v4.69: un hecho que avanza durante el día se nombra completo, no por el
ángulo de la primera nota (caso del profesor Juan Cubillos, 2026-12-05)."""
import re

import clasificador_ia as ci


def test_guia_trae_la_regla_del_hecho_completo():
    guia = ci._cargar_guia()
    seccion_subtema = guia.split("## 3. Subtema", 1)[1].split("## 4.", 1)[0]
    assert "Un hecho que avanza durante el día se nombra completo" in seccion_subtema
    assert "Ataque y muerte del profesor Juan Cubillos" in seccion_subtema


def test_ejemplos_usan_el_nombre_del_caso():
    guia = ci._cargar_guia()
    # El nombre viejo solo puede aparecer en «Errores que no hay que repetir».
    ejemplos = guia.split("**Errores que no hay que repetir**", 1)[0]
    assert "Captura de atacantes del profesor Juan Cubillos" not in ejemplos
    assert re.search(r"→ \*\*Positivo / Ataque y muerte del profesor Juan Cubillos /", ejemplos)
