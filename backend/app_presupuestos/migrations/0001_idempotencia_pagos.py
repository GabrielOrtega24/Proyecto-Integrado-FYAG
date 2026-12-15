from django.db import migrations


def agregar_clave_idempotencia(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return

    schema_editor.execute("ALTER TABLE pagos ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(64)")
    schema_editor.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS pagos_idempotency_key_key ON pagos (idempotency_key)"
    )


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.RunPython(agregar_clave_idempotencia, migrations.RunPython.noop),
    ]
