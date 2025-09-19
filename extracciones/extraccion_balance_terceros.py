# extract_balance_terceros.py
"""
Ejecuta la extracción de 'Balance de prueba por tercero' desde ADLS Gen2:
- Recorre subcarpetas (meses) dentro de una ruta base.
- Lee solo .xlsx.
- Extrae fecha desde el nombre del archivo -> columna 'fecha_operacion'.
- Agrega 'periodo' (mes/año desde nombre de carpeta si se puede).
- Concatena todo en un DataFrame final.

"""

import sys
import pandas as pd
from azure_utils import (
    load_env,
    list_dirs_in_path,
    list_files_in_path,
    read_excel_from_adls,
    parse_period_from_folder,   # si no la tienes, dímelo y te la paso de nuevo
    parse_date_from_filename,   # la que pegaste en el paso 1
    _normalize_adls_path,       # ya la tienes en azure_utils.py
)


def extract_balance_prueba_por_tercero(base_dir: str) -> pd.DataFrame:
    """
    Recorre subcarpetas (meses) de 'base_dir' y consolida todos los .xlsx en un DataFrame.
    Agrega: ruta_archivo, periodo (por carpeta), fecha_operacion (por filename), empresa/compania.
    """
    base_norm = _normalize_adls_path(base_dir)
    # Inferencia simple de empresa/compañía desde ruta base (ajústalo si cambia tu árbol)
    segs = base_norm.split("/")
    compania = segs[2] if len(segs) > 2 else None

    months = list_dirs_in_path(base_norm)
    if not months:
        print(f"[WARN] No se hallaron subcarpetas dentro de: {base_dir}")
        return pd.DataFrame()

    frames = []
    for mdir in months:
        month_path = mdir["path"]                 # ruta completa relativa al FS
        folder_name = month_path.split("/")[-1]   # p.ej. '01 Enero 2022'
        periodo = parse_period_from_folder(folder_name)

        files = list_files_in_path(month_path, recursive=False, suffix=".xlsx")
        if not files:
            # print(f"[INFO] Sin .xlsx en {month_path}")
            continue

        for f in files:
            ruta = f["path"]
            try:
                df = read_excel_from_adls(ruta)
            except Exception as e:
                print(f"[ERROR] Leyendo {ruta}: {e}")
                continue

            if df is None or df.empty:
                # print(f"[INFO] Vacío: {ruta}")
                continue

            fecha_archivo = parse_date_from_filename(ruta) or f["last_modified"]


            df["fecha_operacion"]= fecha_archivo
            df["fecha_operacion"] = pd.to_datetime(df["fecha_operacion"]).dt.date
            df["compañia"]       = compania
            if "fecha_operacion" not in df.columns:
                # usa la fecha del nombre o last_modified (si aplicaste Opción 1), o bien hoy como último recurso
                fecha_archivo = parse_date_from_filename(ruta)
                if not fecha_archivo:
                    # si tienes Opción 1:
                    fecha_archivo = f.get("last_modified")
                if not fecha_archivo:
                    from datetime import datetime
                    fecha_archivo = datetime.today()
                df["fecha_operacion"] = pd.to_datetime(fecha_archivo).date()

            if "compañia" not in df.columns:
                    df["compañia"] = compania  # viene inferida desde la ruta base
            df=df[["Cuenta","Nombre","NIT","Sucursal","Nombre NIT","SI",'DB', 'CR', 'SF', 'Saldo Anterior', 'Débitos', 'Créditos', 'Nuevo Saldo', 'fecha_operacion', 'compañia']]

            frames.append(df)

    if not frames:
        print("[WARN] No se consolidó ningún DataFrame.")
        return pd.DataFrame()

    final = pd.concat(frames, ignore_index=True)
    final.drop('Columna1', axis=1, inplace=True, errors='ignore')
    return final


def main():
    if len(sys.argv) < 2:
        print("Uso: python extract_balance_terceros.py \"<ruta_base>\"")
        print("Ej.:  python extract_balance_terceros.py \"contai/01. Textiles Estacion JA SAS/Compañia 1/1. Contabilidad/1. Balance de prueba por tercero\"")
        sys.exit(1)

    base = sys.argv[1]
    load_env()
    df = extract_balance_prueba_por_tercero(base)

    print("\n✅ Extracción completada")
    print("Filas:", len(df))
    if len(df):
        print("Columnas:", list(df.columns))
        # Muestra una vista mínima
        cols_preview = [c for c in ["ruta_archivo", "periodo", "fecha_operacion"] if c in df.columns]
        print(df[cols_preview].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
