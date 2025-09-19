import os
from hashlib import md5
import pandas as pd
import pymysql
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from pymysql.constants import CLIENT
from azure_utils import load_env
from extracciones.extraccion_balance_terceros import extract_balance_prueba_por_tercero

# === Configuración para dos compañías ===
COMPANIES = [
    {
        "name": "Compañia 1",
        "base": "contai/01. Textiles Estacion JA SAS/Compañia 1/1. Contabilidad/1. Balance de prueba por tercero",
        "table": "balance_prueba_tercero_compania1",
        "ddl": "../ddl/balance_prueba_terceros.sql",
    },
    {
        "name": "Compañia 2",
        "base": "contai/01. Textiles Estacion JA SAS/Compañia 2/1. Contabilidad/1. Balance de prueba por tercero",
        "table": "balance_prueba_tercero_compania2",
        "ddl": "../ddl/balance_prueba_terceros.sql",
    },
]

# === Conexión MySQL (Azure) ===
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
import os

def make_engine():
    host = os.getenv("MYSQL_HOST", "").strip().lstrip("@")
    port = int(os.getenv("MYSQL_PORT", "3306"))
    db   = os.getenv("MYSQL_DATABASE", "").strip()
    user = os.getenv("MYSQL_USER", "").strip()
    pwd  = os.getenv("MYSQL_PASSWORD", "")


    url = URL.create(
        drivername="mysql+pymysql",
        username=user,
        password=pwd,     # URL.create maneja caracteres especiales en la pass (como '@')
        host=host,
        port=port,
        database=db,
    )
    ca_bundle = "/etc/ssl/certs/ca-certificates.crt"
    # connect_args: aquí van TLS y flags opcionales
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=3600,
        connect_args={
            # TLS con verificación usando el CA G2:
            "ssl": {"ca": ca_bundle},

            # Si quieres habilitar LOAD DATA LOCAL INFILE en algún flujo:
            "client_flag": CLIENT.LOCAL_FILES,
            "local_infile": 1,  # o True
        },
    )


# === Ejecutar DDL desde archivo ===
def ensure_table(engine, ddl_file: str, table: str):
    ddl_path = os.path.join(os.path.dirname(__file__), ddl_file)
    with open(ddl_path, "r", encoding="utf-8") as f:
        ddl_sql = f.read().replace("{{TABLE}}", table)

    with engine.begin() as conn:
        for stmt in ddl_sql.split(";"):
            s = stmt.strip()
            if s:
                conn.execute(text(s))
    print(f"[OK] DDL ejecutado para `{table}`")


# === row_hash (sin cambiar nombres) ===
def compute_row_hash(df: pd.DataFrame) -> pd.DataFrame:
    """
    Llave de negocio: compañia + fecha_operacion + NIT + Cuenta
    (agrega 'Sucursal' si lo necesitas)
    """
    key_cols = ["compañia","fecha_operacion","NIT","Cuenta"]  # usa "compania" si tu df/ddl no tiene ñ
    for c in key_cols:
        if c not in df.columns:
            df[c] = None

    def _mk(row):
        parts = ["" if pd.isna(row[c]) else str(row[c]) for c in key_cols]
        return md5("|".join(parts).encode("utf-8")).hexdigest()

    df = df.copy()
    df["row_hash"] = df.apply(_mk, axis=1)
    return df

# === UPSERT (sin mapeo) ===
def upsert_df(engine, df: pd.DataFrame, table: str, chunk_size: int = 5000):
    import numpy as np
    from datetime import date, datetime

    if df.empty:
        print(f"[INFO] DF vacío; nada que cargar en `{table}`.")
        return

    # --- Sanitización de valores ---
    df = df.copy()

    # Asegura tipo date sin hora (evita NaT)
    if "fecha_operacion" in df.columns:
        df["fecha_operacion"] = pd.to_datetime(df["fecha_operacion"], errors="coerce").dt.date

    # Convierte NaN/NaT -> None para TODOS los tipos
    # (PyMySQL no sabe serializar NaN/NaT)
    df = df.astype(object).where(pd.notna(df), None)

    cols = list(df.columns)
    col_list = ",".join(f"`{c}`" for c in cols)
    placeholders = ",".join(["%s"] * len(cols))
    update_cols = [c for c in cols if c != "row_hash"]
    set_clause = ",".join(f"`{c}`=VALUES(`{c}`)" for c in update_cols)

    sql = f"""
        INSERT INTO `{table}` ({col_list})
        VALUES ({placeholders})
        ON DUPLICATE KEY UPDATE {set_clause}
    """

    rows = df.values.tolist()

    with engine.begin() as conn:
        raw = conn.connection
        cur = raw.cursor()
        try:
            total = len(rows)
            for i in range(0, total, chunk_size):
                batch = rows[i:i+chunk_size]
                cur.executemany(sql, batch)
        finally:
            cur.close()

    print(f"[OK] UPSERT: {len(df)} filas → `{table}`")

def ensure_indexes(engine, table: str):
    """Crea índices si no existen (idempotente)."""
    desired = {
        "idx_bpt_nit":    ("NIT",),
        "idx_bpt_cuenta": ("Cuenta",),
    }

    with engine.begin() as conn:
        existing = {
            row[0]
            for row in conn.execute(
                text("""
                    SELECT INDEX_NAME
                    FROM INFORMATION_SCHEMA.STATISTICS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t
                """),
                {"t": table},
            )
        }

        for idx_name, cols in desired.items():
            if idx_name in existing:
                # ya existe, saltar
                continue
            cols_list = ", ".join(f"`{c}`" for c in cols)
            conn.execute(text(f"CREATE INDEX `{idx_name}` ON `{table}` ({cols_list})"))
            print(f"[OK] Índice creado: {idx_name} → {cols_list}")


# === Proceso por compañía ===
def process_company(engine, company_cfg):
    name  = company_cfg["name"]
    base  = company_cfg["base"]
    table = company_cfg["table"]
    ddl   = company_cfg["ddl"]

    print(f"\n=== Procesando {name} → `{table}` ===")

    # 1) Extraer
    df = extract_balance_prueba_por_tercero(base)
    if df is None or df.empty:
        print(f"[WARN] Sin datos extraídos para {name}")
        return

    # 2) Asegurar 'compañia' (o 'compania') concordante con tu DDL
    col_comp = "compañia" if "compañia" in df.columns else ("compania" if "compania" in df.columns else None)
    if col_comp is None:
        # si tu extractor no trae esta col, créala con el nombre que tu DDL espera
        # descomenta la línea que corresponda a tu DDL:
        # df["compania"] = name
        df["compañia"] = name
    else:
        df[col_comp] = df[col_comp].fillna(name)

    # 4) Calcular hash
    df = compute_row_hash(df)

    # 5) Asegurar tabla con DDL externo
    ensure_table(engine, ddl_file=ddl, table=table)
    ensure_indexes(engine, table)
    # 6) Cargar
    upsert_df(engine, df, table=table)

# === Runner ===
def main():
    load_env()
    engine = make_engine()
    for cfg in COMPANIES:
        process_company(engine, cfg)

if __name__ == "__main__":
    main()
