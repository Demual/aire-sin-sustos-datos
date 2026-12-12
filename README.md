# Datos de Aire sin sustos

La tarea diaria que sustituye a la API de calidad del aire de Open-Meteo, que
no permite el uso comercial y la app llevará anuncios. Baja la previsión de
Copernicus (CAMS), la reparte en cuadros de medio grado y la publica como
ficheros estáticos en Cloudflare Pages, que los sirve gratis y sin límite de
tráfico. La app baja solo el cuadro donde está.

## Qué hace cada día

1. **Descarga** del Atmosphere Data Store (`aire/descarga.py`), en paralelo:
   - la previsión europea de las 00 UTC, de 0 a 96 h, a 0,1°: seis pólenes,
     polvo, PM2,5, PM10, ozono, NO₂ y SO₂. Se publica completa a las 08:30 UTC.
   - la global de las 00 UTC (0,4°), garantizada a las 10:00 UTC: el espesor
     óptico de toda Europa (la turbidez del cielo) y, en Canarias, que queda
     al sur del modelo europeo, el polvo, las partículas y los gases a ras de
     suelo. Si falla, la de las 12 UTC del día anterior, que cubre las mismas
     horas. Para la calima conviene la más reciente: el 25/09/2026, para dos
     días después, la de las 00 UTC veía 23 µg/m³ de polvo en Las Palmas y la
     de doce horas antes, 2.
2. **Lectura** (`aire/lectura.py`): todo a una rejilla común de 0,1° y en
   µg/m³. La europea va tal cual; de la global se toma el punto más cercano,
   sin interpolar, como Open-Meteo (en la costa, interpolar con puntos de mar
   borraba media calima).
3. **Índice europeo** de calidad del aire (`aire/eaqi.py`), en la escala de 0
   a 100 que usaba Open-Meteo y con los tramos de la Agencia Europea de Medio
   Ambiente revisados en 2024. Comparado con Open-Meteo en Madrid el
   25/09/2026: 72 horas, la mayor diferencia fue 0,5 (su redondeo).

Comparado el resultado con Open-Meteo el 25/09/2026 en Granada, Madrid,
Sevilla, Viena y Milán: pólenes, PM2,5, PM10 e índice, iguales; el polvo
difiere en décimas (Open-Meteo lo redondea a enteros). En Canarias, con la
misma pasada global, las PM10 coinciden y el polvo sale un 10 % más alto.
4. **Días pasados** (`aire/archivo.py`): la media de las primeras 24 horas de
   cada día se guarda en `archivo/AAAA-MM-DD.npz` y se publica con lo demás.
   Al día siguiente se recogen de la propia web los de la semana anterior.
5. **Cuadros** (`aire/cuadros.py`): un JSON por cuadro de 0,5° que tenga algo
   de tierra (unos 6.600; el límite gratis de Cloudflare Pages es 20.000
   ficheros), con el huso horario de cada celda.

## Probar en local

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # en Linux: .venv/bin/pip
.venv/Scripts/python -m pytest -q tests
.venv/Scripts/python -m aire --fecha 2026-09-25 --datos descargas --salida sitio
```

La clave del ADS se lee de `~/.cdsapirc` o de la variable `ADS_KEY`. Con
`--datos`, lo ya descargado no se vuelve a pedir. `--archivo` dice de dónde
salen los días pasados: una carpeta con los `.npz` o la web publicada (por
defecto, la variable `SITIO_URL`).

## El tiempo: servidor intermedio de MET Norway

La app no pide el tiempo a `api.met.no`: lo pide a esta misma web,
`/met/complete?lat=..&lon=..`, y la web se lo pide a MET Norway. Sus
condiciones (https://api.met.no/doc/TermsOfService) piden que las apps con
usuarios no llamen desde cada móvil (auditoría legal del 14/10/2026, A-R1).

- `functions/met/complete.js` es una función de Cloudflare Pages. Se publica
  con la web, en el mismo `wrangler pages deploy` de la tarea, y solo se
  ejecuta en esa ruta: los cuadros siguen siendo estáticos.
- `proxy/met.mjs` es la lógica, sin nada de Cloudflare:
  - redondea las coordenadas a dos decimales;
  - pide la versión «complete» con un User-Agent con contacto que nombra a
    JR Soft y a las apps que lo usan (Aire sin sustos y Plic);
  - guarda cada respuesta en la caché de Cloudflare hasta su `Expires`, y un
    día más;
  - al caducar, vuelve a pedir con `If-Modified-Since` (un 304 alarga la
    copia);
  - espera a MET como mucho 8 segundos;
  - si MET falla, da la última copia diez minutos, siempre que MET la haya
    confirmado en las últimas seis horas; si no, un 503 o un 502;
  - con un 429 (o un 403) frena todo el centro de datos lo que pida su
    `Retry-After`, y al menos diez minutos;
  - límites que no molestan a un usuario normal (las cifras y su porqué, en
    `LIMITES` de `proxy/met.mjs`): como mucho 150.000 llamadas a MET al día y
    600 por minuto en cada centro de datos, y 300 por minuto por IP; lo que
    sale de la caché no cuenta;
  - si la caché falla, contesta igual.
  - A la app le pasa `Expires`, `Last-Modified` y la hora de la previsión
    (`X-Aire-Prevision`), y le contesta 304 si ya tiene esa previsión.
- La caché, el freno y los límites son de cada centro de datos de Cloudflare
  (la Cache API no es global).
- No guarda registros. Para el límite por IP, la IP se convierte en un
  resumen SHA-256 con una sal aleatoria de cada centro y cada día, que no
  permite recuperarla y caduca a los dos minutos. MET Norway solo ve la IP de
  Cloudflare.
- Coste: el plan gratuito de Workers, que cubre las funciones de Pages
  (100.000 invocaciones al día en la cuenta, también las de Plic). Esa cuota
  solo se puede proteger antes de que se ejecute la función, con una regla
  de límite de peticiones de Cloudflare, y en `*.pages.dev` no las hay: haría
  falta un dominio propio.

Probarlo en local, sin desplegar nada:

```bash
node --test proxy/met.test.mjs
npx wrangler@3 pages dev sitio_base --port 8788
curl "http://127.0.0.1:8788/met/complete?lat=40.42&lon=-3.70"
```

Desde el emulador de Android, la app se compila con
`--dart-define=MET_URL=http://10.0.2.2:8788/met`.

## Los ficheros

`/v1/{lat0}_{lon0}.json`, con la esquina suroeste del cuadro redondeada hacia
abajo a medio grado: Granada (37,18, −3,60) está en `/v1/37.0_-4.0.json`. Si
no existe (mar, o fuera de Europa y Canarias), la respuesta es 404 gracias a
`sitio_base/404.html`: sin él, Cloudflare Pages toma la web por una aplicación
de una sola página y devuelve la portada con un 200, que la app lee como una
respuesta rota.

```jsonc
{
  "version": 1,
  "run": "2026-09-25T00:00Z",        // pasada del modelo europeo
  "generated": "2026-09-25T08:58Z",
  "lat0": 37.0, "lon0": -4.0, "step": 0.1, "rows": 5, "cols": 5,
  "tz": ["Europe/Madrid"],            // uno, o uno por celda si hay frontera
  "start": "2026-09-25T00:00Z", "hours": 97,
  "hourly": {
    "olive_pollen": {"scale": 10, "cells": [0, 0, [0, 12, null, …], …]},
    …
  },
  "dailyStart": "2026-09-18", "days": 7,
  "daily": { … }                      // medias de días UTC, mismo formato
}
```

- 25 celdas de 0,1°, de suroeste a noreste, fila a fila: la de (lat, lon) es
  `fila * cols + col`, con `fila = floor((lat − lat0) / 0,1)`.
- Cada celda es `null` (sin datos), un entero (la serie no cambia: casi
  siempre ceros de polen fuera de temporada) o la lista con huecos.
- El valor real es el entero dividido por `scale`.
- Variables con los nombres de Open-Meteo: `alder_pollen`, `birch_pollen`,
  `grass_pollen`, `mugwort_pollen`, `olive_pollen`, `ragweed_pollen`
  (granos/m³), `dust`, `pm2_5`, `pm10` (µg/m³), `aerosol_optical_depth` y
  `european_aqi`. Una variable sin ningún dato en el cuadro no sale: el polen
  en Canarias, donde no hay modelo.
- `/v1/info.json` resume la última pasada.

## Puesta en marcha

1. Un repositorio **público** en GitHub con esta carpeta como raíz (las
   Actions de un repositorio público no gastan minutos).
2. En Cloudflare, un proyecto de Pages de subida directa con rama de
   producción `main`. Su nombre va en la variable del repositorio
   `PROYECTO_PAGES` y su dirección (`https://<proyecto>.pages.dev`) en
   `SITIO_URL`. Al crearlo, súbele a mano lo de `sitio_base/`: la tarea lee
   de la web los días pasados y falla si la dirección todavía no existe.
3. Secretos del repositorio: `ADS_KEY` (la clave del ADS),
   `CLOUDFLARE_API_TOKEN` (con permiso «Cloudflare Pages: Edit») y
   `CLOUDFLARE_ACCOUNT_ID`.

`.github/workflows/diaria.yml` se ejecuta a las 10:15 UTC y, de repuesto, a
las 14:45, 18:40, 22:30, 02:30 y 06:30 UTC, repartidas por el día. GitHub no
garantiza las tareas programadas (el 27/09/2026 no lanzó dos) y las lanza con
horas de retraso: del 09 al 12/12/2026 llegaron con 14-15 h, todas de
madrugada, y la web se quedó cuatro días en la pasada del 08/12. Por eso cada
programada genera la pasada más reciente que ya existe: la del día desde las
10:00 UTC y, antes, la de ayer; si la web ya la tiene, termina en un par de
minutos sin llamar a Copernicus (al lanzarla a mano se genera siempre la del
día). Al terminar, `aire/al_dia.py` comprueba la web: si su pasada tiene más
de 36 h (la más reciente posible nunca pasa de 34), la tarea sale en rojo y
GitHub avisa por correo. Después
de publicar borra las publicaciones viejas de Cloudflare (`aire/despliegues.py`):
cada una son unos 280 MB y se guardan todas. Se quedan las tres últimas, para
poder volver atrás si una sale mal, y la que esté en marcha; al lanzarla a mano
se puede elegir cuántas. Al terminar vuelve a activarse a sí misma: GitHub
apaga las tareas programadas de los repositorios públicos tras 60 días sin
actividad.

## Licencia y atribución

Los datos de Copernicus tienen licencia CC BY 4.0. Quien los use, la app
incluida, tiene que decir:

> Contains modified Copernicus Atmosphere Monitoring Service information 2026.
> Neither the European Commission nor ECMWF is responsible for any use that may
> be made of the Copernicus information or data it contains.

La portada del sitio (`sitio_base/index.html`) lo dice y explica los cambios.
