# -*- coding: utf-8 -*-
"""
logica_reservas.py
Lógica de negocio del Sistema de Reserva de Canchas (Proyecto 4 - INF-382).
Contiene los dos módulos centrales analizados mediante Complejidad Ciclomática de McCabe:
  - Módulo 1: verificar_disponibilidad  -> V(G) = 6 (N=14, E=18, D=5)
  - Módulo 2: registrar_reserva         -> V(G) = 6 (N=14, E=18, D=5)
"""

HORA_APERTURA = 8
HORA_CIERRE = 22


def verificar_disponibilidad(reservas_existentes, cancha_id, fecha, hora_inicio, hora_fin):
    """
    MÓDULO 1 PARA MCCABE: Verificación de disponibilidad (RF3 y RNF1).
    Comprueba que el horario esté dentro del rango de atención (08:00-22:00)
    y verifica que no exista solapamiento con ninguna reserva ACTIVA
    para la misma cancha y fecha.

    Complejidad Ciclomática:
      - Decisiones (D) = 5  -> V(G) = D + 1 = 6
      - Nodos (N) = 14, Aristas (E) = 18 -> V(G) = E - N + 2 = 6
    """
    # [N2 | D1] Validar rango horario de atención y coherencia inicio < fin
    if hora_inicio < HORA_APERTURA or hora_fin > HORA_CIERRE or hora_inicio >= hora_fin:
        # [N3] Retorno por horario inválido
        return (False, "Horario fuera de atención (08:00 a 22:00) o rango inválido.")

    # [N4] Inicializar estado de búsqueda
    disponible = True
    i = 0

    # [N5 | D2] Recorrer reservas registradas mientras siga disponible
    while i < len(reservas_existentes) and disponible:
        # [N6] Obtener la reserva actual
        r = reservas_existentes[i]
        # [N7 | D3] Comprobar si coincide cancha, fecha y estado ACTIVA
        if r["cancha_id"] == cancha_id and r["fecha"] == fecha and r["estado"] == "ACTIVA":
            # [N8 | D4] Detectar solapamiento horario (RNF1: evitar duplicados)
            if hora_inicio < r["hora_fin"] and hora_fin > r["hora_inicio"]:
                # [N9] Marcar conflicto detectado
                disponible = False
        # [N10] Avanzar al siguiente registro
        i += 1

    # [N11 | D5] Evaluar bandera final
    if disponible:
        # [N12] Horario libre
        return (True, "Cancha disponible en el horario solicitado.")
    else:
        # [N13] Horario ocupado
        return (False, "Conflicto: ya existe una reserva activa en ese horario.")


def registrar_reserva(cliente_existe, cancha_activa, fecha_valida, disponible, duracion_horas, tarifa_hora):
    """
    MÓDULO 2 PARA MCCABE: Registro de reserva (RF2 y RNF1).
    Valida precondiciones del cliente, estado de la cancha, vigencia de fecha,
    duración permitida (1 a 4 horas), disponibilidad (sin duplicados) y calcula
    el importe total aplicando 10% de descuento en reservas de 3 o más horas.

    Complejidad Ciclomática:
      - Decisiones (D) = 5  -> V(G) = D + 1 = 6
      - Nodos (N) = 14, Aristas (E) = 18 -> V(G) = E - N + 2 = 6
    """
    # [N2 | D1] Verificar que el cliente exista en el sistema
    if not cliente_existe:
        # [N3] Error de cliente inexistente
        return (False, 0.0, "Error: el cliente no está registrado en el sistema.")

    # [N4 | D2] Verificar que la cancha esté habilitada/activa
    if not cancha_activa:
        # [N5] Error de cancha inactiva
        return (False, 0.0, "Error: la cancha seleccionada no se encuentra activa.")

    # [N6 | D3] Validar fecha vigente y duración permitida (1 a 4 horas)
    if not fecha_valida or duracion_horas < 1 or duracion_horas > 4:
        # [N7] Error de fecha o duración
        return (False, 0.0, "Error: fecha pasada o duración fuera de rango (1 a 4 horas).")

    # [N8 | D4] Validar disponibilidad previa (RNF1)
    if not disponible:
        # [N9] Error por reserva duplicada o solapada
        return (False, 0.0, "Error: la cancha ya cuenta con una reserva en ese horario.")

    # [N10] Calcular monto base
    monto_total = round(float(duracion_horas) * float(tarifa_hora), 2)

    # [N11 | D5] Descuento del 10% para bloques de 3 o 4 horas
    if duracion_horas >= 3:
        # [N12] Aplicar descuento promocional
        monto_total = round(monto_total * 0.90, 2)

    # [N13] Confirmar operación exitosa
    return (True, monto_total, f"Reserva confirmada exitosamente. Total a pagar: Bs. {monto_total:.2f}")
