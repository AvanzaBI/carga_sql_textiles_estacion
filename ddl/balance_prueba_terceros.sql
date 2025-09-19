CREATE TABLE IF NOT EXISTS {{TABLE}} (
    Cuenta VARCHAR(50),
    Nombre VARCHAR(255),
    NIT VARCHAR(50),
    Sucursal VARCHAR(50),
    `Nombre NIT` VARCHAR(255),
    SI DECIMAL(18,2),
    DB DECIMAL(18,2),
    CR DECIMAL(18,2),
    SF DECIMAL(18,2),
    `Saldo Anterior` DECIMAL(18,2),
    `Débitos` DECIMAL(18,2),
    `Créditos` DECIMAL(18,2),
    `Nuevo Saldo` DECIMAL(18,2),
    fecha_operacion DATE,
    compañia VARCHAR(25),
    row_hash CHAR(32) NOT NULL,
    CONSTRAINT uq_balance_tercero_rowhash UNIQUE (row_hash)
) 
ENGINE=InnoDB
DEFAULT CHARSET = utf8mb4
COLLATE = utf8mb4_unicode_ci;
