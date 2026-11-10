"""Cuándo se genera y cuándo no: `--si-falta` frente a la hora de la pasada.

GitHub lanza las programadas con horas de retraso: la de las 17:40 UTC cruzó
la medianoche el 03/11 y el 10/11/2026, cuando la pasada del día nuevo aún no
existía, y Copernicus contestó 400.
"""

import datetime as dt

import pytest
import requests

from aire import principal

HOY = dt.date(2026, 11, 10)
AYER = HOY - dt.timedelta(days=1)
PROGRAMADA = ["--si-falta"]
MANUAL: list[str] = []


def _a_las(hora: int, minuto: int = 0, dia: dt.date = HOY) -> dt.datetime:
    return dt.datetime(dia.year, dia.month, dia.day, hora, minuto, tzinfo=dt.timezone.utc)


class Tarea:
    """`main` sin red: apunta a qué llama y lo que deja para los pasos siguientes."""

    def __init__(self, monkeypatch, tmp_path):
        self.salida = tmp_path / "salida_action"
        self.salida.write_text("", encoding="utf-8")
        self.preguntas_a_la_web: list[dt.date] = []
        self.generados: list[dt.date] = []
        self.ya_publicado = False
        self.fallo: Exception | None = None
        self.carpeta = tmp_path / "sitio"
        monkeypatch.setenv("GITHUB_OUTPUT", str(self.salida))
        monkeypatch.setattr(principal, "_ya_publicado", self._ya_publicado)
        monkeypatch.setattr(principal, "generar", self._generar)

    def _ya_publicado(self, dia, sitio):
        self.preguntas_a_la_web.append(dia)
        return self.ya_publicado

    def _generar(self, dia, salida, datos, fuente_archivo):
        self.generados.append(dia)
        if self.fallo:
            raise self.fallo
        return {}

    def lanzar(self, argumentos: list[str], ahora: dt.datetime) -> int:
        return principal.main([*argumentos, "--salida", str(self.carpeta)], ahora=ahora)

    @property
    def publicar(self) -> str:
        return self.salida.read_text(encoding="utf-8").strip()


@pytest.fixture
def tarea(monkeypatch, tmp_path) -> Tarea:
    return Tarea(monkeypatch, tmp_path)


@pytest.mark.parametrize("ahora", [_a_las(0, 0), _a_las(0, 51), _a_las(8, 30), _a_las(9, 59)])
def test_antes_de_la_hora_la_programada_termina_sin_llamar_a_nadie(tarea, ahora):
    assert tarea.lanzar(PROGRAMADA, ahora) == 0
    assert tarea.generados == []
    assert tarea.preguntas_a_la_web == []
    assert tarea.publicar == "publicar=false"


@pytest.mark.parametrize("ahora", [_a_las(10, 0), _a_las(10, 15), _a_las(23, 59)])
def test_desde_la_hora_la_programada_genera_si_falta(tarea, ahora):
    assert tarea.lanzar(PROGRAMADA, ahora) == 0
    assert tarea.generados == [HOY]
    assert tarea.publicar == "publicar=true"


def test_el_cruce_de_medianoche_cambia_de_dia_y_vuelve_a_esperar(tarea):
    tarea.lanzar(PROGRAMADA, _a_las(23, 59, AYER))
    assert tarea.generados == [AYER]

    tarea.lanzar(PROGRAMADA, _a_las(0, 0))
    assert tarea.generados == [AYER], "a las 00:00 aún no puede estar la pasada del día nuevo"


def test_con_la_pasada_ya_publicada_no_genera(tarea):
    tarea.ya_publicado = True
    assert tarea.lanzar(PROGRAMADA, _a_las(12, 30)) == 0
    assert tarea.preguntas_a_la_web == [HOY]
    assert tarea.generados == []
    assert tarea.publicar == "publicar=false"


def test_un_400_cuando_la_pasada_ya_deberia_estar_sigue_fallando(tarea):
    tarea.fallo = requests.HTTPError("400 Client Error: Bad Request")
    with pytest.raises(requests.HTTPError):
        tarea.lanzar(PROGRAMADA, _a_las(10, 15))
    assert tarea.publicar == ""


def test_un_error_de_red_de_la_tarde_sigue_fallando(tarea):
    tarea.fallo = requests.ConnectionError("sin red")
    with pytest.raises(requests.ConnectionError):
        tarea.lanzar(PROGRAMADA, _a_las(17, 40))
    assert tarea.publicar == ""


def test_la_manual_no_mira_la_hora(tarea):
    assert tarea.lanzar(MANUAL, _a_las(0, 51)) == 0
    assert tarea.generados == [HOY]
    assert tarea.publicar == "publicar=true"


def test_la_manual_de_madrugada_falla_si_copernicus_falla(tarea):
    tarea.fallo = requests.HTTPError("400 Client Error: Bad Request")
    with pytest.raises(requests.HTTPError):
        tarea.lanzar(MANUAL, _a_las(0, 51))


def test_con_fecha_pasada_la_hora_de_hoy_no_importa(tarea):
    assert tarea.lanzar([*PROGRAMADA, "--fecha", AYER.isoformat()], _a_las(0, 51)) == 0
    assert tarea.generados == [AYER]


def test_sin_reloj_inyectado_usa_la_hora_utc(tarea, monkeypatch):
    class Reloj(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return _a_las(0, 51).astimezone(tz)

    monkeypatch.setattr(principal.dt, "datetime", Reloj)
    assert principal.main([*PROGRAMADA, "--salida", str(tarea.carpeta)]) == 0
    assert tarea.generados == []
    assert tarea.publicar == "publicar=false"
