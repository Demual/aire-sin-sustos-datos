"""Cuándo se genera y cuándo no: `--si-falta` frente a la hora de la pasada.

GitHub lanza las programadas con horas de retraso. La de las 17:40 UTC cruzó
la medianoche el 03/11 y el 10/11/2026, cuando la pasada del día nuevo aún no
existía, y Copernicus contestó 400. Del 09 al 12/12/2026 llegaron todas con
14-15 h de retraso, de madrugada: no hacían nada y la web se quedó cuatro días
en la pasada del 08/12. Antes de la hora, la programada publica la de ayer si
la web no la tiene.
"""

import datetime as dt
import io
import json

import pytest
import requests

from aire import principal

HOY = dt.date(2026, 11, 10)
AYER = HOY - dt.timedelta(days=1)
ANTEAYER = HOY - dt.timedelta(days=2)
PROGRAMADA = ["--si-falta"]
MANUAL: list[str] = []


def _a_las(hora: int, minuto: int = 0, dia: dt.date = HOY) -> dt.datetime:
    return dt.datetime(dia.year, dia.month, dia.day, hora, minuto, tzinfo=dt.timezone.utc)


class Tarea:
    """`main` sin red: apunta a qué llama y lo que deja para los pasos siguientes.

    [web] es el día de la pasada que tiene la web (None: no contesta). Como en
    la GitHub Action, lo generado se publica: la web pasa a tenerlo.
    """

    def __init__(self, monkeypatch, tmp_path):
        self.salida = tmp_path / "salida_action"
        self.salida.write_text("", encoding="utf-8")
        self.preguntas_a_la_web = 0
        self.generados: list[dt.date] = []
        self.web: dt.date | None = ANTEAYER
        self.fallo: Exception | None = None
        self.carpeta = tmp_path / "sitio"
        monkeypatch.setenv("GITHUB_OUTPUT", str(self.salida))
        monkeypatch.setenv("SITIO_URL", "https://ejemplo.pages.dev")
        monkeypatch.setattr(principal, "_pasada_en_la_web", self._pasada_en_la_web)
        monkeypatch.setattr(principal, "generar", self._generar)

    def _pasada_en_la_web(self, sitio):
        assert sitio == "https://ejemplo.pages.dev"
        self.preguntas_a_la_web += 1
        return self.web

    def _generar(self, dia, salida, datos, fuente_archivo):
        self.generados.append(dia)
        if self.fallo:
            raise self.fallo
        return {}

    def lanzar(self, argumentos: list[str], ahora: dt.datetime) -> int:
        self.salida.write_text("", encoding="utf-8")
        codigo = principal.main([*argumentos, "--salida", str(self.carpeta)], ahora=ahora)
        if self.publicar == "publicar=true":
            self.web = self.generados[-1]
        return codigo

    @property
    def publicar(self) -> str:
        return self.salida.read_text(encoding="utf-8").strip()


@pytest.fixture
def tarea(monkeypatch, tmp_path) -> Tarea:
    return Tarea(monkeypatch, tmp_path)


# Antes de la hora de la pasada del día (10:00 UTC).


@pytest.mark.parametrize("ahora", [_a_las(0, 0), _a_las(0, 51), _a_las(8, 56), _a_las(9, 59)])
def test_antes_de_la_hora_la_programada_publica_la_de_ayer_si_falta(tarea, ahora):
    tarea.web = ANTEAYER
    assert tarea.lanzar(PROGRAMADA, ahora) == 0
    assert tarea.generados == [AYER]
    assert tarea.publicar == "publicar=true"


@pytest.mark.parametrize("ahora", [_a_las(0, 0), _a_las(0, 51), _a_las(8, 56), _a_las(9, 59)])
def test_antes_de_la_hora_con_la_de_ayer_ya_publicada_no_hace_nada(tarea, ahora):
    tarea.web = AYER
    assert tarea.lanzar(PROGRAMADA, ahora) == 0
    assert tarea.preguntas_a_la_web == 1
    assert tarea.generados == []
    assert tarea.publicar == "publicar=false"


def test_tras_dias_sin_publicar_salta_a_la_de_ayer(tarea):
    """El 12/12/2026 a las 08:56 UTC la web aún tenía la del 08/12."""
    tarea.web = HOY - dt.timedelta(days=4)
    tarea.lanzar(PROGRAMADA, _a_las(8, 56))
    assert tarea.generados == [AYER], "la más reciente que hay, no las de los días perdidos"


def test_las_programadas_que_llegan_de_madrugada_ya_no_se_pierden(tarea):
    """Las cuatro del 09/12/2026 cayeron el 10/12 a las 00:56, 03:29, 05:16 y
    07:06 UTC: la primera publica la del 09 y las otras ya no hacen nada."""
    tarea.web = ANTEAYER
    for hora, minuto in [(0, 56), (3, 29), (5, 16), (7, 6)]:
        assert tarea.lanzar(PROGRAMADA, _a_las(hora, minuto)) == 0
    assert tarea.generados == [AYER]
    assert tarea.web == AYER


def test_si_la_web_no_contesta_genera_igual(tarea):
    tarea.web = None
    tarea.lanzar(PROGRAMADA, _a_las(3, 0))
    assert tarea.generados == [AYER]
    assert tarea.publicar == "publicar=true"


def test_no_pisa_una_pasada_mas_nueva_que_la_de_ayer(tarea):
    """Una manual puede haber publicado la de hoy antes de las 10:00 UTC."""
    tarea.web = HOY
    tarea.lanzar(PROGRAMADA, _a_las(9, 30))
    assert tarea.generados == []
    assert tarea.publicar == "publicar=false"


# Desde la hora de la pasada del día.


@pytest.mark.parametrize("ahora", [_a_las(10, 0), _a_las(10, 15), _a_las(23, 59)])
def test_desde_la_hora_la_programada_genera_la_de_hoy_si_falta(tarea, ahora):
    tarea.web = AYER
    assert tarea.lanzar(PROGRAMADA, ahora) == 0
    assert tarea.generados == [HOY]
    assert tarea.publicar == "publicar=true"


def test_con_la_pasada_de_hoy_ya_publicada_no_genera(tarea):
    tarea.web = HOY
    assert tarea.lanzar(PROGRAMADA, _a_las(12, 30)) == 0
    assert tarea.preguntas_a_la_web == 1
    assert tarea.generados == []
    assert tarea.publicar == "publicar=false"


# Los dos lados de la medianoche.


def test_el_cruce_de_medianoche_no_repite_ni_se_salta_ningun_dia(tarea):
    tarea.web = ANTEAYER
    tarea.lanzar(PROGRAMADA, _a_las(23, 59, AYER))
    assert tarea.generados == [AYER]

    tarea.lanzar(PROGRAMADA, _a_las(0, 0))
    assert tarea.generados == [AYER], "a las 00:00 la de ayer ya está en la web y la de hoy aún no existe"
    assert tarea.publicar == "publicar=false"

    tarea.lanzar(PROGRAMADA, _a_las(10, 0))
    assert tarea.generados == [AYER, HOY]


def test_si_el_dia_entero_se_pierde_la_madrugada_lo_recupera(tarea):
    """Ninguna programada cayó ayer después de las 10:00 UTC."""
    tarea.web = ANTEAYER
    tarea.lanzar(PROGRAMADA, _a_las(9, 0, AYER))
    assert tarea.generados == [], "a las 09:00 de ayer, la de anteayer ya era la más reciente"

    tarea.lanzar(PROGRAMADA, _a_las(1, 30))
    assert tarea.generados == [AYER]


# Los fallos siguen fallando.


def test_un_400_cuando_la_pasada_ya_deberia_estar_sigue_fallando(tarea):
    tarea.web = AYER
    tarea.fallo = requests.HTTPError("400 Client Error: Bad Request")
    with pytest.raises(requests.HTTPError):
        tarea.lanzar(PROGRAMADA, _a_las(10, 15))
    assert tarea.publicar == ""


def test_un_fallo_al_generar_la_de_ayer_tambien_falla(tarea):
    tarea.web = ANTEAYER
    tarea.fallo = requests.HTTPError("400 Client Error: Bad Request")
    with pytest.raises(requests.HTTPError):
        tarea.lanzar(PROGRAMADA, _a_las(3, 0))
    assert tarea.generados == [AYER]
    assert tarea.publicar == ""


def test_un_error_de_red_de_la_tarde_sigue_fallando(tarea):
    tarea.web = AYER
    tarea.fallo = requests.ConnectionError("sin red")
    with pytest.raises(requests.ConnectionError):
        tarea.lanzar(PROGRAMADA, _a_las(17, 40))
    assert tarea.publicar == ""


# Las manuales y las de una fecha pedida.


def test_la_manual_no_mira_la_hora_ni_la_web(tarea):
    tarea.web = HOY
    assert tarea.lanzar(MANUAL, _a_las(0, 51)) == 0
    assert tarea.generados == [HOY]
    assert tarea.preguntas_a_la_web == 0
    assert tarea.publicar == "publicar=true"


def test_la_manual_de_madrugada_falla_si_copernicus_falla(tarea):
    tarea.fallo = requests.HTTPError("400 Client Error: Bad Request")
    with pytest.raises(requests.HTTPError):
        tarea.lanzar(MANUAL, _a_las(0, 51))


def test_con_fecha_pasada_la_hora_de_hoy_no_importa(tarea):
    tarea.web = ANTEAYER
    assert tarea.lanzar([*PROGRAMADA, "--fecha", AYER.isoformat()], _a_las(0, 51)) == 0
    assert tarea.generados == [AYER]


def test_con_fecha_pedida_no_cambia_de_dia(tarea):
    tarea.web = ANTEAYER
    assert tarea.lanzar([*PROGRAMADA, "--fecha", HOY.isoformat()], _a_las(0, 51)) == 0
    assert tarea.generados == []
    assert tarea.preguntas_a_la_web == 0
    assert tarea.publicar == "publicar=false"


def test_sin_reloj_inyectado_usa_la_hora_utc(tarea, monkeypatch):
    class Reloj(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return _a_las(0, 51).astimezone(tz)

    tarea.web = AYER
    monkeypatch.setattr(principal.dt, "datetime", Reloj)
    assert principal.main([*PROGRAMADA, "--salida", str(tarea.carpeta)]) == 0
    assert tarea.generados == []
    assert tarea.preguntas_a_la_web == 1
    assert tarea.publicar == "publicar=false"


# Lo que se lee de la web.


class _Respuesta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _web_que_contesta(monkeypatch, cuerpo: bytes | Exception) -> list[str]:
    pedidas: list[str] = []

    def abrir(peticion, timeout):
        pedidas.append(peticion.full_url)
        if isinstance(cuerpo, Exception):
            raise cuerpo
        return _Respuesta(cuerpo)

    monkeypatch.setattr(principal.urllib.request, "urlopen", abrir)
    return pedidas


def test_la_pasada_de_la_web_se_lee_de_su_info(monkeypatch):
    pedidas = _web_que_contesta(monkeypatch, json.dumps({"run": "2026-12-08T00:00Z"}).encode())
    assert principal._pasada_en_la_web("https://ejemplo.pages.dev/") == dt.date(2026, 12, 8)
    assert pedidas[0].startswith("https://ejemplo.pages.dev/v1/info.json?t="), "sin caché de por medio"


@pytest.mark.parametrize("cuerpo", [b"no es json", b'{"version": 1}', b'{"run": "ayer"}', OSError("sin red")])
def test_si_la_web_no_dice_su_pasada_no_se_sabe(monkeypatch, cuerpo):
    _web_que_contesta(monkeypatch, cuerpo)
    assert principal._pasada_en_la_web("https://ejemplo.pages.dev") is None


def test_sin_web_no_se_pregunta(monkeypatch):
    pedidas = _web_que_contesta(monkeypatch, b"{}")
    assert principal._pasada_en_la_web(None) is None
    assert pedidas == []
