# ROMEX: un solo proyecto, dos formas de correrlo (local y nube)

El código es el mismo. Lo único que cambia es la **configuración** (variables de entorno):

| | Local | Nube |
|---|---|---|
| Dónde corre | Docker en tu máquina (`docker-compose.yml`) | Render (backend y frontend por separado) |
| Base de datos | Contenedor PostgreSQL | Supabase |
| Fotos | Volumen de Docker | Bucket de Supabase |
| Configuración | `.env.local` | Variables en el panel de Render (y `.env.nube` para operar desde tu máquina) |

Archivos de configuración (los reales no se suben a GitHub):
- `.env.local.example` → cópialo a `.env.local` (local).
- `.env.nube.example` → cópialo a `.env.nube` (credenciales de la nube; si ya tenías un `.env` con las de Supabase, renómbralo a `.env.nube`).

---

## 1. Correrlo en local

Requiere Docker Desktop abierto.

```
cp .env.local.example .env.local        # solo la primera vez (en Windows: copy)
docker compose up --build
```
El backend aplica las migraciones y crea los roles al arrancar. En otra terminal, la primera vez:
```
docker compose exec backend python manage.py createsuperuser
```
- App: http://localhost:3000 · API: http://localhost:8000/api/health/ · Panel: http://localhost:8000/admin/
- Detener: `docker compose down` · Empezar de cero (borra base y fotos locales): `docker compose down -v`
- Pruebas: `docker compose exec backend python manage.py test tests`

## 2. Correrlo en la nube (Render + Supabase)

Se despliega solo cuando subes el código a GitHub (si tienes el deploy automático; si no, "Manual Deploy").

**Backend (Render).** El `backend/Dockerfile` ejecuta `migrate` y luego arranca gunicorn, así que cada deploy aplica las migraciones pendientes. Variables en Render → Environment (los mismos nombres que `.env.nube.example`):
`POSTGRES_*` (Supabase), `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS` (dominio del backend), `CORS_ALLOWED_ORIGINS` y `CSRF_TRUSTED_ORIGINS` (dominio del frontend, con https://), `USE_SUPABASE_STORAGE=1` y las `AWS_*` del bucket.

**Frontend (Render).** Variable `NEXT_PUBLIC_API_URL` con la URL pública del backend (se fija al construir: después de cambiarla, vuelve a desplegar).

**Operar la base de la nube desde tu máquina** (migrar a mano, crear el administrador, etc.). Usa el mismo proyecto con `.env.nube`:
```
docker compose -f docker-compose.yml -f docker-compose.nube.yml run --rm --no-deps backend python manage.py migrate
docker compose -f docker-compose.yml -f docker-compose.nube.yml run --rm --no-deps backend python manage.py sync_roles
docker compose -f docker-compose.yml -f docker-compose.nube.yml run --rm --no-deps backend python manage.py createsuperuser
```
Ten cuidado: esos comandos tocan la base **real**. `--no-deps` evita que se levante la base local.

## Reglas para que siga siendo un solo proyecto
- Nunca escribas direcciones, claves ni contraseñas en el código: todo va en variables de entorno.
- Local y nube son bases independientes: lo que registras en una no aparece en la otra.
- Si agregas una variable nueva, agrégala a `.env.local.example`, a `.env.nube.example` y al panel de Render.
