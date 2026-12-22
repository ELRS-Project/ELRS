from django.db import migrations, models


def migrate_servers(apps, schema_editor):
    """Keep the original server tree and isolate manually flagged devices in mixed categories."""
    categories = apps.get_model("assets", "AssetCategory").objects.using(schema_editor.connection.alias)
    assets = apps.get_model("assets", "Asset").objects.using(schema_editor.connection.alias)
    candidates = categories.filter(models.Q(name__iexact="Servers") | models.Q(name__iexact="Serwery"))
    root = candidates.filter(parent__name__iexact="Computers").first() or candidates.order_by("pk").first()
    if root is None:
        if not assets.filter(is_server=True).exists():
            return
        root = categories.create(name="Servers")
    categories.filter(pk=root.pk).update(code="SERVERS")

    descendants = {root.pk}
    pending = descendants
    while pending:
        pending = set(categories.filter(parent_id__in=pending).values_list("pk", flat=True)) - descendants
        descendants.update(pending)

    outside = assets.filter(is_server=True).exclude(category_id__in=descendants)
    source_ids = list(outside.order_by().values_list("category_id", flat=True).distinct())
    for source in categories.filter(pk__in=source_ids):
        name = f"Imported servers #{source.pk} - {source.name}"[:100]
        child, _ = categories.get_or_create(parent_id=root.pk, name=name)
        outside.filter(category_id=source.pk).update(category_id=child.pk)


def restore_server_flags(apps, schema_editor):
    """Rebuild server flags for the current hierarchy when reversing the migration."""
    categories = apps.get_model("assets", "AssetCategory").objects.using(schema_editor.connection.alias)
    assets = apps.get_model("assets", "Asset").objects.using(schema_editor.connection.alias)
    pending = set(categories.filter(code="SERVERS").values_list("pk", flat=True))
    visited = set()
    while pending:
        visited.update(pending)
        pending = set(categories.filter(parent_id__in=pending).values_list("pk", flat=True)) - visited
    assets.filter(category_id__in=visited).update(is_server=True)


class Migration(migrations.Migration):
    dependencies = [("assets", "0002_asset_server_cores")]

    operations = [
        migrations.AddField(
            model_name="assetcategory",
            name="code",
            field=models.SlugField(
                blank=True, null=True, unique=True, max_length=50,
                help_text="Optional unique code. SERVERS identifies servers in this category and all its subcategories.",
            ),
        ),
        migrations.RunPython(migrate_servers, restore_server_flags),
        migrations.RemoveField(model_name="asset", name="is_server"),
    ]
