"""Factores diarios de Fama y French (cinco factores) y momentum, de la biblioteca de Kenneth French.
Se publican con unas semanas de rezago: el modelo de factores solo corre cuando hay suficientes días de ANT cubiertos.

La descarga reintenta cortes y errores 5xx o 429, y cada archivo se revisa (ZIP legible, columnas que usa
analisis/riesgo.py, al menos una fecha) antes de reemplazar datos/factores.parquet. Si falla, el flujo sigue con la
copia de la corrida anterior, que queda intacta en la caché."""
import io, pathlib, sys, time, zipfile

import pandas as pd
import requests

RAIZ = pathlib.Path(__file__).resolve().parents[1]
BASE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
ARCHIVOS = {"ff5": "F-F_Research_Data_5_Factors_2x3_daily_CSV.zip", "mom": "F-F_Momentum_Factor_daily_CSV.zip"}
COLUMNAS = {"ff5": ["Mkt-RF", "SMB", "HML", "RMW", "CMA", "RF"], "mom": ["Mom"]}


def pedir(url: str, intentos: int = 4, espera: float = 10) -> bytes:
    for i in range(intentos):
        try:
            r = requests.get(url, timeout=120)
            if r.ok:
                return r.content
            if r.status_code != 429 and r.status_code < 500:
                sys.exit(f"{url}: HTTP {r.status_code}")
            motivo = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            motivo = type(e).__name__
        print(f"reintento {i + 1} de {intentos} ({motivo}): {url}", file=sys.stderr)
        if i < intentos - 1:
            time.sleep(espera * (i + 1))
    sys.exit(f"{url}: no respondió tras {intentos} intentos")


def leer_zip(contenido: bytes, clave: str) -> pd.DataFrame:
    """Factores de un ZIP de French; se detiene si no es un ZIP, si faltan columnas o si no trae fechas."""
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as z:
            texto = z.read(z.namelist()[0]).decode("latin-1")
    except (zipfile.BadZipFile, IndexError):
        sys.exit(f"{ARCHIVOS[clave]}: no es un ZIP legible")
    try:
        d = leer_csv_french(texto)
    except StopIteration:
        sys.exit(f"{ARCHIVOS[clave]}: no trae ninguna fila con fecha")
    faltan = [c for c in COLUMNAS[clave] if c not in d.columns]
    if faltan:
        sys.exit(f"{ARCHIVOS[clave]}: faltan las columnas {faltan}")
    return d


def leer_csv_french(texto: str) -> pd.DataFrame:
    """Los CSV de French traen notas arriba y abajo: se toman solo las filas que empiezan con una fecha AAAAMMDD."""
    lineas = texto.splitlines()
    ini = next(i for i, l in enumerate(lineas) if l.strip()[:8].isdigit()) - 1
    filas = [lineas[ini]] + [l for l in lineas[ini + 1:] if l.strip()[:8].isdigit() and len(l.split(",")[0].strip()) == 8]
    d = pd.read_csv(io.StringIO("\n".join(filas)))
    d = d.rename(columns={d.columns[0]: "fecha"})
    d.columns = [c.strip() for c in d.columns]
    d["fecha"] = pd.to_datetime(d["fecha"].astype(str).str.strip(), format="%Y%m%d")
    for c in d.columns[1:]:
        d[c] = pd.to_numeric(d[c], errors="coerce") / 100  # vienen en porcentaje
    return d


def main(pedir=pedir, carpeta=RAIZ / "datos"):
    partes = [leer_zip(pedir(BASE + archivo), clave) for clave, archivo in ARCHIVOS.items()]
    f = partes[0].merge(partes[1], on="fecha", how="inner")
    if f.empty:
        sys.exit("los factores de Fama y French y el momentum no comparten ninguna fecha")
    carpeta.mkdir(exist_ok=True)
    temporal = carpeta / "factores.parquet.parcial"
    f.to_parquet(temporal, index=False)
    temporal.replace(carpeta / "factores.parquet")
    print("factores hasta", f["fecha"].max().date())


if __name__ == "__main__":
    main()
