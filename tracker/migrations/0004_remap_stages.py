from django.db import migrations

MAP = {'building': 'idea', 'ready': 'ordered', 'presented': 'completed'}


def forward(apps, schema_editor):
    P = apps.get_model('tracker', 'Participation')
    for old, new in MAP.items():
        P.objects.filter(stage=old).update(stage=new)


class Migration(migrations.Migration):
    dependencies = [('tracker', '0003_school_staff_alter_participation_stage')]
    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
