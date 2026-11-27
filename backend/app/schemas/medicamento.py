from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class Presentacion(BaseModel):
    cn: str | None = None
    nombre: str | None = None
    estado: str | None = None
    comercializado: bool | None = None


class Medicamento(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    nregistro: str | None = None
    nombre: str | None = None
    principios_activos: str | None = None
    laboratorio: str | None = None
    estado: str | None = None
    comercializado: bool | None = None
    requiere_receta: bool | None = None
    afecta_conduccion: bool | None = None
    triangulo_negro: bool | None = None
    prospecto_url: HttpUrl | None = None
    ficha_tecnica_url: HttpUrl | None = None
    presentaciones: list[Presentacion] = Field(default_factory=list)


class MedicamentoSearchResponse(BaseModel):
    items: list[Medicamento]
