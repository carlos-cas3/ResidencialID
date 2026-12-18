# ResidencialID

Sistema de control de acceso para un edificio residencial con reconocimiento facial: registra residentes con un video, extrae y aumenta los rostros, entrena un modelo (OpenCV LBPH), captura en vivo desde la cámara y registra/reporta los accesos.

## Componentes

| Componente | Ruta | Qué hace | Puerto |
|---|---|---|---|
| API | `backend/` | FastAPI: residentes (CRUD, subida de video a Supabase Storage), accesos y coordinación del entrenamiento | 5000 |
| Reconocimiento | `faceRecord/` | FastAPI + OpenCV: `/generate-dataset`, `/train-model`, cámara (`/camera/start`, `/camera/stop`, `/camera/status`, `/video-stream`, `/events` SSE); incluye GUI de escritorio (`gui.py`) | 8000 |
| Web | `frontend/` | SPA React 19 + Vite + Tailwind: dashboard, residentes, cámara, entrenamiento y reportes | 5173 |

## Flujo

1. El frontend llama al backend (`http://localhost:5000`): alta de residente con video (`POST /residentes/upload`), que sube el archivo a Supabase Storage (bucket `residentes_videos`) y crea el registro.
2. El backend coordina el entrenamiento con `faceRecord` (`MICROSERVICIO_URL`): `POST /generate-dataset` y `POST /train-model`.
3. `faceRecord` abre la cámara, publica el stream de video y los eventos SSE, reconoce rostros y registra los accesos.
4. El frontend muestra los accesos y reportes consultando `GET /accesos/` en el backend.

## Requisitos

- Python 3.10+ para `backend/` y `faceRecord/`; Node.js 18+ para `frontend/`
- Proyecto Supabase con las tablas que usan los servicios (`residentes`, `accesos`) y el bucket de Storage `residentes_videos`
- Cámara accesible para la parte de reconocimiento

## Configuración

`backend/.env`:

```env
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-supabase-key
SUPABASE_KEY_SERVICE_ROLE=your-service-role-key
SUPABASE_BUCKET=residentes_videos
MICROSERVICIO_URL=http://localhost:8000
```

`faceRecord/config.py` (importado por los módulos de `faceRecord/`): `SUPABASE_URL` y `SUPABASE_KEY`; ver `faceRecord/README.md`.

## Cómo ejecutar

1) Backend (puerto 5000):

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --port 5000
```

2) faceRecord (puerto 8000):

```bash
cd faceRecord
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
python api.py
```

Para la interfaz de escritorio de captura/entrenamiento: `python gui.py`.

3) Frontend (puerto 5173):

```bash
cd frontend
npm ci
npm run dev             # http://localhost:5173
```

Las URLs de los servicios están fijas en el código del frontend: la cámara apunta a `http://localhost:8000` (`src/features/cameraView`) y el resto a `http://localhost:5000`.

## Pruebas y estado

- Sin pruebas automatizadas. `faceRecord/test.py` y `faceRecord/test_camera.py` son scripts manuales para detectar cámaras, no una suite.
- Verificado el 2026-12-18: `npm ci` + `npm run build` del frontend OK y los archivos Python compilan (`compileall`). No se ejecutó el reconocimiento facial (requiere cámara, modelos y Supabase).
- `npm run lint` del frontend reporta 6 errores de variables sin usar.
- Los `requirements.txt` están en UTF-16; pip los lee, pero algunos editores pueden mostrarlos raros.
- CORS abierto (`allow_origins=["*"]`) en el backend: útil en local, conviene restringirlo en producción.
