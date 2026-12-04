from pydantic import BaseModel, Field


class PosicionOut(BaseModel):
    clave: str
    nombre: str
    padre: str = ""
    estatus: str = "ACTIVO"
    area: str = ""


class PosicionCreateRequest(BaseModel):
    clave: str = Field(..., min_length=2, max_length=50)
    nombre: str = Field(..., min_length=2, max_length=150)
    categoria: str = Field(default="", max_length=150)
    padre: str = Field(default="", max_length=100)
    estatus: str = Field(default="ACTIVO")
    solo_local: bool = False


class PosicionesListResponse(BaseModel):
    posiciones: list[PosicionOut]
    ultima_clave: str
    siguiente_clave: str


class UsuarioCreateRequest(BaseModel):
    nombres: str = Field(..., min_length=1, max_length=120)
    apellidos: str = Field(..., min_length=1, max_length=120)
    correo_clave: str = Field(..., min_length=3, max_length=150)
    posicion: str = Field(default="", max_length=150)
    guardar_produccion: bool = True


class AltaCompletaRequest(BaseModel):
    posicion: PosicionCreateRequest
    usuario: UsuarioCreateRequest


class ClasificadoresPlantillaResponse(BaseModel):
    puesto: str
    area: str = ""
    total: int = 0
    resumen: dict[str, int] = {}


class AsignarClasificadoresRequest(BaseModel):
    id_aryve: str = Field(..., min_length=1, max_length=30)
    puesto: str = Field(..., min_length=2, max_length=150)


class UsuarioUpdateRequest(BaseModel):
    nombres: str | None = None
    apellidos: str | None = None
    posicion: str | None = None
    guardar_produccion: bool | None = None
    activo: bool | None = None


class UsuarioOut(BaseModel):
    id: str
    id_aryve: str = ""
    clave: str = ""
    nombres: str
    apellidos: str
    correo_clave: str
    posicion: str = ""
    posicion_clave: str = ""
    area: str = ""
    telefono: str = ""
    vigencia_fin: str = ""
    entorno: str = "PROD"
    activo: bool = True
    actualizado_en: str = ""


class SyncAryveResponse(BaseModel):
    ok: bool
    total_sincronizados: int
    actualizado_en: str


class CrearAryveJobResponse(BaseModel):
    job_id: str
    status: str
