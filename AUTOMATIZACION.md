# Boletín de Secretaría en un solo paso

`boletin.bat` hace lo que hoy haces a mano entre la descarga y el Power BI:

1. Limpia el xlsx, igual que la app.
2. Clasifica las notas con IA, si pusiste una clave de API.
3. Agrega las notas al consolidado de la 1 p.m. o de las 6 p.m., en las carpetas de siempre.
4. Agrega las notas al Excel acumulado del Power BI, sin Duplicadas ni No aplica, y marca el boletín actual.
5. Escribe el txt de resumen y una lista de casos por revisar.

## Instalar (una sola vez, en tu equipo)

1. Instala **Python 3.13** desde python.org. Las versiones más nuevas no sirven con los paquetes de la app.
2. Descarga este repositorio en una carpeta fija.
3. Copia `boletin_config.ejemplo.ini`, ponle el nombre `boletin_config.ini` y escribe la ruta de tu carpeta `secretaria bogota`.
4. Crea la carpeta `.streamlit` y dentro el archivo `secrets.toml`, con los mismos valores que ya usa la app:

   ```toml
   REGIONES_CSV_URL = "..."
   INTERNET_CSV_URL = "..."
   ANTHROPIC_API_KEY = "..."   # opcional: sin ella clasifica la skill
   ```

5. Haz doble clic en `boletin.bat`. La primera vez instala los paquetes.

`boletin_config.ini` y `secrets.toml` se quedan en tu equipo: git los ignora.

## Usar cada día

**Con clave de API**

1. Deja el xlsx del programa en `secretaria bogota\entrada`.
2. Abre `boletin.bat` y elige 1 (1 p.m.) o 2 (6 p.m.).
3. Abre la lista de `por revisar`. Si corriges algo, hazlo en el consolidado, guárdalo y elige 3 o 4.
4. En Power BI, pulsa **Actualizar** y exporta el PDF.

**Sin clave de API**

1. Deja el xlsx en `entrada` y elige 1 o 2. Queda el dossier limpio en la carpeta del boletín.
2. Corre la skill de Secretaría, como siempre.
3. Elige 3 (1 p.m.) o 4 (6 p.m.): toma el consolidado de la skill y lo suma al Excel del Power BI.
4. En Power BI, pulsa **Actualizar** y exporta el PDF.

El boletín es el que eliges, no el de la hora del reloj. Puedes correr el de la 1 p.m. a la 1:10.

## Conectar el Power BI (una sola vez)

El Excel del Power BI **acumula** todos los boletines. Cada nota lleva su `FECHA INFORME`, su `HORA B` y una columna nueva, **`Boletín actual`**, que dice `Sí` solo en las notas del último boletín.

1. En `boletin_config.ini`, pon en `excel_power_bi` la ruta del Excel acumulado que usas hoy.
2. Corre un boletín. Tu Excel no se toca: el script copia su historia a otro archivo, al lado, terminado en `_automatico`. Conserva los encabezados, el nombre de la hoja y el de la tabla.
3. Haz una copia del `.pbix`. En Power BI Desktop: **Transformar datos → Configuración de origen de datos → Cambiar origen** y elige el archivo `_automatico`.
4. Pulsa **Actualizar**. En el panel **Filtros**, arrastra `Boletín actual` a **Filtros de todas las páginas** y marca `Sí`. Si una página muestra la evolución de varios días, pon el filtro solo en las demás páginas.
5. Si tienes segmentadores de fecha u hora, déjalos sin selección o quítalos.
6. Para el título con el día y la hora, crea esta medida y ponla en una tarjeta. Cambia `Tabla` por el nombre de tu tabla:

   ```
   Título boletín =
   "Boletín del " & FORMAT(MAX(Tabla[FECHA INFORME]), "dd/MM/yyyy")
       & " · " & SELECTEDVALUE(Tabla[HORA B])
   ```

Desde ahí, en cada boletín solo pulsas **Actualizar** y exportas el PDF: el informe pasa solo de la 1 p.m. a las 6 p.m. y al día siguiente.

Cosas que conviene saber:

- Trabaja solo con el archivo `_automatico`. Lo que pegues a mano en el anterior ya no llega al informe.
- Las correcciones van en el consolidado. Después elige 3 o 4: se reemplazan solo las notas de ese boletín.
- Si a un día le falta un boletín en el Excel y su consolidado está en las carpetas, se agrega solo.
- Para ver un boletín anterior, quita el filtro `Boletín actual` y elige la fecha y la hora.
- Se guardan valores, no hipervínculos. En `ENLACE` queda la dirección completa.
- La versión anterior del Excel queda en la carpeta `respaldo`.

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
| «estaba abierto en Excel: las notas quedaron en …_v2» | Sigue en el `_v2` y cierra el anterior sin guardar. |
| «NO se actualizó» el Excel del Power BI | Ciérralo y elige 3 o 4. |
| «El modelo no devolvió N notas» | Elige otra vez 1 o 2: solo se clasifican esas. |
| Cualquier ERROR | El xlsx sigue en `entrada`: corrige y vuelve a correr. No se repiten notas. |

Los xlsx procesados quedan en `entrada\procesados`.
