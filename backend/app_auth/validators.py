"""Validadores de entrada y seguridad — Algoritmo Módulo 11 para RUT chileno."""

import re
from rest_framework import serializers


def validar_rut_chileno(rut_raw: str) -> str:
    """
    Valida y normaliza un RUT chileno al formato 'XXXXXXXX-D' (sin puntos, con guion)
    usando el algoritmo matemático Módulo 11. Coincide exactamente con
    fn_validar_rut_chileno() en PostgreSQL 16.
    """
    if not rut_raw:
        raise serializers.ValidationError("El RUT es obligatorio.")

    rut_limpio = re.sub(r"[^0-9Kk]", "", str(rut_raw)).upper()
    if len(rut_limpio) < 8 or len(rut_limpio) > 9:
        raise serializers.ValidationError("Formato de RUT chileno inválido.")

    cuerpo, dv_ingresado = rut_limpio[:-1], rut_limpio[-1]
    if not cuerpo.isdigit():
        raise serializers.ValidationError("Formato de RUT chileno inválido.")
    suma = 0
    multiplo = 2
    for digito in reversed(cuerpo):
        suma += int(digito) * multiplo
        multiplo = 2 if multiplo == 7 else multiplo + 1

    resto = 11 - (suma % 11)
    if resto == 11:
        dv_calculado = "0"
    elif resto == 10:
        dv_calculado = "K"
    else:
        dv_calculado = str(resto)

    if dv_ingresado != dv_calculado:
        raise serializers.ValidationError(
            "El dígito verificador del RUT es incorrecto (Módulo 11)."
        )

    return f"{cuerpo}-{dv_calculado}"
