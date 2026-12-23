# Análisis técnico: Cómo hace EK10 las consultas de tarjetas a Aryve

**Archivo origen:** `backend/app/modules/ppto_kontrol/service.py`  
**Host destino:** `https://suite.ekloud.net:1445/Aryve`

---

## 1. Resumen de concurrencia y volumen

- **Hilos paralelos en escaneo (`SCAN_WORKERS`):** `15` (`ThreadPoolExecutor(max_workers=15)`).
- **Hilos paralelos en limpieza (`CLEAN_WORKERS`):** `5`.
- **Bloqueo global (`_SCAN_GLOBAL_LOCK`):** Solo permite **1 escaneo de obra a la vez** en todo el servidor (las peticiones concurrentes esperan su turno).
- **Sesión compartida (`_SESSION_CACHE`):** Reutiliza la cookie `.AspNet.ApplicationCookie` por usuario durante `1500` segundos (`25 min`) con `HTTPAdapter(pool_connections=15, pool_maxsize=15)`.
- **Caché de escaneo (`SCAN_CACHE_TTL_SECONDS`):** `0` (sin caché; cada escaneo consulta en vivo).
- **Caché de catálogo de obras (`_OBRAS_CACHE`):** `600` segundos (`10 min`).

### ¿Cuántas peticiones HTTP se disparan al escanear una obra de `N` tarjetas?
Ejemplo con `AOO-ENCINOS` (`979` tarjetas):
1. **1** `POST` de login (si la sesión no estaba en caché).
2. **1** `POST` para listar obras (si el catálogo expiró >10 min).
3. **1** `GET` para descargar el árbol WBS completo de la obra.
4. **`N` (`979`)** peticiones `POST GetBP/GetAll` — **1 por cada tarjeta**, ejecutadas en paralelo con **15 hilos**.
5. **`M` (`>= N`)** peticiones `GET GetSuministros` — **1 por cada fila/asignación** encontrada en cada tarjeta (si una tarjeta está fraccionada en 2 o 3 filas, hace 2 o 3 llamadas extra).

**Total estimado para 979 tarjetas:** ~**2,000+ peticiones HTTP** (`POST` + `GET` de solo lectura) en ráfaga usando 15 conexiones simultáneas.

---

## 2. Detalle exacto de cada petición

### Paso 1: Autenticación (`_get_aryve_session`)
- **Método y URL:** `POST https://suite.ekloud.net:1445/Aryve/kontrol/login/validate`
- **Body (`form-data`):** `{"username": user, "password": pwd, "returnUrl": "", "msj": ""}`
- **Timeout:** `20s`
- **Resultado:** Obtiene la cookie `.AspNet.ApplicationCookie`.

### Paso 2: Catálogo de obras (`listar_obras_vigentes_sync`)
- **Método y URL:** `POST https://suite.ekloud.net:1445/Aryve/base/scco/PresupuestosBase/GetBP/GetObras/`
- **Body (`JSON`):** `{"parametros": {}}`
- **Timeout:** `25s`

### Paso 3: Árbol WBS de la obra (`escanear_ppto_kontrol_sync`)
- **Método y URL:** `GET https://suite.ekloud.net:1445/Aryve/base/scco/PresupuestoKontrol/GetBP/GetWBS/{param}`
- **Codificación de `{param}`:** `base64(urlencode(json_compacto))` de:
  ```json
  {"idObra": 123, "idTipoWBS": 4, "filtros": null}
  ```
- **Headers extra:** `x-ek-page-id: PptoKontrol`, `content-type: application/json; charset=UTF-8`
- **Timeout:** `30s`
- **Resultado:** Devuelve `IdTabulador` y el árbol jerárquico donde se extraen todas las tarjetas (`id_wbs`).

### Paso 4: Asignaciones de cada tarjeta (`_evaluar_tarjeta`) — *15 hilos en paralelo*
- **Método y URL:** `POST https://suite.ekloud.net:1445/Aryve/base/scco/PresupuestoKontroTarjetasAsignacion/GetBP/GetAll`
- **Body (`JSON`):**
  ```json
  {"parametros": {"IdWBSTarjeta": 456789}}
  ```
- **Headers extra:** `x-ek-page-id: PptoKontrol`
- **Timeout:** `(10, 20)` (10s conexión, 20s lectura), con hasta 2 intentos.

### Paso 5: Suministros de cada asignación (`_evaluar_tarjeta`) — *15 hilos en paralelo*
Por cada fila devuelta en el Paso 4 que tenga `ID` (`id_asignacion`):
- **Método y URL:** `GET https://suite.ekloud.net:1445/Aryve/base/scco/PresupuestoKontroTarjetasAsignacion/Get/GetSuministros/{param}`
- **Codificación de `{param}`:** `base64(urlencode(json_compacto))` de:
  ```json
  {
    "param0": id_asignacion,
    "param1": id_tipo_kontrol,
    "param2": true,
    "param3": id_wbs,
    "param4": id_tabulador,
    "param6": 1
  }
  ```
- **Headers extra:** `x-ek-page-id: PptoKontrol`, `content-type: application/json; charset=UTF-8`
- **Timeout:** `(10, 20)`, con hasta 2 intentos.

---

## 3. Headers comunes en todas las peticiones (`_base_headers`)

```json
{
  "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
  "Referer": "https://suite.ekloud.net:1445/Aryve/",
  "Accept": "application/json, text/plain, */*",
  "X-Requested-With": "XMLHttpRequest"
}
```
Además `session.verify = False` (no valida certificado TLS).

---

## 4. Posibles recomendaciones si el equipo de TI quiere suavizar la carga

1. **Reducir `SCAN_WORKERS`** de `15` a `3`–`5` hilos (o hacer las peticiones secuenciales con una pausa pequeña entre tarjetas).
2. **Agregar un pequeño `time.sleep(0.05)`** entre llamadas dentro de `_evaluar_tarjeta` para no saturar el pool de SQL Server / IIS en Aryve cuando la obra tiene ~1,000 tarjetas.
3. **Activar `SCAN_CACHE_TTL_SECONDS`** (por ejemplo `300` segundos) para evitar repetir escaneos idénticos seguidos.
