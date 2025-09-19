# manual_list_paths.py
"""
Runner manual para listar rutas en ADLS Gen2 (usando azure_utils.py).

Ejemplos de uso:
  python manual_list_paths.py --dir "" --recursive 0 --files 1 --dirs 0 --max 10
  python manual_list_paths.py --dir "raw/ventas/2025/09" --suffix ".parquet" --max 20
  python manual_list_paths.py --base "raw/contai/01. Textiles Estacion JA SAS/Compañia 1/1. Contabilidad" \
      --variation "1. Balance de prueba por tercero" --suffix ".xlsx" --max 10 --by-variation 1
"""

import argparse
from datetime import datetime
from azure_utils import load_env, list_paths, list_paths_by_variation

def as_bool(x: str) -> bool:
    return str(x).strip().lower() in {"1", "true", "t", "yes", "y", "si", "sí"}

def parse_args():
    p = argparse.ArgumentParser(description="Listado manual de rutas en ADLS Gen2.")
    # Modo 1: ruta directa
    p.add_argument("--dir", default="", help="Ruta dentro del contenedor ('' = raíz).")
    # Modo 2: base + variation
    p.add_argument("--base", default="", help="Inicio común de la ruta (base_dir).")
    p.add_argument("--variation", default="", help="Parte variable de la ruta. Si vacío, usa solo base.")
    p.add_argument("--by-variation", default="0", help="1 para usar base/variation; 0 para usar --dir.")
    # Filtros
    p.add_argument("--prefix", default=None, help="Filtra por prefijo del nombre base.")
    p.add_argument("--suffix", default=None, help="Filtra por sufijo de la ruta (ej. .xlsx, .parquet).")
    p.add_argument("--modified-since", default=None, help="ISO-8601: 2025-09-18T00:00:00Z")
    p.add_argument("--recursive", default="1", help="1/0: Recorrer subdirectorios.")
    p.add_argument("--dirs", default="0", help="1/0: Incluir directorios.")
    p.add_argument("--files", default="1", help="1/0: Incluir archivos.")
    p.add_argument("--max", type=int, default=50, help="Máximo de resultados (0 = sin límite).")
    return p.parse_args()

def main():
    args = parse_args()
    load_env()

    recursive = as_bool(args.recursive)
    include_dirs = as_bool(args.dirs)
    include_files = as_bool(args.files)
    max_results = None if (args.max is None or args.max == 0) else args.max

    modified_since = None
    if args.modified_since:
        # Permite “Z” al final
        iso = args.modified_since.replace("Z", "+00:00")
        modified_since = datetime.fromisoformat(iso)

    if as_bool(args.by_variation):
        # Construye base/variation y lista
        rows = list_paths_by_variation(
            base_dir=args.base,
            variation=args.variation,
            recursive=recursive,
            prefix=args.prefix,
            suffix=args.suffix,
            modified_since=modified_since,
            include_dirs=include_dirs,
            include_files=include_files,
            max_results=max_results,
        )
        used_path = f"{args.base.rstrip('/')}/{args.variation.lstrip('/')}" if args.variation else args.base
        print(f"\n== Listado (by_variation) => {used_path or '(raíz)'} ==")
    else:
        # Usa la ruta directa --dir
        rows = list_paths(
            directory_path=args.dir,
            recursive=recursive,
            prefix=args.prefix,
            suffix=args.suffix,
            modified_since=modified_since,
            include_dirs=include_dirs,
            include_files=include_files,
            max_results=max_results,
        )
        print(f"\n== Listado (directo) => {args.dir or '(raíz)'} ==")

    if not rows:
        print("(sin resultados)")
        return

    # Imprime una vista legible
    for i, r in enumerate(rows, 1):
        kind = "DIR " if r["is_directory"] else "FILE"
        size = "-" if r["is_directory"] else (str(r["size"]) if r["size"] is not None else "?")
        lm = r["last_modified"].isoformat() if r["last_modified"] else "-"
        print(f"{i:>3}. [{kind}] {r['path']}  |  size={size}  |  last_modified={lm}")

if __name__ == "__main__":
    main()
