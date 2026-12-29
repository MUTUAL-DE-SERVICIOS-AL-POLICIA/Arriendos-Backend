"""
Vistas de autenticación y gestión de usuarios LDAP.

Este módulo contiene:
- get_user_permissions: Función para obtener permisos RBAC de un usuario
- Bind_User_Ldap: Función para autenticar usuario contra LDAP
- Connect_Ldap: Vista para probar conexión LDAP
- Auth: Vista principal de autenticación (login)
- Users_Ldap: Vista para listar usuarios del directorio LDAP

Flujo de autenticación:
1. Si LDAP está habilitado (LDAP_STATUS=True):
   - Autentica únicamente contra LDAP (sin fallback a BD local)
   - Si LDAP es exitoso, crea o sincroniza el usuario local con
     nombre, apellido y correo obtenidos del directorio
2. Si LDAP está deshabilitado:
   - Autentica contra la base de datos local
3. Si la autenticación es exitosa:
   - Genera tokens JWT
   - Retorna datos del usuario, rol y permisos RBAC

Autor: Dilan Torrez
Fecha: 2026
"""

from django.conf import settings
from rest_framework.response import Response
from django.http import JsonResponse
from ldap3 import Server, Connection, ALL, SUBTREE
from ldap3.utils.conv import escape_filter_chars
from ldap3.utils.dn import escape_rdn
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework import status, generics
from rest_framework.views import APIView
from django.contrib.auth import get_user_model
from users.serializers import UserCustomSerializer
from drf_yasg.utils import swagger_auto_schema
from roles.models import UserRole, RolePermission
from rest_framework.permissions import IsAuthenticated
from roles.permissions import HasModulePermission
from users.models import Record
import logging

security_logger = logging.getLogger('security')


def get_user_permissions(user):
    """
    Obtiene los permisos del usuario basado en su rol RBAC.

    Esta función es utilizada por la vista Auth para retornar
    los permisos del usuario en la respuesta de login.

    Parámetros:
        - user: Instancia de User de Django

    Retorna:
        - Tupla (role_name, permissions)
        - role_name: Nombre del rol o None si no tiene rol
        - permissions: Lista de permisos en formato "modulo.permiso"
                       (ej: ["products.view", "leases.add"])

    Ejemplo de uso:
        role_name, permissions = get_user_permissions(user)
        # role_name: "Operador"
        # permissions: ["products.view", "leases.view", "leases.add"]
    """
    # Superusuarios tienen acceso a todos los permisos (rol null = invisible en frontend)
    if user.is_superuser:
        from roles.models import Module, Permission
        permissions = []
        for module in Module.objects.all():
            for perm in Permission.objects.all():
                permissions.append(f"{module.codename}.{perm.codename}")
        return None, permissions

    try:
        # Buscar el rol asignado al usuario
        user_role = UserRole.objects.get(user=user)
        role = user_role.role

        # Verificar que el rol esté activo
        if not role.is_active:
            return None, []

        # Obtener los permisos del rol por módulo
        role_permissions = RolePermission.objects.filter(role=role).select_related('module')
        permissions = []
        for rp in role_permissions:
            for perm in rp.permissions.all():
                # Formato: "modulo.permiso" (ej: "products.view")
                permissions.append(f"{rp.module.codename}.{perm.codename}")

        return role.name, permissions
    except UserRole.DoesNotExist:
        # Si no tiene rol, retorna permisos vacíos
        return None, []

def Bind_User_Ldap(user, password):
    """
    Autentica un usuario contra el servidor LDAP.

    Realiza la conexión al directorio LDAP y valida las credenciales
    del usuario. Utiliza las credenciales de servicio configuradas
    en settings.py para la conexión inicial.

    Parámetros:
        - user: Nombre de usuario LDAP (uid)
        - password: Contraseña del usuario

    Retorna:
        - True: Si la autenticación fue exitosa
        - None: Si la autenticación falló

    Configuración requerida en settings.py:
        - LDAP_SERVER: Dirección del servidor LDAP
        - LDAP_USER: Usuario de servicio para conexión
        - LDAP_PASSWORD: Contraseña de servicio
        - LDAP_USER_DN: DN base para buscar usuarios
    """
    if not user or not password:
        return None

    ldap_server = settings.LDAP_SERVER
    ldap_user = settings.LDAP_USER
    ldap_password = settings.LDAP_PASSWORD
    server = Server(ldap_server, get_info=ALL)
    connection = None
    try:
        # Conexión inicial con credenciales de servicio
        connection = Connection(server, ldap_user, ldap_password, auto_bind=True)
        # Construir DN del usuario: uid=usuario,ou=users,dc=...
        user_dn = f"uid={escape_rdn(str(user))}, {settings.LDAP_USER_DN}"
        # Intentar autenticar al usuario con su contraseña
        with Connection(server, user_dn, password, auto_bind=True):
            return True
    except Exception:
        return None
    finally:
        if connection:
            try:
                connection.unbind()
            except Exception:
                pass


def Get_Ldap_User(username):
    """
    Obtiene los datos basicos de un usuario desde el directorio LDAP.

    Se usa al iniciar sesion para crear o actualizar el usuario local
    con su nombre, apellido y correo, evitando guardar solo el username.

    Retorna un dict con username, first_name, last_name y email.
    Si el usuario no existe o ocurre un error, retorna un dict vacio.
    """
    username = str(username or '').strip()
    if not username:
        return {}

    server = Server(settings.LDAP_SERVER, get_info=ALL)
    connection = None
    try:
        connection = Connection(server, settings.LDAP_USER, settings.LDAP_PASSWORD, auto_bind=True)
        search_filter = f"(uid={escape_filter_chars(username)})"
        connection.search(
            settings.LDAP_BASE,
            search_filter,
            SUBTREE,
            attributes=settings.ATTRIBUTES,
        )
        if not connection.entries:
            return {}

        entry = connection.entries[0]

        def get_value(attribute):
            raw = getattr(entry, attribute, None)
            return str(raw).strip() if raw else ''

        return {
            'username': get_value('uid') or username,
            'first_name': get_value('givenName'),
            'last_name': get_value('sn'),
            'email': get_value('mail'),
        }
    except Exception as e:
        security_logger.warning(f"LDAP_LOOKUP_ERROR: usuario={username} error={str(e)}")
        return {}
    finally:
        if connection:
            try:
                connection.unbind()
            except Exception:
                pass


class Connect_Ldap(APIView):
    """Endpoint de diagnostico de conexion LDAP (solo con permisos de usuarios)."""

    permission_classes = [IsAuthenticated, HasModulePermission]
    rbac_module = 'users'

    def get(self, request):
        ldap_server = settings.LDAP_SERVER
        ldap_user = settings.LDAP_USER
        ldap_password = settings.LDAP_PASSWORD
        server = Server(ldap_server, get_info=ALL)
        connection = None
        try:
            connection = Connection(server, ldap_user, ldap_password, auto_bind=True)
            return Response({"estado": "conectado"}, status=status.HTTP_200_OK)
        except Exception:
            return Response({"error": "falló la conexión"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        finally:
            if connection:
                try:
                    connection.unbind()
                except Exception:
                    pass

User = get_user_model()


class Auth(TokenObtainPairView):
    """
    Vista principal de autenticación (login).

    Extiende TokenObtainPairView de DRF SimpleJWT para agregar
    información adicional del usuario y sus permisos RBAC.

    Flujo de autenticación:
    1. Si LDAP está habilitado (LDAP_STATUS=True):
       a. Autentica únicamente contra LDAP (sin fallback a BD local)
       b. Si LDAP es exitoso:
          - Crea o actualiza el usuario local con nombre, apellido
            y correo obtenidos del directorio
    2. Si LDAP está deshabilitado:
       a. Autentica contra la base de datos local
    3. Si la autenticación es exitosa (LDAP o local):
       a. Genera tokens JWT (access y refresh)
       b. Retorna datos del usuario y permisos RBAC

    Estructura de respuesta exitosa (200 OK):
    {
        "access": "token_jwt...",
        "refresh": "token_refresh...",
        "user_id": 1,
        "username": "admin",
        "first_name": "Administrador",
        "last_name": "Sistema",
        "role": "Operador",
        "permissions": ["products.view", "leases.view", ...]
    }

    Estructura de error (401 Unauthorized):
    {
        "error": "Credenciales inválidas"
    }

    URL: /api/login/auth/
    Método HTTP: POST
    """

    def _get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR', '0.0.0.0')

    def post(self, request, *args, **kwargs):
        username = str(request.data.get('username') or '').strip()
        password = request.data.get('password') or ''
        ip = self._get_client_ip(request)
        response = None
        user = None

        # Si LDAP está habilitado, intentar autenticación LDAP
        if settings.LDAP_STATUS == True:
            ldap_ok = False
            try:
                ldap_ok = Bind_User_Ldap(username, password)
            except Exception as e:
                ldap_ok = False
                security_logger.warning(f"LDAP_ERROR: usuario={username} error={str(e)}")

            if ldap_ok:
                # LDAP exitoso: crear o sincronizar usuario en BD local
                ldap_data = Get_Ldap_User(username)
                try:
                    user = User.objects.get(username=username)
                    # set_password hace el hash una sola vez; antes se pasaba
                    # make_password() a create_user/set_password y se hasheaba dos veces.
                    user.set_password(password)
                    if ldap_data.get('first_name'):
                        user.first_name = ldap_data['first_name']
                    if ldap_data.get('last_name'):
                        user.last_name = ldap_data['last_name']
                    if ldap_data.get('email'):
                        user.email = ldap_data['email']
                    user.save()
                except User.DoesNotExist:
                    # Usuario no existe en DB local, crearlo con datos de LDAP
                    user = User.objects.create_user(
                        username=username,
                        password=password,
                        first_name=ldap_data.get('first_name') or username,
                        last_name=ldap_data.get('last_name') or '',
                        email=ldap_data.get('email') or '',
                    )

        # Si LDAP está habilitado pero falló, rechazar login (sin fallback a DB)
        if settings.LDAP_STATUS == True and user is None:
            security_logger.warning(f"LOGIN_FAIL_LDAP: usuario={username} ip={ip}")
            Record.objects.create(
                user=None,
                action="LOGIN_FAIL",
                model="User",
                detail=f"Login LDAP fallido para usuario {username}",
                instance_id=None,
            )
            return Response({'error': 'Credenciales inválidas'}, status=status.HTTP_401_UNAUTHORIZED)

        # Solo si LDAP no está habilitado, intentar autenticación local
        if user is None:
            try:
                response = super().post(request, *args, **kwargs)
            except Exception as e:
                security_logger.warning(f"LOGIN_FAIL: usuario={username} ip={ip} error={str(e)}")
                Record.objects.create(
                    user=None,
                    action="LOGIN_FAIL",
                    model="User",
                    detail=f"Intento de login fallido para usuario {username} (excepción: {str(e)})",
                    instance_id=None,
                )
                return Response({'error': 'Credenciales inválidas'}, status=status.HTTP_401_UNAUTHORIZED)
            if response.status_code != status.HTTP_200_OK:
                security_logger.warning(f"LOGIN_FAIL: usuario={username} ip={ip}")
                Record.objects.create(
                    user=None,
                    action="LOGIN_FAIL",
                    model="User",
                    detail=f"Intento de login fallido para usuario {username}",
                    instance_id=None,
                )
                return response
            user = User.objects.filter(username=username).first()
            if user is None:
                security_logger.warning(f"LOGIN_FAIL: usuario={username} ip={ip}")
                Record.objects.create(
                    user=None,
                    action="LOGIN_FAIL",
                    model="User",
                    detail=f"Intento de login fallido para usuario {username} (no existe)",
                    instance_id=None,
                )
                return Response({'error': 'Credenciales inválidas'}, status=status.HTTP_401_UNAUTHORIZED)

        # Autenticación exitosa (LDAP o local): generar tokens JWT
        if response is None:
            try:
                response = super().post(request, *args, **kwargs)
            except Exception as e:
                security_logger.warning(f"LOGIN_FAIL: usuario={username} ip={ip} error={str(e)}")
                Record.objects.create(
                    user=None,
                    action="LOGIN_FAIL",
                    model="User",
                    detail=f"Intento de login fallido para usuario {username} (excepción: {str(e)})",
                    instance_id=None,
                )
                return Response({'error': 'Credenciales inválidas'}, status=status.HTTP_401_UNAUTHORIZED)
        if response.status_code == status.HTTP_200_OK:
            response.data['user_id'] = user.id
            response.data['username'] = user.username
            response.data['first_name'] = user.first_name
            response.data['last_name'] = user.last_name

            # Obtener permisos RBAC del usuario
            role_name, permissions = get_user_permissions(user)
            response.data['role'] = role_name
            response.data['permissions'] = permissions
            response.data['is_superuser'] = user.is_superuser

            security_logger.info(f"LOGIN_OK: usuario={username} ip={ip}")
            Record.objects.create(
                user=user,
                action="LOGIN",
                model="User",
                detail=f"Login exitoso para usuario {username}",
                instance_id=user.id,
            )

        return response

class Users_Ldap(generics.GenericAPIView):
    """
    Vista para listar usuarios del directorio LDAP que no existen en la BD.

    Consulta el directorio LDAP y retorna los usuarios que:
    1. Existen en el directorio LDAP
    2. NO existen en la base de datos local

    Esto permite identificar qué usuarios LDAP pueden ser importados
    al sistema.

    Permisos requeridos: users.view (Ver usuarios)
    Método HTTP: GET

    Estructura de respuesta (202 Accepted):
    {
        "message": "List of users LDAP",
        "users": [
            {
                "username": "usuario1",
                "first_name": "Nombre",
                "last_name": "Apellido",
                "email": "correo@ejemplo.com"
            },
            ...
        ]
    }

    Configuración LDAP requerida en settings.py:
        - LDAP_SERVER: Dirección del servidor LDAP
        - LDAP_USER: Usuario de servicio
        - LDAP_PASSWORD: Contraseña de servicio
        - LDAP_BASE: Base DN para búsqueda
        - LDAP_FILTER: Filtro de búsqueda
        - ATTRIBUTES: Atributos a retornar

    URL: /api/login/ldap/users/
    """
    permission_classes = [IsAuthenticated, HasModulePermission]
    rbac_module = 'users'

    @swagger_auto_schema(
        operation_description="Listado de usuarios LDAP",
    )
    def get(self, request, *args, **kwargs):
        serializer_class = UserCustomSerializer
        queryset = User.objects.all()

        # Conectar al servidor LDAP
        ldap_server = settings.LDAP_SERVER
        ldap_password = settings.LDAP_PASSWORD
        server = Server(ldap_server, get_info=ALL)
        connection = None
        try:
            connection = Connection(server, settings.LDAP_USER, ldap_password, auto_bind=True)

            # Buscar usuarios en el directorio LDAP
            connection.search(settings.LDAP_BASE, settings.LDAP_FILTER, SUBTREE, attributes=settings.ATTRIBUTES)

            # Obtener usuarios de la BD local para comparar
            data = []
            users_dba = User.objects.all()
            user_to_compare = []
            for user_dba in users_dba:
                user_list = user_dba.username
                user_to_compare.append(user_list)

            # Filtrar usuarios que NO existen en la BD local
            for entry in connection.entries:
                if entry.uid and not entry.uid in user_to_compare:
                    user = {
                        "username": str(entry.uid) if entry.uid else '',
                        "first_name": str(entry.givenName) if entry.givenName else '',
                        "last_name": str(entry.sn) if entry.sn else '',
                        "email": str(entry.mail) if entry.mail else ''
                    }
                    data.append(user)

            response_data = {"message": "List of users LDAP", "users": data}
            return JsonResponse(response_data, safe=False, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": f"Error de conexión LDAP: {str(e)}"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        finally:
            if connection:
                try:
                    connection.unbind()
                except Exception:
                    pass