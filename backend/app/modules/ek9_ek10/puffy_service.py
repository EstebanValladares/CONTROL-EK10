"""Integración con Puffy Web para preparar y confirmar requisiciones EK10."""
import json
import os
from pathlib import Path
import re
import threading
import time
from typing import Any

import httpx

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_FOLIOS_FIJOS_PATH = _BACKEND_DIR / "data" / "ek9_ek10_folios_fijos.json"
_lock = threading.Lock()


class PuffyService:
    """Cliente HTTP para preparar/confirmar requisiciones en Puffy y persistir folios fijados."""

    _cookies: dict[str, str] = {}

    @classmethod
    def _config(cls) -> dict[str, str]:
        return {
            "base_url": os.getenv("PUFFY_URL", "http://34.51.46.13/puffy").rstrip("/"),
            "usuario": os.getenv("PUFFY_USER", "yeudiel.esteban").strip(),
            "clave": os.getenv("PUFFY_PASS", "uDFkmJWaa4abQ56").strip(),
        }

    @classmethod
    def _headers(cls, base_url: str) -> dict[str, str]:
        origin = base_url.split("/puffy")[0] if "/puffy" in base_url else base_url
        return {
            "X-Puffy": "1",
            "Origin": origin,
            "Referer": f"{base_url}/",
        }

    @classmethod
    async def _asegurar_sesion(cls, client: httpx.AsyncClient, force_login: bool = False) -> None:
        cfg = cls._config()
        headers = cls._headers(cfg["base_url"])

        if cls._cookies and not force_login:
            client.cookies.update(cls._cookies)
            try:
                chk = await client.get(f"{cfg['base_url']}/api/yo", headers=headers, timeout=8.0)
                if chk.status_code == 200:
                    return
            except Exception:
                pass

        client.cookies.clear()
        res = await client.post(
            f"{cfg['base_url']}/api/entrar",
            json={"usuario": cfg["usuario"], "clave": cfg["clave"]},
            headers=headers,
            timeout=15.0,
        )
        if res.status_code != 200:
            raise RuntimeError(f"No se pudo iniciar sesión en Puffy (HTTP {res.status_code}).")
        cls._cookies = dict(client.cookies)

    @classmethod
    def extraer_folio(cls, texto: str, obra: str = "") -> str:
        if not texto:
            return ""
        obra_clean = re.sub(r"[^A-Z0-9]", "", str(obra or "").upper())
        if obra_clean:
            m = re.search(rf"\b({re.escape(obra_clean)}-\d{{5,}})\b", texto, re.IGNORECASE)
            if m:
                return m.group(1).upper()
        m = re.search(r"\b([A-Z0-9]{2,6}-\d{5,})\b", texto, re.IGNORECASE)
        return m.group(1).upper() if m else ""

    @classmethod
    def extraer_faltantes_verificado(
        cls,
        texto: str,
        items: list[dict[str, Any]] | None = None,
    ) -> str:
        """Resume en formato legible los faltantes cuando Puffy rechaza por saldo insuficiente."""
        if not texto:
            return ""

        txt_low = texto.lower()
        keywords_rechazo = (
            "falta", "insuficiente", "sin saldo", "no hay", "no cuenta",
            "no alcanza", "disponible", "excede", "supera", "no se puede",
            "no es posible", "sin cantidad", "agotado", "cero",
            "sin pasar", "no se guard", "ampliar el presupuesto", "solo queda",
        )
        if not any(k in txt_low for k in keywords_rechazo):
            return ""

        def _to_float(raw: str) -> float | None:
            try:
                return float(str(raw).replace(",", "").strip())
            except Exception:
                return None

        mapa_cant: dict[str, float] = {}
        for it in (items or []):
            cod = re.sub(r"\.0+$", "", str(it.get("insumo") or "").strip())
            c = _to_float(str(it.get("cantidad") or 0))
            if cod and c is not None:
                mapa_cant[cod] = c

        partes: list[str] = []
        vistos: set[str] = set()

        for seg in re.split(r"[\n;]+", texto):
            seg_clean = seg.strip()
            if not seg_clean:
                continue
            codigos = re.findall(r"(?<!\.)\b(\d{5,10})\b", seg_clean)
            for cod in codigos:
                if cod in vistos:
                    continue
                falta_val: float | None = None
                m_falta = re.search(
                    r"(?:falta(?:n|nte)?|faltan)\s*[:=]?\s*([\d,]+(?:\.\d+)?)",
                    seg_clean,
                    re.IGNORECASE,
                )
                if m_falta:
                    falta_val = _to_float(m_falta.group(1))
                else:
                    m_sol = re.search(
                        r"(?:solicitad[ao]s?|pides?|requerid[ao]s?)\s*[:=]?\s*([\d,]+(?:\.\d+)?)",
                        seg_clean,
                        re.IGNORECASE,
                    )
                    m_disp = re.search(
                        r"(?:disponible|saldo|hay|cuenta\s+con|(?:solo\s+)?quedan?|restan?|libres?)\s*[:=]?\s*([\d,]+(?:\.\d+)?)",
                        seg_clean,
                        re.IGNORECASE,
                    )
                    if m_sol and m_disp:
                        sol = _to_float(m_sol.group(1))
                        disp = _to_float(m_disp.group(1))
                        if sol is not None and disp is not None and sol > disp:
                            falta_val = sol - disp
                    elif m_disp and cod in mapa_cant:
                        disp = _to_float(m_disp.group(1))
                        if disp is not None and mapa_cant[cod] > disp:
                            falta_val = mapa_cant[cod] - disp

                if falta_val is None and cod in mapa_cant:
                    falta_val = mapa_cant[cod]

                if falta_val is not None and falta_val > 0:
                    partes.append(f"{cod} falta {falta_val:.2f}")
                    vistos.add(cod)

        if partes:
            return "SIN REQUISICION: " + "; ".join(partes)
        resumen = re.sub(r"\s+", " ", texto).strip()
        return f"SIN REQUISICION: {resumen[:220]}"

    @classmethod
    async def preparar_requisicion(
        cls,
        obra: str,
        items: list[dict[str, Any]],
        contratacion: str = "MARY EK9_1",
        solicitante: str = "Yeudiel Esteban Richard Pérez",
        texto_libre: str | None = None,
    ) -> dict[str, Any]:
        """Envía los insumos marcados o un texto libre a Puffy para preparar una requisición EK10."""
        obra_clean = str(obra or "EY0").strip().upper()
        texto_custom = str(texto_libre or "").strip()

        if texto_custom:
            texto_prompt = texto_custom
        else:
            if not items:
                raise ValueError("Marca al menos un insumo o escribe un texto libre antes de enviar a Puffy.")

            lineas = [
                "puedes hacer una requisicion",
                f"Obra: {obra_clean}, contratación {contratacion} y a nombre de {solicitante}",
            ]
            for it in items:
                insumo = re.sub(r"\.0+$", "", str(it.get("insumo") or "").strip())
                cant = it.get("cantidad")
                partida = str(it.get("partida") or "").strip()
                if not insumo:
                    continue
                if partida:
                    lineas.append(f"{insumo}, {cant}, {partida}")
                else:
                    lineas.append(f"{insumo}, {cant}")

            if len(lineas) <= 2:
                raise ValueError("Los insumos seleccionados no tienen clave válida.")

            texto_prompt = "\n".join(lineas)
        cfg = cls._config()
        headers = cls._headers(cfg["base_url"])

        async with httpx.AsyncClient(timeout=60.0) as client:
            await cls._asegurar_sesion(client)
            res = await client.post(
                f"{cfg['base_url']}/api/chat",
                json={"texto": texto_prompt},
                headers=headers,
            )
            if res.status_code == 401:
                await cls._asegurar_sesion(client, force_login=True)
                res = await client.post(
                    f"{cfg['base_url']}/api/chat",
                    json={"texto": texto_prompt},
                    headers=headers,
                )

        if res.status_code != 200:
            raise RuntimeError(f"Error consultando Puffy (HTTP {res.status_code}): {res.text[:250]}")

        data = res.json()
        respuesta = data.get("respuesta") or ""
        acciones = data.get("acciones") or []
        accion_pendiente = next(
            (a for a in acciones if a.get("estado") == "pendiente" or a.get("id")),
            None,
        )
        accion_id = accion_pendiente.get("id") if accion_pendiente else None
        folio_tentativo = cls.extraer_folio(respuesta, obra_clean)
        verificado_sugerido = ""
        if not accion_id and not folio_tentativo:
            verificado_sugerido = cls.extraer_faltantes_verificado(respuesta, items=items)

        return {
            "ok": True,
            "prompt_enviado": texto_prompt,
            "respuesta": respuesta,
            "accion_id": accion_id,
            "accion": accion_pendiente,
            "folio_tentativo": folio_tentativo,
            "verificado_aryve_sugerido": verificado_sugerido,
        }

    @classmethod
    async def confirmar_requisicion(cls, accion_id: Any, obra: str = "") -> dict[str, Any]:
        """Confirma en Puffy la acción pendiente y retorna el folio definitivo."""
        if not accion_id:
            raise ValueError("No hay una acción pendiente de Puffy para confirmar.")

        cfg = cls._config()
        headers = cls._headers(cfg["base_url"])
        url = f"{cfg['base_url']}/api/acciones/{accion_id}/confirmar"

        async with httpx.AsyncClient(timeout=60.0) as client:
            await cls._asegurar_sesion(client)
            res = await client.post(url, json={"seleccion": None}, headers=headers)
            if res.status_code == 401:
                await cls._asegurar_sesion(client, force_login=True)
                res = await client.post(url, json={"seleccion": None}, headers=headers)

        if res.status_code != 200:
            try:
                err_json = res.json()
                msg = err_json.get("error") or err_json.get("detail") or err_json.get("mensaje") or res.text
            except Exception:
                msg = res.text
            raise RuntimeError(f"Puffy no pudo confirmar la requisición (HTTP {res.status_code}): {msg}")

        data = res.json()
        texto_completo = json.dumps(data, ensure_ascii=False)
        folio = (
            data.get("folio")
            or data.get("Folio")
            or cls.extraer_folio(
                f"{data.get('respuesta') or ''} {data.get('mensaje') or ''} {texto_completo}",
                obra,
            )
        )
        return {
            "ok": True,
            "folio": str(folio or "").strip(),
            "respuesta": data.get("respuesta") or data.get("mensaje") or "Requisición confirmada en Puffy.",
            "raw": data,
        }

    @classmethod
    def cargar_folios_fijos(cls) -> dict[str, dict[str, Any]]:
        with _lock:
            if not _FOLIOS_FIJOS_PATH.exists():
                return {}
            try:
                data = json.loads(_FOLIOS_FIJOS_PATH.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
            except Exception:
                return {}

    @classmethod
    def guardar_folio_fijo(
        cls,
        cc: str,
        numero: int,
        folio: str | None = None,
        oc: str | None = None,
        requi_fija: bool | None = None,
    ) -> None:
        if folio is None and oc is None:
            return
        key = f"{str(cc or 'EY0').strip().upper()}_{int(numero)}"
        with _lock:
            data: dict[str, Any] = {}
            if _FOLIOS_FIJOS_PATH.exists():
                try:
                    loaded = json.loads(_FOLIOS_FIJOS_PATH.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        data = loaded
                except Exception:
                    data = {}

            prev = data.get(key) or {}
            nuevo_folio = prev.get("folio", "") if folio is None else str(folio).strip().upper()
            nueva_oc = prev.get("oc", "") if oc is None else str(oc).strip().upper()
            es_fija = prev.get("requi_fija", False) if requi_fija is None else bool(requi_fija)

            data[key] = {
                "cc": str(cc or "EY0").strip().upper(),
                "numero": int(numero),
                "folio": nuevo_folio,
                "oc": nueva_oc,
                "requi_fija": es_fija,
                "actualizado": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            _FOLIOS_FIJOS_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = _FOLIOS_FIJOS_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, _FOLIOS_FIJOS_PATH)
