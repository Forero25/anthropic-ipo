"""Escribe la sección «Resultado» del README a partir de resultados/resumen.json.

El flujo diario recalcula resumen.json después de cada cierre y el bot lo publica, pero las cifras del README se copiaban
a mano: el 26-dic-2026 el README seguía en «datos hasta el 21 de diciembre» (22 sesiones y la beta de entonces) mientras
el JSON ya iba en 25 sesiones. Ahora el flujo corre este script después del análisis y guarda el README con los
resultados. Solo usa la biblioteca estándar.

    python analisis/readme_resultado.py            # reescribe la sección marcada del README
    python analisis/readme_resultado.py --revisar  # sale con error si el README no coincide con resumen.json
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[1]
README = RAIZ / "README.md"
RESUMEN = RAIZ / "resultados" / "resumen.json"
INICIO, FIN = "<!-- resultado:inicio -->", "<!-- resultado:fin -->"
MERCADO = "QQQ"   # el Nasdaq-100; el resto de las correlaciones son los pares

NUMEROS = {1: "uno", 2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve",
           10: "diez"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def co(x: float, decimales: int) -> str:
    """Coma decimal y signo menos tipográfico: −0,14."""
    return ("−" if x < 0 and round(abs(x), decimales) > 0 else "") + f"{abs(x):,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def pct(x: float, decimales: int = 1) -> str:
    return f"{co(x * 100, decimales)} %"


def usd(x: float) -> str:
    return f"US${co(x, 2)}" if round(x, 2) != round(x) else f"US${co(x, 0)}"


def lista(cosas: list) -> str:
    cosas = [str(c) for c in cosas]
    return cosas[0] if len(cosas) == 1 else ", ".join(cosas[:-1]) + " y " + cosas[-1]


def cuantos(n: int) -> str:
    return NUMEROS.get(n, str(n))


def fecha_larga(iso: str) -> str:
    anio, mes, dia = (int(x) for x in iso[:10].split("-"))
    return f"{dia} de {MESES[mes - 1]} de {anio}"


def sobre_o_bajo(x: float, referencia: str) -> str:
    """«89,2 % sobre el precio de oferta» o «5,0 % por debajo del precio de oferta» (con la contracción)."""
    if x >= 0:
        return f"{pct(x)} sobre {referencia}"
    return f"{pct(-x)} por debajo " + (f"del {referencia[3:]}" if referencia.startswith("el ") else f"de {referencia}")


def frase_oferta(o: dict, d: dict) -> str:
    bajo, alto = o["rango_indicativo"]
    p = o["precio_oferta"]
    frente = ("por encima del" if p > alto else "por debajo del" if p < bajo else "dentro del") + " rango indicativo"
    return (f"**Oferta.** {co(o['acciones_ofrecidas'] / 1e6, 0)} millones de acciones a {usd(p)}, {frente} de {usd(bajo)} "
            f"a {usd(alto)}: un recaudo de {co(d['recaudo_oferta_musd'], 0)} millones de dólares, según el prospecto final "
            f"(424B4){' y cruzado con la prensa' if o.get('verificado') else ''}.")


def frase_primer_dia(d: dict) -> str:
    m = d["retorno_mercado_dia"]
    return (f"**Primer día.** Abrió en {usd(d['apertura'])} ({pct(d['prima_apertura'])} sobre la oferta) y cerró en "
            f"{usd(d['cierre'])}: una {'subida' if d['retorno_primer_dia'] >= 0 else 'caída'} de "
            f"{pct(abs(d['retorno_primer_dia']))}, o de {pct(d['retorno_ajustado_mercado'])} descontando el Nasdaq-100, que "
            f"{'cayó' if m < 0 else 'subió'} {pct(abs(m))} ese día. Quedaron {co(d['dinero_sobre_la_mesa_musd'], 0)} millones "
            f"de dólares sobre la mesa.")


def frase_historia(h: dict) -> str:
    desde, hasta = h["anios"]
    mesa, recaudo = h["anios_con_mas_dinero_en_la_mesa_que_ant"], h["anios_con_mas_recaudo_que_ant"]
    u = h["ultimo_anio"]

    def anios(lst: list, verbo: str) -> str:
        if not lst:
            return f"ningún año completo {verbo}"
        if len(lst) == 1:
            return f"solo uno {verbo} ({lst[0]})"
        return f"solo {cuantos(len(lst))} años completos, con todas sus salidas a bolsa, {verbo} ({', '.join(map(str, lst))})"

    primera = anios(mesa, "dejaron más dinero sobre la mesa" if len(mesa) > 1 else "dejó más dinero sobre la mesa")
    segunda = anios(recaudo, "recaudaron más" if len(recaudo) > 1 else "recaudó más")
    frente = "por debajo del" if h["retorno_ant"] < h["retorno_medio_historico"] else "por encima del"
    return (f"**Frente a la historia** (tabla 1 de Ritter, {desde}-{hasta}). {primera[0].upper() + primera[1:]} y "
            f"{segunda}. ANT sola recaudó {co(h['ant_vs_ultimo_anio']['recaudo'], 1)} veces lo de las {u['n']} salidas de "
            f"{u['anio']}. Su retorno del primer día queda {frente} promedio histórico ponderado "
            f"({pct(h['retorno_medio_historico'])}).")


def frase_debut(dd: dict, n_pares: int) -> str:
    u, n = dd["ultimo"], dd["sesiones"]
    return (f"**Desde el debut.** Tras {n} sesiones, la acción está {sobre_o_bajo(u['vs_oferta'], 'el precio de oferta')} y "
            f"{sobre_o_bajo(u['vs_primer_cierre'], 'el primer cierre')}; desde la víspera del debut, el Nasdaq-100 va "
            f"{pct(u['mercado'])} y la mediana de {cuantos(n_pares)} pares {pct(u['pares_mediana'])}. Cerró por encima del "
            f"precio de oferta en {dd['sesiones_sobre_oferta']} de las {n}.")


def frase_valoracion(v: dict) -> str:
    q = v["percentiles"]
    return (f"**Valoración.** Con los supuestos de `entradas/supuestos.yaml` y las cifras base del prospecto, el DCF da un "
            f"valor mediano de {usd(q['p50'])} por acción (90 % de las simulaciones entre {usd(q['p5'])} y {usd(q['p95'])}) "
            f"frente al cierre del primer día, {usd(v['precio_referencia'])}; el {pct(v['prob_valor_sobre_precio'])} de las "
            f"simulaciones supera ese precio. Para justificarlo con el resto de supuestos en su valor central, las ventas "
            f"tendrían que crecer {pct(v['crecimiento_implicito'], 0)} el primer año. Es una lectura de los supuestos, no un "
            f"precio objetivo.")


def frase_riesgo(b: dict, corr: dict) -> str:
    lo, hi = b["ic95"]
    con_cero, con_dos = lo <= 0 <= hi, lo <= 2 <= hi
    if con_cero and con_dos:
        lectura = "Con tan poca historia no distingue a ANT de una acción que no sigue al mercado ni de una que lo amplifica al doble."
    elif con_cero:
        lectura = "Todavía no distingue a ANT de una acción que no sigue al mercado."
    elif con_dos:
        lectura = "Ya descarta que no siga al mercado, pero no que lo amplifique al doble."
    else:
        lectura = "Ya descarta tanto que no siga al mercado como que lo amplifique al doble."
    pares = {k: v for k, v in corr.items() if k not in ("n", MERCADO)}
    alta, baja = max(pares, key=pares.get), min(pares, key=pares.get)
    return (f"**Riesgo.** Con {b['n']} retornos diarios ya se estima la beta frente al Nasdaq-100: {co(b['beta'], 2)}, con un "
            f"intervalo de 95 % que va de {co(lo, 2)} a {co(hi, 2)} (R² de {co(b['r2'], 2)}). {lectura} Entre los pares, la "
            f"correlación diaria más alta es con {alta} ({co(pares[alta], 2)}) y la más baja con {baja} ({co(pares[baja], 2)}).")


def frase_pendientes(r: dict) -> str | None:
    """Lo que aún no tiene historia suficiente; un modelo ya estimado sale de la lista (y su frase hay que redactarla)."""
    falta = []
    if "nota" in r.get("garch", {}):
        falta.append("el GARCH (desde 120 sesiones)")
    if "nota" in r.get("factores", {}):
        falta.append("los factores (desde 60 sesiones con factores publicados)")
    if not falta:
        return None
    return f"**Todavía no** se estima{'n' if len(falta) > 1 else ''} {' ni '.join(falta)}."


def seccion(r: dict) -> str:
    n_pares = len([k for k in r["correlaciones"] if k not in ("n", MERCADO)])
    vinetas = [frase_oferta(r["oferta"], r["debut"]), frase_primer_dia(r["debut"]), frase_historia(r["historia"]),
               frase_debut(r["desde_el_debut"], n_pares), frase_valoracion(r["dcf"]),
               frase_riesgo(r["beta"], r["correlaciones"]), frase_pendientes(r)]
    return "\n".join([
        INICIO,
        f"Cifras de `resultados/resumen.json` (datos hasta el {fecha_larga(r['ultimo_dato'])}; el flujo las recalcula cada "
        f"día hábil, así que las de «Desde el debut» cambian).",
        "",
        *[f"- {v}" for v in vinetas if v],
        FIN,
    ])


def actualizar(texto: str, r: dict) -> str:
    patron = re.compile(re.escape(INICIO) + r".*?" + re.escape(FIN), re.S)
    if len(patron.findall(texto)) != 1:
        raise SystemExit(f"README: se esperaba una sola sección entre {INICIO} y {FIN}")
    return patron.sub(lambda _: seccion(r), texto)


def main(argv: list[str]) -> int:
    r = json.loads(RESUMEN.read_text(encoding="utf-8"))
    actual = README.read_text(encoding="utf-8")
    nuevo = actualizar(actual, r)
    if "--revisar" in argv:
        if nuevo != actual:
            print("La sección «Resultado» del README no coincide con resultados/resumen.json: corre "
                  "python analisis/readme_resultado.py", file=sys.stderr)
            return 1
        return 0
    if nuevo != actual:
        README.write_text(nuevo, encoding="utf-8")
        print("README: sección «Resultado» actualizada")
    else:
        print("README: la sección «Resultado» ya estaba al día")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
