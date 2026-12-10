# -*- coding: utf-8 -*-
"""
app.py
Servidor Web del Sistema de Reserva de Canchas (Proyecto 4 - INF-382).
Ejecuta una aplicación web completa en http://127.0.0.1:8000 sin dependencias externas.
"""

import os
import json
import threading
import webbrowser
from datetime import date, datetime
from urllib.parse import urlparse, parse_qs
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.cookies import SimpleCookie

from logica_reservas import verificar_disponibilidad, registrar_reserva, HORA_APERTURA, HORA_CIERRE
from seguridad import RepositorioSeguro, crear_token_sesion, verificar_token_sesion

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "canchas.db")
REPO = RepositorioSeguro(DB_PATH)
PORT = 8000


class CanchasHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {self.address_string()} - {format % args}")

    def _send_json(self, data, status=200, extra_headers=None):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, filepath, content_type):
        if not os.path.exists(filepath):
            self.send_error(404, "Archivo no encontrado")
            return
        with open(filepath, "rb") as f:
            content = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(content)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        try:
            return json.loads(raw)
        except Exception:
            return {}

    def _get_session(self):
        cookie_hdr = self.headers.get("Cookie", "")
        cookie = SimpleCookie()
        cookie.load(cookie_hdr)
        if "rdc_session" in cookie:
            return verificar_token_sesion(cookie["rdc_session"].value)
        return None

    def _require_auth(self):
        ses = self._get_session()
        if not ses:
            self._send_json({"ok": False, "mensaje": "Acceso no autorizado. Inicie sesión primero (RNF2)."}, status=401)
            return None
        return ses

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            return self._send_file(os.path.join(BASE_DIR, "templates", "index.html"), "text/html; charset=utf-8")
        if path == "/static/styles.css":
            return self._send_file(os.path.join(BASE_DIR, "static", "styles.css"), "text/css; charset=utf-8")
        if path == "/static/app.js":
            return self._send_file(os.path.join(BASE_DIR, "static", "app.js"), "application/javascript; charset=utf-8")

        if path == "/api/sesion":
            ses = self._get_session()
            return self._send_json({"autenticado": bool(ses), "usuario": ses})

        if path == "/api/canchas":
            return self._send_json({"ok": True, "canchas": REPO.listar_canchas()})

        if path == "/api/disponibilidad":
            try:
                cancha_id = int(qs.get("cancha_id", ["1"])[0])
            except ValueError:
                return self._send_json({"ok": False, "mensaje": "ID de cancha inválido."}, status=400)
            fecha = qs.get("fecha", [date.today().isoformat()])[0]
            cancha = REPO.obtener_cancha(cancha_id)
            if not cancha:
                return self._send_json({"ok": False, "mensaje": "Cancha no encontrada."}, status=404)
            reservas = REPO.listar_reservas(cancha_id=cancha_id, fecha=fecha)
            franjas = []
            for h in range(HORA_APERTURA, HORA_CIERRE):
                disp, msg = verificar_disponibilidad(reservas, cancha_id, fecha, h, h + 1)
                ocupante = None
                if not disp:
                    for r in reservas:
                        if r["estado"] == "ACTIVA" and h < r["hora_fin"] and (h + 1) > r["hora_inicio"]:
                            ocupante = f"{r['cliente_nombre']} (#{r['id_reserva']})"
                            break
                franjas.append({
                    "hora_inicio": h,
                    "hora_fin": h + 1,
                    "etiqueta": f"{h:02d}:00 - {h+1:02d}:00",
                    "disponible": disp and bool(cancha["activa"]),
                    "ocupante": ocupante if cancha["activa"] else "Cancha en mantenimiento",
                })
            return self._send_json({"ok": True, "cancha": cancha, "fecha": fecha, "franjas": franjas})

        # Endpoints protegidos por sesión (RNF2)
        if path == "/api/clientes":
            if not self._require_auth():
                return
            return self._send_json({"ok": True, "clientes": REPO.listar_clientes()})

        if path == "/api/reservas":
            if not self._require_auth():
                return
            estado = qs.get("estado", [None])[0]
            return self._send_json({"ok": True, "reservas": REPO.listar_reservas(estado=estado)})

        if path == "/api/auditoria":
            if not self._require_auth():
                return
            return self._send_json({"ok": True, "auditoria": REPO.obtener_auditoria()})

        self._send_json({"ok": False, "mensaje": "Ruta no encontrada."}, status=404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        data = self._read_json()

        if path == "/api/login":
            user = REPO.autenticar(data.get("username", ""), data.get("password", ""))
            if not user:
                return self._send_json({"ok": False, "mensaje": "Usuario o contraseña incorrectos."}, status=401)
            token = crear_token_sesion(user["id_usuario"], user["username"], user["rol"])
            cookie_val = f"rdc_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800"
            return self._send_json(
                {"ok": True, "usuario": {"usr": user["username"], "rol": user["rol"], "nombre": user["nombre_completo"]}},
                extra_headers={"Set-Cookie": cookie_val},
            )

        if path == "/api/logout":
            ses = self._get_session()
            if ses:
                REPO.registrar_auditoria(ses["usr"], "LOGOUT", "Cierre de sesión seguro.")
            return self._send_json(
                {"ok": True, "mensaje": "Sesión cerrada."},
                extra_headers={"Set-Cookie": "rdc_session=; Path=/; HttpOnly; Max-Age=0"},
            )

        ses = self._require_auth()
        if not ses:
            return

        if path == "/api/clientes":
            ok, nuevo_id, msg = REPO.crear_cliente(
                data.get("nombre", ""),
                data.get("ci", ""),
                data.get("telefono", ""),
                data.get("correo", ""),
                actor=ses["usr"],
            )
            return self._send_json({"ok": ok, "id_cliente": nuevo_id, "mensaje": msg}, status=(201 if ok else 400))

        if path == "/api/reservas":
            try:
                id_cliente = int(data.get("id_cliente", 0))
                id_cancha = int(data.get("id_cancha", 0))
                hora_inicio = int(data.get("hora_inicio", 0))
                hora_fin = int(data.get("hora_fin", 0))
            except (ValueError, TypeError):
                return self._send_json({"ok": False, "mensaje": "Datos numéricos inválidos."}, status=400)

            fecha = (data.get("fecha") or "").strip()
            try:
                fecha_obj = datetime.strptime(fecha, "%Y-%m-%d").date()
                fecha_valida = fecha_obj >= date.today()
            except ValueError:
                fecha_valida = False

            cliente = REPO.obtener_cliente(id_cliente)
            cancha = REPO.obtener_cancha(id_cancha)
            cancha_activa = bool(cancha and cancha["activa"])
            tarifa = cancha["tarifa_hora"] if cancha else 0.0
            duracion = hora_fin - hora_inicio

            # 1) Ejecutar Módulo 1 de McCabe: verificar_disponibilidad
            reservas_dia = REPO.listar_reservas(cancha_id=id_cancha, fecha=fecha)
            disp_ok, disp_msg = verificar_disponibilidad(reservas_dia, id_cancha, fecha, hora_inicio, hora_fin)

            # Si el error fue rango horario fuera de 08:00-22:00, informarlo claro
            if not disp_ok and "fuera de atención" in disp_msg:
                return self._send_json({"ok": False, "mensaje": disp_msg}, status=400)

            # 2) Ejecutar Módulo 2 de McCabe: registrar_reserva
            reg_ok, monto, reg_msg = registrar_reserva(
                cliente_existe=bool(cliente),
                cancha_activa=cancha_activa,
                fecha_valida=fecha_valida,
                disponible=disp_ok,
                duracion_horas=duracion,
                tarifa_hora=tarifa,
            )
            if not reg_ok:
                return self._send_json({"ok": False, "mensaje": reg_msg}, status=400)

            # 3) Persistencia atómica en SQLite (RNF1 + RNF2)
            saved, id_res, save_msg = REPO.guardar_reserva(
                id_cliente=id_cliente,
                id_cancha=id_cancha,
                id_usuario=ses["uid"],
                fecha=fecha,
                hora_inicio=hora_inicio,
                hora_fin=hora_fin,
                monto_total=monto,
                actor=ses["usr"],
            )
            if not saved:
                return self._send_json({"ok": False, "mensaje": save_msg}, status=409)
            return self._send_json({"ok": True, "id_reserva": id_res, "monto_total": monto, "mensaje": reg_msg}, status=201)

        if path == "/api/reservas/cancelar":
            try:
                id_reserva = int(data.get("id_reserva", 0))
            except (ValueError, TypeError):
                return self._send_json({"ok": False, "mensaje": "ID de reserva inválido."}, status=400)
            ok, msg = REPO.cancelar_reserva(id_reserva, data.get("motivo", ""), actor=ses["usr"])
            return self._send_json({"ok": ok, "mensaje": msg}, status=(200 if ok else 400))

        self._send_json({"ok": False, "mensaje": "Endpoint no encontrado."}, status=404)


def main():
    import os
    port = int(os.environ.get("PORT", PORT))
    en_nube = "PORT" in os.environ
    host = "0.0.0.0" if en_nube else "127.0.0.1"

    server = ThreadingHTTPServer((host, port), CanchasHandler)
    url = f"http://{host}:{port}"
    print("=" * 62)
    print("  SISTEMA DE RESERVA DE CANCHAS")
    print(f"  Servidor activo en: {url}")
    print("  Credenciales demo : admin / Admin123!  |  operador / Oper123!")
    print("=" * 62)
    if not en_nube:
        threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido correctamente.")
        server.server_close()
if __name__ == "__main__":
    main()
