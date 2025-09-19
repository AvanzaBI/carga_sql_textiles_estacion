from __future__ import annotations # Para anotaciones de tipo futuras
import os # Para trabajo con variables de entorno
from typing import Optional # Para anotaciones de tipo opcional
from dotenv import load_dotenv # Cargar variables de entorno desde .env
from azure.storage.filedatalake import DataLakeServiceClient # Cliente para ADLS Gen2
from azure.identity import DefaultAzureCredential # Credenciales por defecto de Azure
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Union
from azure.core.exceptions import ClientAuthenticationError, HttpResponseError
import re
from datetime import datetime
from io import BytesIO
import pandas as pd
import io

def load_env(dotenv_path: Optional[str] = None) -> None:
    """Carga variables desde .env si existe (no pisa variables ya exportadas)."""
    load_dotenv(dotenv_path=dotenv_path, override=False)

def get_datalake_service_client(
    account_name: Optional[str] = None,
    account_key: Optional[str] = None,
) -> DataLakeServiceClient:
    # 1) Nombre de cuenta
    account_name = account_name or os.getenv("STORAGE_ACCOUNT_NAME")
    if not account_name:
        raise ValueError("Falta STORAGE_ACCOUNT_NAME en .env o argumento.")

    account_url = f"https://{account_name}.dfs.core.windows.net"

    # 2) Credenciales
    key = account_key or os.getenv("STORAGE_ACCOUNT_KEY")
    if key:
        return DataLakeServiceClient(account_url=account_url, credential=key)


    # 3) DefaultAzureCredential (útil en VM de Azure con identidad administrada o az login)
    credential = DefaultAzureCredential(exclude_interactive_browser_credential=False)
    return DataLakeServiceClient(account_url=account_url, credential=credential)

def get_filesystem_client(
    filesystem_name: Optional[str] = None,
    service_client: Optional[DataLakeServiceClient] = None,
):
    """
    Obtiene el cliente del contenedor (filesystem) indicado.
    Si no pasas nombre, usa FILE_SYSTEM del .env.
    """
    fs = filesystem_name or os.getenv("FILE_SYSTEM")
    if not fs:
        raise ValueError("Falta FILE_SYSTEM en .env o argumento.")

    sc = service_client or get_datalake_service_client()
    return sc.get_file_system_client(file_system=fs)

import os

def _normalize_adls_path(user_path: str) -> str:
    fs = (os.getenv("FILE_SYSTEM") or "").strip("/")
    p = (user_path or "").strip().lstrip("/")
    if fs and (p == fs or p.startswith(fs + "/")):
        p = p[len(fs):].lstrip("/")
    return p

# (Opcional) añade filtro suffix a tu función simple:
def list_files_in_path(path: str, recursive: bool = True, suffix: str | None = None):
    """
    Lista únicamente archivos bajo 'path' (relativo al FILE_SYSTEM).
    Acepta también 'raw/...' y '/' inicial; se normaliza.
    """
    fs = get_filesystem_client()
    norm_path = _normalize_adls_path(path)
    it = fs.get_paths(path=norm_path or None, recursive=recursive)

    out = []
    count = 0
    for p in it:
        if not p.is_directory:
            name = p.name or ""
            if suffix and not name.endswith(suffix):
                continue
            out.append({
                "path": name,
                "last_modified": getattr(p, "last_modified", None),  # <-- añade esto
            })
            count += 1
    return out

def list_dirs_in_path(path: str):
    """
    Devuelve las subcarpetas INMEDIATAS de 'path' (no recursivo).
    """
    fs = get_filesystem_client()
    norm_path = _normalize_adls_path(path)
    it = fs.get_paths(path=norm_path or None, recursive=False)

    dirs = []
    for p in it:
        if bool(p.is_directory):
            dirs.append({
                "path": p.name,  # ruta completa relativa al FILE_SYSTEM
                "last_modified": getattr(p, "last_modified", None),
            })
    return dirs

def read_file_bytes(path: str) -> bytes:
    """
    Descarga el archivo de ADLS (ruta relativa al FILE_SYSTEM) y devuelve bytes.
    Acepta 'raw/...' o '/...' y lo normaliza.
    """
    fs = get_filesystem_client()
    norm_path = _normalize_adls_path(path)
    file_client = fs.get_file_client(norm_path)
    downloader = file_client.download_file()
    return downloader.readall()

def read_excel_from_adls(path: str, sheet_name: str | int | None = None, skiprows: int = 0, dtype=None) -> pd.DataFrame:
    """
    Lee un .xlsx de ADLS a DataFrame (usa read_file_bytes + BytesIO).
    """
    # Defaults desde .env si no pasas explícitos
    if sheet_name is None:
        sheet_env = os.getenv("SHEET_NAME", "0").strip()
        sheet_name = int(sheet_env) if sheet_env.isdigit() else sheet_env
    if skiprows is None:
        skiprows = int(os.getenv("SKIPROWS", "0"))

    raw = read_file_bytes(path)
    bio = BytesIO(raw)
    return pd.read_excel(bio, sheet_name=sheet_name, skiprows=skiprows, dtype=dtype)

_SPANISH_MONTHS = {
    "enero":1,"febrero":2,"marzo":3,"abril":4,"mayo":5,"junio":6,
    "julio":7,"agosto":8,"septiembre":9,"setiembre":9,"octubre":10,"noviembre":11,"diciembre":12
}

def _month_from_spanish(word: str) -> int | None:
    w = (word or "").lower().strip()
    w = (w
         .replace("á","a").replace("é","e").replace("í","i")
         .replace("ó","o").replace("ú","u"))
    return _SPANISH_MONTHS.get(w)

def parse_period_from_folder(folder_name: str) -> datetime | None:
    """
    Intenta parsear '01 Enero 2022' o 'Enero 2022' -> datetime(2022, 1, 1).
    Devuelve None si no se puede.
    """
    s = folder_name.strip().lower()
    # elimina prefijos numéricos como "01 ":
    s = re.sub(r"^\d{1,2}\s+", "", s)
    m = re.match(r"([a-záéíóúñ]+)\s+(\d{4})$", s)
    if not m:
        return None
    month_name, year = m.group(1), int(m.group(2))
    month = _SPANISH_MONTHS.get(month_name.replace("á","a").replace("é","e").replace("í","i").replace("ó","o").replace("ú","u"), None)
    if not month:
        return None
    return datetime(year, month, 1)

def parse_date_from_filename(filename: str) -> datetime | None:
    """
    Intenta detectar fecha en el nombre del archivo (basename).
    Soporta patrones comunes:
      - AAAA-MM-DD, AAAA_MM_DD, AAAAMMDD
      - DD-MM-AAAA, DD_MM_AAAA
      - 'Enero 2025', '01 Enero 2025' (mes en español)
    Devuelve datetime o None si no puede.
    """
    name = filename.rsplit("/", 1)[-1].lower()

    # 1) AAAA-MM-DD o AAAA_MM_DD
    m = re.search(r"(\d{4})[-_](\d{2})[-_](\d{2})", name)
    if m:
        y, mo, d = map(int, m.groups())
        try: return datetime(y, mo, d)
        except ValueError: pass

    # 2) AAAAMMDD
    m = re.search(r"(\d{4})(\d{2})(\d{2})", name)
    if m:
        y, mo, d = map(int, m.groups())
        try: return datetime(y, mo, d)
        except ValueError: pass

    # 3) DD-MM-AAAA o DD_MM_AAAA
    m = re.search(r"(\d{2})[-_](\d{2})[-_](\d{4})", name)
    if m:
        d, mo, y = map(int, m.groups())
        try: return datetime(y, mo, d)
        except ValueError: pass

    # 4) Mes español + año (con o sin prefijo numérico de día/orden)
    #    ejemplos: "01 enero 2025", "enero 2025"
    m = re.search(r"(?:\b\d{1,2}\s+)?([a-záéíóúñ]+)\s+(\d{4})", name)
    if m:
        mes_word, y = m.group(1), int(m.group(2))
        mo = _month_from_spanish(mes_word)
        if mo:
            try: return datetime(y, mo, 1)
            except ValueError: pass

    return None

from typing import List, Dict
import pandas as pd

def inspect_columns_in_path(path: str) -> List[Dict[str, List[str]]]:
    """
    Inspecciona archivos Excel en una ruta ADLS Gen2 y devuelve sus columnas detectadas.
    - path: ruta base dentro del FileSystem (ej. 'contai/.../Balance de prueba por tercero')
    - max_files: máximo número de archivos a revisar (para no leer todos si son muchos)

    Retorna: lista de dicts [{ 'file': ruta_archivo, 'columns': [col1, col2, ...] }]
    """
    fs = get_filesystem_client()
    norm_path = _normalize_adls_path(path)
    it = fs.get_paths(path=norm_path, recursive=True)

    out = []
    count = 0
    for p in it:
        if p.is_directory:
            continue
        if not p.name.endswith(".xlsx"):
            continue

        try:
            # abrimos solo el encabezado: nrows=0
            bio = io.BytesIO()
            file_client = fs.get_file_client(p.name)
            download = file_client.download_file()
            bio.write(download.readall())
            bio.seek(0)

            df = pd.read_excel(bio, sheet_name=0, nrows=0)  # solo cabecera
            cols = list(df.columns)

            out.append({"file": p.name, "columns": cols})
            count += 1
        except Exception as e:
            out.append({"file": p.name, "error": str(e)})
            continue

    return out
