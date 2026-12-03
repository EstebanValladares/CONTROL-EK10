# EK10

Arquitectura escalable de bajo costo en Google Cloud (sin Docker):

- **Frontend (`frontend/`):** Vue 3 + Vite + Tailwind CSS + Vue Router (lazy-loading por vista) + Pinia. Se compila a estáticos para Firebase Hosting.
- **Backend (`backend/`):** FastAPI + Uvicorn + Redis + ARQ Worker.
- **Big Data / Grafos / Hashes:** `polars` + `fastexcel` (calamine) + `xlsxwriter` (constant_memory) + `rustworkx` + `xxhash`.

## Desarrollo local

### 1. Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -e .
copy .env.example .env
uvicorn app.main:app --reload
```
En otra terminal (requiere Redis local):
```bash
cd backend
arq app.workers.arq_worker.WorkerSettings
```

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```

## Despliegue en VM Ubuntu (Google Cloud sin Docker)
1. Instalar `redis-server`, `nginx` y Python 3.12 en la VM.
2. Copiar los servicios de `deploy/systemd/` a `/etc/systemd/system/` y habilitarlos con `systemctl enable --now ek10-api ek10-worker`.
3. Configurar `deploy/nginx/ek10-api.conf` en `/etc/nginx/sites-available/` y activar SSL con `certbot`.
4. Compilar `frontend/` (`npm run build`) y subir `frontend/dist/` a **Firebase Hosting**.
