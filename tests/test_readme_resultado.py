"""Pruebas del generador de la sección «Resultado» del README (analisis/readme_resultado.py), con un resumen fabricado.

No leen el README ni resultados/resumen.json: cada prueba fija el resumen y la frase que debe salir.
"""
import copy
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "analisis"))
import readme_resultado as rr  # noqa: E402

BASE = {
    "ultimo_dato": "2026-12-24",
    "oferta": {"precio_oferta": 83.0, "acciones_ofrecidas": 980_000_000, "rango_indicativo": [70.0, 78.0], "verificado": True},
    "debut": {"apertura": 111.5, "cierre": 97.17, "prima_apertura": 0.3434, "retorno_primer_dia": 0.1707,
              "retorno_ajustado_mercado": 0.1927, "retorno_mercado_dia": -0.0219, "dinero_sobre_la_mesa_musd": 13886.6,
              "recaudo_oferta_musd": 81340.0},
    "historia": {"anios": [1980, 2025], "anios_con_mas_dinero_en_la_mesa_que_ant": [1999, 2000, 2020, 2021],
                 "anios_con_mas_recaudo_que_ant": [2021], "ultimo_anio": {"anio": 2025, "n": 90},
                 "ant_vs_ultimo_anio": {"recaudo": 2.087}, "retorno_ant": 0.1707, "retorno_medio_historico": 0.19},
    "desde_el_debut": {"sesiones": 25, "sesiones_sobre_oferta": 23,
                       "ultimo": {"vs_oferta": 0.89217, "vs_primer_cierre": 0.61624, "mercado": 0.03414, "pares_mediana": -0.031}},
    "dcf": {"percentiles": {"p5": 22.116, "p50": 47.219, "p95": 133.62}, "precio_referencia": 97.17,
            "prob_valor_sobre_precio": 0.11614, "crecimiento_implicito": 2.578},
    "beta": {"n": 24, "beta": 1.154, "ic95": [-0.048, 2.356], "r2": 0.2059},
    "correlaciones": {"n": 24, "NVDA": 0.25, "MSFT": 0.028, "AMZN": 0.35, "QQQ": 0.45},
    "garch": {"n": 24, "nota": "menos de 120 sesiones"},
    "factores": {"n": 0, "nota": "menos de 60 sesiones"},
}


def resumen(**cambios):
    r = copy.deepcopy(BASE)
    for ruta, valor in cambios.items():
        *padres, hoja = ruta.split("__")
        d = r
        for p in padres:
            d = d[p]
        d[hoja] = valor
    return r


def test_formato_colombiano():
    assert rr.co(81340, 0) == "81.340" and rr.co(-0.14, 2) == "−0,14" and rr.co(-0.0001, 2) == "0,00"
    assert rr.pct(0.1707) == "17,1 %" and rr.pct(2.578, 0) == "258 %"
    assert rr.usd(83.0) == "US$83" and rr.usd(111.5) == "US$111,50" and rr.usd(97.17) == "US$97,17"
    assert rr.fecha_larga("2026-12-24") == "24 de diciembre de 2026"


def test_seccion_completa():
    t = rr.seccion(resumen())
    assert t.startswith(rr.INICIO) and t.endswith(rr.FIN)
    assert "(datos hasta el 24 de diciembre de 2026;" in t
    assert ("980 millones de acciones a US$83, por encima del rango indicativo de US$70 a US$78: un recaudo de 81.340 "
            "millones de dólares, según el prospecto final (424B4) y cruzado con la prensa.") in t
    assert "Abrió en US$111,50 (34,3 % sobre la oferta) y cerró en US$97,17: una subida de 17,1 %" in t
    assert "descontando el Nasdaq-100, que cayó 2,2 % ese día. Quedaron 13.887 millones de dólares sobre la mesa." in t
    assert "Solo cuatro años completos, con todas sus salidas a bolsa, dejaron más dinero sobre la mesa (1999, 2000, 2020, 2021) y solo uno recaudó más (2021)." in t
    assert "ANT sola recaudó 2,1 veces lo de las 90 salidas de 2025. Su retorno del primer día queda por debajo del promedio histórico ponderado (19,0 %)." in t
    assert "Tras 25 sesiones, la acción está 89,2 % sobre el precio de oferta y 61,6 % sobre el primer cierre" in t
    assert "el Nasdaq-100 va 3,4 % y la mediana de tres pares −3,1 %. Cerró por encima del precio de oferta en 23 de las 25." in t
    assert "valor mediano de US$47,22 por acción (90 % de las simulaciones entre US$22,12 y US$133,62)" in t
    assert "el 11,6 % de las simulaciones supera ese precio" in t and "tendrían que crecer 258 % el primer año" in t
    assert "Con 24 retornos diarios ya se estima la beta frente al Nasdaq-100: 1,15, con un intervalo de 95 % que va de −0,05 a 2,36 (R² de 0,21)." in t
    assert "la correlación diaria más alta es con AMZN (0,35) y la más baja con MSFT (0,03)." in t   # QQQ no es un par
    assert "**Todavía no** se estiman el GARCH (desde 120 sesiones) ni los factores (desde 60 sesiones con factores publicados)." in t


def test_precio_bajo_la_oferta_y_bajo_el_rango():
    t = rr.seccion(resumen(desde_el_debut__ultimo={"vs_oferta": -0.05, "vs_primer_cierre": -0.2, "mercado": -0.01,
                                                   "pares_mediana": 0.0},
                           oferta__precio_oferta=65.0))
    assert "la acción está 5,0 % por debajo de el precio de oferta" not in t   # se escribe con contracción
    assert "la acción está 5,0 % por debajo del precio de oferta y 20,0 % por debajo del primer cierre" in t
    assert "por debajo del rango indicativo" in t


@pytest.mark.parametrize("ic, lectura", [
    ((-0.05, 2.36), "no distingue a ANT de una acción que no sigue al mercado ni de una que lo amplifica al doble"),
    ((-0.05, 1.5), "Todavía no distingue a ANT de una acción que no sigue al mercado."),
    ((0.3, 2.4), "Ya descarta que no siga al mercado, pero no que lo amplifique al doble."),
    ((0.6, 1.6), "Ya descarta tanto que no siga al mercado como que lo amplifique al doble."),
])
def test_lectura_de_la_beta(ic, lectura):
    assert lectura in rr.seccion(resumen(beta__ic95=list(ic)))


def test_pendientes_salen_de_la_lista_cuando_se_estiman():
    assert "**Todavía no** se estima el GARCH (desde 120 sesiones)." in rr.seccion(resumen(factores={"n": 70, "alfa": 0.1}))
    sin_pendientes = rr.seccion(resumen(factores={"n": 70}, garch={"n": 130, "alpha": 0.1}))
    assert "Todavía no" not in sin_pendientes


def test_actualizar_reemplaza_solo_la_seccion_marcada():
    readme = f"# ANT\n\n## Resultado\n\n{rr.INICIO}\nviejo\n{rr.FIN}\n\n## Análisis\n"
    nuevo = rr.actualizar(readme, resumen())
    assert nuevo.startswith("# ANT\n\n## Resultado\n\n") and nuevo.endswith("\n\n## Análisis\n") and "viejo" not in nuevo
    assert rr.actualizar(nuevo, resumen()) == nuevo
    with pytest.raises(SystemExit, match="una sola sección"):
        rr.actualizar("# sin marcas\n", resumen())
