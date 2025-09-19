

def test_extract_balance():
    from azure_utils import load_env
    from extracciones.extraccion_balance_terceros import extract_balance_prueba_por_tercero
    import pandas as pd
    import os
    load_env()
    base = "contai/01. Textiles Estacion JA SAS/Compañia 1/1. Contabilidad/1. Balance de prueba por tercero"

    df = extract_balance_prueba_por_tercero(base)

    print("\n✅ Extracción completada. Filas:", len(df))
    if len(df):
        # Ruta de salida en carpeta 'archivos'
        out_dir = os.path.join(os.path.dirname(__file__), "..", "archivos")
        os.makedirs(out_dir, exist_ok=True)   # crea la carpeta si no existe

        out_file = os.path.join(out_dir, "balance_terceros.xlsx")

        # Puedes elegir formato: CSV, Excel, Parquet
        df.to_excel(out_file, index=False)

        print(f"Archivo guardado en: {out_file}")
    else:
        print("⚠️ DataFrame vacío, no se guardó archivo.")

if __name__ == "__main__":
    print("=== Test A: Extraccion base terceros ===")
    test_extract_balance()