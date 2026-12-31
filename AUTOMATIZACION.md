# Boletín de Secretaría con `boletin.bat`

El script se instala en **tu equipo**, donde está Claude. En el equipo remoto no se instala nada.

| Paso | Dónde | Quién |
|---|---|---|
| 1. Generar el xlsx en el programa | Remoto | Tú |
| 2. Copiarlo a `secretaria bogota\entrada` | Los dos | Tú |
| 3. Limpiarlo, igual que la app | Tu equipo | **Script**, opción 1 o 2 |
| 4. Clasificar con la skill | Tu equipo | **Claude**, cuando se lo pides |
| 5. Preparar las filas de la base y el mensaje | Tu equipo | **Script**, opción 3 o 4 |
| 6. Copiar ese xlsx al remoto y pegar sus filas al final de la base | Los dos | Tú |
| 7. Actualizar el Power BI, exportar el PDF y publicar | Remoto | Tú |
| 8. Enviar el correo y el WhatsApp | Donde lo haces hoy | Tú |

La opción 1 es la de la 1 p.m. y la 2 la de las 6 p.m.; la 3 y la 4 siguen el mismo orden. El boletín es el que eliges, no el de la hora del reloj.

## Pedírselo a Claude

En vez de abrir `boletin.bat`, puedes pedírselo a Claude en la aplicación de escritorio. En la pestaña **Code**, abre la carpeta de este repositorio y escribe:

- `/boletin instalar`: prepara tu equipo y te dice qué falta.
- `/boletin probar`: mira la ventana remota, sin cambiar nada, y dice si puede manejarla.
- `/boletin 1pm` o `/boletin 6pm`: hace el boletín.

Se detiene dos veces para que apruebes: después de clasificar y antes de publicar. Los envíos los haces tú.

Para que maneje la ventana remota, activa **Computer use** en la configuración de la aplicación y deja la conexión abierta. Pide antes autorización a quien administra ese equipo, porque Claude toma capturas de esa pantalla. Sin eso, `/boletin` hace lo de tu equipo y te va diciendo qué copiar y pegar.

## Instalar (una sola vez, en tu equipo)

1. Instala **Python 3.13** desde python.org. Las versiones más nuevas no sirven con los paquetes de la app.
2. Descarga este repositorio en una carpeta fija.
3. Copia la base del Power BI del equipo remoto al tuyo, en `secretaria bogota\plantilla`.
4. Copia `boletin_config.ejemplo.ini`, ponle el nombre `boletin_config.ini` y revisa las rutas y el enlace.
5. Crea la carpeta `.streamlit` y dentro el archivo `secrets.toml`, con los mismos valores que ya usa la app:

   ```toml
   REGIONES_CSV_URL = "..."
   INTERNET_CSV_URL = "..."
   ANTHROPIC_API_KEY = "..."   # opcional: sin ella clasifica la skill
   ```

6. Haz doble clic en `boletin.bat`. La primera vez instala los paquetes.

`boletin_config.ini` y `secrets.toml` se quedan en tu equipo: git los ignora.

## Pegar las filas

El paso 5 deja un xlsx en la carpeta `para pegar` del boletín. Trae solo las filas nuevas, sin encabezado, sin Duplicadas ni No aplica, y con las columnas en el orden de la base.

1. Copia ese archivo al equipo remoto y ábrelo allá. No copies las celdas de un equipo a otro: se pueden dañar las fechas y los enlaces.
2. Las filas ya vienen seleccionadas: pulsa Ctrl+C.
3. En la base, quita los filtros si hay alguno puesto.
4. Párate en la columna A de la primera fila vacía, pega y guarda.

- **No pegues dos veces el mismo boletín.** Si corriges el consolidado y vuelves a preparar las filas, borra primero las de ese boletín en la base.
- **Tu copia de la base solo se lee.** Cámbiala por una reciente si en la real cambian las columnas, o de vez en cuando, para que detecte notas ya cargadas en otros boletines.
- **Columnas vacías.** Si una columna que venías llenando queda vacía, el script avisa cuál.

## Si tu equipo ve la carpeta de la base

Pon la ruta real en `base_power_bi` y el script agrega las filas dentro de la base, sin que las pegues. Deja igual el resto del archivo, guarda antes una copia en `secretaria bogota\respaldo base Power BI` y no repite boletines. Si la base está abierta o hay algo escrito debajo de la última nota, no escribe nada y dice por qué. Las otras hojas con fórmulas o tablas dinámicas solo se recalculan al abrirla en Excel.

## Con clave de API

Las opciones 1 y 2 también clasifican, y no hace falta correr la skill. Revisa la lista de `por revisar`, corrige en el consolidado y sigue con la 3 o la 4. La API se paga aparte de la suscripción a Claude.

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
| «No hay descargas de hoy sin procesar» | Copia el xlsx a `entrada`. Para usar uno de otro día: `boletin.bat 1pm --archivo "C:\ruta\archivo.xlsx"`. |
| «Hay otras descargas de hoy sin procesar» | Si también son de este boletín, repite la opción. Si no, ignora el aviso. |
| «No hay consolidado» | Falta correr la skill con ese boletín. |
| «Cierra en Excel…» o «está abierto en Excel» | Ciérralo y elige 3 o 4 otra vez. |
| «Ya habías preparado las filas» | Si ya las pegaste, borra las de ese boletín en la base antes de pegar. |
| «El modelo no devolvió N notas» | Elige otra vez 1 o 2: solo se clasifican esas. |
| Faltó un boletín de otro día | `boletin.bat 6pm --actualizar --fecha 30-12-2026` |
