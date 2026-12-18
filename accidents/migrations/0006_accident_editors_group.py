from django.db import migrations


def create_editors_group(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")
    content_type, _ = ContentType.objects.using(schema_editor.connection.alias).get_or_create(
        app_label="accidents", model="accidentownership"
    )
    permission, _ = Permission.objects.using(schema_editor.connection.alias).get_or_create(
        content_type=content_type,
        codename="manage_any_accident",
        defaults={"name": "Может изменять любую карточку ДТП"},
    )
    group, _ = Group.objects.using(schema_editor.connection.alias).get_or_create(
        name="Операторы ДТП"
    )
    group.permissions.add(permission)


def remove_editors_group(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.using(schema_editor.connection.alias).filter(name="Операторы ДТП").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accidents", "0005_alter_accidentownership_options"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]
    operations = [migrations.RunPython(create_editors_group, remove_editors_group)]
