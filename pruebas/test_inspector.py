def test_inspect_columns():
    from azure_utils import load_env, inspect_columns_in_path
    load_env()

    base = "contai/01. Textiles Estacion JA SAS/Compañia 2/1. Contabilidad/1. Balance de prueba por tercero"
    result = inspect_columns_in_path(base)

    for r in result:
        print("\n📂 Archivo:", r["file"])
        if "error" in r:
            print("   ⚠️ Error:", r["error"])
        else:
            print("   Columnas:", r["columns"])

if __name__ == "__main__":
    print("=== Test B: Inspección columnas en archivos Excel ===")
    test_inspect_columns()