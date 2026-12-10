# -*- coding: utf-8 -*-
"""
seguridad.py
Capa de persistencia y seguridad del Sistema de Reserva de Canchas (RNF2).
Implementa:
  - Hashing de contraseñas con PBKDF2-HMAC-SHA256 + sal aleatoria (120,000 iteraciones).
  - Tokens de sesión firmados con HMAC-SHA256 y comparación en tiempo constante.
  - Consultas SQL parametrizadas (protección contra Inyección SQL).
  - Bitácora de auditoría inmutable de acciones sobre la base de datos.
"""

import os
import re
import hmac
import time
import json
import base64
import hashlib
import secrets
import sqlite3
from datetime import datetime, date

SECRET_KEY = secrets.token_bytes(32)
PBKDF2_ITERATIONS = 120_000


def hash_password(password: str, salt: bytes = None) -> str:
    """Genera un hash seguro PBKDF2-HMAC-SHA256 en formato pbkdf2_sha256$iter$salt$hash."""
    if salt is None:
        salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verificar_password(password: str, stored_hash: str) -> bool:
    """Verifica una contraseña contra su hash almacenado en tiempo constante."""
    try:
        alg, iters, salt_hex, hash_hex = stored_hash.split("$")
        if alg != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iters),
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


def crear_token_sesion(user_id: int, username: str, rol: str) -> str:
    """Genera un token firmado HMAC-SHA256 válido por 8 horas."""
    payload = {
        "uid": user_id,
        "usr": username,
        "rol": rol,
        "exp": int(time.time()) + 8 * 3600,
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    sig = hmac.new(SECRET_KEY, raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verificar_token_sesion(token: str):
    """Valida la firma HMAC y la expiración del token; retorna el payload o None."""
    if not token or "." not in token:
        return None
    try:
        raw, sig = token.split(".", 1)
        expected = hmac.new(SECRET_KEY, raw.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def validar_cliente_datos(nombre: str, ci: str, telefono: str, correo: str):
    """Valida reglas de formato para RF1 (Registro de Clientes)."""
    nombre = (nombre or "").strip()
    ci = (ci or "").strip()
    telefono = (telefono or "").strip()
    correo = (correo or "").strip()

    if len(nombre) < 3 or not re.match(r"^[A-Za-zÁÉÍÓÚáéíóúÑñ\s]+$", nombre):
        return (False, "El nombre debe tener al menos 3 letras y solo caracteres alfabéticos.")
    if not re.match(r"^\d{6,10}(-[A-Za-z0-9]{1,2})?$", ci):
        return (False, "El C.I. debe contener entre 6 y 10 dígitos (opcional complemento ej. 6123456-1A).")
    if not re.match(r"^\d{7,8}$", telefono):
        return (False, "El teléfono/celular debe contener 7 u 8 dígitos numéricos.")
    if correo and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", correo):
        return (False, "El formato del correo electrónico no es válido.")
    return (True, "OK")


class RepositorioSeguro:
    """Capa de acceso a datos con SQLite parametrizado, restricciones de integridad y auditoría."""

    def __init__(self, ruta_bd: str = "canchas.db"):
        self.ruta_bd = ruta_bd
        self._inicializar_bd()

    def _conectar(self):
        conn = sqlite3.connect(self.ruta_bd)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _inicializar_bd(self):
        with self._conectar() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS usuarios (
                    id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    nombre_completo TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    rol TEXT NOT NULL CHECK(rol IN ('ADMINISTRADOR', 'OPERADOR')),
                    creado_en TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS clientes (
                    id_cliente INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre TEXT NOT NULL,
                    ci TEXT UNIQUE NOT NULL,
                    telefono TEXT NOT NULL,
                    correo TEXT DEFAULT '',
                    creado_en TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS canchas (
                    id_cancha INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre TEXT UNIQUE NOT NULL,
                    tipo_deporte TEXT NOT NULL,
                    tarifa_hora REAL NOT NULL CHECK(tarifa_hora > 0),
                    activa INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS reservas (
                    id_reserva INTEGER PRIMARY KEY AUTOINCREMENT,
                    id_cliente INTEGER NOT NULL,
                    id_cancha INTEGER NOT NULL,
                    id_usuario INTEGER NOT NULL,
                    fecha TEXT NOT NULL,
                    hora_inicio INTEGER NOT NULL CHECK(hora_inicio >= 8 AND hora_inicio < 22),
                    hora_fin INTEGER NOT NULL CHECK(hora_fin > 8 AND hora_fin <= 22 AND hora_fin > hora_inicio),
                    monto_total REAL NOT NULL CHECK(monto_total >= 0),
                    estado TEXT NOT NULL DEFAULT 'ACTIVA' CHECK(estado IN ('ACTIVA', 'CANCELADA')),
                    motivo_cancelacion TEXT DEFAULT '',
                    creado_en TEXT NOT NULL,
                    FOREIGN KEY (id_cliente) REFERENCES clientes(id_cliente),
                    FOREIGN KEY (id_cancha) REFERENCES canchas(id_cancha),
                    FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario)
                );

                CREATE TABLE IF NOT EXISTS auditoria (
                    id_log INTEGER PRIMARY KEY AUTOINCREMENT,
                    fecha_hora TEXT NOT NULL,
                    usuario TEXT NOT NULL,
                    accion TEXT NOT NULL,
                    detalle TEXT NOT NULL
                );
                """
            )
            # Semilla inicial de usuarios (contraseñas SIEMPRE con hash PBKDF2 + salt)
            cur = conn.execute("SELECT COUNT(*) AS c FROM usuarios")
            if cur.fetchone()["c"] == 0:
                ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                conn.execute(
                    "INSERT INTO usuarios (username, nombre_completo, password_hash, rol, creado_en) VALUES (?, ?, ?, ?, ?)",
                    ("admin", "Administrador General", hash_password("Admin123!"), "ADMINISTRADOR", ahora),
                )
                conn.execute(
                    "INSERT INTO usuarios (username, nombre_completo, password_hash, rol, creado_en) VALUES (?, ?, ?, ?, ?)",
                    ("operador", "Operador de Turno", hash_password("Oper123!"), "OPERADOR", ahora),
                )

            # Semilla inicial de canchas
            cur = conn.execute("SELECT COUNT(*) AS c FROM canchas")
            if cur.fetchone()["c"] == 0:
                canchas_seed = [
                    ("Cancha Norte — Fútbol 7 (Césped Sintético)", "Fútbol 7", 150.0, 1),
                    ("Cancha Sur — Futsal Techada", "Futsal", 100.0, 1),
                    ("Cancha Este — Básquetbol", "Básquetbol", 80.0, 1),
                    ("Cancha Oeste — Voleibol", "Voleibol", 70.0, 1),
                    ("Cancha Mantenimiento (Inactiva)", "Fútbol 7", 120.0, 0),
                ]
                conn.executemany(
                    "INSERT INTO canchas (nombre, tipo_deporte, tarifa_hora, activa) VALUES (?, ?, ?, ?)",
                    canchas_seed,
                )

            # Semilla inicial de clientes y una reserva de muestra para hoy
            cur = conn.execute("SELECT COUNT(*) AS c FROM clientes")
            if cur.fetchone()["c"] == 0:
                ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                conn.execute(
                    "INSERT INTO clientes (nombre, ci, telefono, correo, creado_en) VALUES (?, ?, ?, ?, ?)",
                    ("Carlos Mendoza Quispe", "6123456", "71234567", "cmendoza@umsa.bo", ahora),
                )
                conn.execute(
                    "INSERT INTO clientes (nombre, ci, telefono, correo, creado_en) VALUES (?, ?, ?, ?, ?)",
                    ("Lucía Paredes Flores", "7456890", "76543210", "lparedes@correo.bo", ahora),
                )
                hoy = date.today().isoformat()
                conn.execute(
                    """INSERT INTO reservas
                       (id_cliente, id_cancha, id_usuario, fecha, hora_inicio, hora_fin, monto_total, estado, creado_en)
                       VALUES (?, ?, ?, ?, ?, ?, ?, 'ACTIVA', ?)""",
                    (1, 1, 1, hoy, 18, 20, 300.0, ahora),
                )
                conn.execute(
                    "INSERT INTO auditoria (fecha_hora, usuario, accion, detalle) VALUES (?, ?, ?, ?)",
                    (ahora, "sistema", "INIT_BD", "Base de datos SQLite inicializada con cifrado PBKDF2-SHA256."),
                )

    def registrar_auditoria(self, usuario: str, accion: str, detalle: str):
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._conectar() as conn:
            conn.execute(
                "INSERT INTO auditoria (fecha_hora, usuario, accion, detalle) VALUES (?, ?, ?, ?)",
                (ahora, usuario, accion, detalle),
            )

    def autenticar(self, username: str, password: str):
        with self._conectar() as conn:
            row = conn.execute(
                "SELECT id_usuario, username, nombre_completo, password_hash, rol FROM usuarios WHERE username = ?",
                ((username or "").strip(),),
            ).fetchone()
            if row and verificar_password(password or "", row["password_hash"]):
                self.registrar_auditoria(row["username"], "LOGIN_OK", "Inicio de sesión verificado con PBKDF2-SHA256.")
                return dict(row)
        self.registrar_auditoria(username or "anonimo", "LOGIN_FAIL", "Intento de acceso con credenciales inválidas.")
        return None

    def listar_canchas(self):
        with self._conectar() as conn:
            rows = conn.execute("SELECT * FROM canchas ORDER BY id_cancha").fetchall()
            return [dict(r) for r in rows]

    def obtener_cancha(self, id_cancha: int):
        with self._conectar() as conn:
            row = conn.execute("SELECT * FROM canchas WHERE id_cancha = ?", (id_cancha,)).fetchone()
            return dict(row) if row else None

    def listar_clientes(self):
        with self._conectar() as conn:
            rows = conn.execute("SELECT * FROM clientes ORDER BY id_cliente DESC").fetchall()
            return [dict(r) for r in rows]

    def obtener_cliente(self, id_cliente: int):
        with self._conectar() as conn:
            row = conn.execute("SELECT * FROM clientes WHERE id_cliente = ?", (id_cliente,)).fetchone()
            return dict(row) if row else None

    def crear_cliente(self, nombre: str, ci: str, telefono: str, correo: str, actor: str):
        ok, msg = validar_cliente_datos(nombre, ci, telefono, correo)
        if not ok:
            return (False, None, msg)
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            with self._conectar() as conn:
                cur = conn.execute(
                    "INSERT INTO clientes (nombre, ci, telefono, correo, creado_en) VALUES (?, ?, ?, ?, ?)",
                    (nombre.strip(), ci.strip(), telefono.strip(), correo.strip(), ahora),
                )
                nuevo_id = cur.lastrowid
            self.registrar_auditoria(actor, "CREAR_CLIENTE", f"Cliente ID={nuevo_id} registrado (CI={ci.strip()}).")
            return (True, nuevo_id, "Cliente registrado correctamente.")
        except sqlite3.IntegrityError:
            return (False, None, f"Error: ya existe un cliente registrado con el C.I. {ci.strip()}.")

    def listar_reservas(self, cancha_id=None, fecha=None, estado=None):
        sql = """
            SELECT r.id_reserva, r.id_cliente, c.nombre AS cliente_nombre, c.ci AS cliente_ci,
                   r.id_cancha AS cancha_id, ca.nombre AS cancha_nombre, ca.tipo_deporte,
                   r.fecha, r.hora_inicio, r.hora_fin, r.monto_total, r.estado,
                   r.motivo_cancelacion, r.creado_en
            FROM reservas r
            JOIN clientes c ON c.id_cliente = r.id_cliente
            JOIN canchas ca ON ca.id_cancha = r.id_cancha
            WHERE 1=1
        """
        params = []
        if cancha_id is not None:
            sql += " AND r.id_cancha = ?"
            params.append(int(cancha_id))
        if fecha:
            sql += " AND r.fecha = ?"
            params.append(fecha)
        if estado:
            sql += " AND r.estado = ?"
            params.append(estado)
        sql += " ORDER BY r.fecha DESC, r.hora_inicio ASC"
        with self._conectar() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def guardar_reserva(self, id_cliente: int, id_cancha: int, id_usuario: int,
                        fecha: str, hora_inicio: int, hora_fin: int, monto_total: float, actor: str):
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._conectar() as conn:
            # Transacción atómica (protección adicional de concurrencia para RNF1)
            conn.execute("BEGIN IMMEDIATE")
            conflicto = conn.execute(
                """SELECT id_reserva FROM reservas
                   WHERE id_cancha = ? AND fecha = ? AND estado = 'ACTIVA'
                     AND ? < hora_fin AND ? > hora_inicio""",
                (id_cancha, fecha, hora_inicio, hora_fin),
            ).fetchone()
            if conflicto:
                conn.rollback()
                return (False, None, "Conflicto de concurrencia: el horario acaba de ser reservado.")
            cur = conn.execute(
                """INSERT INTO reservas
                   (id_cliente, id_cancha, id_usuario, fecha, hora_inicio, hora_fin, monto_total, estado, creado_en)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'ACTIVA', ?)""",
                (id_cliente, id_cancha, id_usuario, fecha, hora_inicio, hora_fin, monto_total, ahora),
            )
            nuevo_id = cur.lastrowid
            conn.commit()
        self.registrar_auditoria(
            actor,
            "CREAR_RESERVA",
            f"Reserva ID={nuevo_id} | Cancha={id_cancha} | Fecha={fecha} | {hora_inicio}:00-{hora_fin}:00 | Bs. {monto_total:.2f}",
        )
        return (True, nuevo_id, "Reserva almacenada con éxito.")

    def cancelar_reserva(self, id_reserva: int, motivo: str, actor: str):
        motivo = (motivo or "Cancelación solicitada por el cliente").strip()
        with self._conectar() as conn:
            row = conn.execute("SELECT id_reserva, estado FROM reservas WHERE id_reserva = ?", (id_reserva,)).fetchone()
            if not row:
                return (False, "La reserva especificada no existe.")
            if row["estado"] == "CANCELADA":
                return (False, "La reserva ya se encontraba cancelada.")
            conn.execute(
                "UPDATE reservas SET estado = 'CANCELADA', motivo_cancelacion = ? WHERE id_reserva = ?",
                (motivo, id_reserva),
            )
        self.registrar_auditoria(actor, "CANCELAR_RESERVA", f"Reserva ID={id_reserva} cancelada. Motivo: {motivo}")
        return (True, f"Reserva #{id_reserva} cancelada. El horario quedó disponible nuevamente.")

    def obtener_auditoria(self, limite: int = 25):
        with self._conectar() as conn:
            logs = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM auditoria ORDER BY id_log DESC LIMIT ?", (limite,)
                ).fetchall()
            ]
            usuarios_seg = [
                {
                    "username": r["username"],
                    "rol": r["rol"],
                    "hash_preview": r["password_hash"][:42] + "...",
                }
                for r in conn.execute("SELECT username, rol, password_hash FROM usuarios").fetchall()
            ]
            return {"logs": logs, "usuarios": usuarios_seg, "ruta_bd": os.path.abspath(self.ruta_bd)}
