# Boletín de Secretaría en un solo paso

`boletin.bat` hace lo que hoy haces a mano entre la descarga y el Power BI:

1. Limpia el xlsx, igual que la app.
2. Clasifica las notas con IA, si pusiste una clave de API.
3. Agrega las notas al consolidado de la 1 p.m. o de las 6 p.m., en las carpetas de siempre.
4. Escribe el Excel del Power BI, sin Duplicadas ni No aplica.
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
4. Actualiza el Power BI.

**Sin clave de API**

1. Deja el xlsx en `entrada` y elige 1 o 2. Queda el dossier limpio en la carpeta del boletín.
2. Corre la skill de Secretaría, como siempre.
3. Elige 3 o 4 para sacar el Excel del Power BI.

El boletín es el que eliges, no el de la hora del reloj. Puedes correr el de la 1 p.m. a la 1:10.

## Conectar el Power BI (una sola vez)

El Excel queda en `secretaria bogota\Power BI\Base_PowerBI_Secretaria.xlsx` y se reemplaza en cada boletín con las notas de ese boletín. La hoja se llama `Resultado`.

En Power BI Desktop: **Transformar datos → Configuración de origen de datos → Cambiar origen** y elige ese archivo. Haz antes una copia del `.pbix`. Si tu informe acumula varios días o usa otro nombre de hoja, no lo conectes todavía: hay que ajustar el script.

Si `excel_power_bi` apunta a un Excel que ya tenías, el script no lo toca y escribe otro terminado en `_automatico`.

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
