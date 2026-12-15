from django.core.management.base import BaseCommand, CommandError
from rest_framework.exceptions import APIException

from app_reportes.alertas import DIAS_MAXIMO, DIAS_POR_DEFECTO, enviar_alertas


class Command(BaseCommand):
    help = "Envía a Finanzas el resumen del dashboard desde una tarea programada."

    def add_arguments(self, parser):
        parser.add_argument("--dias", type=int, default=DIAS_POR_DEFECTO)

    def handle(self, *args, **options):
        dias = options["dias"]
        if not 0 <= dias <= DIAS_MAXIMO:
            raise CommandError(f"--dias debe estar entre 0 y {DIAS_MAXIMO}.")
        try:
            destinatarios = enviar_alertas(dias=dias)
        except APIException as error:
            raise CommandError(str(error.detail)) from error
        self.stdout.write(self.style.SUCCESS(f"Resumen enviado a {len(destinatarios)} destinatarios."))
