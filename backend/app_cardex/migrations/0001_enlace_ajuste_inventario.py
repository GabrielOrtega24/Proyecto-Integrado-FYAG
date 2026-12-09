from django.db import migrations


def agregar_enlace_ajuste(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return

    schema_editor.execute(
        """
        ALTER TABLE detalles_inventario
        ADD COLUMN IF NOT EXISTS id_movimiento_ajuste BIGINT
            REFERENCES movimientos_cardex(id_movimiento) ON DELETE RESTRICT ON UPDATE CASCADE
        """
    )
    schema_editor.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS detalles_inventario_id_movimiento_ajuste_key
        ON detalles_inventario (id_movimiento_ajuste)
        """
    )


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [migrations.RunPython(agregar_enlace_ajuste, migrations.RunPython.noop)]
