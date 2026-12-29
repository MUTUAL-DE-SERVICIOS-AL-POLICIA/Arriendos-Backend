import os
from django.core.management.base import BaseCommand, CommandError
from roles.models import Module, Permission, Role, RolePermission, UserRole
from django.contrib.auth import get_user_model
User = get_user_model()


class Command(BaseCommand):
    help = 'Crea los modulos, permisos y roles iniciales del sistema RBAC'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('Iniciando creacion de RBAC...'))

        modules_data = [
            {'name': 'Productos', 'codename': 'products', 'description': 'Gestion de productos, tarifas, precios'},
            {'name': 'Inmuebles', 'codename': 'rooms', 'description': 'Gestion de inmuebles y ambientes'},
            {'name': 'Clientes', 'codename': 'customers', 'description': 'Gestion de clientes y tipos de cliente'},
            {'name': 'Arriendos', 'codename': 'leases', 'description': 'Gestion de arriendos y reservas'},
            {'name': 'Finanzas', 'codename': 'financials', 'description': 'Gestion de pagos y garantias'},
            {'name': 'Requisitos', 'codename': 'requirements', 'description': 'Gestion de requisitos'},
            {'name': 'Usuarios', 'codename': 'users', 'description': 'Gestion de usuarios y roles del sistema'},
            {'name': 'Registros', 'codename': 'records', 'description': 'Consulta de registros de cambios del sistema'},
            {'name': 'Documentos', 'codename': 'documents', 'description': 'Acceso a documentos PDF, Excel y reportes'},
            {'name': 'Planes', 'codename': 'plans', 'description': 'Consulta de planes de descuento'},
        ]

        permissions_data = [
            {'name': 'Ver', 'codename': 'view'},
            {'name': 'Crear', 'codename': 'add'},
            {'name': 'Editar', 'codename': 'change'},
            {'name': 'Eliminar', 'codename': 'delete'},
        ]

        modules = {}
        for md in modules_data:
            module, _ = Module.objects.get_or_create(
                codename=md['codename'],
                defaults={'name': md['name'], 'description': md['description']}
            )
            modules[md['codename']] = module
            self.stdout.write(f'  Modulo: {module.name}')

        permissions = {}
        for pd in permissions_data:
            perm, _ = Permission.objects.get_or_create(
                codename=pd['codename'],
                defaults={'name': pd['name']}
            )
            permissions[pd['codename']] = perm
            self.stdout.write(f'  Permiso: {perm.name}')

        roles_config = {
            'Administrador': {
                'description': 'Acceso total al sistema',
                'modules': {m: list(permissions.values()) for m in modules.values()},
            },
            'Operador': {
                'description': 'Operaciones diarias de arriendos',
                'modules': {
                    modules['products']: [permissions['view']],
                    modules['rooms']: [permissions['view']],
                    modules['customers']: [permissions['view'], permissions['add']],
                    modules['leases']: [permissions['view'], permissions['add'], permissions['change']],
                    modules['financials']: [permissions['view']],
                    modules['requirements']: [permissions['view']],
                    modules['plans']: [permissions['view']],
                },
            },
            'Visualizador': {
                'description': 'Solo lectura en todo el sistema',
                'modules': {m: [permissions['view']] for m in modules.values()},
            },
        }

        for role_name, config in roles_config.items():
            role, role_created = Role.objects.get_or_create(
                name=role_name,
                defaults={'description': config['description']}
            )
            self.stdout.write(f'  Rol: {role.name}')

            # No borrar permisos ya configurados: esto se ejecuta en cada
            # arranque y antes reiniciaba las personalizaciones del admin.
            if role_created or not RolePermission.objects.filter(role=role).exists():
                for module, perms in config['modules'].items():
                    rp, _ = RolePermission.objects.get_or_create(role=role, module=module)
                    rp.permissions.set(perms)
            else:
                self.stdout.write(f'    Permisos existentes conservados para {role.name}')

        admin_user = User.objects.filter(username='admin').first()
        if admin_user is None:
            admin_password = os.environ.get('ADMIN_PASSWORD')
            if not admin_password:
                raise CommandError(
                    "Debe definir ADMIN_PASSWORD para crear el usuario administrador inicial."
                )
            admin_user = User.objects.create_superuser(
                username='admin',
                password=admin_password,
                first_name='Administrador',
                last_name='Sistema',
            )
            self.stdout.write('  Usuario admin creado')

        admin_role = Role.objects.get(name='Administrador')
        UserRole.objects.get_or_create(user=admin_user, defaults={'role': admin_role})
        self.stdout.write(f'  Rol Administrador asignado a admin')

        self.stdout.write(self.style.SUCCESS('RBAC inicializado correctamente!'))
