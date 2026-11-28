"""Persistencia en SQLite. Dos tablas:
- lecturas: cada intento de leer una patente, con lo que leyó cada captura y
  el tiempo de cada etapa (diagnóstico y medición de latencia).
- estadias: qué patente ocupa qué plaza, desde y hasta cuándo. Lo que
  consulta el tótem es la estadía abierta (egreso NULL) de una patente.
- conexion_sensado: cada vez que el ESP32 se conecta o se desconecta del
  broker. Mientras está desconectado, el estado de las plazas puede no estar
  al día (RNF03).
"""

import json
import sqlite3
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS lecturas (
    id              INTEGER PRIMARY KEY,
    momento         TEXT NOT NULL,     -- ISO 8601, hora local
    plaza           TEXT NOT NULL,
    patente         TEXT,              -- NULL si ninguna captura dio una lectura válida
    formato         TEXT,              -- 'viejo' / 'mercosur'
    votos           INTEGER NOT NULL,  -- capturas que coincidieron con la patente elegida
    capturas        INTEGER NOT NULL,
    lecturas_crudas TEXT NOT NULL,     -- JSON: lectura corregida de cada captura (null = sin patente)
    textos_ocr      TEXT,              -- JSON: lo que devolvió el motor en cada captura, antes de corregir
    t_captura_ms    REAL,
    t_recorte_ms    REAL,
    t_ocr_ms        REAL,
    t_total_ms      REAL,
    relectura       INTEGER NOT NULL DEFAULT 0,  -- 1: completó la patente de una estadía ya abierta
    t_deteccion_ms  REAL,              -- ESP32: primera lectura del sensor -> publicación del aviso
    t_aviso_ms      REAL               -- Raspberry Pi: recepción del aviso -> registro (incluye la espera)
);
CREATE TABLE IF NOT EXISTS estadias (
    id          INTEGER PRIMARY KEY,
    plaza       TEXT NOT NULL,
    patente     TEXT,                  -- NULL: plaza ocupada, patente sin leer
    ingreso     TEXT NOT NULL,
    egreso      TEXT,                  -- NULL mientras el auto sigue en la plaza
    lectura_id  INTEGER REFERENCES lecturas(id),   -- lectura del ingreso
    relectura_id INTEGER REFERENCES lecturas(id)   -- relectura que completó la patente
);
CREATE INDEX IF NOT EXISTS idx_estadias_patente ON estadias(patente, egreso);
CREATE INDEX IF NOT EXISTS idx_estadias_plaza ON estadias(plaza, egreso);
CREATE TABLE IF NOT EXISTS conexion_sensado (
    id      INTEGER PRIMARY KEY,
    momento TEXT NOT NULL,
    estado  TEXT NOT NULL              -- 'conectado' / 'desconectado'
);
"""


class BaseDatos:
    """Base SQLite del sistema: estadías, lecturas y conexión del ESP32."""
    def __init__(self, ruta):
        """Abre (o crea) la base en ruta, en modo WAL, con el esquema ESQUEMA."""
        Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(ruta)
        self._con.row_factory = sqlite3.Row
        # WAL: el tótem puede leer mientras el pipeline escribe.
        self._con.execute("PRAGMA journal_mode=WAL")
        self._con.executescript(ESQUEMA)
        # Bases creadas antes de guardar el texto crudo del OCR.
        columnas = {fila[1] for fila in self._con.execute("PRAGMA table_info(lecturas)")}
        if "textos_ocr" not in columnas:
            self._con.execute("ALTER TABLE lecturas ADD COLUMN textos_ocr TEXT")
        if "relectura" not in columnas:
            self._con.execute("ALTER TABLE lecturas ADD COLUMN relectura INTEGER NOT NULL DEFAULT 0")
        for columna in ("t_deteccion_ms", "t_aviso_ms"):
            if columna not in columnas:
                self._con.execute(f"ALTER TABLE lecturas ADD COLUMN {columna} REAL")
        columnas = {fila[1] for fila in self._con.execute("PRAGMA table_info(estadias)")}
        if "relectura_id" not in columnas:
            self._con.execute("ALTER TABLE estadias ADD COLUMN relectura_id INTEGER")

    def registrar_ingreso(self, lectura, momento):
        """Guarda la lectura y abre una estadía en la plaza. Devuelve el id de
        la estadía. Si la plaza ya tenía una estadía abierta (se perdió el
        evento de salida) la cierra antes."""
        with self._con:
            self._con.execute(
                "UPDATE estadias SET egreso = ? WHERE plaza = ? AND egreso IS NULL",
                (momento, lectura.plaza))
            lectura_id = self._guardar_lectura(lectura, momento)
            cursor = self._con.execute(
                "INSERT INTO estadias (plaza, patente, ingreso, lectura_id) VALUES (?, ?, ?, ?)",
                (lectura.plaza, lectura.patente, momento, lectura_id))
        return cursor.lastrowid

    def completar_patente(self, lectura, momento):
        """Relectura: pone la patente en la estadía abierta de la plaza que
        quedó sin leer. La hora de ingreso no cambia. Devuelve False si la
        plaza ya no tiene una estadía abierta sin patente (por ejemplo, el
        auto salió)."""
        with self._con:
            fila = self._con.execute(
                "SELECT id FROM estadias WHERE plaza = ? AND egreso IS NULL AND patente IS NULL",
                (lectura.plaza,)).fetchone()
            if fila is None:
                return False
            lectura_id = self._guardar_lectura(lectura, momento, relectura=True)
            self._con.execute("UPDATE estadias SET patente = ?, relectura_id = ? WHERE id = ?",
                              (lectura.patente, lectura_id, fila["id"]))
        return True

    def _guardar_lectura(self, lectura, momento, relectura=False):
        """Inserta una lectura con sus tiempos y devuelve su id."""
        cursor = self._con.execute(
            """INSERT INTO lecturas (momento, plaza, patente, formato, votos, capturas,
                   lecturas_crudas, textos_ocr, t_captura_ms, t_recorte_ms, t_ocr_ms, t_total_ms,
                   relectura, t_deteccion_ms, t_aviso_ms)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (momento, lectura.plaza, lectura.patente, lectura.formato, lectura.votos,
             lectura.capturas, json.dumps(lectura.crudas), json.dumps(lectura.textos_ocr),
             lectura.tiempos_ms["captura"], lectura.tiempos_ms["recorte"],
             lectura.tiempos_ms["ocr"], lectura.tiempos_ms["total"], int(relectura),
             lectura.deteccion_ms, lectura.aviso_ms))
        return cursor.lastrowid

    def registrar_egreso(self, plaza, momento):
        """Cierra la estadía abierta de la plaza. Devuelve False si no había."""
        with self._con:
            cursor = self._con.execute(
                "UPDATE estadias SET egreso = ? WHERE plaza = ? AND egreso IS NULL",
                (momento, plaza))
        return cursor.rowcount > 0

    def registrar_conexion(self, estado, momento):
        """Guarda un cambio de conexión del ESP32. Devuelve False si es el
        mismo estado que el último registrado (mensaje retenido repetido)."""
        with self._con:
            if self.conexion_sensado() == estado:
                return False
            self._con.execute("INSERT INTO conexion_sensado (momento, estado) VALUES (?, ?)",
                              (momento, estado))
        return True

    def conexion_sensado(self):
        """Último estado de conexión del ESP32, o None si nunca se registró."""
        fila = self._con.execute(
            "SELECT estado FROM conexion_sensado ORDER BY id DESC LIMIT 1").fetchone()
        return fila["estado"] if fila else None

    def estadia_abierta(self, plaza):
        """Estadía abierta de la plaza (patente, ingreso), o None."""
        return self._con.execute(
            "SELECT patente, ingreso FROM estadias WHERE plaza = ? AND egreso IS NULL",
            (plaza,)).fetchone()

    def buscar_patente(self, patente):
        """Estadía abierta de la patente (plaza, ingreso), o None."""
        return self._con.execute(
            "SELECT plaza, ingreso FROM estadias WHERE patente = ? AND egreso IS NULL",
            (patente,)).fetchone()

    def ocupacion(self):
        """Estadías abiertas, una por plaza ocupada."""
        return self._con.execute(
            "SELECT plaza, patente, ingreso FROM estadias WHERE egreso IS NULL ORDER BY plaza"
        ).fetchall()

    def cerrar(self):
        """Cierra la conexión con la base."""
        self._con.close()
