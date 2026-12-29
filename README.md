# La salida a bolsa de Anthropic, con datos

Anthropic, la empresa que desarrolla Claude, empezó a cotizar en el Nasdaq el 19 de noviembre de 2026 con el símbolo ANT. Este repositorio estudia esa salida a bolsa con las herramientas de las finanzas empíricas: cuánto dinero quedó sobre la mesa el primer día, cómo se mueve la acción frente al mercado y a sus pares, y qué crecimiento hace falta para justificar su precio.

## Resultado

<!-- resultado:inicio -->
Cifras de `resultados/resumen.json` (datos hasta el 28 de diciembre de 2026; el flujo las recalcula cada día hábil, así que las de «Desde el debut» cambian).

- **Oferta.** 980 millones de acciones a US$83, por encima del rango indicativo de US$70 a US$78: un recaudo de 81.340 millones de dólares, según el prospecto final (424B4) y cruzado con la prensa.
- **Primer día.** Abrió en US$111,50 (34,3 % sobre la oferta) y cerró en US$97,17: una subida de 17,1 %, o de 19,3 % descontando el Nasdaq-100, que cayó 2,2 % ese día. Quedaron 13.887 millones de dólares sobre la mesa.
- **Frente a la historia** (tabla 1 de Ritter, 1980-2025). Solo cuatro años completos, con todas sus salidas a bolsa, dejaron más dinero sobre la mesa (1999, 2000, 2020, 2021) y solo uno recaudó más (2021). ANT sola recaudó 2,1 veces lo de las 90 salidas de 2025. Su retorno del primer día queda por debajo del promedio histórico ponderado (19,0 %).
- **Desde el debut.** Tras 26 sesiones, la acción está 85,7 % sobre el precio de oferta y 58,7 % sobre el primer cierre; desde la víspera del debut, el Nasdaq-100 va 3,1 % y la mediana de seis pares 2,6 %. Cerró por encima del precio de oferta en 24 de las 26.
- **Valoración.** Con los supuestos de `entradas/supuestos.yaml` y las cifras base del prospecto, el DCF da un valor mediano de US$47,22 por acción (90 % de las simulaciones entre US$22,12 y US$133,62) frente al cierre del primer día, US$97,17; el 11,6 % de las simulaciones supera ese precio. Para justificarlo con el resto de supuestos en su valor central, las ventas tendrían que crecer 258 % el primer año. Es una lectura de los supuestos, no un precio objetivo.
- **Riesgo.** Con 25 retornos diarios ya se estima la beta frente al Nasdaq-100: 1,17, con un intervalo de 95 % que va de −0,03 a 2,36 (R² de 0,21). Con tan poca historia no distingue a ANT de una acción que no sigue al mercado ni de una que lo amplifica al doble. Entre los pares, la correlación diaria más alta es con AMZN (0,35) y la más baja con MSFT (0,03).
- **Todavía no** se estiman el GARCH (desde 120 sesiones) ni los factores (desde 60 sesiones con factores publicados).
<!-- resultado:fin -->

Artículo: [ES](https://nicolasforero.pages.dev/escritos/anthropic-ipo/) · [EN](https://nicolasforero.pages.dev/en/writing/anthropic-ipo/).

## Qué calcula

| Bloque | Pregunta | Método | Estado |
|---|---|---|---|
| Oferta | ¿A qué precio y cuántas acciones? | Lectura del prospecto final (424B4) en SEC EDGAR, cruzada con la prensa | Corre en cada actualización |
| Primer día | ¿Cuánto subió desde el precio de oferta? | Retorno del primer día, prima de apertura, retorno ajustado por el Nasdaq-100, dinero dejado sobre la mesa (Ritter, 1991; Loughran y Ritter, 2004) | Corre en cada actualización |
| Recorrido intradía | ¿Cuándo hizo máximos y mínimos? | Precios de 1 minuto, VWAP | Corre en cada actualización |
| Desde el debut | ¿Cómo le ha ido después del primer día? | Retorno acumulado sesión a sesión frente al precio de oferta y al primer cierre, comparado con el Nasdaq-100 y la mediana de seis pares | Corre en cada actualización |
| Riesgo | ¿Cuánto se mueve y con qué? | Volatilidad realizada con retornos de 5 minutos; beta frente al Nasdaq-100 con errores robustos; correlaciones con NVDA, MSFT, GOOGL, AMZN, META y ORCL | La beta se estima desde 20 sesiones |
| Volatilidad condicional | ¿La volatilidad persiste? | GARCH(1,1) con errores t | Desde 120 sesiones |
| Factores | ¿Es solo mercado o también tamaño, valor y momentum? | Fama-French de cinco factores más momentum | Desde 60 sesiones con factores publicados |
| Historia | ¿Qué tan grande fue frente a 46 años de salidas a bolsa? | Tabla 1 de Jay Ritter (1980-2025): recaudo, dinero sobre la mesa y retorno del primer día por año | Corre en cada actualización |
| Valoración | ¿Qué crecimiento descuenta el precio? | DCF con simulación de Monte Carlo (cinco supuestos inciertos), DCF inverso y análisis de sensibilidad. Las cifras base (ventas de doce meses, margen, caja neta, acciones) se leen del 424B4 | Corre en cada actualización |

Cada medida dice cuántas observaciones usa y no se calcula si son muy pocas. Con una semana de historia, una beta no significa nada, y el resultado lo dice en vez de inventar precisión.

## Cómo está hecho

```
ingesta/edgar.py     prospecto final (424B4) de EDGAR ──> resultados/oferta_edgar.json
ingesta/precios.py   Yahoo Finance: diarios + 1 minuto acumulado ──> datos/ (caché del flujo, no se publica)
ingesta/factores.py  biblioteca de Kenneth French ──> datos/factores.parquet
analisis/            oferta, debut, riesgo, dcf ──> resultados/resumen.json
```

GitHub Actions corre todo cada día hábil después del cierre de Nueva York (`.github/workflows/diario.yml`): pruebas, descarga y análisis. Yahoo guarda los precios de 1 minuto unos 30 días; el flujo los acumula en su caché para no perder el primer día. La sección «Resultado» de este README la escribe `analisis/readme_resultado.py` con el resumen de cada corrida, y el flujo la guarda junto con los resultados.

## Lo que este proyecto no hace

- **No es una recomendación de inversión.** Describe lo que pasó y qué supuestos son coherentes con el precio; no dice si comprar o vender.
- **El DCF no es un precio objetivo.** Es una distribución de valores bajo supuestos explícitos, cada uno con su fuente; cambiar los supuestos cambia el resultado, y el análisis de sensibilidad muestra cuánto.
- **No publica precios.** Se descargan en cada corrida; el repositorio solo guarda retornos y estadísticas.
- **No usa cifras de la prensa como resultado.** La prensa sirve para cruzar: si el prospecto dice otra cosa, el flujo se detiene.
- **No compara empresa por empresa.** La comparación histórica usa los agregados anuales de Ritter, no cada salida a bolsa por separado.
- **Los supuestos del DCF son míos.** Están en `entradas/supuestos.yaml`, cada uno con su razón; las cifras base vienen del prospecto. Con otros supuestos, otro resultado.

## Conflicto de interés

Este proyecto se desarrolló con ayuda de Claude, un modelo de Anthropic, la empresa que se analiza. Por eso todas las cifras salen de código y de fuentes públicas verificables, el tono es descriptivo y no hay recomendaciones.

## Reproducir

```
pip install -r requirements.txt
pytest
python ingesta/precios.py
python ingesta/factores.py
SEC_USER_AGENT="Tu nombre tu@correo" python ingesta/edgar.py   # la SEC exige nombre y correo
python analisis/correr.py
```

## Datos y licencias

- Prospecto: SEC EDGAR (dominio público).
- Precios: Yahoo Finance, descargados en cada corrida y no redistribuidos.
- Factores: [Kenneth R. French Data Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html).
- Estadísticas históricas: Jay R. Ritter, [Initial Public Offerings: Updated Statistics](https://site.warrington.ufl.edu/ritter/ipo-data/), Universidad de Florida.

Código bajo licencia MIT.
