from django.db import migrations


UUID_TABLES = ("users", "events", "registrations", "tickets", "notifications", "feedback")
CREATED_AT_TABLES = ("users", "events", "registrations", "notifications", "feedback")
CASCADE_KEYS = (
    ("registrations", "user_id", "users"),
    ("tickets", "registration_id", "registrations"),
    ("notifications", "user_id", "users"),
    ("feedback", "user_id", "users"),
)


def apply_rules(schema_editor, forward):
    connection = schema_editor.connection
    if connection.vendor != "postgresql":
        return

    quote = schema_editor.quote_name
    with connection.cursor() as cursor:
        for table, column, parent in CASCADE_KEYS:
            constraints = connection.introspection.get_constraints(cursor, table)
            name, = (
                name for name, definition in constraints.items()
                if definition["columns"] == [column] and definition["foreign_key"] == (parent, "id")
            )
            action = "CASCADE" if forward else "NO ACTION"
            schema_editor.execute(
                f"ALTER TABLE {quote(table)} DROP CONSTRAINT {quote(name)}, "
                f"ADD CONSTRAINT {quote(name)} FOREIGN KEY ({quote(column)}) "
                f"REFERENCES {quote(parent)} (id) ON DELETE {action} DEFERRABLE INITIALLY DEFERRED"
            )

    for table in UUID_TABLES:
        change = "SET DEFAULT gen_random_uuid()" if forward else "DROP DEFAULT"
        schema_editor.execute(f"ALTER TABLE {quote(table)} ALTER COLUMN id {change}")
    for table in CREATED_AT_TABLES:
        change = "SET DEFAULT now()" if forward else "DROP DEFAULT"
        schema_editor.execute(f"ALTER TABLE {quote(table)} ALTER COLUMN created_at {change}")
    category_default = "SET DEFAULT true" if forward else "DROP DEFAULT"
    schema_editor.execute(f"ALTER TABLE categories ALTER COLUMN is_active {category_default}")

    for table in ("categories", "venues"):
        generation = "ALWAYS" if forward else "BY DEFAULT"
        schema_editor.execute(f"ALTER TABLE {quote(table)} ALTER COLUMN id SET GENERATED {generation}")


def forwards(apps, schema_editor):
    apply_rules(schema_editor, forward=True)


def backwards(apps, schema_editor):
    apply_rules(schema_editor, forward=False)


class Migration(migrations.Migration):
    dependencies = [("unievents", "0001_initial")]
    operations = [migrations.RunPython(forwards, backwards)]
