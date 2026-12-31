# Boletín de Secretaría en dos pasos

`boletin.bat` hace lo que hoy haces a mano entre la descarga y el Power BI.

**Paso 1, procesar (opciones 1 y 2)**

1. Toma el xlsx más reciente de hoy en la carpeta del programa. De esa carpeta solo lee.
2. Lo limpia, igual que la app.
3. Con clave de API, lo clasifica y lo agrega al consolidado. Sin clave, deja el dossier limpio en la carpeta del boletín para la skill.

**Paso 2, pasar a la base (opciones 3 y 4)**

1. Toma el consolidado revisado de ese boletín.
2. Agrega sus notas al final de la base (el Excel que lee el Power BI), sin Duplicadas ni No aplica.
3. Escribe el mensaje del correo y WhatsApp, con la fecha, la hora y el enlace.

## Instalar (una sola vez)

Instálalo en un equipo que vea las dos carpetas: la del programa y la de la base del Power BI.

1. Instala **Python 3.13** desde python.org. Las versiones más nuevas no sirven con los paquetes de la app.
2. Descarga este repositorio en una carpeta fija.
3. Copia `boletin_config.ejemplo.ini`, ponle el nombre `boletin_config.ini` y revisa las rutas y el enlace.
4. Crea la carpeta `.streamlit` y dentro el archivo `secrets.toml`, con los mismos valores que ya usa la app:

   ```toml
   REGIONES_CSV_URL = "..."
   INTERNET_CSV_URL = "..."
   ANTHROPIC_API_KEY = "..."   # opcional: sin ella clasifica la skill
   ```

5. Haz doble clic en `boletin.bat`. La primera vez instala los paquetes.

`boletin_config.ini` y `secrets.toml` se quedan en tu equipo: git los ignora.

## Usar en cada boletín

1. Genera el xlsx en el programa.
2. Abre `boletin.bat` y elige 1 (1 p.m.) o 2 (6 p.m.).
3. Sin clave de API, corre la skill, como hoy. Con clave, abre la lista de `por revisar` y corrige en el consolidado.
4. Cierra la base si está abierta en Excel, y elige 3 o 4.
5. En Power BI: **Actualizar**, exporta el PDF y **Publicar**.
6. Copia el mensaje que quedó en pantalla y envíalo con el PDF.

El boletín es el que eliges, no el de la hora del reloj. Puedes correr el de la 1 p.m. a la 1:10.

## Cómo cuida la base

- **Solo agrega filas al final.** El resto del archivo queda igual: otras hojas, formatos, filtros y las notas anteriores. Si las notas están en una tabla de Excel, la tabla se extiende.
- **Los encabezados de la base mandan.** Cada dato entra por el nombre de su columna: `IMPACTO` es el tono y `TEMA` es el subtema. Si una columna que venías llenando queda vacía, avisa cuál.
- **No repite.** Si eliges 3 o 4 dos veces, la segunda no agrega nada. Una nota que ya está en otro boletín tampoco se repite.
- **Correcciones.** Corrige en el consolidado y elige 3 o 4 otra vez. Si ese boletín es el último de la base, se reemplazan sus filas. Si ya hay otras debajo, no las toca y te dice qué notas corregir a mano.
- **Respaldo.** Antes de cada cambio guarda una copia en `secretaria bogota\respaldo base Power BI`. Conserva las últimas 20.
- **Ante la duda, se detiene.** Si la base está abierta, si hay algo escrito debajo de la última nota o si no encuentra `ID`, `FECHA INFORME` y `HORA B`, no escribe nada y te dice por qué.

- **Otras hojas con fórmulas o tablas dinámicas** solo se recalculan al abrir la base en Excel. Si el Power BI las lee, ábrela, actualízalas y guárdala antes de seguir.

## Mostrar solo el boletín actual

Si hoy eliges la fecha y la hora a mano en Power BI, esta columna lo hace por ti. En **Modelado → Nueva columna**, cambia `Tabla` por el nombre de tu tabla:

```
Boletín actual =
VAR dia = MAX(Tabla[FECHA INFORME])
VAR hora = MAXX(FILTER(Tabla, Tabla[FECHA INFORME] = dia), Tabla[HORA B])
RETURN IF(Tabla[FECHA INFORME] = dia && Tabla[HORA B] = hora, "Sí", "No")
```

Después arrastra `Boletín actual` a **Filtros de todas las páginas**, marca `Sí` y quita la selección de fecha y hora. `FECHA INFORME` debe ser de tipo Fecha. Pruébalo primero en una copia del `.pbix`.

Para el título con el día y la hora, crea esta medida y ponla en una tarjeta:

```
Título boletín =
FORMAT(MAX(Tabla[FECHA INFORME]), "dd/MM/yyyy") & " · " & SELECTEDVALUE(Tabla[HORA B])
```

## El enlace fijo

El enlace se mantiene si publicas siempre **el mismo archivo, con el mismo nombre y en la misma área de trabajo**, y aceptas **reemplazar** el que ya existe. Si lo publicas con otro nombre, se crea otro informe y el enlace sigue mostrando el viejo.

Si el enlace viene de **Publicar en la web**, Microsoft avisa que los cambios pueden tardar cerca de una hora en verse. Antes de enviar el mensaje, abre el enlace en una ventana de incógnito y comprueba la fecha y la hora.

Fuentes: [Publicar en la web](https://learn.microsoft.com/en-us/power-bi/collaborate-share/service-publish-to-web) y [ejemplo de Microsoft](https://learn.microsoft.com/en-gb/power-bi/create-reports/sample-covid-19-us).

## Antes de confiar en la IA

Compárala con un día que ya hayas revisado:

```bat
boletin.bat --comparar "C:\ruta\Consolidado_Secretaria_General_20261205_1pm.xlsx"
```

Dice en qué porcentaje coincide y deja un Excel con cada diferencia. No cambia tu consolidado, pero gasta saldo de la API.

## Diferencias con la skill

- La columna `texto` es la que arma la app. La skill la rehace nota por nota.
- Si un caso avanza y su subtema debe cambiar, el script no corrige las notas que ya están en el consolidado.
- La regla de Radio y Televisión (mismo Medio y misma Hora) se aplica dentro de cada archivo, no contra el consolidado.

## Si algo sale mal

| Mensaje | Qué hacer |
|---|---|
| «No hay descargas de hoy sin procesar» | Genera el xlsx en el programa. Para usar uno de otro día: `boletin.bat 1pm --archivo "C:\ruta\archivo.xlsx"`. |
| «Hay otras descargas de hoy sin procesar» | Si también son de este boletín, repite la opción. Si no, ignora el aviso. |
| «está abierto en Excel, aquí o en otro equipo» | Ciérralo y elige 3 o 4 otra vez. |
| «No se encuentra» la base o la carpeta | Conecta la unidad o la VPN. |
| «El modelo no devolvió N notas» | Elige otra vez 1 o 2: solo se clasifican esas. |
| Faltó pasar un boletín de otro día | `boletin.bat 6pm --actualizar --fecha 30-12-2026` |
