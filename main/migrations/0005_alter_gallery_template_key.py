from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("main", "0004_alter_gallery_template_key"),
    ]

    operations = [
        migrations.AlterField(
            model_name="gallery",
            name="template_key",
            field=models.CharField(
                choices=[
                    ("valentine", "14 февраля"),
                    ("womens_day", "8 марта"),
                    ("birthday", "День рождения"),
                    ("anniversary", "Годовщина"),
                    ("new_year", "Новый год"),
                    ("year_farewell", "Прощание с годом"),
                    ("classic", "Классическая"),
                ],
                default="classic",
                max_length=32,
                verbose_name="Повод",
            ),
        ),
    ]
