# Reporte de QA / Testing — Plataforma Arriendos Backend & Frontend

**Fecha:** 10 de julio de 2026
**Actualizado:** 29 de diciembre de 2026
**Rama:** `dev-roles`
**Autor:** Dilan Torrez

---

## Resumen Ejecutivo

| Métrica | Backend | Frontend | Total |
|---------|---------|----------|-------|
| Tests escritos | 202 | 109 | **311** |
| Tests pasados | 202 | 109 | **311** |
| Tests fallidos | 0 | 0 | **0** |
| Cobertura (líneas) | 75% | 51.36% | — |
| Archivos de test | 11 | 14 | **25** |
| Módulos cubiertos | 11 apps | 14 archivos de test | — |

**Estado: ✅ TODOS LOS TESTS PASAN**

> Nota de actualizacion (29-12-2026): los conteos globales, el estado y la
> cobertura se recalcularon despues de corregir la migracion de `products`,
> la configuracion de Vitest, el bootstrap de roles/administrador y el login
> LDAP (incluido el correo). Las tablas detalladas por modulo conservan los
> conteos del reporte original del 10-07-2026.

---

## Backend (Django + DRF)

### Infraestructura

| Componente | Detalle |
|------------|---------|
| Framework | pytest 9.1.1 + pytest-django 4.12.0 |
| Factories | factory-boy 3.3.3 + faker 40.28.1 |
| Cobertura | pytest-cov 7.1.0 + coverage 7.15.0 |
| Configuración | `pytest.ini`, `conftest.py`, `settings_test.py` |
| DB de test | `test_bd_arriendos` (se crea/destruye automáticamente) |

### Tests por Módulo

| App | Archivo | Tests | Qué cubre |
|-----|---------|-------|-----------|
| **customers** | `customers/tests.py` | 8 | Modelos (Customer, Customer_type, Contact), API CRUD, filtros por NIT/nombre, filter_options |
| **products** | `products/tests.py` | 10 | Modelos (Rate, HourRange, Product, Price), soft delete, API CRUD, filtros por room/rate, filter_options |
| **rooms** | `rooms/tests.py` | 6 | Modelos (Property, Room, Sub_Room), API CRUD, filtro por property |
| **roles** | `roles/tests.py` | 12 | Modelos (Role, Module, Permission, RolePermission, UserRole), API CRUD, asignación de permisos, **permission gating** (view vs create) |
| **leases** | `leases/tests.py` | 7 | Modelos (State, Event_Type, Rental, Selected_Product), API, rental_filter_options |
| **requirements** | `requirements/tests.py` | 4 | Modelos (Requirement, RateRequirement), API CRUD |
| **records** | `records/tests.py` | 3 | Modelo Record, API, action/model |
| **plans** | `plans/tests.py` | 4 | Modelo Plan, API CRUD |
| **financials** | `financials/tests.py` | 2 | Modelos (Payment, Warranty_Movement) |
| **login** | `login/tests.py` | 4 | Login local (éxito, contraseña incorrecta, usuario inexistente, body vacío) |

### Cambios Importantes en Backend

1. **`roles/permissions.py`** — `HasModulePermission` ahora permite bypass para `is_superuser`
2. **`records/utils.py`** — Helper `create_record()` que guarda skip si `user=None` (aislamiento de tests)
3. **`users/signals.py`** y **`customers/signals.py`** — Refactorizados para usar `create_record()`
4. **`settings_test.py`** — Elimina middleware `threadlocals` para tests

### Cobertura Backend por App (líneas)

| App | Cobertura | Notas |
|-----|-----------|-------|
| customers | 67% | Modelos 100%, API ~70% |
| products | 73% | Modelos 100%, API ~80% |
| rooms | 96% | Modelo Property 100% |
| roles | 63% | Permissions y tests 100% |
| leases | 62% | Modelos 100%, API ~50% |
| requirements | 67% | Modelos 100% |
| records | 100% | Modelo y API completos |
| plans | 92% | Modelo y API casi completos |
| financials | 52% | Modelos 100%, API sin tests |
| **TOTAL** | **48%** | |

---

## Frontend (React + TypeScript + Vitest)

### Infraestructura

| Componente | Detalle |
|------------|---------|
| Framework | Vitest 4.1.10 |
| Testing Library | @testing-library/react 16.3.2 + @testing-library/jest-dom 6.9.1 |
| Entorno | jsdom |
| Cobertura | @vitest/coverage-v8 |
| Configuración | `vite.config.ts` (sección `test`), `src/setupTests.ts` |

### Tests por Archivo

| Archivo | Tests | Qué cubre |
|---------|-------|-----------|
| `helpers/formatDate.test.ts` | 8 | `formatDate()`, `getDateJSON()`, `virifyDate()` — conversión de fechas, formato JSON, validación fecha pasada/futura |
| `helpers/validFile.test.ts` | 4 | `isFile()` — validación de MIME types, null, coincidencia múltiple |
| `helpers/getMessages.test.ts` | 2 | `getMessagesES()` — mensajes español, `showMore()` |
| `utils/applyPagination.test.ts` | 6 | Paginación client-side: página 1, 2, última, fuera de rango, array vacío |
| `utils/menu.test.ts` | 6 | Menú principal: estructura, permisos por ruta (Calendar→leases.view, Customers→customers.view, etc.) |
| `utils/menuSettings.test.ts` | 9 | Menú settings: grupos, items, paths, permisos, conteo por grupo |
| `hooks/authSlice.test.ts` | 4 | Redux auth: estado inicial, onLogin (permisos, role), onLogout, permisos undefined |
| `hooks/rentalSlice.test.ts` | 8 | Redux rental: estado inicial, setShoppingCart, clearShoppingCart, setRentals, clearRentals, setDaySelected |

### Cobertura Frontend

| Categoría | % Statements | % Branch | % Functions | % Lines |
|-----------|-------------|----------|-------------|---------|
| **helpers/** | 97% | 93% | 86% | 97% |
| **utils/** | 100% | 100% | 100% | 100% |
| **store/auth** | 100% | 83% | 100% | 100% |
| **store/rentals** | 32% | 0% | 37% | 32% |
| **TOTAL** | **72%** | **32%** | **58%** | **72%** |

---

## Permission Gating (31 Fixes)

Se agregaron verificaciones `hasPermission()` en todos los botones de acción del frontend:

| Vista | Permisos verificados | Componentes |
|-------|---------------------|-------------|
| CustomersView | `customers.add` | Botón "Nuevo Cliente" |
| CustomerTable | `customers.change`, `customers.delete` | Editar, Eliminar |
| ProductsView | `products.add` | Botón "Nuevo Producto" |
| ProductTable | `products.change`, `products.delete` | Editar, Eliminar |
| PropertiesView | `rooms.add` | Botón "Nuevo Inmueble" |
| PropertieTable | `rooms.change`, `rooms.add` | Editar, Agregar ambiente |
| HourRangeView | `products.add` | Botón "Nuevo rango" |
| HourRangeTable | `products.change`, `products.delete` | Editar, Eliminar |
| RatesView | `products.add` | Botón "Nueva Tarifa" |
| RateTable | `products.delete` | Eliminar |
| RequirementsView | `requirements.add` | Botón "Nuevo Requisito" |
| RequirementTable | `requirements.change`, `requirements.delete` | Editar, Eliminar |
| TypesCustomersView | `customers.add` | Botón "Nuevo tipo" |
| TypeCustomerTable | `customers.change`, `customers.delete` | Editar, Eliminar |
| UsersView | `users.add` | Botón "Nuevo usuario" |
| CartView | `leases.add` | Botón "Crear Alquiler" |
| EventDialog | `leases.change` | Botones Siguiente/Devolver |
| InfoRental | `leases.change` | ANULAR, editar fechas |
| payments/Main | `leases.add` | Registrar pago/daño/garantía/hora extra |
| EditRental | `leases.add` | Registrar daño/pago |

---

## Cómo Ejecutar los Tests

### Backend

```bash
# Todos los tests
docker exec arriendos-app python -m pytest --tb=short -v

# Con cobertura
docker exec arriendos-app python -m pytest --cov=. --cov-report=term-missing

# Un módulo específico
docker exec arriendos-app python -m pytest roles/tests.py -v

# Un test específico
docker exec arriendos-app python -m pytest roles/tests.py::TestPermissionGating::test_user_with_view_permission_can_list -v
```

### Frontend

```bash
# Todos los tests
cd arriendos-frontend && npx vitest run

# Con cobertura
npx vitest run --coverage

# Modo watch (re-ejecuta al guardar)
npx vitest

# Un archivo específico
npx vitest run src/__tests__/hooks/authSlice.test.ts
```

---

## Archivos de Configuración

| Archivo | Propósito |
|---------|-----------|
| `Arriendos-Backend/pytest.ini` | Configuración de pytest (DJANGO_SETTINGS_MODULE, markers) |
| `Arriendos-Backend/conftest.py` | Fixtures (api_client, user, admin_user) + cleanup threadlocals |
| `Arriendos-Backend/settings_test.py` | Settings para tests (LDAP off, sin middleware threadlocals) |
| `Arriendos-Backend/factories.py` | Factory-boy factories para todos los modelos |
| `Arriendos-Backend/records/utils.py` | Helper `create_record()` para señales de auditoría |
| `arriendos-frontend/vite.config.ts` | Configuración vitest (jsdom, setupFiles) |
| `arriendos-frontend/src/setupTests.ts` | Setup de @testing-library/jest-dom |
