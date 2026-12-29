from django.db import migrations


def forwards(apps, schema_editor):
    """
    Crea el modulo 'plans' y conserva el acceso de lectura que existia
    antes de aplicar RBAC a las consultas de planes.

    - Administrador: todos los permisos del nuevo modulo.
    - Resto de roles existentes: solo 'view', para que el carrito siga
      pudiendo consultar los planes sin romper la logica actual.
    """
    Module = apps.get_model('roles', 'Module')
    Permission = apps.get_model('roles', 'Permission')
    Role = apps.get_model('roles', 'Role')
    RolePermission = apps.get_model('roles', 'RolePermission')

    module, _ = Module.objects.get_or_create(
        codename='plans',
        defaults={
            'name': 'Planes',
            'description': 'Consulta de planes de descuento',
        },
    )

    permissions = {}
    for codename, name in (
        ('view', 'Ver'),
        ('add', 'Crear'),
        ('change', 'Editar'),
        ('delete', 'Eliminar'),
    ):
        permissions[codename], _ = Permission.objects.get_or_create(
            codename=codename,
            defaults={'name': name},
        )

    for role in Role.objects.all():
        role_permission, _ = RolePermission.objects.get_or_create(
            role=role,
            module=module,
        )
        if role.name == 'Administrador':
            role_permission.permissions.set(permissions.values())
        else:
            role_permission.permissions.add(permissions['view'])


class Migration(migrations.Migration):

    dependencies = [
        ('roles', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
