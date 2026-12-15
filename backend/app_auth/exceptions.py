"""Manejador global seguro de excepciones sin exposición de stack traces (OWASP A05)."""

import logging
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger_seguridad = logging.getLogger("fyag.seguridad")


def manejador_seguro_excepciones_fyag(exc, context):
    """
    Intercepta excepciones no controladas para evitar fugas de arquitectura o
    trazas internas hacia el cliente, registrando el detalle internamente.
    """
    response = exception_handler(exc, context)
    if response is None:
        vista = context.get("view")
        logger_seguridad.critical(
            "Error interno no controlado en vista %s: %s",
            vista.__class__.__name__ if vista else "desconocida",
            exc,
            exc_info=True,
        )
        return Response(
            {
                "error": "Error interno procesando la solicitud. Contacte a soporte.",
                "codigo_soporte": "ERR-FYAG-500",
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    return response
