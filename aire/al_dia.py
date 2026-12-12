"""Que la web no se quede atrás en silencio.

    python -m aire.al_dia          # con SITIO_URL

Termina con error (y la GitHub Action, en rojo: GitHub avisa por correo) si la
pasada que tiene la web es de hace más de [LIMITE]. Del 09 al 12/12/2026 todas
las ejecuciones salieron en verde sin publicar nada y la web se quedó cuatro
días en la pasada del 08/12; solo se supo porque la app lo decía.

Se mide desde la pasada (las 00 UTC de su día). La más reciente que puede haber
es la de hoy desde las 10:00 UTC y, antes, la de ayer: nunca tiene más de 34 h.
Con más de 36 h, la tarea no ha publicado lo que debía.
"""

import datetime as dt
import os
import sys
import time

from .principal import info_de_la_web, pasada_de

LIMITE = dt.timedelta(hours=36)
INTENTOS = 3
ESPERA = 20  # segundos entre intentos


def comprobar(info: dict, ahora: dt.datetime) -> str | None:
    """El aviso si la pasada de [info] es demasiado vieja, o None si va bien."""
    pasada = pasada_de(info)
    horas = (ahora - pasada) / dt.timedelta(hours=1)
    if ahora - pasada > LIMITE:
        return (
            f"La web sigue con la pasada del {pasada:%d/%m/%Y} ({horas:.0f} h, más de "
            f"{LIMITE / dt.timedelta(hours=1):.0f}): la tarea no ha publicado la de los días siguientes."
        )
    print(f"La web tiene la pasada del {pasada:%d/%m/%Y} ({horas:.0f} h): al día.")
    return None


def main(ahora: dt.datetime | None = None, espera: float = ESPERA) -> int:
    sitio = os.environ.get("SITIO_URL")
    if not sitio:
        print("::error title=Web sin comprobar::Falta la variable SITIO_URL.")
        return 1
    # Si la web no contesta, o aún no enseña lo que se acaba de publicar, se
    # mira un par de veces más antes de dar la alarma.
    for intento in range(1, INTENTOS + 1):
        error: Exception | None = None
        aviso: str | None = None
        try:
            aviso = comprobar(info_de_la_web(sitio), ahora or dt.datetime.now(dt.timezone.utc))
        except Exception as e:
            error = e
        if error is None and aviso is None:
            return 0
        if intento < INTENTOS:
            print(f"{aviso or f'No se pudo leer la web ({error})'}. Otra vez en {espera:.0f} s.", flush=True)
            time.sleep(espera)
    if error is not None:
        print(f"::error title=Web sin comprobar::No se pudo leer la pasada de {sitio}: {error}")
    else:
        print(f"::error title=La web no se renueva::{aviso}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
