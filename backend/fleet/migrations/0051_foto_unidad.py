from django.db import migrations, models


class Migration(migrations.Migration):
    """Units can have an optional photo, like workers and spare parts."""

    dependencies = [("fleet", "0050_placa_vigente_unica")]

    operations = [
        migrations.AddField(
            model_name="unit",
            name="photo",
            field=models.ImageField(
                blank=True,
                db_column="foto",
                help_text="Opcional. Se guarda reducida y sin metadatos.",
                max_length=255,
                upload_to="unidades/",
                verbose_name="fotografía",
            ),
        ),
    ]
