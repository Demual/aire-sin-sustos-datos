"""La comprobación del final de la tarea: en rojo si la web se ha quedado atrás.

Del 09 al 12/12/2026 la web se quedó en la pasada del 08/12 y todas las
ejecuciones salieron en verde.
"""

import datetime as dt

import pytest

from aire import al_dia

SITIO = "https://ejemplo.pages.dev"


def _a_las(dia: int, hora: int, minuto: int = 0) -> dt.datetime:
    return dt.datetime(2026, 12, dia, hora, minuto, tzinfo=dt.timezone.utc)


@pytest.fixture
def web(monkeypatch):
    """La web de la tarea: [respuestas] se dan en orden (un Exception, falla)."""

    class Web:
        respuestas: list = []
        leidas = 0

        def info(self, sitio):
            assert sitio == SITIO
            self.leidas += 1
            r = self.respuestas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

    w = Web()
    monkeypatch.setenv("SITIO_URL", SITIO)
    monkeypatch.setattr(al_dia, "info_de_la_web", w.info)
    return w


def _info(dia: int) -> dict:
    return {"run": f"2026-12-{dia:02d}T00:00Z", "generated": f"2026-12-{dia:02d}T10:20Z"}


@pytest.mark.parametrize(
    ("pasada", "ahora"),
    [
        (12, _a_las(12, 10, 20)),  # la de hoy, recién publicada
        (11, _a_las(12, 9, 59)),  # antes de las 10:00 UTC, la de ayer es la más reciente
        (11, _a_las(12, 10, 15)),  # una programada de las 09:59 que tarda en publicarla
        (11, _a_las(12, 12, 0)),  # 36 h justas
    ],
)
def test_con_la_pasada_mas_reciente_posible_va_en_verde(web, capsys, pasada, ahora):
    web.respuestas = [_info(pasada)]
    assert al_dia.main(ahora=ahora) == 0
    assert "al día" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("pasada", "ahora"),
    [
        (11, _a_las(12, 12, 1)),
        (8, _a_las(12, 8, 57)),  # el 12/12/2026, cuando lo vio Javier
        (8, _a_las(9, 13, 0)),  # el primer día que ya debió saltar
    ],
)
def test_con_una_pasada_de_mas_de_36_h_falla_en_rojo(web, capsys, pasada, ahora):
    web.respuestas = [_info(pasada)] * al_dia.INTENTOS
    assert al_dia.main(ahora=ahora, espera=0) == 1
    ultima = capsys.readouterr().out.strip().splitlines()[-1]
    assert ultima.startswith("::error title=La web no se renueva::")
    assert f"la pasada del {pasada:02d}/12/2026" in ultima
    assert web.leidas == al_dia.INTENTOS


def test_si_la_web_tarda_en_enseñar_lo_recien_publicado_no_da_la_alarma(web):
    web.respuestas = [_info(11), _info(13)]
    assert al_dia.main(ahora=_a_las(13, 12, 30), espera=0) == 0
    assert web.leidas == 2


def test_si_la_web_no_contesta_lo_intenta_otra_vez(web):
    web.respuestas = [OSError("sin red"), _info(12)]
    assert al_dia.main(ahora=_a_las(12, 11), espera=0) == 0
    assert web.leidas == 2


def test_si_la_web_no_contesta_nunca_falla_en_rojo(web, capsys):
    web.respuestas = [OSError("sin red")] * al_dia.INTENTOS
    assert al_dia.main(ahora=_a_las(12, 11), espera=0) == 1
    assert web.leidas == al_dia.INTENTOS
    assert "::error title=Web sin comprobar::" in capsys.readouterr().out


def test_un_info_sin_pasada_falla_en_rojo(web, capsys):
    web.respuestas = [{"version": 1}] * al_dia.INTENTOS
    assert al_dia.main(ahora=_a_las(12, 11), espera=0) == 1
    assert "::error title=Web sin comprobar::" in capsys.readouterr().out


def test_sin_sitio_falla_en_rojo(monkeypatch, capsys):
    monkeypatch.delenv("SITIO_URL", raising=False)
    assert al_dia.main(ahora=_a_las(12, 11)) == 1
    assert "SITIO_URL" in capsys.readouterr().out
