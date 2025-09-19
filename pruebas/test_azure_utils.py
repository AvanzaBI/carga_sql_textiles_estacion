# pruebas/test_azure_utils.py
"""
Script de prueba manual para conexión a ADLS Gen2.
Ejecuta con:
    python pruebas/test_azure_utils.py
"""

from azure_utils import load_env, get_datalake_service_client, get_filesystem_client, list_files_in_path


def test_service_connection():
    load_env()
    sc = get_datalake_service_client()
    print("✅ Servicio conectado:", sc.url)


def test_filesystem_connection():
    load_env()
    fs = get_filesystem_client()
    print("✅ FileSystem conectado:", fs.file_system_name)


def test_list_contents_per_subdir():
    from azure_utils import load_env, list_dirs_in_path, list_files_in_path
    load_env()

    # Ruta base (lo que ves en tu captura)
    base = "contai/01. Textiles Estacion JA SAS/Compañia 1/1. Contabilidad/1. Balance de prueba por tercero"

    subdirs = list_dirs_in_path(base)
    print(f"\n📁 Subcarpetas en: {base}")
    if not subdirs:
        print("(sin subcarpetas)")
        return

    for d in subdirs:
        carpeta = d["path"]  # p.ej. contai/.../1. Balance.../01 Enero 2022
        print(f"\n== {carpeta} ==")
        # lista SOLO archivos dentro de esa subcarpeta (no recursivo; cambia recursive=True si quieres bajar más)
        files = list_files_in_path(carpeta, recursive=False,suffix = ".xlsx")   # puedes poner suffix=".xlsx" si quieres
        if not files:
            print("(sin archivos)")
        else:
            for f in files:
                print("-", f["path"])

if __name__ == "__main__":
    print("=== Test A: Servicio ===")
    test_service_connection()
    print("\n=== Test B: FileSystem ===")
    test_filesystem_connection()
    print("\n=== Test C: Listado de archivos ===")
    test_list_contents_per_subdir()


