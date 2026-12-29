import pytest
from rest_framework.test import APIClient
from django.contrib.auth.models import User
from django.contrib.auth.hashers import check_password
from django.test import override_settings
from login.views import Bind_User_Ldap, Get_Ldap_User


@pytest.mark.django_db
class TestLocalLoginSuccess:
    """POST /api/login/auth/ — login exitoso"""

    def setup_method(self):
        self.client = APIClient()

    def test_login_success_returns_tokens(self):
        User.objects.create_user(username='testuser', password='testpass123')
        response = self.client.post('/api/login/auth/', {
            'username': 'testuser', 'password': 'testpass123'
        }, format='json')
        assert response.status_code == 200
        assert 'access' in response.data
        assert 'refresh' in response.data
        assert len(response.data['access']) > 0

    def test_superuser_login_returns_tokens(self):
        User.objects.create_superuser(username='admin', password='admin123', email='admin@test.com')
        response = self.client.post('/api/login/auth/', {
            'username': 'admin', 'password': 'admin123'
        }, format='json')
        assert response.status_code == 200
        assert 'access' in response.data

    def test_login_wrong_password_returns_401(self):
        User.objects.create_user(username='testuser', password='correct')
        response = self.client.post('/api/login/auth/', {
            'username': 'testuser', 'password': 'wrongpass'
        }, format='json')
        assert response.status_code == 401

    def test_login_nonexistent_user_returns_401(self):
        response = self.client.post('/api/login/auth/', {
            'username': 'nobody', 'password': 'nopass'
        }, format='json')
        assert response.status_code == 401

    def test_login_missing_fields_returns_401(self):
        response = self.client.post('/api/login/auth/', {}, format='json')
        assert response.status_code == 401

    def test_login_returns_user_data(self):
        User.objects.create_user(username='testuser', password='pass123')
        response = self.client.post('/api/login/auth/', {
            'username': 'testuser', 'password': 'pass123'
        }, format='json')
        assert response.status_code == 200
        assert 'access' in response.data
        assert 'refresh' in response.data

    def test_login_inactive_user_returns_401(self):
        User.objects.create_user(username='inactive', password='pass123', is_active=False)
        response = self.client.post('/api/login/auth/', {
            'username': 'inactive', 'password': 'pass123'
        }, format='json')
        assert response.status_code == 401

    def test_connect_ldap_requires_authentication(self):
        response = APIClient().get('/api/login/connect_ldap/')
        assert response.status_code == 401


@pytest.mark.django_db
class TestLdapLogin:
    """Login LDAP: crea/actualiza el usuario local con datos del directorio."""

    def setup_method(self):
        self.client = APIClient()

    @override_settings(LDAP_STATUS=True)
    def test_first_login_creates_user_with_email_and_names(self, monkeypatch):
        ldap_user = {
            'username': 'ldapuser',
            'first_name': 'Ana',
            'last_name': 'Perez',
            'email': 'ana.perez@ejemplo.org',
        }
        monkeypatch.setattr('login.views.Bind_User_Ldap', lambda user, password: True)
        monkeypatch.setattr('login.views.Get_Ldap_User', lambda username: ldap_user)

        response = self.client.post('/api/login/auth/', {
            'username': 'ldapuser', 'password': 'ldap-pass-123'
        }, format='json')

        assert response.status_code == 200
        user = User.objects.get(username='ldapuser')
        assert user.first_name == 'Ana'
        assert user.last_name == 'Perez'
        assert user.email == 'ana.perez@ejemplo.org'
        # La contrasena debe haberse guardado una sola vez, no doble hash.
        assert check_password('ldap-pass-123', user.password)

    @override_settings(LDAP_STATUS=True)
    def test_existing_user_gets_ldap_email_and_names(self, monkeypatch):
        user = User.objects.create_user(username='ldapuser', password='old-pass')
        monkeypatch.setattr('login.views.Bind_User_Ldap', lambda user, password: True)
        monkeypatch.setattr('login.views.Get_Ldap_User', lambda username: {
            'username': 'ldapuser',
            'first_name': 'Ana',
            'last_name': 'Perez',
            'email': 'ana.perez@ejemplo.org',
        })

        response = self.client.post('/api/login/auth/', {
            'username': 'ldapuser', 'password': 'ldap-pass-123'
        }, format='json')

        assert response.status_code == 200
        user.refresh_from_db()
        assert user.first_name == 'Ana'
        assert user.last_name == 'Perez'
        assert user.email == 'ana.perez@ejemplo.org'

    @override_settings(LDAP_STATUS=True)
    def test_empty_password_is_rejected_before_ldap_call(self):
        assert Bind_User_Ldap('ldapuser', '') is None

    @override_settings(
        LDAP_SERVER='ldap://ldap.test',
        LDAP_USER='cn=admin,dc=test',
        LDAP_PASSWORD='secret',
        LDAP_BASE='dc=test',
        ATTRIBUTES=['uid', 'givenName', 'sn', 'mail'],
    )
    def test_get_ldap_user_extracts_email_and_names(self, monkeypatch):
        class FakeEntry:
            uid = 'ldapuser'
            givenName = 'Ana'
            sn = 'Perez'
            mail = 'ana.perez@ejemplo.org'

        class FakeConnection:
            def __init__(self, *args, **kwargs):
                self.entries = [FakeEntry()]

            def search(self, *args, **kwargs):
                return True

            def unbind(self):
                return True

        class FakeServer:
            def __init__(self, *args, **kwargs):
                pass

        monkeypatch.setattr('login.views.Server', FakeServer)
        monkeypatch.setattr('login.views.Connection', FakeConnection)

        data = Get_Ldap_User('ldapuser')

        assert data == {
            'username': 'ldapuser',
            'first_name': 'Ana',
            'last_name': 'Perez',
            'email': 'ana.perez@ejemplo.org',
        }
