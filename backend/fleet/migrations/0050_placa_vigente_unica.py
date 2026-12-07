from django.db import migrations, models


class Migration(migrations.Migration):
    """The plate in force is unique, step 3 of 3: the unique index (only for assignments with no end date)."""

    dependencies = [("fleet", "0049_placa_vigente_unica_datos")]

    operations = [
        migrations.AddConstraint(
            model_name="unitlicenseplate",
            constraint=models.UniqueConstraint(
                condition=models.Q(("end_date__isnull", True)),
                fields=("plate_key",),
                name="placa_vigente_unica_por_identificador",
            ),
        ),
    ]
