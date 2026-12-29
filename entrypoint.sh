#!/bin/bash
set -e

echo "========================================="
echo "  ARRIENDOS BACKEND"
echo "  Fecha: $(date '+%Y-%m-%d %H:%M:%S')"
echo "  Entorno: ${ENVIRONMENT:-development}"
echo "========================================="

# Esperar a que la base de datos este lista (max 60 segundos)
echo "Verificando conexion a PostgreSQL..."
python - <<'PY'
import os
import sys
import time

import psycopg2

host = os.environ.get('DB_HOST', '127.0.0.1')
port = os.environ.get('DB_PORT', '5432')
dbname = os.environ.get('DB_NAME', 'bd_arriendos')
user = os.environ.get('DB_USER', 'postgres')
password = os.environ.get('DB_PASSWORD', '')

for i in range(30):
    try:
        conn = psycopg2.connect(host=host, port=port, dbname=dbname, user=user, password=password)
        conn.close()
        print(f'  BD conectada: {host}:{port}/{dbname}')
        sys.exit(0)
    except psycopg2.OperationalError:
        print(f'  Intento {i+1}/30 - BD no disponible, esperando 2s...')
        time.sleep(2)

print(f'  ERROR: No se pudo conectar a {host}:{port}/{dbname}')
sys.exit(1)
PY

# Aplicar migraciones
echo "Aplicando migraciones..."
python manage.py migrate --noinput
echo "  Migraciones aplicadas correctamente."

# Inicializar RBAC (modulos, permisos, roles) si no existen
echo "Verificando RBAC..."
python manage.py create_initial_roles

# Precargar imagenes de ambientes (no falla si no existe)
echo "Precargando imagenes de ambientes..."
python manage.py seed_images || echo "  [WARN] seed_images omitido (seed_data/properties.json no encontrado)"

# Iniciar servidor segun entorno
echo "========================================="
echo "  Iniciando servidor..."
echo "========================================="
if [ "$ENVIRONMENT" = "production" ]; then
    echo "  Modo: PRODUCCION (Gunicorn)"
    exec gunicorn -c gunicorn_config.py Arriendos_Backend.wsgi:application
else
    echo "  Modo: DESARROLLO (runserver)"
    exec python manage.py runserver 0.0.0.0:9005
fi
