# -*- coding: utf-8 -*-
"""
test_caja_blanca.py
Pruebas automatizadas de Caja Blanca (Caminos Básicos de McCabe) y Caja Negra
para el Proyecto 4: Sistema de Reserva de Canchas (INF-382).
Ejecutar con:  python -m unittest test_caja_blanca.py -v
"""

import os
import tempfile
import unittest
from datetime import date, timedelta

from logica_reservas import verificar_disponibilidad, registrar_reserva
from seguridad import RepositorioSeguro, hash_password, verificar_password


class TestCajaBlancaModulo1VerificarDisponibilidad(unittest.TestCase):
    """6 Caminos Independientes de verificar_disponibilidad -> V(G) = 6."""

    def test_M1_CP1_horario_fuera_de_rango(self):
        # Camino 1: 1-2-3-14
        ok, msg = verificar_disponibilidad([], 1, "2026-12-15", 6, 8)
        self.assertFalse(ok)
        self.assertIn("fuera de atención", msg)

    def test_M1_CP2_lista_reservas_vacia(self):
        # Camino 2: 1-2-4-5-11-12-14
        ok, msg = verificar_disponibilidad([], 1, "2026-12-15", 10, 12)
        self.assertTrue(ok)
        self.assertIn("disponible", msg)

    def test_M1_CP3_reserva_en_otra_cancha_o_cancelada(self):
        # Camino 3: 1-2-4-5-6-7-10-5-11-12-14
        reservas = [{"cancha_id": 2, "fecha": "2026-12-15", "hora_inicio": 10, "hora_fin": 12, "estado": "ACTIVA"}]
        ok, _ = verificar_disponibilidad(reservas, 1, "2026-12-15", 10, 12)
        self.assertTrue(ok)

    def test_M1_CP4_misma_cancha_sin_solapamiento(self):
        # Camino 4: 1-2-4-5-6-7-8-10-5-11-12-14
        reservas = [{"cancha_id": 1, "fecha": "2026-12-15", "hora_inicio": 8, "hora_fin": 10, "estado": "ACTIVA"}]
        ok, _ = verificar_disponibilidad(reservas, 1, "2026-12-15", 10, 12)
        self.assertTrue(ok)

    def test_M1_CP5_conflicto_solapamiento_duplicado(self):
        # Camino 5: 1-2-4-5-6-7-8-9-10-5-11-13-14
        reservas = [{"cancha_id": 1, "fecha": "2026-12-15", "hora_inicio": 10, "hora_fin": 12, "estado": "ACTIVA"}]
        ok, msg = verificar_disponibilidad(reservas, 1, "2026-12-15", 11, 13)
        self.assertFalse(ok)
        self.assertIn("Conflicto", msg)

    def test_M1_CP6_multiples_reservas_segunda_en_conflicto(self):
        # Camino 6: 1-2-4-5-6-7-8-10-5-6-7-8-9-10-5-11-13-14
        reservas = [
            {"cancha_id": 1, "fecha": "2026-12-15", "hora_inicio": 8, "hora_fin": 10, "estado": "ACTIVA"},
            {"cancha_id": 1, "fecha": "2026-12-15", "hora_inicio": 10, "hora_fin": 12, "estado": "ACTIVA"},
        ]
        ok, _ = verificar_disponibilidad(reservas, 1, "2026-12-15", 10, 11)
        self.assertFalse(ok)


class TestCajaBlancaModulo2RegistrarReserva(unittest.TestCase):
    """6 Caminos Independientes de registrar_reserva -> V(G) = 6."""

    def test_M2_CP1_cliente_inexistente(self):
        # Camino 1: 1-2-3-14
        ok, monto, _ = registrar_reserva(False, True, True, True, 2, 120.0)
        self.assertFalse(ok)
        self.assertEqual(monto, 0.0)

    def test_M2_CP2_cancha_inactiva(self):
        # Camino 2: 1-2-4-5-14
        ok, monto, _ = registrar_reserva(True, False, True, True, 2, 120.0)
        self.assertFalse(ok)
        self.assertEqual(monto, 0.0)

    def test_M2_CP3_fecha_o_duracion_invalida(self):
        # Camino 3: 1-2-4-6-7-14
        ok, monto, _ = registrar_reserva(True, True, True, True, 5, 120.0)
        self.assertFalse(ok)
        self.assertEqual(monto, 0.0)

    def test_M2_CP4_cancha_no_disponible_RNF1(self):
        # Camino 4: 1-2-4-6-8-9-14
        ok, monto, _ = registrar_reserva(True, True, True, False, 2, 120.0)
        self.assertFalse(ok)
        self.assertEqual(monto, 0.0)

    def test_M2_CP5_reserva_exitosa_sin_descuento(self):
        # Camino 5: 1-2-4-6-8-10-11-13-14
        ok, monto, _ = registrar_reserva(True, True, True, True, 2, 120.0)
        self.assertTrue(ok)
        self.assertEqual(monto, 240.0)

    def test_M2_CP6_reserva_exitosa_con_descuento_10_porciento(self):
        # Camino 6: 1-2-4-6-8-10-11-12-13-14
        ok, monto, _ = registrar_reserva(True, True, True, True, 3, 120.0)
        self.assertTrue(ok)
        self.assertEqual(monto, 324.0)


class TestCajaNegraIntegracionSistema(unittest.TestCase):
    """Validación funcional y no funcional (TC-001 a TC-007) sobre RepositorioSeguro."""

    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.repo = RepositorioSeguro(self.tmp.name)

    def tearDown(self):
        if os.path.exists(self.tmp.name):
            os.remove(self.tmp.name)

    def test_TC001_registrar_cliente_valido(self):
        ok, cid, _ = self.repo.crear_cliente("Pedro Morales", "8123456", "71234567", "pmorales@umsa.bo", "admin")
        self.assertTrue(ok)
        self.assertIsNotNone(cid)

    def test_TC002_rechazar_cliente_ci_invalido(self):
        ok, cid, msg = self.repo.crear_cliente("Juan123", "12*/#", "abc", "mal_correo", "admin")
        self.assertFalse(ok)
        self.assertIsNone(cid)

    def test_TC005_evitar_reserva_duplicada_RNF1(self):
        manana = (date.today() + timedelta(days=1)).isoformat()
        ok1, _, _ = self.repo.guardar_reserva(1, 1, 1, manana, 14, 16, 300.0, "admin")
        ok2, _, _ = self.repo.guardar_reserva(2, 1, 1, manana, 15, 17, 300.0, "admin")
        self.assertTrue(ok1)
        self.assertFalse(ok2)

    def test_TC006_cancelar_reserva_libera_horario(self):
        manana = (date.today() + timedelta(days=1)).isoformat()
        ok1, rid, _ = self.repo.guardar_reserva(1, 2, 1, manana, 16, 18, 200.0, "admin")
        self.assertTrue(ok1)
        ok_c, _ = self.repo.cancelar_reserva(rid, "Cambio de fecha", "admin")
        self.assertTrue(ok_c)
        ok2, _, _ = self.repo.guardar_reserva(2, 2, 1, manana, 16, 18, 200.0, "admin")
        self.assertTrue(ok2)

    def test_TC007_seguridad_hash_y_anti_sqli_RNF2(self):
        # Intento de inyección SQL en login
        user = self.repo.autenticar("admin' OR '1'='1", "cualquiera")
        self.assertIsNone(user)
        # Verificación real PBKDF2-SHA256
        h = hash_password("ClaveSecreta99!")
        self.assertNotIn("ClaveSecreta99!", h)
        self.assertTrue(verificar_password("ClaveSecreta99!", h))
        self.assertFalse(verificar_password("OtraClave", h))


if __name__ == "__main__":
    unittest.main(verbosity=2)
