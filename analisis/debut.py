"""El primer día de ANT en bolsa: precio de oferta, apertura, cierre y el recorrido minuto a minuto.

Convenciones (Ritter, 1991; Loughran y Ritter, 2004):
- retorno del primer día = cierre del primer día / precio de oferta − 1 (la "infravaloración");
- prima de apertura = apertura / precio de oferta − 1;
- dinero dejado sobre la mesa = (cierre − precio de oferta) × acciones vendidas en la oferta;
- retorno ajustado por mercado = retorno del día de ANT desde la oferta − retorno del Nasdaq-100 (QQQ) ese día.
"""
import numpy as np
import pandas as pd


def dia(d: pd.DataFrame, ticker: str, fecha) -> pd.Series:
    f = d[(d["ticker"] == ticker) & (pd.to_datetime(d["fecha"]).dt.normalize() == pd.Timestamp(fecha))]
    if f.empty:
        raise ValueError(f"No hay datos diarios de {ticker} el {fecha}.")
    return f.iloc[0]


def resumen(diarios: pd.DataFrame, oferta: dict, mercado="QQQ") -> dict:
    p0, n = oferta["precio_oferta"], oferta["acciones_ofrecidas"]
    fecha = pd.Timestamp(oferta["fecha_debut"])
    a = dia(diarios, oferta["ticker"], fecha)
    m = diarios[diarios["ticker"] == mercado].sort_values("fecha")
    m_ret = m.set_index(pd.to_datetime(m["fecha"]).dt.normalize())["close"].pct_change().loc[fecha]
    ret = a["close"] / p0 - 1
    return {
        "precio_oferta": p0, "apertura": float(a["open"]), "cierre": float(a["close"]),
        "maximo": float(a["high"]), "minimo": float(a["low"]), "volumen": int(a["volume"]),
        "prima_apertura": float(a["open"] / p0 - 1), "retorno_primer_dia": float(ret),
        "retorno_mercado_dia": float(m_ret), "retorno_ajustado_mercado": float(ret - m_ret),
        "cierre_vs_apertura": float(a["close"] / a["open"] - 1),
        "dinero_sobre_la_mesa_musd": float((a["close"] - p0) * n / 1e6),
        "recaudo_oferta_musd": float(p0 * n / 1e6),
    }


def recorrido(intradia: pd.DataFrame, oferta: dict) -> dict:
    """Recorrido minuto a minuto del primer día: cuándo hizo el máximo y el mínimo, y cuánto tiempo pasó bajo la apertura."""
    fecha = pd.Timestamp(oferta["fecha_debut"]).date()
    d = intradia[(intradia["ticker"] == oferta["ticker"]) & (pd.to_datetime(intradia["hora"]).dt.date == fecha)]
    d = d[d["volume"] > 0].sort_values("hora")
    if d.empty:
        return {}
    precio_tipico = (d["high"] + d["low"] + d["close"]) / 3
    vwap = float((precio_tipico * d["volume"]).sum() / d["volume"].sum())
    apertura = float(d["open"].iloc[0])
    return {
        "primer_minuto": str(pd.Timestamp(d["hora"].iloc[0]).time())[:5],
        "minutos_con_operaciones": int(len(d)),
        "hora_maximo": str(pd.Timestamp(d.loc[d["high"].idxmax(), "hora"]).time())[:5],
        "hora_minimo": str(pd.Timestamp(d.loc[d["low"].idxmin(), "hora"]).time())[:5],
        "vwap": vwap, "vwap_vs_oferta": vwap / oferta["precio_oferta"] - 1,
        "share_minutos_bajo_apertura": float((d["close"] < apertura).mean()),
        # cada 5 minutos, como retorno frente al precio de oferta (no se publican series de precios)
        "serie_vs_oferta": [{"hora": str(pd.Timestamp(h).time())[:5], "r": round(float(c) / oferta["precio_oferta"] - 1, 5)}
                            for h, c in zip(d["hora"], d["close"])][::5],
    }


def desde_el_debut(diarios: pd.DataFrame, oferta: dict, mercado="QQQ",
                   pares=("NVDA", "MSFT", "GOOGL", "AMZN", "META", "ORCL")) -> dict:
    """Recorrido sesión a sesión desde el debut, como retornos acumulados (no se publican precios).

    - ANT frente al precio de oferta y frente al cierre del primer día;
    - el Nasdaq-100 (QQQ) y la mediana de los pares, acumulados desde el cierre anterior al debut, para comparar
      con lo que hizo el mercado en las mismas sesiones.
    """
    fecha = pd.Timestamp(oferta["fecha_debut"])
    p = diarios.pivot_table(index=pd.to_datetime(diarios["fecha"]).dt.normalize(), columns="ticker", values="adj_close").sort_index()
    c = diarios[diarios["ticker"] == oferta["ticker"]].assign(fecha=lambda x: pd.to_datetime(x["fecha"]).dt.normalize())
    c = c.set_index("fecha")["close"].sort_index().loc[fecha:]
    # Yahoo a veces entrega la última sesión sin precio ajustado, sin la fila del mercado o, como el 23-dic-2026, con
    # la fila de ANT sin cierre. Esas sesiones no se pueden comparar: se omiten y quedan listadas, en vez de romper el
    # cálculo o publicar NaN (que además no es JSON válido y frenó la sincronización del sitio).
    con_mercado = p[mercado].dropna().index if mercado in p else p.index
    validas = c.notna() & c.index.isin(con_mercado)
    omitidas = [str(f.date()) for f in c.index[~validas]]
    c = c[validas]
    if c.empty:
        return {}
    previo = p.loc[:fecha - pd.Timedelta(days=1)].iloc[-1]
    serie = []
    for f, cierre in c.items():
        m = p.loc[f]
        pares_ret = [float(m[t] / previo[t] - 1) for t in pares if t in p and pd.notna(m.get(t)) and pd.notna(previo.get(t))]
        serie.append({"fecha": str(f.date()), "vs_oferta": round(float(cierre / oferta["precio_oferta"] - 1), 5),
                      "vs_primer_cierre": round(float(cierre / c.iloc[0] - 1), 5),
                      "mercado": round(float(m[mercado] / previo[mercado] - 1), 5) if mercado in p else None,
                      "pares_mediana": round(float(np.median(pares_ret)), 5) if pares_ret else None})
    ult = serie[-1]
    return {"sesiones": len(serie), "serie": serie, "sesiones_omitidas": omitidas,
            "sesiones_sobre_oferta": int(sum(s["vs_oferta"] > 0 for s in serie)),
            "ultimo": ult, "min_vs_oferta": min(s["vs_oferta"] for s in serie), "max_vs_oferta": max(s["vs_oferta"] for s in serie)}
