# Secretaría General de la Alcaldía de Bogotá — Limpieza y Análisis de Noticias

App Streamlit basada en **API_2_Grill v4.67**, adaptada a un solo cliente,
con una función nueva en la **v1.0**: **Resumen para informe** a partir de
un xlsx corregido.


### v1.61 — Boletín en un solo comando y reglas de la skill (2026-12-31)

- **`boletin_automatico.py`** (y `boletin.bat` para Windows): toma el xlsx
  más reciente de la carpeta del programa, lo limpia, lo clasifica, lo agrega
  al consolidado del boletín y escribe el txt y la lista de casos por revisar.
  Sin clave de API solo limpia y deja el dossier donde lo busca la skill.
- **Base del Power BI** (`base_power_bi.py`): con el consolidado revisado,
  prepara un xlsx con las filas listas para pegar al final de la base, sin
  Duplicadas ni No aplica, y escribe el mensaje del correo y WhatsApp. Si el
  equipo ve la base, puede agregarlas directamente sin cambiar lo demás.
- **`/boletin`** (`.claude/skills/boletin`): con el xlsx en la carpeta de
  entrada, Claude limpia, clasifica, para a que el usuario revise y entrega las
  filas para pegar y el mensaje.
  Instalación y uso en `AUTOMATIZACION.md`.
- La clasificación con IA de la app sigue ahora las reglas de la skill que le
  faltaban: **No aplica / Cont relacionado**, pronunciamiento sin gestión,
  crítica con defensa de la Alcaldía, campañas propias y tono de las notas
  mixtas según lo que predomina.
- Una columna de **Opinión** lleva TIPO Opinión de terceros aunque sea Foto,
  Entorno Gustavo Petro o Aspirantes Alcaldía.
- **txt de resumen:** el tema del primer párrafo es el de más notas del tono
  que se reporta, no el de más notas en general.

### v1.59 — Clasificación con IA: salidas estructuradas (2026-12-04)

- Corrige el error 400 «tool_choice: type "tool" and "any" are not supported
  for this model»: Claude Sonnet 5.5 no acepta forzar una herramienta. La
  clasificación ahora pide la respuesta con **salidas estructuradas**
  (`output_config.format` con `json_schema`, objetos con
  `additionalProperties: false`), que garantizan el formato sin herramientas.
- Si la respuesta queda cortada (`max_tokens`) o no es un JSON válido, se
  avisa y se entrega el archivo limpio, como cualquier otro error de la IA.
- `anthropic>=2.17.0` en requirements.txt (versión con `output_config`).

### v1.58 — Clasificación opcional de tono y subtema con IA (2026-12-04)

- Nuevo paso **3. Clasificación con IA (opcional)**, apagado por defecto. Si
  se activa, después de la limpieza **Claude Sonnet 5.5** (`claude-sonnet-5-5`)
  llena Tono_IA, Subtema_IA, TIPO y GÉNERO. Sin la casilla, la app hace lo mismo que antes (solo
  limpieza).
- El modelo lee cada nota (título, medio, texto y resumen) con
  `guia_clasificacion.md`: las reglas de Secretaría (reglas de tono, subtema, TIPO y GÉNERO, regla del alcalde, subtemas fijos Foto, Aspirantes Alcaldía y Entorno Gustavo Petro) y **ejemplos de referencia**
  tomados de consolidados ya revisados.
- **Consolidado del boletín (opcional):** si se sube, el modelo recibe los
  subtemas que ya existen ese día para repetir el mismo nombre en el mismo
  hecho; las notas cuyo ID ya está en el consolidado conservan su
  clasificación y se marcan como duplicadas las que repiten Medio y Web Ext.
- Al final, un pase de **unificación** junta los subtemas nuevos que son el
  mismo hecho y se **validan** en código: máximo 8 palabras (con un
  reintento para acortar), sin paréntesis, valores permitidos y subtemas
  fijos.
- Las duplicadas del archivo («ID duplicada») quedan Duplicada / - y no se
  envían al modelo.
- En resultados se ven la distribución de tonos, los subtemas nuevos, los
  unificados y los **casos dudosos** para revisar.
- Solo se escriben las columnas de clasificación (e «ID duplicada» en las
  duplicadas frente al consolidado); el resto de celdas, estilos e
  hipervínculos no cambia. Si la API falla, se entrega el archivo limpio y
  se avisa.
- Requiere `ANTHROPIC_API_KEY` en los secrets de Streamlit (paquete
  `anthropic`). Usa salidas estructuradas (`output_config.format`), porque Sonnet 5.5 no acepta forzar una herramienta. La guía va con caché de prompt para abaratar los lotes.
- Código: `clasificador_ia.py`; pruebas: `tests/test_clasificador_ia.py` y
  `tests/test_app_clasificacion_ia.py` (con un modelo simulado, sin llamar
  a la API).

### v1.57 — Lectura ágil de las notas ya analizadas (2026-11-28)

- De la hoja de notas ya analizadas (Google Sheets) se descarga **solo la
  columna ID** (consulta gviz de Google), no la hoja entera con todas sus
  columnas. Si esa consulta no responde, se usa la exportación completa de
  antes.
- La hoja se lee **en segundo plano** desde que empieza el proceso, a la
  vez que se carga la configuración y se lee el Excel.
- El reloj del panel ya no se queda en 00:01 mientras se espera la hoja, y
  la tabla «Tiempo por etapa» muestra cuánto tardó esa lectura.
- Nada más cambia: TIPO, GÉNERO, Tono_IA y Subtema_IA siguen saliendo vacíos.

### v1.56 — Inicio de la columna «texto» (2026-11-28)

- «texto» ya no empieza con guiones, espacios, «:» ni signos sueltos
  («- : la alcaldía…» → «La alcaldía…»).
- Solo la primera letra de la primera palabra va en mayúscula (también
  después de «¿», «¡», comillas o paréntesis); el resto del texto no cambia.

### v1.55 — Solo limpieza y detección de duplicados, sin IA ni APIs (2026-11-28)

- La app ya **no clasifica**: **Tono_IA, Subtema_IA, TIPO y GÉNERO salen
  vacíos** (también en las duplicadas, que se reconocen por «ID duplicada»).
  La inferencia se hace por fuera, en local. Tema_IA no se exporta.
- **No se llama a ninguna API** (ni OpenAI, ni Claude, ni Jev) ni se usan
  modelos PKL. Se quitaron de la interfaz el selector de motor, el criterio
  de tono, la lista de Temas, el modelo, los ajustes del análisis, la
  memoria de subtemas y «Retomar tono y subtema de la hoja».
- Todo lo demás sigue igual: lectura y normalización, regiones, menciones,
  **duplicados**, Link Nota / Streaming / Link Ext / Web Ext / Audio,
  **Contexto analizado** (mismas reglas locales por segmentos del cuerpo) y
  **texto**, formato del boletín (FECHA INFORME, HORA B y orden de columnas,
  con TIPO y GÉNERO vacíos), filtro de notas ya analizadas (Google Sheets),
  Prominencia opcional, historial y correo de auditoría.


### v1.54 — Todo subtema sobre Petro = «Entorno Gustavo Petro» (2026-11-25)

- El rótulo de los subtemas sobre Petro (`subtemas_politicos.petro_general`)
  pasa de «Entorno político» a **«Entorno Gustavo Petro»**, el mismo de Petro
  como alcalde.
- `aplicar_entorno_petro` ya no exime las filas marcadas como corrección
  manual: la hoja del boletín de la 1:00 p.m. traía «Crítica al expresidente
  Gustavo Petro» (nota 62163985) y, leída como corrección, quedaba así en el
  de las 6. Siguen exentas las notas cuyo subtema o titular nombran a un
  vocero («Galán responde a Petro…»).

### v1.53 — El subtema se construye desde el texto: nada de palabras sueltas ni extractos del titular (2026-11-25)

- **Guarda final** (`guarda_final_subtema_construido`, la última antes del
  Excel y de la memoria): un subtema con menos de 3 palabras de contenido
  («Militarización») o que es extracto del titular («Siglo siendo la casa
  del Congreso» de «El Capitolio Nacional un siglo siendo la casa del
  Congreso») se **reconstruye con IA desde el texto de la nota** (Haiku u
  OpenAI, según el motor), con un reintento que explica por qué se rechazó
  la propuesta. El nuevo rótulo pasa el validador de forma (3 a 7 palabras,
  sin verbo inicial, sin copia) y la fidelidad a cada fila; todas las
  filas que compartían el rótulo malo reciben el mismo. Nunca se recorta el
  titular. Exentos: correcciones manuales, rótulos políticos del perfil
  («Entorno político», «Entorno Gustavo Petro»), subtemas fijos y nombres
  propios de programas u obras. Lo que no se pueda reconstruir queda en el
  resumen (`subtemas_construidos_final.sobrevivientes`).
- La memoria de subtemas ya no guarda rótulos malos (la guarda corre antes).

### v1.52 — Operativos, allanamientos y acciones del Distrito = Positivo (2026-11-25)

Regla del usuario: los operativos, allanamientos y acciones de la Alcaldía
quedaban Neutro. Antes (v1.45) «operativos de control o de espacio público»
contaban como medida restrictiva; ya no.

- **Rúbrica del modelo** (`motor_haiku.RUBRICA_TONO`) y **criterio del perfil**
  (`criterio_custom`): son gestión (Positivo) los operativos de seguridad, de
  control o de espacio público, los allanamientos, capturas, incautaciones y
  sellamientos y la recuperación del espacio público, aunque la Alcaldía
  aparezca como fuente del operativo. También la respuesta con acción
  (proceso sancionatorio al contratista). Siguen Neutro las restricciones
  puras: pico y placa, cierres, decretos, alertas, prohibiciones y cortes.
- **Pase final** (`gestion_distrito_positiva`):
  - un operativo, allanamiento, captura o incautación en el titular sube si
    el cliente aparece en el cuerpo, aunque sea como fuente;
  - «refuerza», «nueva ruta de atención», «allanamiento», «sellamiento» y
    «operativo» cuentan como gestión;
  - «procedimiento/proceso sancionatorio» cuenta como respuesta con acción.

  En los dos dossieres del 2026-11-25 suben: operativo en Bosa (62149323),
  nueva ruta de atención a mujeres (62160430), IDU contra el contratista de
  Usaquén (62152616) y la red hospitalaria (62148830).
- **Petro como alcalde**: sigue con «Entorno Gustavo Petro» (decisión del
  usuario).

### v1.51 — Subtema sobre Petro = Entorno político; acción del alcalde en otra ciudad = Positivo (2026-11-25)

- **Petro** (`aplicar_entorno_petro`, perfil `subtemas_politicos.petro_general`):
  si el subtema final trata de Gustavo Petro («Defensa de Petro a
  congresista Estrada», «Crítica al expresidente Gustavo Petro»), la nota es
  **Neutro**, su subtema **«Entorno político»** y su TIPO **«Información
  general»**. Las reglas de opinión posteriores no cambian ese TIPO. No se
  tocan: la corrección manual de la hoja, Petro como alcalde («Entorno
  Gustavo Petro») ni las notas donde el subtema o el titular nombran a un
  vocero («Galán responde a Petro…»). Un perfil sin la clave nueva que tenga
  la regla de Petro usa «Entorno político».
- **Gestión del Distrito con titular de otra ciudad**: «Gobernadores de
  Colombia cierran filas con el Meta tras el atentado en Villavicencio»
  quedaba Neutro porque el titular sitúa la nota fuera de Bogotá. Su
  subtema igual, «Bogotá pone su red hospitalaria…», sí quedaba Positivo.
  Ahora cuenta el cuerpo, si la oración nombra al alcalde, la marca o un
  alias (no la «Alcaldía» suelta, que puede ser la de esa ciudad). «Puso a
  disposición» y «ofreció la red, el apoyo…» son respuesta con acción.

### v1.50 — Compilaciones de titulares: solo los puntos del cliente (2026-11-25)

Caso real (City TV, «Titulares», 12 noticias en una nota). El extractor la
trataba como una sola noticia. Entraba el punto de TransMilenio (entidad
adscrita), el mínimo de caracteres se completaba con el punto de la toma de
rehenes y el punto del cliente quedaba a medias. Con ese texto el subtema
salió «Afectación de TransMilenio por protestas».

- `contexto_cliente.partir_compilacion` reconoce las compilaciones:
  - una lista numerada (1., 2., 3., …) o con viñetas que arranca al comienzo
    del cuerpo;
  - un titular de compilación («Titulares», «Resumen de noticias»,
    «Noticiero»…) con 3+ párrafos.

  Una lista dentro de una noticia («las medidas son: 1. … 2. …») no cuenta.
- En una compilación cada punto es una noticia. Al Contexto analizado y a
  «texto» entran solo los puntos COMPLETOS que nombran a la marca, sus alias,
  sus voceros o la Alcaldía. Si ningún punto lo hace, entran los de entidades
  adscritas. El mínimo de caracteres nunca se completa con otros puntos.
- Esos puntos son también el cuerpo con el que la nota se compara, se agrupa
  y se valora (`_texto_fila`). El tono y el subtema salen solo de lo que la
  nota dice del cliente.

### v1.49 — Columna texto más limpia, menciones ajenas fuera y mismo hecho al evaluador (2026-11-25)

Auditoría nota por nota del dossier del 2026-11-25.

- **Orden del xlsx del boletín**: «Resumen - Aclaracion» va donde estaba
  «texto» (después de «Link Nota») y «texto» donde estaba el Resumen
  (después de «Contexto analizado»). El contenido no cambia.
- **Extracto del cliente (Contexto analizado y texto)**: ya no cuentan como
  mención del cliente:
  - el secretario general de otra entidad («de las Naciones Unidas»);
  - los exalcaldes y el cargo en pasado («el alcalde mayor Samuel Moreno»,
    «el alcalde (Samuel Moreno)», «destituido como alcalde de Bogotá»,
    «cuando fungía como alcalde», «llegó a convertirse en alcalde»);
  - otra persona en la Alcaldía («asesor de Petro en la Alcaldía de
    Bogotá») y el contexto electoral («suena para la alcaldía de Bogotá»).

  La misma oración repetida en el cuerpo entra una sola vez. «texto» ya no
  empieza con el cierre suelto de un titular en pregunta («? Es
  importante…»). El relleno hasta 15 palabras se toma sin las plantillas del
  medio.
- **Mismo hecho con subtemas distintos** (caso alumbrado: «Cambio de
  operador…», «Nuevo modelo…», «Nuevo operador del alumbrado público»): el
  evaluador de agrupación (modo Claude Haiku) también recibe las notas cuyos
  subtemas comparten el núcleo del asunto (2+ raíces de contenido, una de
  ellas poco común en el dossier), aunque sus textos se parezcan poco. El
  agente decide agrupar o separar. Lo que agrupa cuenta como una sola
  noticia también para la memoria y la hoja del boletín.

### v1.48 — Plantillas del medio fuera del texto y guarda final de subtema (2026-11-25)

Caso real del 2026-11-25: la nota 62149319 (concurso «Navidad en palabras e
imágenes», Pulzo) quedó con el subtema «Declaratoria alerta ambiental Fase 1
suroccidente», igual que otras 8 notas sin relación (escombros, Salsa al
Parque, ahorro de energía, cortes de luz).

Causa: todas las notas de Pulzo arrancan con el mismo encabezado («Bogotá
cuenta con un espacio de información muy completo […] principales noticias
de la Administración Distrital»). El extractor tomaba «Administración
Distrital» como alusión al cliente y metía esa frase en el Contexto
analizado y en la columna «texto». El pase de la misma nota (v1.46) vio ese
pasaje literal en 6 notas de Pulzo y las unió, y por encadenamiento arrastró
la versión de Bogota.gov.co, Colombinews y Dxtcapital de cada una: 12 notas
de 6 noticias en un solo subtema. La fidelidad final (v1.13) ya no lo
frenaba porque los pases v1.44-v1.47 corren después de ella.

- **Plantillas del medio** (`contexto_cliente.oraciones_plantilla`,
  `quitar_plantillas`): una oración que se repite en notas distintas del
  mismo medio (3+ notas, o 2 que fuera de ella casi no comparten texto) es
  encabezado o pie del medio, igual que las plantillas conocidas (Pulzo,
  «artículo curado con IA», Portal Bogotá). No cuenta como mención del
  cliente, no entra al Contexto analizado ni a «texto» y no cuenta para
  comparar notas. Las versiones impresa y web de la misma nota no se tocan.
- **Misma nota sin encadenar** (`unificar_misma_nota_final`): además del
  pasaje compartido, las dos notas deben parecerse de verdad (coseno ≥ 0,30;
  notas distintas de Pulzo ≈ 0,10, la misma noticia en dos medios ≈
  0,46-0,99) y un bloque solo se une a otro si se parecen en promedio. Los
  fragmentos repetidos en 3+ notas del mismo medio no cuentan. Entre gemelas
  solo compiten rótulos fieles a todas.
- **Guarda final de subtema** (`guarda_final_subtema_fiel`): es el último
  pase. Si el subtema de una nota cambió después del volcado y no es fiel a
  su título, cuerpo y Contexto analizado, la nota recupera el subtema que
  tenía al volcar. Las correcciones manuales de la hoja y los rótulos
  políticos no se tocan. El resumen lo informa en
  `subtemas_restituidos_por_fidelidad`.

### v1.45 — Gestiones, anuncios y respuestas con acción del Distrito = Positivo (2026-11-21)

Criterio del usuario: muchas acciones, gestiones, ayudas y programas de la
Alcaldía y de sus entidades adscritas quedaban Neutro.

- **Instrucciones del modelo** (`RUBRICA_TONO`, ejemplos y `criterio_custom`
  del perfil). Lo que cambia:
  - El rol *gestion* incluye el **anuncio** de un programa, una convocatoria,
    becas, un subsidio, un descuento, una feria, un festival o una obra que
    inicia, aunque aún no se haya entregado.
  - También cuentan los operativos con resultados (capturas, incautaciones),
    los llamados ciudadanos y la gestión de las **entidades adscritas** (IDU,
    TransMilenio, Empresa Metro, IDRD, IDIGER, alcaldías locales…).
  - **Respuesta con acción** (instaló, envió cuadrillas, reparó, sancionó,
    abrió investigación, entregó ayudas) = Positivo. Solo reconocer, explicar
    o pedir paciencia sigue Neutro («Galán reconoce afectaciones al cronograma
    del metro»).
  - Las **medidas, alertas y restricciones** siguen Neutro: Alerta Fase 1,
    pico y placa, cierres, decretos, plan de ahorro con prohibiciones,
    operativos de control o de espacio público.
  - Ante duda entre Positivo y Neutro, si el Distrito ejecuta, entrega o
    anuncia algo a favor de la gente, gana Positivo.
- **Pase final determinista** (`aplicar_gestion_distrito_final` /
  `gestion_distrito_positiva`): una nota Neutro cuyo titular o Contexto
  analizado cuenta una gestión, un anuncio con beneficio o una respuesta con
  acción del cliente o de una entidad adscrita pasa a Positivo, junto con las
  demás filas de la misma noticia.
  - No sube: notas de Petro o de aspirantes, opinión, tono manual, otra ciudad,
    el Distrito citado solo como fuente («según la Alcaldía…»), privados
    (restaurantes que «ofrecen menús») ni críticas dirigidas sin acción.
  - Corre después de la regla del vocero y antes de los subtemas políticos,
    que siguen mandando.
- **Calibración** con 431 titulares revisados a mano entre el 13 y el 21 de
  noviembre (`tests/data/tono_titulares_revisados_2026-11.csv`). Con solo el
  titular, la regla sube 139 notas y 131 son Positivas en la revisión (94 %);
  ningún Negativo. Los 8 restantes son anuncios que la revisión dejó Neutro
  (bazares, Jóvenes a la E, Mi Casa en Bogotá) y que con el nuevo criterio
  son Positivos.
- La memoria de clasificaciones se renueva sola: el criterio del perfil
  cambió, y con él su huella.
- Pruebas: `tests/test_v145_tono_gestion_distrito.py`.

### v1.44 — La misma noticia, un solo subtema (2026-11-21)

Revisión humana del boletín del 21 de noviembre (52 notas, 17 corregidas).

- **Memoria de subtemas por noticia** (`anclar_subtemas_previos`): el rótulo
  recordado ahora pasa a todas las filas de la misma noticia que armó el pase
  por noticia, no solo a su grupo original. Caso real: de 17 notas de la
  «Alerta Fase 1», 11 tomaban «Declaratoria alerta ambiental Fase 1
  suroccidente» y 6 se quedaban con «Alerta Fase 1 por contaminación en
  suroccidente». Si la memoria trae rótulos distintos para la misma noticia,
  gana la corrección manual y luego el más repetido. El **tono** de una
  corrección manual sigue viajando solo dentro de su grupo (no se impone a
  otros medios).
- **Petro como alcalde** (`aplicar_subtemas_politicos`): también lee el
  Contexto analizado (`es_nota_petro_alcalde_contexto`: «Petro ocupaba la
  Alcaldía», «en ese entonces, el expresidente era alcalde», «este último se
  desempeñaba como alcalde»), con Petro en el titular. Y lleva el rótulo a
  las demás filas de la misma noticia que nombran a Petro. Caso real: la
  viuda de Miguel Uribe acusa a Petro, repartida entre «Entorno Gustavo
  Petro», «Acusación contra Gustavo Petro por atentado» y «Acusación de viuda
  de Uribe contra Petro».
- **Forma del subtema** (`unificar_forma_subtemas`, último pase): el mismo
  rótulo con otras mayúsculas o tildes es un solo subtema («…fase 1…» /
  «…Fase 1…»); en el perfil del Distrito sobra el «en Bogotá» final («Bar
  Week 2026 en Bogotá» → «Bar Week 2026»). No toca correcciones manuales ni
  rótulos políticos.
- **TIPO por actor**: el verbo de habla tiene que ser del cliente (a lo sumo
  8 palabras de la mención). Caso real: Metro Tinto salía Institucional por el
  «aseguró» de un trabajador en la misma oración en que «ya visitó el
  alcalde».
- **Columna en primera persona** (`aplicar_columna_primera_persona`, modo
  Haiku): una nota web escrita por el autor en primera persona («compramos la
  boleta… lo que muchos temíamos…»), sin citas ni atribuciones, pasa a
  GÉNERO Opinión; su Positivo sin elogio explícito baja a Neutro. Caso real:
  pares.com.co, «El peor lugar para ir a un concierto en Bogotá». Las
  entrevistas pregunta-respuesta («afirma el director») no cuentan.
- Sin cambio (criterio del analista, no regla general): fundir
  «Temperaturas cercanas a 26 grados» con «Impactos del fenómeno de El Niño».
- Pruebas: `tests/test_v144_misma_noticia_final.py`.

### v1.38 — GÉNERO por URL solo con la sección del enlace (2026-11-15)

- Una nota de minuto30.com («incendio-cerca-de-la-autopista-sur-genero-una-
  **columna**-de-humo-...») salía **Opinión** (y TIPO Opinión de terceros)
  porque la regla buscaba «columna» en cualquier parte de la URL, incluido
  el titular del slug. Ahora (`genero_por_url`) solo cuenta la **sección**
  del enlace: un subdominio (`opinion.medio.com`) o un segmento corto de la
  ruta (`/opinion/`, `/columnistas/`, `/editorial/`). El slug largo de la
  nota no cuenta: «columna de humo», «columna vertebral» o
  «editorial-planeta-...» siguen siendo Noticia.
- La Sección - Programa cuenta por palabra completa (`seccion_es_opinion`).
- Aplica en las tres reglas: `aplicar_opinion_haiku`, `aplicar_genero_por_url`
  y el dato `url_contiene_opinion` que recibe el modelo. Las instrucciones
  del modelo aclaran que la palabra «columna» en el titular no es Opinión
  (la memoria de clasificaciones se renueva una vez por este cambio).
- Pruebas: `tests/test_v138_genero_url_columna.py`.

### v1.37 — Subtemas políticos fijos y memoria de subtemas del boletín (2026-11-15)

- **Aspirantes a la Alcaldía** (perfil `subtemas_politicos.aspirantes`): toda
  nota sobre personas que quieren ser alcalde de Bogotá (candidatos,
  precandidatos, aspirantes, «se lanza a la Alcaldía», «próximo alcalde»,
  encuestas e intención de voto) queda en el subtema **«Aspirantes Alcaldía
  de Bogotá»**, tono **Neutro** y TIPO **Información general**. No cuentan
  las alcaldías de otras ciudades.
- **Petro como alcalde** (`subtemas_politicos.petro`): titular que nombra a
  Petro con la Alcaldía (candidato, exalcalde, «cuando Petro era alcalde»,
  su administración) => **«Entorno Gustavo Petro»**, Neutro, Información
  general. Tiene prioridad sobre Aspirantes.
- El **GÉNERO no se fija**: sigue siendo Noticia, Opinión, Reportaje o
  Entrevista según la nota. Las reglas corren sobre las filas ya volcadas,
  después de todas las unificaciones (`aplicar_subtemas_politicos`).
- **Memoria de subtemas del boletín** (`memoria_cliente.cargar_subtemas`):
  cada corrida guarda título, comienzo del texto y subtema final de cada
  noticia (`historial/subtemas_<cliente>.json`, 3 días). En la corrida
  siguiente, una noticia igual (mismo titular) o muy parecida (titulares
  con casi las mismas palabras y los mismos nombres propios, o el mismo
  comienzo del texto) conserva aquel subtema, y con ella las demás notas
  que en esta corrida comparten su subtema. No depende de la huella de
  configuración, así un ajuste del perfil no la borra. Se apaga con la
  casilla «Reutilizar clasificaciones previas» (`memoria_subtemas: false`).
- **Descargar y subir la memoria** (Streamlit Cloud borra el disco al
  reiniciar o volver a publicar la app): en la configuración, el panel
  «🧠 Memoria de subtemas del boletín» muestra cuántas noticias hay en
  memoria, permite subir el JSON guardado y descargarlo; en los resultados
  de cada corrida hay un botón «⬇ Descargar memoria de subtemas». Rutina:
  descargarla al terminar la jornada y subirla al abrir la app. Al subirla
  se fusiona con lo que haya (por titular gana lo más reciente) y lo
  vencido (más de 3 días) se descarta.
- Pruebas: `tests/test_v137_subtemas_politicos_memoria.py`.

### v1.36 — Contexto analizado por segmentos y tono «respuesta» (2026-11-14)

- **Contexto analizado** (`contexto_cliente.py`): ya no son las tres primeras
  oraciones con la marca. Se ubican TODAS las menciones del cliente en el
  CuerpoEs y se arma el contexto con esos segmentos, en el orden del texto:
  el Título (si nombra al cliente) + cada oración con mención, la anterior
  cuando depende de ella («Frente a esto, el alcalde…») y la siguiente cuando
  sigue la cita o el sujeto («El mandatario agregó…»). Entre segmentos no
  contiguos va « […] ». Tope 1.200 caracteres (900 en radio y TV), mínimo 403.
- **Qué cuenta como mención** (perfil con `tono_distrito_positivo`): la
  Secretaría General, la Alcaldía, el Distrito y la administración distrital;
  el alcalde por nombre o por cargo («el mandatario distrital», «alcalde
  mayor»); los voceros; y las secretarías y entidades adscritas (Movilidad,
  Gobierno, Seguridad, IDU, TransMilenio, Empresa Metro, UAESP, IDRD,
  alcaldías locales…). **No cuentan**: candidatos a la Alcaldía, exalcaldes,
  otros alcaldes, secretarías de otra ciudad ni homónimos (Juan Manuel Galán,
  avenida Luis Carlos Galán).
- **El modelo recibe** el contexto, `hecho` (la entrada de la nota, para el
  subtema) y `menciones_cliente` (qué se ubicó y de qué clase).
- **Tono: que nombren al alcalde no hace Positiva la nota.** Rol nuevo
  `respuesta` = Neutro: el cliente reconoce, explica o responde por algo
  adverso. «Galán reconoce afectaciones al cronograma del metro por obras en
  la estación 16 y traslado de redes» = Neutro. `gestion` exige una acción
  concreta ya ejecutada.
- **Reglas en código**: un titular adverso sin verbo de gestión nunca queda
  Positivo (`aplicar_regla_respuesta_a_problema`) y ninguna regla lo sube.
  Antes la regla del distrito lo subía porque el texto decía «obras» (y
  «donde» contaba como «donar»). El auditor de tono revisa los Positivos con
  titular adverso.
- Pruebas: `tests/test_contexto_segmentos_y_respuesta.py`.

### Nunca agrupar porque sí (caso «Jardín Olarte», 2026-11-09)

Dossier real de la Secretaría General revisado a mano (51 filas). Con las
etiquetas revisadas como respuesta del modelo, el código las dañaba en 7
subtemas; ahora coinciden salvo una unificación legítima.

- **El pie del medio no es evidencia.** El pase «una noticia = un subtema»
  unía dos notas de Pulzo porque compartían «Pulzo.com se escribe con Z», y
  dos de Bogotá.gov por su pie fijo. Los pasajes entre notas del mismo medio
  ya no cuentan, y un pasaje compartido solo une si además los textos se
  parecen (coseno >= 0,20).
- **El nombre propio de un programa es un subtema válido** («Plan Motos y
  Vehículos en Engativá», «Jóvenes a la E», «Operación Kratos»): no se
  rechaza por corto ni por estar en el titular, y ninguna reparación lo
  reemplaza por un recorte del texto.
- **Una reparación nunca deja un rótulo peor**: si el respaldo recortado
  empieza con verbo o es otro extracto, se conserva el del modelo.
- **Tono**: notas cuyo titular nombra a una figura ajena del perfil
  (`tono_neutro_titulo`, hoy «Petro») y no a un vocero propio son Neutro;
  un titular de candidaturas o elecciones no sube a Positivo.
- **TIPO, definiciones del cliente (2026-11-09)**: Institucional incluye la
  Alcaldía y el alcalde mismos; Información general incluye la política
  ajena (Petro, Ordóñez, aspirantes a la Alcaldía), y un titular electoral o
  de una figura de `tono_neutro_titulo` queda en Información general.
- **TIPO**: una fila sin `tipo` o `genero` se rechaza (antes quedaba en el
  valor por defecto y todo salía «Información general» o «Institucional»);
  definiciones con orden de decisión y ejemplos; la gestión de un programa,
  feria, jornada u obra es «Proyectos y programas», no «Institucional».

## Agilidad, medición por etapa y pantalla de resultados (portado de API_2_Grill)

- **Clasificación en paralelo.** Con 100 o más noticias, hasta 4 agentes
  Haiku clasifican tramos a la vez; un agente de cierre recoge lo pendiente
  y revisa la consistencia entre tramos. `paralelo: 1` vuelve a un agente.
- **Auditor de tono y evaluador de agrupación a la vez.**
- **Memoria del cliente** (`memoria_cliente.py`): una noticia ya clasificada
  con la misma configuración no vuelve al modelo. Caduca a los 45 días y se
  invalida si cambia la configuración o las instrucciones del motor. Se
  apaga con la casilla «Reutilizar clasificaciones previas» o
  `memoria: false`.

Con TIPO y GÉNERO activos, la memoria guarda y reutiliza también esos dos campos; una noticia solo se reutiliza si los trae y son válidos.
- **Candidatos por matriz** de rapidfuzz en el revisor y el evaluador
  (mismo resultado que antes).
- **Medición por etapa**: `process_dossier` devuelve `tiempos`.
- **Pantalla de resultados**: distribución de tono, tabla de subtemas,
  noticias clasificadas con filtro, pestaña «Para revisar», tiempo por etapa
  e historial como tabla.

## Tono por rol, auditor de tono y una noticia = un subtema (portado de API_2_Grill)

Se conserva todo lo que esta app ya hacía; se suma:

- **Tono por rol del cliente.** El agente Haiku decide primero el papel de la
  marca, alias o vocero en la nota (`gestion`, `logro` = Positivo; `critica`,
  `afectacion` = Negativo; `equilibrada`, `referencial` = Neutro) y el tono
  sale de ahí. `guardar_clasificacion` rechaza la fila si no coinciden. El
  criterio de tono del perfil sigue mandando en los casos que nombre.
- **Auditor de tono** (`motor_haiku.auditar_tono`): verifica los Negativos,
  los tonos sin mención literal del cliente, los Positivos sin el cliente en
  el título y los subtemas con tonos distintos. Se apaga con
  `auditor_tono: false` en `ai_config`.
- **Subagentes con contexto.** `revisor-subtemas` y `evaluador-agrupacion`
  reciben cliente, alias, voceros y criterio en su propio pedido.
- **Subtema preciso.** Hecho + objeto + dato distintivo, con prueba de
  precisión; "mismo hecho" exige el mismo evento, actores, lugar y momento.
- **Una noticia = un subtema, un tono y un tema** (`unificar_por_noticia`,
  pase final de Grill v4.72): las noticias iguales o realmente similares
  (mismo titular comparable, mismo CuerpoEs, pasaje literal compartido o
  texto muy parecido) terminan con un solo subtema. Nunca une dos notas del
  mismo molde con lugar o persona distintos.

Banco de pruebas sin API (`python3 tools/banco_agrupacion.py --semillas 5`),
86 noticias con varias notas: subtema partido 11 -> 0, fusiones de noticias
distintas 7 -> 6, filas con un subtema correcto 86,5 % -> 91,8 %.

## Cliente y enfoque

| Campo | Valor |
|---|---|
| Marca | Secretaría General de la Alcaldía de Bogotá |
| Alias / palabras relacionadas | Secretaría General, Secretaría General de la Alcaldía Mayor de Bogotá, Alcaldía Mayor de Bogotá, Alcaldía de Bogotá, Distrito Capital, Administración Distrital |
| Voceros | Miguel Silva Moyano (secretario general de la Alcaldía Mayor de Bogotá, verificado en 2026) |
| Criterio de tono | Aspectual estricto (recomendado) |
| Perfil | `clientes/secretaria_general_de_la_alcaldia_de_bogota.json` |

Enfoque: el análisis mide el tono **solo sobre la marca, sus alias y sus
voceros**, no sobre la noticia en general. Las menciones a la Alcaldía o
al cargo de manera referencial también cuentan para la visibilidad de
este cliente, como en el ejemplo del informe. El resto del motor
(agrupación, tono/tema/subtema, guarda positiva, anti-copia) es el de
Grill v4.67 sin cambios.

## Resumen para informe (lo nuevo en v1.0)

Al final de la página, en **📝 Resumen para informe**:

1. Resube el **xlsx corregido** (el que ya trae `Tono_IA`, `Subtema_IA` y
   `Contexto analizado`).
2. Solo se lee la **primera hoja, sin importar su nombre**. Si el archivo
   trae más hojas, se ignoran y la app avisa cuántas ignoró.
3. La app calcula, sin IA:
   - el **tono dominante** de `Tono_IA` (el que más apariciones tiene) y
     su porcentaje sobre el total de filas con `Tono_IA`, con el formato
     pedido: `51 %` (espacio antes del símbolo, entero redondeado);
   - el **subtema con más apariciones** de `Subtema_IA` (desempate: el que
     aparece primero en el archivo).
4. Con la API (`gpt-6-luna`, la misma de Grill) redacta dos párrafos:
   - **Párrafo 1**, con plantilla fija:
     > En el reciente periodo, la visibilidad de la Secretaría General de
     > la Alcaldía de Bogotá en medios tradicionales registró un tono
     > neutro del 51 %, impulsado por noticias relacionadas a […].
     
     El fragmento entre corchetes se redacta con la API a partir de los
     `Contexto analizado` del subtema principal y **debe medir entre 140
     y 160 caracteres** (la app muestra el conteo y reintenta hasta 3
     veces si no cae en rango).
   - **Párrafo 2**, también con la API, que empieza siempre con
     “En términos generales, la agenda mediática se centró en …” y
     resume los subtemas destacados siguientes (puestos 2 a 5; si solo
     hay un subtema, se usa ese).
5. El texto queda en un cuadro para copiar y se puede descargar como
   `.txt`. Las tablas de conteos quedan visibles para auditar el
   porcentaje y el subtema principal.

Sin `OPENAI_API_KEY` la sección no falla: genera un resumen extractivo
(recorte de `Contexto analizado`, sin inventar texto) y lo marca
claramente como “sin IA”. La vía principal, con clave, es la API.

La lógica vive en `resumen_informe.py` (funciones puras, probables sin
Streamlit) y la interfaz en `app.py` (`render_resumen_tab`).

## Conexión manual en Streamlit

1. En Streamlit Cloud, **New app → Deploy** apuntando a este repo, rama
   `main`, archivo principal `app.py`.
2. En **Settings → Secrets**, configura los mismos Secrets que usa
   API_2_Grill (`APP_PASSWORD`, `OPENAI_API_KEY`, y los de configuración
   de regiones/internet). Para usar **solo** el Resumen para informe
   bastan `APP_PASSWORD` y `OPENAI_API_KEY`.
3. El resto del flujo (dossier estándar / columnas personalizadas) es
   el de API_2_Grill: elige el perfil único de este cliente antes de
   procesar.

## Motor Claude Haiku

En la pestaña estándar, «Motor de clasificación» ofrece dos opciones:

- **OpenAI Luna**: el motor anterior (gpt-6-luna + Jev + PKL). Opcional; **Claude Haiku es el valor por defecto**.
- **Claude Haiku (agente + revisor)**: un agente Claude Haiku (`motor_haiku.py`, Claude Agent SDK) clasifica Tono_IA, Subtema_IA y, si se pide, Tema_IA (de la lista de Temas cuando se elige una). Al final un subagente `revisor-subtemas` revisa la consistencia. La limpieza, el Contexto analizado, el agrupamiento, las guardas deterministas de tono y subtema y el layout del Excel son los mismos. No usa PKL ni Jev.

Con el perfil de la Secretaría (`clasificar_tipo_genero`), el motor Haiku también llena **TIPO** (Institucional, Información general, Programas y proyectos, Opinión de terceros, Ranking) y **GÉNERO** (Noticia, Reportaje, Opinión, Entrevista, Editorial), en las mismas columnas que OpenAI. El agente recibe Sección - Programa, Tipo de Medio, Medio y si la Web Ext contiene "opinion"; los duplicados heredan. Después corren las mismas reglas deterministas del camino OpenAI (guardia de Entrevista, Sección, URL, Ranking, TIPO por actor) y una regla final propia de Haiku que gana sobre el modelo: Web Ext o Sección con opinión/columna/columnistas da GÉNERO Opinión y TIPO Opinión de terceros (salvo Ranking o autor de la entidad); "editorial" da Editorial; laopinion y desopinion no cuentan.

El motor Haiku se factura a la clave de Claude Platform. Agrega en los Secrets de Streamlit:

```toml
ANTHROPIC_API_KEY = "sk-ant-..."
```

Sin esa clave, elegir Claude Haiku muestra un error y el motor OpenAI sigue funcionando.

## Archivos

- `app.py` — interfaz (Grill v4.67 + sección Resumen, versión visible v1.17)
- `resumen_informe.py` — lectura de primera hoja, conteos y redacción
- `clientes/` — solo el perfil de este cliente
- `analyzer_tono_tema.py`, `pipeline.py`, `ai_analyzer.py`,
  `catalogo_tono_tema.py`, `perfil_cliente.py`, `pkl_classifier.py`,
  `historial_cliente.py`, `auditoria_mail.py` — motor Grill v4.67
- `SPEC_TONO_TEMA.md` — especificación de tono/tema heredada de Grill
- `requirements.txt` — dependencias (Streamlit, pandas, openpyxl, openai…)

## Novedades v1.1 (2026-10-30, pendiente de push)

- Sigla **SGB** agregada como alias, junto a "Secretaría General de
  Bogotá".
- La comparación de marca/alias/vocero ya era sin mayúsculas ni acentos
  (se normaliza antes de comparar); se verificó con pruebas: valen
  "miguel silva" en minúsculas, "MIGUEL SILVA MOYANO" y "Miguel Silva"
  (nombre + primer apellido), además del nombre completo.
- Corrección general en estos dos repos (no en Grill): las siglas de 2
  letras ya cuentan en título y en Contexto analizado (antes se exigían
  3 caracteres y "DP" se caía); los bordes de palabra evitan que "DP"
  cuente dentro de otra palabra.

## Novedades v1.2 (2026-10-30, pendiente de push)

- Aviso de cliente en todas las pantallas: en la pantalla de contraseña
  ("Sistema de Limpieza y Análisis") aparece "📍 App de: Secretaría
  General de la Alcaldía de Bogotá", y tras ingresar queda un aviso
  permanente con el mismo texto (fuera del contenedor que se borra al
  procesar, así que también se ve durante el procesamiento y en la vista
  de resultados) y en el pie de página. Las dos apps comparten diseño y
  título de sistema, por eso el aviso es explícito y no depende solo del
  encabezado.

## Novedades v1.3 (2026-10-30, pendiente de push)

- Corrección de la v1.2: el aviso permanente tras ingresar se había
  escrito como texto plano sin `f`, así que en pantalla salía literal
  "{CLIENTE_NOMBRE}" en vez del nombre. Ahora es f-string en los tres
  sitios (contraseña, aviso permanente y pie) y se verifica el texto
  renderizado, no solo el código fuente.

## Novedades v1.4 (2026-10-30, pendiente de push)

- El selector "Perfil de cliente" de la pestaña "Dossier estándar" ahora
  sale por defecto con el perfil de esta app ("Secretaría General de la
  Alcaldía de Bogotá"), en vez de "Sin perfil (configuración manual)".
  Al abrir, la marca, los alias, los voceros y el criterio quedan
  precargados; "Sin perfil" sigue disponible si se quiere configurar a
  mano.

## Novedades v1.5 (2026-10-30, pendiente de push)

- Soporte genérico en el motor para subtemas fijos del perfil
  (`subtemas_fijos`: frase → subtema exacto), que se aplica después del
  etiquetado y antes de asignar temas. En este repo el perfil lo trae
  vacío, así que no cambia ningún comportamiento; el cambio de contenido
  es solo para Defensoría (Alertas Tempranas).

## Novedades v1.6 (2026-10-30, pendiente de push; incluye la v1.5, aún sin publicar)

- Nuevas columnas TIPO y GÉNERO, justo antes de "Link Nota", en la
  pestaña estándar y en la de Columnas personalizadas. Se asignan por
  grupo (misma noticia = mismo TIPO y GÉNERO) en el mismo etiquetado
  con IA, sin llamadas extra al modelo.
- TIPO: "Institucional" si la noticia trata de la propia Secretaría/
  Alcaldía o interviene su vocero (la intervención del vocero también
  es Institucional, aunque hable de un proyecto); "Proyectos y
  programas" si trata de un proyecto, programa, iniciativa o acción
  concreta que no es institucional; "Información general" si solo
  menciona de forma general o referencial a la entidad o al cargo.
- GÉNERO: "Opinión" solo si es una columna de opinión firmada (una
  noticia que cita a otra persona NO es opinión); "Entrevista" solo
  si hay un diálogo claro de preguntas y respuestas entre dos personas
  que se alternan (una sola declaración o cita NO es entrevista); en
  cualquier otro caso, y siempre que haya duda, "Noticia".
- Refuerzos deterministas: una Entrevista sin preguntas ni marcas de
  dos interlocutores baja a Noticia; si la Sección del dossier dice
  Opinión/Columna y el modelo marcó Noticia, sube a Opinión (nunca
  sobrescribe una Entrevista). Valor inválido o empate: TIPO =
  Información general, GÉNERO = Noticia. Las duplicadas llevan "-"
  como en Tema/Subtema.

## Novedades v1.7 (2026-10-30; incluida en v1.8, solo Secretaría)

- Perfil ampliado por adición (no reemplaza nada): vocero adicional
  Carlos Fernando Galán, alcalde de Bogotá, y alias adicional Bogotá
  Camina Segura, estrategia distrital. Lo anterior queda intacto
  (Miguel Silva Moyano, Alcaldía de Bogotá, resto de alias).
- Formas adicionales del vocero Galán (mismo v1.7, a pedido del
  usuario): "Galán", "Carlos Galán" y "el alcalde" también cuentan
  como vocero, para darle mayor peso al tono con base en la
  Secretaría o el secretario cuando ese vocero aparece. Con esto
  queda resuelta la limitación anterior de "Galán" solo.

## Novedades v1.8 (2026-10-31; incluida en v1.9, solo Secretaría)

- Filtro de notas ya analizadas (Google Sheets): antes de procesar,
  la app compara la columna NoticiaId del dossier con la columna ID
  de la hoja "Base, boletín SGB" (primera hoja, "Mes actual") y
  solo procesa las notas que NO están en la hoja. El archivo
  descargable contiene solo las notas nuevas; al final se informa
  cuántas notas ya analizadas se omitieron.
- La hoja se lee en cada corrida vía exportación CSV pública (sin
  inicio de sesión, igual que los mapas de región/internet), así que
  si se agregan notas analizadas a la hoja, la siguiente corrida ya
  las excluye. La comparación tolera ID numérico, decimal ("123.0")
  y con espacios; las filas sin ID nunca se omiten (se procesan, por
  duda) y si el dossier no trae columna de ID, se procesa todo.
- El límite de 1.000 filas aplica a las notas NUEVAS, no al total del
  archivo: las omitidas no consumen llamadas a la API.
- Opción "Excluir notas ya analizadas (Google Sheets)" en ambas
  pestañas (activada por defecto). Si la hoja no se puede leer, el
  proceso se detiene con un mensaje claro en vez de reprocesar en
  silencio; desmarcando la opción se procesan todas las notas.
- Defensoría no se toca (sin esta función).
- Rendimiento (misma v1.8): la hoja trae más de 30 mil filas y 21
  columnas, pero la app ahora pide solo la columna ID al leerla
  (usecols), así no parsea ni carga en memoria títulos y resúmenes
  de 32 mil notas; la descarga es la misma (Google no permite bajar
  una sola columna), pero el parseo pasa de 21 columnas a 1 y el
  filtro en sí es una búsqueda en conjunto (instantánea). No hay
  caché: cada corrida lee la hoja actual para no excluir notas
  agregadas entre corridas. La app muestra "Leyendo notas ya
  analizadas (Google Sheets)…" mientras lo hace.

## Novedades v1.9 (2026-10-31; incluida en v1.10, solo Secretaría)

- Orden exacto del xlsx final para el boletín (por perfil
  "formato_boletin", solo Secretaría): ID Noticia, Fecha, Medio,
  Región, Tipo de Medio, Sección - Programa, Título, Duración - Nro.
  Caracteres, CPE, Audiencia, Tier, Tono_IA, Subtema_IA, TIPO, GÉNERO,
  Link Nota, texto, Link Ext, Web Ext, FECHA INFORME, HORA B,
  ID duplicada, Contexto analizado, Resumen - Aclaracion, Audio.
  En la pestaña estándar la salida es exactamente esas 25; en la
  personalizada van esas 25 primero y después las columnas
  personalizadas extra (para no perder datos propios).
- FECHA INFORME es la misma Fecha de la nota (mismo valor y mismo
  formato de fecha). HORA B es la hora del boletín según la hora de
  Bogotá en que se corre: antes de la 1 p.m. -> "1:00 p.m.", desde
  la 1 p.m. -> "6:00 p.m." (se usa hora de Bogotá, no la del
  servidor, que corre en UTC). Tema_IA no está en la lista y por
  tanto no se exporta en este formato, aunque se haya calculado.
- Defensoría no se toca (su perfil no trae el formato boletín y su
  salida queda como antes).

## Novedades v1.10 (2026-10-31, pendiente de push; solo Secretaría)

- Mismo Título => mismo Subtema_IA (garantía final determinista): dos
  notas con el título idéntico, o levemente igual, ya no pueden quedar
  con subtemas distintos. Causa: la unificación v4.31 tiene guarda de
  fidelidad (si ningún subtema es fiel al título Y cuerpo de todas las
  filas, no unifica) y después la guarda por fila y la puerta final
  anti-copia vuelven a separar subtemas (reformulación LLM por grupo,
  no determinista entre grupos). El nuevo pase final corre después de
  la puerta anti-copia y antes de volcar, sin LLM y sin guarda de
  fidelidad, y escribe el mismo subtema en las etiquetas de grupo y en
  los ajustes por fila: nada posterior lo separa. Solo toca el subtema
  (tono, tema, TIPO y GÉNERO quedan como están); hechos distintos que
  solo comparten la marca no se unen.
- Alias de respaldo (2026-10-31): 'Secretaría de' también vale si no
  se encuentran 'Secretaría General de la Alcaldía de Bogotá' ni
  'Secretaría General'. En la práctica, cualquier 'Secretaría de...'
  cuenta como mención (la comparación no distingue mayúsculas ni
  acentos). Los voceros Galán / Carlos Fernando Galán / Carlos Galán
  / el alcalde ya estaban en el perfil desde v1.7; no se veían en la
  app publicada porque v1.7-v1.10 siguen sin push (la app en vivo es
  v1.6): al publicar v1.10, el campo Vocero(s) mostrará todos los
  voceros del perfil por defecto.
- Defensoría no se toca.

## Novedades v1.11 (2026-10-31, pendiente de push; solo Secretaría)

- Corrección del orden del xlsx final (pedido del usuario 2026-10-31):
  entra "Link (Streaming - Imagen)" entre "texto" y "Link Ext", y sale
  "Web Ext". El orden queda: ID Noticia, Fecha, Medio, Región, Tipo de
  Medio, Sección - Programa, Título, Duración - Nro. Caracteres, CPE,
  Audiencia, Tier, Tono_IA, Subtema_IA, TIPO, GÉNERO, Link Nota, texto,
  Link (Streaming - Imagen), Link Ext, FECHA INFORME, HORA B,
  ID duplicada, Contexto analizado, Resumen - Aclaracion, Audio.
  (El usuario lo escribió como "Link (Streaming"; se usa la columna
  existente "Link (Streaming - Imagen".)
- La detección de la columna ID de la hoja ya analizadas ahora acepta
  también "ID Noticia" y "NoticiaId" (antes solo "ID").
- Defensoría no se toca.

## Novedades v1.12 (2026-10-31, nunca pusheada; incluida en v1.13; solo Secretaría)

- Foco exacto del perfil (corrección del usuario 2026-10-31): aliases
  SOLO "Secretaría General", "Secretaría General de la Alcaldía de
  Bogotá" y "Alcaldía de Bogotá"; voceros Miguel Silva Moyano, Miguel
  Silva, Carlos Fernando Galán, Galán, Carlos Galán, el alcalde. Salen
  "Alcaldía Mayor de Bogotá", "Secretaría General de Bogotá",
  "Secretaría General de la Alcaldía Mayor de Bogotá", "Distrito
  Capital", "Administración Distrital", "SGB", "Bogotá Camina Segura"
  y el alias de respaldo "Secretaría de" (que hacía valer CUALQUIER
  "Secretaría de..." y metía notas ajenas a la Secretaría General).
  Auditoría previa: el motor ya era idéntico al de API_2_Grill salvo
  las adiciones documentadas (umbral 3→2 para siglas, 'alerta',
  TIPO/GÉNERO, fix de título, filtro Sheets, boletín, Resumen); la
  agrupación no se tocó: el problema era el foco, no el motor.
- Tono: regla general determinista (vale para cualquier cliente):
  decreto/resolución/acuerdo/ordenanza sin crítica = Neutro (baja
  Negativo a Neutro; con crítica o léxico de falla/incumplimiento se
  respeta el Negativo; no toca Positivos). Corre al final, después de
  la auditoría Jev y de toda canonización de tono.
- Velocidad: las auditorías Jev (tono por grupo y temas por subtema
  distinto) eran secuenciales y dominaban el tiempo de 123 notas
  (más de 5 minutos). Ahora corren en paralelo con los mismos workers
  (8); las llamadas, los resultados por grupo y el orden de aplicación
  son idénticos: solo cambia el tiempo, no la calidad. Los lotes
  principales ya eran paralelos; el fetch de Sheets y el Resumen son
  segundos y no eran el cuello de botella.
- Defensoría no se toca.

## Novedades v1.13 (2026-10-31, nunca pusheada; incluida en v1.14; solo Secretaría)

- Incluye todo lo de v1.12 (foco exacto, regla decreto, Jev paralelo),
  que nunca se pusheó.
- Web Ext vuelve al xlsx del boletín como ÚLTIMA columna (tras Audio):
  Secretaría 26 columnas, Defensoría 24. (v1.11 la había sacado; el
  usuario la necesita para ver la URL web de la nota.)
- GÉNERO por URL web: si la Web Ext trae /opinion/, /columna(s)/ o
  /editorial/ y el grupo quedó como Noticia, la fila pasa a Opinión
  (ejemplo real: https://elpilon.com.co/opinion/columnas/caradura-este-senor
  ya no queda como Noticia). Solo sube Noticia a Opinión; nunca toca
  Entrevista, Opinión ni duplicadas. Mismo criterio del rescate por
  Sección, pero con la evidencia de la URL.
- Fidelidad FINAL por fila (lo grave de la agrupación): la guarda
  v4.35/v4.50 corría ANTES de la puerta anti-copia y del pase
  título-final, y esos dos reescriben subtemas sin re-verificar por
  fila (el título-final impone el canon sin guarda). Ahora, justo
  antes de volcar, cada fila vuelve a verificarse con el mismo cotejo
  (nombre propio + asunto en SU título/cuerpo): si el subtema final
  no corresponde a esa fila, recupera su especificidad con un rótulo
  de su propio titular (o 'Hecho informativo'). No rompe título
  idéntico = mismo subtema cuando el canon sí corresponde a cada fila;
  solo separa la fila cuyo cuerpo prueba otro hecho distinto. No toca
  tono, tema ni la etiqueta del grupo.
- Defensoría no se toca (salvo el motor compartido, que es idéntico).

## Novedades v1.14 (2026-10-31, nunca pusheada; incluida en v1.15; solo Secretaría)

- Incluye todo lo de v1.13 (nunca pusheada).
- Sin cambio de HORA B para Secretaría: sigue "1:00 p.m." antes de la 1
  p.m. de Bogotá y "6:00 p.m." desde la 1 p.m. El campo nuevo es
  genérico (ver Defensoría v1.10) y aquí queda explícito en "6:00 p.m.".
- Defensoría no se toca (salvo el motor compartido, que es idéntico).

## Novedades v1.15 (2026-10-31, PUSH HECHO, solo Secretaría)

- Incluye todo lo de v1.14 (nunca pusheada).
- Sin cambio de HORA B para Secretaría: sigue corte 13, antes
  "1:00 p.m.", después "6:00 p.m.". El horario del boletín ahora es
  un campo genérico de perfil (ver Defensoría v1.11) y aquí queda
  explícito con los valores de siempre.
- Defensoría no se toca (salvo el motor compartido, que es idéntico).

## Novedades v1.16 (2026-10-31, PUSH HECHO, solo Secretaría)

- FECHA INFORME es la fecha de procesamiento (Bogotá, mismo instante
  que HORA B), NO la Fecha de la nota: todas las filas llevan la
  misma fecha, la del día en que se corrió. Antes llevaba la Fecha
  de cada nota (v1.9). HORA B no cambia (corte 13, 1:00 p.m. /
  6:00 p.m.), confirmado por el usuario 2026-10-31.
- Defensoría no se toca (salvo el motor compartido, que es idéntico).

## Novedades v1.17 (2026-10-31, pendiente de push; solo Secretaría)

- Columna "ENLACE" como texto plano: el enlace se escribe tal cual,
  sin hipervínculo (con write_string: write() lo convertiría en
  hipervínculo solo). Aplica a cualquier capitalización (ENLACE,
  Enlace, enlace). Link Nota, Link Ext, Web Ext y Audio no cambian
  (siguen como hipervínculos).
- Defensoría no se toca (salvo el motor compartido, que es idéntico).

## Novedades v1.29 (2026-11-02; solo Secretaría)

Coherencia de subtema y tono: noticias iguales o similares = mismo
subtema y mismo tono; el subtema siempre corresponde a su noticia.

- Causas encontradas: (1) los lotes de etiquetado corren en paralelo y
  no se ven entre sí, y la unificación LLM previa solo veía la lista de
  subtemas, sin la noticia, y no fusionaba nada si había un Negativo;
  (2) los pases finales por fila (fidelidad, anti-copia, título-final)
  reescribían subtemas DESPUÉS de unificar el tono, así que el mismo
  subtema podía salir con tonos distintos; (3) los ejemplos del prompt
  enseñaban dos subtemas distintos para la misma noticia (PAE, Canal
  del Dique); (4) el perfil no traía guía de subtemas para Bogotá.
- Consolidación por hecho (`consolidar_hechos_llm`): el modelo ve todas
  las noticias (titular + entrada + subtema propuesto) y agrupa las que
  cuentan el mismo hecho con un solo subtema. Cada agrupación se valida
  en código: el subtema debe ser fiel (nombres propios + asunto) a CADA
  noticia del hecho y bien formado (sin copia del titular); si no, no se
  agrupa. Hechos distintos que solo comparten al alcalde, la ciudad o la
  entidad no se unen. También corrige un subtema que no corresponde a su
  noticia, solo si el actual falla el cotejo de fidelidad. Si la llamada
  falla, se usa la unificación anterior.
- Garantía final (`garantizar_coherencia_hecho`), último pase antes de
  volcar: misma noticia (mismo grupo, mismo hecho consolidado o mismo
  titular) => mismo subtema, si hay un rótulo fiel a todas; mismo
  subtema final => mismo tono (mayoría por número de notas; empate =>
  Neutro).
- Prompt: regla explícita de coherencia (mismo hecho => mismo subtema y
  tono; no agrupar por agrupar; cada subtema describe su grupo) y
  ejemplos contradictorios corregidos.
- Perfil: `guia_subtema` con el enfoque Alcaldía de Bogotá / alcalde
  Galán / Secretaría General (hecho concreto, no la entidad; ejemplos).
- Corrección: `volcar_analisis_en_filas` usaba `km` sin recibirlo
  (NameError en el respaldo de subtema vacío).

## Novedades v1.30 (2026-11-02; solo Secretaría)

Precisión de tema (Subtema_IA), tono, TIPO y columna texto, según la
especificación del usuario.

- **Tema (Subtema_IA)**: indica de qué habla la nota. Si trata de un
  proyecto, programa u obra con nombre propio, es ese nombre ("Metro de
  Bogotá", "Regiotram del Norte", "Línea 137"); si no, el asunto concreto.
  El mismo tema lleva el mismo rótulo. El validador acepta nombres propios
  de 2+ palabras aunque estén en el titular (antes "Línea 137" se
  rechazaba por corto y por copia).
- **Agrupación**: puede haber noticias sin agrupar. Solo se agrupan las
  que el modelo ve como el mismo hecho y cuyo rótulo común corresponde al
  titular y al **Contexto analizado** de cada una.
- **Tono por hecho, no por tema**: la misma noticia lleva un solo tono,
  pero dos noticias distintas del mismo tema (avance del metro vs.
  críticas por sobrecostos del metro) conservan cada una el suyo.
- **Tono enfocado en marca, alias y voceros**: criterio del perfil con
  la definición del usuario (Positivo = destaca gestión o labor;
  Negativo = críticas o funcionarios en corrupción; Neutro = mención
  referencial). Corrección: las reglas que detectan "crítica dirigida a
  la marca" ignoraban a los voceros, así que una crítica al alcalde
  Galán o al secretario Miguel Silva bajaba de Negativo a Neutro; y
  "cuestionan a la Alcaldía de Bogotá" no coincidía por el artículo.
  La pestaña personalizada usa el criterio del perfil si no se escribe
  otro.
- **TIPO**: reglas reescritas con las definiciones del usuario
  (Institucional = nombramientos, presupuesto, ampliación, sede…;
  Proyectos y programas = gestión, programas, subsidios, jornadas, aunque
  los anuncie el alcalde; Opinión de terceros; Ranking; Información
  general). Antes, la sola intervención del vocero hacía Institucional
  cualquier nota. La misma noticia lleva el mismo TIPO (mayoría clara).
- **texto**: más de 15 palabras. Si el texto derivado del Contexto
  analizado es más corto, se completa con oraciones completas y literales
  del Resumen - Aclaracion (sin palabras que no estén ahí; sin el
  titular). Si el resumen no alcanza, queda lo que haya.

## Novedades v1.31 (2026-11-02; solo Secretaría)

Agrupación lógica y estricta: solo se agrupan noticias iguales o muy
parecidas; las notas específicas conservan su propio subtema.

- **Agrupación estricta** (`agrupacion_estricta: true` en el perfil): dos
  noticias comparten subtema SOLO con evidencia: título igual o muy
  parecido (ratio/token_sort >= 85 % sobre palabras de contenido),
  Contexto analizado con pasajes literales compartidos (>= 50 % de
  5-gramas) o CuerpoEs igual o muy parecido (>= 50 %). Se omiten las
  uniones por parecido del rótulo (canonización, unificación por
  similitud, rótulos finales) y por "ancla" temática (misma historia de
  riesgo, mismo evento, ancla de persona). Los pases finales por título
  usan el mismo umbral estricto (antes token_set 60-70, que unía
  titulares que solo compartían palabras).
- **Guía de subtema**: precisa por nota; usa el nombre del proyecto
  solo si la nota trata de él; no forzar una nota a un tema ajeno.
- **Más ágil con el mismo modelo**: la consolidación ya no envía todo el
  dossier al modelo; solo los grupos con evidencia, y sin llamada si uno
  de sus subtemas ya es fiel a todos. La auditoría de tono Jev corre en
  paralelo con el etiquetado (antes esperaba a que terminara).
- **Tono, correcciones**:
  - El patrón de "crítica" no exigía inicio de palabra: "atac"
    coincidía dentro de "contratación", y cualquier nota de contratación
    del distrito se trataba como crítica (Positivo bajaba a Neutro).
  - Cuando la marca o su vocero es sujeto de una gestión ("la Alcaldía
    presentó…", "el alcalde entregó…"), el Positivo ya no baja a Neutro
    por tener una sola mención.
  - Empates de tono dentro de la misma noticia: se deciden con la
    evidencia del texto (gestión de la marca => Positivo; crítica
    dirigida => Negativo) en vez de ir siempre a Neutro.

## Novedades v1.32 (2026-11-02; solo Secretaría)

- Se quita la sección "📝 Resumen para informe" (pedido del usuario) y su
  módulo `resumen_informe.py`. Las secciones anteriores de este README que
  la describen quedan como historial.

## Novedades v1.33 (2026-11-02; solo Secretaría)

Correcciones a partir de la evaluación de un dossier real (189 notas, boletín
1 p.m. del 2026-11-02): 107 de 176 notas salían Positivas y 0 Negativas; más
de 60 Positivos eran menciones referenciales.

- **Tono solo por gestión** (flag `tono_solo_gestion` en el perfil):
  - Que el alcalde o la entidad *hable* (dijo, señaló, recordó) o firme una
    columna ya no sube a Positivo: el Positivo exige gestión o labor.
  - Menciones que no son de la marca se ignoran para el tono: el cargo
    ("aspirante/candidato a la Alcaldía de Bogotá", "cuando Petro era
    alcalde", "durante la administración de Petro", "sucesor del alcalde"),
    otros alcaldes ("el alcalde Cristian Portilla", "el alcalde de Cali") y
    homónimos del vocero ("Juan Manuel Galán").
  - Condolencias, homenajes y reacciones del alcalde en noticias de
    fallecimiento o despedida => Neutro (69 notas sobre Navarro Wolff salían
    Positivas), salvo que la Alcaldía ejecute una gestión (anuncia, entrega…).
  - Opinión de terceros con preocupación o crítica sobre la marca no puede
    ser Positivo, y la regla del distrito no la sube.
  - Criterio del perfil: sin "declaración que los deja bien" y con la lista
    explícita de casos Neutros.
  - Repetición sin conexión sobre el dossier: Positivos 107 -> 30.
- **Variantes del mismo rótulo** (con agrupación estricta): "Fallecimiento de
  Antonio Navarro" = "...Wolff" = "Muerte de Antonio Navarro Wolff" se unen
  si el rótulo elegido corresponde a cada nota (Navarro: 18 -> 14 subtemas;
  los ángulos distintos, como trayectoria o relación con Petro, quedan
  aparte).
- **Columna texto**: si el texto es un crédito al final del Resumen
  ("Fuente: Alcaldía de Bogotá."), se completa con las oraciones
  anteriores, literales (13 notas tenían 4 a 11 palabras).

### v1.33, segunda parte: calibración con 132 notas etiquetadas a mano

Con el archivo de etiquetas manuales del usuario (IMPACTO, TEMA, TIPO,
GÉNERO) se midió el acierto real y se calibraron las reglas:

| | v1.32 | v1.33 |
|---|---|---|
| Tono | 34 % | 93 % |
| TIPO | 43 % | 75 % |
| GÉNERO | 100 % | 100 % |
| Subtemas distintos (manual: 27) | 57 | 35 |
| Navarro Wolff (71 notas) | 19 subtemas | 3 |

- **Tono** (con `tono_solo_gestion`):
  - Medidas restrictivas del Distrito en el titular (pico y placa,
    restricciones, decretos, calendario) => Neutro.
  - Regla del usuario: Alcaldía solo como crédito => Neutro, pero si una
    secretaría distrital, una entidad del Distrito o un funcionario
    ejecuta la gestión => Positivo. También es Positivo el titular con
    "Bogotá" o la Alcaldía como sujeto de una gestión ("Bogotá nombra",
    "Bogotá abre convocatoria").
  - Nombramientos, convocatorias, aperturas, inversiones y capturas
    cuentan como gestión.
  - Crítica de un tercero que nombra a la marca o a su vocero => Negativo
    (si no la nombra, Neutro).
- **TIPO** (flag `tipo_por_actor`): medida normativa del Distrito =>
  Institucional; sin mención válida de la marca (solo el cargo,
  administraciones pasadas, otros alcaldes u homónimos) => Información
  general; Información general en que el alcalde, el secretario o la
  entidad habla o actúa oficialmente => Institucional.
- **Subtema: un solo subtema por evento grande** (regla del usuario, en
  agrupación estricta): las notas cuyos titulares comparten una frase
  distintiva repetida en al menos 3 titulares ("navarro wolff", "pico
  placa", "plan retorno") toman el subtema más frecuente del bloque, si
  corresponde a cada nota (titular + Contexto analizado + inicio del
  cuerpo).

## Novedades v1.34 (2026-11-02; Secretaría y Defensoría)

Forma del subtema (pedido del usuario: casos reales "Días dejan cinco muertos
en el suroccidente" y "Ellos, una bebé de dos meses"):

- Un subtema **jamás** lleva comas ni puntos (salvo comas de un nombre
  propio de programa, como "Bogotá, mi Ciudad, mi Casa", y cifras como
  "$42,7"), **jamás** empieza con pronombre ("Ellos", "Esto", "Su"…) y
  **jamás** es una oración "sujeto + verbo" ("Días dejan…", "Ministerio
  anunció…").
- Causa: el respaldo que arma un subtema con el titular o una oración del
  cuerpo se usaba en pases que corren después de la puerta anti-copia. Ahora:
  el validador marca estos problemas (la puerta anti-copia los manda a
  reformular), el respaldo no devuelve rótulos así (los repara sin inventar:
  "Cinco muertos en el suroccidente", "Bebé de dos meses") y una revisión
  final obligatoria antes de exportar prefiere el subtema del grupo.
- La guarda de fidelidad ya no cambia un subtema con relación con la nota por
  un respaldo peor (copia del titular o con verbo), como en Defensoría v1.28.

## Novedades v1.35 (2026-11-02; port de Grill v4.70)

Tema y subtema coherentes con el TEXTO de la noticia (pedido del usuario:
noticias iguales o similares no quedaban con el mismo subtema, y se ponían
subtemas a noticias que no tenían que ver, "agrupando por agrupar").

- **Similitud por texto** (`coherencia_texto.py`, compartido con Grill):
  TF-IDF sobre Título + Contexto analizado + CuerpoEs, sin tildes, sin
  palabras vacías y sin los tokens de marca/alias/voceros. Calibración: la
  misma noticia reescrita ≈ 0.55-0.70; hechos distintos del mismo asunto ≈
  0.15-0.20; notas ajenas ≈ 0.00-0.05.
- **Agrupación**: las uniones solo por parecido del titular se vetan si los
  dos CuerpoEs (250+ caracteres) no se parecen (coseno < 0.20). Aplica
  también con `agrupacion_estricta`.
- **Coherencia de subtemas** (`coherencia_subtemas_por_texto`), tras las
  unificaciones/consolidación y antes de los subtemas fijos, del tono y del
  tema: separa las notas sin relación textual con el subtema que recibieron
  (recuperan su subtema propio si es fiel o reciben uno nuevo) y une la
  misma noticia (similitud ≥ 0.45) bajo el rótulo de la mayoría si es fiel
  a todas. La puerta anti-copia no puede devolver un subtema rechazado.
- **Tema**: las familias de subtemas se separan si sus Contexto analizado no
  tienen relación y se unen si son muy parecidos (≥ 0.30).
- **Contexto analizado** desde el CuerpoEs cuando trae marca/alias/vocero;
  voceros también por nombre + primer apellido (expansión automática).
- **Columna texto**: quita el Título aunque difiera en forma (comillas,
  espacios, entidades); conserva el mínimo de 15 palabras de v1.30.
- `Link Ext` ya salía como texto plano desde v1.17; sin cambios.
- Rótulo de emergencia: nominaliza el verbo del titular («Secretaría General
  lanza ventanilla…» → «Lanzamiento de ventanilla…»).
