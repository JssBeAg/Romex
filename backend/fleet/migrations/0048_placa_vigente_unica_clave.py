from django.db import migrations, models


class Migration(migrations.Migration):
    """
    The plate in force is unique across units, whatever the state. Step 1 of 3: the column the
    unique index will use (the identifier of the plate without spaces or hyphens, in uppercase).
    """

    dependencies = [("fleet", "0047_operador_exclusivo")]

    operations = [
        migrations.AddField(
            model_name="unitlicenseplate",
            name="plate_key",
            field=models.CharField(db_column="clave_placa", default="", editable=False, max_length=15),
            preserve_default=False,
        ),
    ]
