"""
URL configuration for Arriendos_Backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.views.static import serve
from drf_yasg.views import get_schema_view
from drf_yasg import openapi
schema_view = get_schema_view(
    openapi.Info(
        title="Backend de Arriendos",
        default_version='v1',
    ),
    public= True,
)
urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/login/', include('login.urls')),
    path('api/rooms/', include('rooms.urls')),
    path('api/customers/', include('customers.urls')),
    path('api/plans/', include('plans.urls')),
    path('api/users/', include('users.urls')),
    path('api/product/', include('products.urls')),
    path('api/requirements/', include('requirements.urls')),
    path('api/leases/', include('leases.urls')),
    path('api/financials/', include('financials.urls')),
    path('api/roles/', include('roles.urls')),
    path('api/records/', include('records.urls')),
    re_path(r'^swagger/$', schema_view.with_ui('swagger', cache_timeout=0), name='schema-swagger-ui'),
]
# En produccion DEBUG=False, por lo que el helper static() de Django no
# registra esta ruta. Se sirve media de forma explicita (nginx puede
# interceptar /media/ antes si esta configurado al frente).
urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
]