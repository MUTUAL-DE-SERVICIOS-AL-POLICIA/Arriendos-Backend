from django.db import migrations


def _get_columns(connection, table_name):
    with connection.cursor() as cursor:
        return {
            column.name
            for column in connection.introspection.get_table_description(cursor, table_name)
        }


def _get_constraints(connection, table_name):
    with connection.cursor() as cursor:
        return connection.introspection.get_constraints(cursor, table_name)


def forwards(apps, schema_editor):
    """
    Agrega las columnas/indices solo si faltan.

    El estado actual de 0001_initial ya incluye estos campos, pero una BD
    que venia de main puede tener aplicada la 0001 historica sin ellos.
    Esta migracion mantiene ambas rutas compatibles:
    - BD nueva: 0001 ya crea todo; aqui no se hace nada.
    - BD que venia de main: 0001 ya estaba aplicada; aqui se agregan las
      columnas e indices que faltan.
    """
    Price = apps.get_model('products', 'Price')
    Product = apps.get_model('products', 'Product')
    connection = schema_editor.connection

    price_columns = _get_columns(connection, Price._meta.db_table)
    for field_name in ('valid_from', 'valid_to'):
        if field_name not in price_columns:
            schema_editor.add_field(Price, Price._meta.get_field(field_name))

    product_columns = _get_columns(connection, Product._meta.db_table)
    if 'is_deleted' not in product_columns:
        schema_editor.add_field(Product, Product._meta.get_field('is_deleted'))

    constraints = _get_constraints(connection, Product._meta.db_table)
    for index in Product._meta.indexes:
        if index.name and index.name not in constraints:
            schema_editor.add_index(Product, index)


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
