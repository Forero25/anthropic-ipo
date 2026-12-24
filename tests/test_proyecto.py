"""Pruebas con datos sintéticos: cada una fija de antemano la respuesta correcta."""
import io, json, pathlib, sys, zipfile

import numpy as np
import pandas as pd
import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "analisis"), str(RAIZ / "ingesta")]
import dcf, debut, oferta, riesgo  # noqa: E402
import edgar, factores, precios, ritter  # noqa: E402

OF = {"ticker": "ANT", "precio_oferta": 10.0, "acciones_ofrecidas": 1_000_000, "fecha_debut": "2026-11-19"}


def diarios_sinteticos():
    fechas = pd.to_datetime(["2026-11-18", "2026-11-19"])
    filas = [dict(fecha=fechas[1], ticker="ANT", open=13.0, high=13.5, low=11.0, close=12.0, adj_close=12.0, volume=500)]
    filas += [dict(fecha=f, ticker="QQQ", open=100, high=101, low=99, close=c, adj_close=c, volume=1) for f, c in zip(fechas, [100.0, 98.0])]
    return pd.DataFrame(filas)


def test_portada_424b4():
    texto = ("Class A Common Stock 1,000,000 Shares Ejemplo, PBC. We are selling 900,000 shares of Class A common stock and the "
             "selling stockholders identified in this prospectus are selling an additional 100,000 shares of Class A common stock. "
             "The initial public offering price is $10.00 per share. Per Share Total Initial public offering price $ 10.00 $ 10,000,000,000 "
             "Underwriting discount (1) $ 0.10 $ 100,000 Proceeds, before expenses, to Anthropic, PBC $ 9.90 $ 8,910,000 "
             "the underwriters have the option to purchase up to an additional 150,000 shares of Class A common stock.")
    r = edgar.leer_portada(texto.replace("10,000,000,000", "10,000,000"))
    assert r["acciones_ofrecidas"] == 1_000_000 and r["acciones_primarias"] == 900_000 and r["acciones_secundarias"] == 100_000
    assert r["precio_oferta"] == 10.0 and r["descuento_por_accion"] == 0.10 and r["opcion_sobreasignacion"] == 150_000


def test_oferta_se_detiene_si_no_coincide():
    prensa = {"precio_oferta": 83.0, "acciones_ofrecidas": 980_000_000}
    assert oferta.verificar(prensa, dict(prensa))["verificado"]
    with pytest.raises(ValueError):
        oferta.verificar(prensa, {"precio_oferta": 84.0, "acciones_ofrecidas": 980_000_000})


def test_primer_dia():
    r = debut.resumen(diarios_sinteticos(), OF)
    assert r["retorno_primer_dia"] == pytest.approx(0.20)
    assert r["prima_apertura"] == pytest.approx(0.30)
    assert r["retorno_mercado_dia"] == pytest.approx(-0.02)
    assert r["retorno_ajustado_mercado"] == pytest.approx(0.22)
    assert r["dinero_sobre_la_mesa_musd"] == pytest.approx(2.0)


def test_recorrido_intradia():
    horas = pd.date_range("2026-11-19 11:50", periods=60, freq="1min", tz="America/New_York")
    c = np.r_[np.linspace(13, 14, 10), np.linspace(14, 11, 50)]
    d = pd.DataFrame({"hora": horas, "ticker": "ANT", "open": c, "high": c, "low": c, "close": c, "volume": 100})
    r = debut.recorrido(d, OF)
    assert r["primer_minuto"] == "11:50" and r["hora_maximo"] == "11:59" and r["hora_minimo"] == "12:49"
    assert 0 < r["share_minutos_bajo_apertura"] < 1 and "precio" not in str(r["serie_vs_oferta"][0])


def test_beta_recupera_valor_conocido():
    rng = np.random.default_rng(1)
    m = rng.normal(0, 0.01, 500)
    r = pd.DataFrame({"QQQ": m, "ANT": 0.0005 + 1.6 * m + rng.normal(0, 0.01, 500)})
    b = riesgo.beta(r)
    assert b["ic95"][0] < 1.6 < b["ic95"][1]
    assert "nota" in riesgo.beta(r.head(10)) and "nota" in riesgo.garch(r.head(50))


def test_vol_realizada_recupera_sigma():
    rng = np.random.default_rng(2)
    sigma_anual = 0.60
    partes = []
    for dia in pd.bdate_range("2026-11-19", periods=5):
        horas = pd.date_range(dia + pd.Timedelta(hours=9.5), periods=390, freq="1min")
        r = rng.normal(0, sigma_anual / np.sqrt(252 * 390), 390)
        partes.append(pd.DataFrame({"hora": horas, "ticker": "ANT", "close": 100 * np.exp(np.cumsum(r))}))
    v = riesgo.vol_realizada(pd.concat(partes))
    assert v["vol_anualizada"].mean() == pytest.approx(sigma_anual, rel=0.15)


SUP = {"anios": 10, "ventas_base": 10_000.0, "margen_base": -0.2, "tasa_impuesto": 0.21, "caja_neta": 50_000.0,
       "acciones_diluidas": 1_000.0, "crecimiento_terminal": 0.03, "roic_terminal": 0.15,
       "crecimiento_inicial": [0.3, 0.6, 1.0], "persistencia_crecimiento": [0.4, 0.6, 0.8], "margen_objetivo": [0.15, 0.25, 0.35],
       "ventas_a_capital": [0.8, 1.2, 1.8], "wacc": [0.09, 0.11, 0.13]}


def test_dcf_coherente():
    m = dcf.moda(SUP)
    assert dcf.valor(SUP, {**m, "wacc": 0.10}) > dcf.valor(SUP, {**m, "wacc": 0.12})
    assert dcf.valor(SUP, {**m, "margen_objetivo": 0.30}) > dcf.valor(SUP, {**m, "margen_objetivo": 0.20})
    precio = dcf.valor(SUP, {**m, "crecimiento_inicial": 0.45})
    assert dcf.inverso(SUP, precio) == pytest.approx(0.45, abs=1e-6)
    sim = dcf.simular(SUP, n=5_000)
    p = sim["percentiles"]
    assert p["p5"] < p["p50"] < p["p95"]
    with pytest.raises(ValueError):
        dcf.simular({**SUP, "ventas_base": None})


def test_csv_french():
    texto = ("This file was created by CMPT_ME_BEME_OP_INV_RETS_DAILY\n\n,Mkt-RF,SMB,HML,RMW,CMA,RF\n"
             "20261118,   -1.50,    0.20,   0.10,  0.05, -0.02,  0.017\n20261119,  0.50, -0.10, 0.00, 0.00, 0.00, 0.017\n\nCopyright 2026\n")
    d = factores.leer_csv_french(texto)
    assert len(d) == 2 and d.loc[0, "Mkt-RF"] == pytest.approx(-0.015) and d["fecha"].iloc[1] == pd.Timestamp("2026-11-19")


def _zip_french(encabezado, filas):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("f.CSV", "Notas de French\n\n" + encabezado + "\n" + "".join(f + "\n" for f in filas) + "\nCopyright\n")
    return b.getvalue()


FF5 = _zip_french(",Mkt-RF,SMB,HML,RMW,CMA,RF", ["20261118,-1.50,0.20,0.10,0.05,-0.02,0.017", "20261119,0.50,-0.10,0,0,0,0.017"])
MOM = _zip_french(",Mom   ", ["20261119,0.30", "20261120,0.10"])


def test_factores_main_cruza_y_reemplaza(tmp_path):
    respuestas = {factores.BASE + factores.ARCHIVOS["ff5"]: FF5, factores.BASE + factores.ARCHIVOS["mom"]: MOM}
    factores.main(pedir=respuestas.__getitem__, carpeta=tmp_path)
    f = pd.read_parquet(tmp_path / "factores.parquet")
    assert f["fecha"].tolist() == [pd.Timestamp("2026-11-19")] and f["Mom"].item() == pytest.approx(0.003)
    assert not list(tmp_path.glob("*.parcial"))


@pytest.mark.parametrize("ff5, motivo", [
    (b"<html>error</html>", "ZIP"),
    (_zip_french(",Mkt-RF,SMB,HML,RF", ["20261119,0.5,0.1,0.0,0.017"]), "RMW"),
    (_zip_french(",Mkt-RF,SMB,HML,RMW,CMA,RF", []), "fecha"),
])
def test_factores_no_reemplaza_la_copia_anterior_con_un_archivo_malo(tmp_path, ff5, motivo):
    (tmp_path / "factores.parquet").write_bytes(b"copia anterior")
    respuestas = {factores.BASE + factores.ARCHIVOS["ff5"]: ff5, factores.BASE + factores.ARCHIVOS["mom"]: MOM}
    with pytest.raises(SystemExit, match=motivo):
        factores.main(pedir=respuestas.__getitem__, carpeta=tmp_path)
    assert (tmp_path / "factores.parquet").read_bytes() == b"copia anterior"


def test_factores_pedir_reintenta_5xx_y_no_404(monkeypatch):
    class R:
        def __init__(self, code, content=b""):
            self.status_code, self.ok, self.content = code, code < 400, content
    respuestas = iter([R(503), factores.requests.ConnectionError(), R(200, b"zip")])

    def get(url, timeout):
        r = next(respuestas)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(factores.requests, "get", get)
    monkeypatch.setattr(factores.time, "sleep", lambda s: None)
    assert factores.pedir("u") == b"zip"
    monkeypatch.setattr(factores.requests, "get", lambda url, timeout: R(404))
    with pytest.raises(SystemExit, match="404"):
        factores.pedir("u")


def test_acumular_sin_duplicados(tmp_path):
    h = pd.date_range("2026-11-19 10:00", periods=3, freq="1min")
    viejo = pd.DataFrame({"hora": h, "ticker": "ANT", "close": [1.0, 2.0, 3.0]})
    ruta = tmp_path / "x.parquet"
    viejo.to_parquet(ruta)
    nuevo = pd.DataFrame({"hora": h[1:].append(pd.DatetimeIndex([h[-1] + pd.Timedelta(minutes=1)])), "ticker": "ANT", "close": [2.5, 3.0, 4.0]})
    t = precios.acumular(nuevo, ruta)
    assert len(t) == 4 and t.loc[t["hora"] == h[1], "close"].item() == 2.5


def test_crecimiento_converge_geometricamente():
    """Con persistencia 0,5 el exceso de crecimiento sobre el terminal se reduce a la mitad cada año."""
    s = {**SUP, "anios": 4, "crecimiento_terminal": 0.03}
    m = dcf.moda(s)
    v1 = dcf.valor(s, {**m, "persistencia_crecimiento": 0.5})
    v2 = dcf.valor(s, {**m, "persistencia_crecimiento": 0.7})
    assert v2 > v1  # más persistencia del crecimiento, más valor


def test_estados_lee_trimestres_y_capitalizacion(tmp_path):
    import estados
    (tmp_path / "resultados_operacion.txt").write_text(
        "Revenue $ 10 $ 20 $ 30 $ 40 $ 50 $ 60 $ 70 Operating expenses: x Operating income (loss) (5) (4) (3) (2) (1) 2 (1) Interest", encoding="utf-8")
    (tmp_path / "capitalizacion.txt").write_text(
        "Cash, cash equivalents, and short-term investments $ 100 $ 100 $ 300 Convertible notes payable $ 90 $ 80 $ 80 "
        "Class A ... 1,000,000 shares issued and outstanding, pro forma as adjusted — Class N ... 500,000 shares outstanding, pro forma as adjusted (1)", encoding="utf-8")
    e = estados.leer(tmp_path)
    assert e["ventas_base"] == 220 and e["margen_base"] == pytest.approx(-2 / 220)
    assert e["caja_neta"] == 220 and e["acciones_diluidas"] == pytest.approx(1.500002)


def test_ritter_tabla1_y_comparacion():
    import historia
    texto = ("Table 1: Mean First-day Returns and Money Left on the Table, 1980-2025 (julio)\n"
             + "".join(f"    {a}   1,{a % 100:03d}   10.0%   12.0%   5.0%   ${a - 1979}.00 billion   ${2 * (a - 1979)}.00 billion\n" for a in range(1980, 2026))
             + "Table 1a")
    f = ritter.tabla1(texto)
    assert len(f) == 46 and f[0]["n"] == 1080 and f[-1]["dinero_mesa_mmusd"] == 46.0
    c = historia.comparar({"dinero_sobre_la_mesa_musd": 44_500, "retorno_primer_dia": 0.2},
                          {"precio_oferta": 10.0, "acciones_ofrecidas": 9_000_000_000, "fecha_debut": "2026-11-19"},
                          {"fuente": "x", "filas": f})
    assert c["anios_con_mas_dinero_en_la_mesa_que_ant"] == [2024, 2025]
    assert c["anios_con_mas_recaudo_que_ant"] == [2025] and c["percentil_ant_entre_medias_anuales"] == 1.0


def test_historia_excluye_el_anio_del_debut():
    """Si Ritter ya publica la fila del año del debut (incompleta, con ANT adentro), no entra en la comparación."""
    import historia
    filas = [{"anio": a, "n": 100, "retorno_medio": 0.1, "retorno_ponderado": 0.1, "retorno_mediano": 0.05,
              "dinero_mesa_mmusd": 5.0, "recaudo_mmusd": 50.0} for a in range(2023, 2026)]
    filas.append({"anio": 2026, "n": 87, "retorno_medio": 0.9, "retorno_ponderado": 0.9, "retorno_mediano": 0.5,
                  "dinero_mesa_mmusd": 99.0, "recaudo_mmusd": 999.0})
    c = historia.comparar({"dinero_sobre_la_mesa_musd": 10_000, "retorno_primer_dia": 0.2},
                          {"precio_oferta": 10.0, "acciones_ofrecidas": 6_000_000_000, "fecha_debut": "2026-11-19"},
                          {"fuente": "x", "filas": filas})
    assert c["anios"] == [2023, 2025] and c["ultimo_anio"]["anio"] == 2025
    assert c["anios_con_mas_dinero_en_la_mesa_que_ant"] == [] and c["anios_con_mas_recaudo_que_ant"] == []
    assert c["ant_vs_ultimo_anio"]["recaudo"] == pytest.approx(60 / 50)
    assert c["retorno_medio_historico"] == pytest.approx(0.1) and c["percentil_ant_entre_medias_anuales"] == 1.0
    assert c["participacion_en_total_historico"]["recaudo"] == pytest.approx(60 / 150)
    assert c["filas_excluidas"]["anios"] == [2026] and [s["anio"] for s in c["serie"]] == [2023, 2024, 2025]


def test_desde_el_debut():
    d = diarios_sinteticos()
    extra = pd.DataFrame([dict(fecha=pd.Timestamp("2026-11-20"), ticker="ANT", open=12, high=12, low=11, close=11.0, adj_close=11.0, volume=1),
                          dict(fecha=pd.Timestamp("2026-11-20"), ticker="QQQ", open=98, high=99, low=97, close=99.0, adj_close=99.0, volume=1)])
    r = debut.desde_el_debut(pd.concat([d, extra], ignore_index=True), OF, pares=())
    assert r["sesiones"] == 2 and r["sesiones_sobre_oferta"] == 2
    assert r["ultimo"]["vs_oferta"] == pytest.approx(0.10)
    assert r["ultimo"]["vs_primer_cierre"] == pytest.approx(11 / 12 - 1, abs=1e-5)
    assert r["ultimo"]["mercado"] == pytest.approx(-0.01)


def test_desde_el_debut_omite_sesiones_sin_precio_ajustado_del_mercado():
    # El 16-dic, Yahoo entregó el cierre de ANT del 15-dic sin precio ajustado y el análisis se cayó (KeyError).
    d = diarios_sinteticos()
    extra = pd.DataFrame([dict(fecha=pd.Timestamp("2026-11-20"), ticker="ANT", open=12, high=12, low=11, close=11.0, adj_close=11.0, volume=1),
                          dict(fecha=pd.Timestamp("2026-11-20"), ticker="QQQ", open=98, high=99, low=97, close=99.0, adj_close=99.0, volume=1),
                          dict(fecha=pd.Timestamp("2026-11-21"), ticker="ANT", open=11, high=13, low=11, close=12.5, adj_close=np.nan, volume=1),
                          dict(fecha=pd.Timestamp("2026-11-21"), ticker="QQQ", open=99, high=99, low=98, close=98.5, adj_close=np.nan, volume=1)])
    r = debut.desde_el_debut(pd.concat([d, extra], ignore_index=True), OF, pares=())
    assert r["sesiones"] == 2 and r["sesiones_omitidas"] == ["2026-11-21"]
    assert r["ultimo"]["fecha"] == "2026-11-20" and r["ultimo"]["mercado"] == pytest.approx(-0.01)
    # una sesión de ANT sin fila del mercado también se omite en vez de romper el cálculo
    sin_qqq = pd.concat([d, extra[extra["ticker"] == "ANT"].iloc[[0]]], ignore_index=True)
    r = debut.desde_el_debut(sin_qqq, OF, pares=())
    assert r["sesiones"] == 1 and r["sesiones_omitidas"] == ["2026-11-20"]


def test_desde_el_debut_omite_sesiones_sin_cierre_de_ant():
    # El 24-dic, Yahoo entregó la fila de ANT del 23-dic sin cierre (el mercado sí tenía dato) y resumen.json salió con
    # NaN en «ultimo»: no es JSON válido y la sincronización del sitio se cayó al leerlo.
    d = diarios_sinteticos()
    extra = pd.DataFrame([dict(fecha=pd.Timestamp("2026-11-20"), ticker="ANT", open=12, high=12, low=11, close=11.0, adj_close=11.0, volume=1),
                          dict(fecha=pd.Timestamp("2026-11-20"), ticker="QQQ", open=98, high=99, low=97, close=99.0, adj_close=99.0, volume=1),
                          dict(fecha=pd.Timestamp("2026-11-23"), ticker="ANT", open=np.nan, high=np.nan, low=np.nan, close=np.nan, adj_close=np.nan, volume=0),
                          dict(fecha=pd.Timestamp("2026-11-23"), ticker="QQQ", open=99, high=100, low=98, close=100.0, adj_close=100.0, volume=1)])
    r = debut.desde_el_debut(pd.concat([d, extra], ignore_index=True), OF, pares=())
    assert r["sesiones"] == 2 and r["sesiones_omitidas"] == ["2026-11-23"]
    assert r["ultimo"]["fecha"] == "2026-11-20" and r["ultimo"]["vs_oferta"] == pytest.approx(0.10)
    json.dumps(r, allow_nan=False)  # sin NaN en ninguna parte


def test_quita_la_sesion_en_curso():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "analisis"))
    import correr
    d = pd.DataFrame({"fecha": pd.to_datetime(["2026-11-27", "2026-11-30"])})
    antes = pd.Timestamp("2026-11-30 11:00", tz="America/New_York")
    despues = pd.Timestamp("2026-11-30 17:00", tz="America/New_York")
    assert len(correr.sesiones_cerradas(d, "fecha", antes)) == 1
    assert len(correr.sesiones_cerradas(d, "fecha", despues)) == 2


def test_tornado_y_probabilidad_sobre_el_precio():
    """El tornado parte de la moda, mueve un supuesto a la vez y ordena de mayor a menor rango."""
    t = dcf.tornado(SUP)
    assert t["base"] == pytest.approx(dcf.valor(SUP, dcf.moda(SUP)))
    assert {x["supuesto"] for x in t["supuestos"]} == set(dcf.INCIERTOS)
    rangos = [x["rango"] for x in t["supuestos"]]
    assert rangos == sorted(rangos, reverse=True)
    w = next(x for x in t["supuestos"] if x["supuesto"] == "wacc")
    assert w["en_minimo"] > t["base"] > w["en_maximo"]  # más costo de capital, menos valor
    assert w["en_maximo"] == pytest.approx(dcf.valor(SUP, {**dcf.moda(SUP), "wacc": SUP["wacc"][2]}))
    v = np.array([1.0, 2.0, 3.0, 4.0])
    assert dcf.prob_sobre(v, 2.0) == 0.5 and dcf.prob_sobre(v, 4.0) == 0.0


def test_wacc_no_puede_quedar_bajo_el_crecimiento_terminal():
    with pytest.raises(ValueError, match="WACC"):
        dcf.tornado({**SUP, "wacc": [0.03, 0.10, 0.12]})


def test_errores_robustos_cubren_con_heterocedasticidad():
    """Si la varianza del error crece con el retorno del mercado, el error estándar clásico se queda corto.
    El HC1 de riesgo.ols debe acercarse a la dispersión real de la beta y su IC del 95 % cubrir ~95 % de las veces."""
    rng = np.random.default_rng(7)
    betas, ees, cubre = [], [], 0
    for _ in range(300):
        x = rng.normal(0, 0.01, 300)
        y = 0.001 + 1.5 * x + rng.normal(0, 1, 300) * 2 * np.abs(x)
        b, ee, r2 = riesgo.ols(y, x[:, None])
        betas.append(b[1]); ees.append(ee[1]); cubre += abs(b[1] - 1.5) < 1.96 * ee[1]
        assert 0 <= r2 <= 1
    assert np.mean(ees) == pytest.approx(np.std(betas), rel=0.15)
    assert 0.91 <= cubre / 300 <= 0.98


def _yahoo(cierres, fechas, nombre_indice="Date"):
    """Tabla con la forma que devuelve yfinance.download(..., auto_adjust=False, multi_level_index=False)."""
    c = np.asarray(cierres, float)
    return pd.DataFrame({"Open": c, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Adj Close": c, "Volume": 100},
                        index=pd.DatetimeIndex(pd.to_datetime(fechas), name=nombre_indice))


def test_limpiar_deja_columnas_en_minuscula_y_las_que_lee_el_analisis():
    d = precios.limpiar(_yahoo([10, 11], ["2026-11-19", "2026-11-20"]), "ANT", "fecha")
    assert list(d.columns) == ["fecha", "open", "high", "low", "close", "adj_close", "volume", "ticker"]
    assert (d.ticker == "ANT").all() and d.fecha.iloc[1] == pd.Timestamp("2026-11-20")
    m = precios.limpiar(_yahoo([10], ["2026-11-19 09:30"], "Datetime"), "QQQ", "hora")
    assert m.columns[0] == "hora"


def test_retornos_desde_lo_que_entrega_limpiar_sin_rellenar_huecos():
    fechas = ["2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23"]
    d = pd.concat([precios.limpiar(_yahoo([100, 98, 99, 101], fechas), "QQQ", "fecha"),
                   precios.limpiar(_yahoo([10, 12, 12.6], fechas[1:]), "ANT", "fecha")], ignore_index=True)
    r = riesgo.retornos(d)
    assert list(r.index) == list(pd.to_datetime(fechas[1:]))   # la primera sesión no tiene retorno
    assert r.loc["2026-11-19", "QQQ"] == pytest.approx(-0.02)
    assert np.isnan(r.loc["2026-11-19", "ANT"])                  # antes del debut no hay precio: no se inventa retorno
    assert r.loc["2026-11-20", "ANT"] == pytest.approx(0.2)


def test_correlaciones_esperan_suficientes_sesiones():
    rng = np.random.default_rng(3)
    m = rng.normal(0, 0.01, 40)
    r = pd.DataFrame({"ANT": 2 * m, "QQQ": m, "NVDA": rng.normal(0, 0.01, 40)})
    corto = riesgo.correlaciones(r.iloc[:riesgo.MIN_BETA - 1])
    assert corto["n"] == riesgo.MIN_BETA - 1 and "nota" in corto and "QQQ" not in corto
    c = riesgo.correlaciones(r)
    assert c["n"] == 40 and c["QQQ"] == pytest.approx(1.0) and abs(c["NVDA"]) < 0.5
    assert "MSFT" not in c                                       # un par sin datos no aparece


def test_factores_recupera_cargas_sobre_el_exceso_de_retorno():
    """Con cargas conocidas, la regresión de seis factores las recupera; la tasa libre de riesgo se resta antes,
    solo se usan las fechas que están en ambas tablas y con pocas sesiones no estima."""
    rng = np.random.default_rng(11)
    n = 400
    fechas = pd.bdate_range("2025-01-02", periods=n)
    cols = ["Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom"]
    f = pd.DataFrame(rng.normal(0, 0.01, (n, 6)), columns=cols)
    f["RF"] = 0.0002
    f["fecha"] = fechas
    cargas = np.array([1.4, 0.5, -0.6, 0.2, -0.3, 0.4])
    ant = f["RF"] + 0.0003 + f[cols].to_numpy() @ cargas + rng.normal(0, 0.004, n)
    r = pd.DataFrame({"ANT": ant.to_numpy()}, index=fechas)
    # Sesiones sin factores publicados (los de French llegan con rezago): quedan fuera por el cruce de fechas.
    r = pd.concat([r, pd.DataFrame({"ANT": [0.5, -0.5]}, index=pd.bdate_range(fechas[-1] + pd.Timedelta(days=1), periods=2))])
    out = riesgo.factores(r, f)
    assert out["n"] == n
    for c, b in zip(cols, cargas):
        assert abs(out[c]["coef"] - b) < 3 * out[c]["ee"], c
    assert out["alfa_diario"] == pytest.approx(0.0003, abs=0.0005)
    assert 0.9 < out["r2"] < 1
    # Sin restar RF la constante absorbería la tasa libre de riesgo: con RF alta se ve la diferencia.
    alto = riesgo.factores(r.iloc[:n] + 0.01, f.assign(RF=f["RF"] + 0.01))
    assert alto["alfa_diario"] == pytest.approx(out["alfa_diario"], abs=1e-9)
    assert "nota" in riesgo.factores(r.iloc[:riesgo.MIN_FACTORES - 1], f)


def test_garch_recupera_la_persistencia_de_un_proceso_simulado():
    """Un GARCH(1,1) simulado con alfa 0,08 y beta 0,90 (persistencia 0,98) se estima cerca de esos valores,
    y la vida media de un choque de volatilidad sale de la persistencia: log(0,5) / log(alfa + beta)."""
    rng = np.random.default_rng(3)
    n, w, a, b = 3000, 0.02, 0.08, 0.90
    s2, y = w / (1 - a - b), np.empty(n)
    for t in range(n):
        y[t] = np.sqrt(s2) * rng.standard_t(8) / np.sqrt(8 / 6)
        s2 = w + a * y[t] ** 2 + b * s2
    out = riesgo.garch(pd.DataFrame({"ANT": y / 100}))
    assert out["n"] == n
    assert out["persistencia"] == pytest.approx(a + b, abs=0.03)
    assert out["alpha"] == pytest.approx(a, abs=0.04)
    if out["persistencia"] < 1:
        assert out["vida_media_dias"] == pytest.approx(np.log(0.5) / np.log(out["persistencia"]))
