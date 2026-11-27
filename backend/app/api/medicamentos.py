from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies import current_user
from app.schemas.medicamento import Medicamento, MedicamentoSearchResponse
from app.services.cima_client import (
    CimaClientError,
    CimaQueryError,
    buscar_medicamento_por_nregistro,
    buscar_medicamentos,
)


router = APIRouter(dependencies=[Depends(current_user)])


@router.get("/buscar", response_model=MedicamentoSearchResponse)
async def buscar(
    nombre: Annotated[
        str,
        Query(
            min_length=1,
            max_length=200,
            description="Nombre del medicamento a buscar en CIMA/AEMPS.",
            examples=["ibuprofeno"],
        ),
    ],
    comercializado: Annotated[
        bool | None,
        Query(description="Filtra por medicamentos comercializados cuando se informa."),
    ] = None,
    receta: Annotated[
        bool | None,
        Query(description="Filtra por medicamentos que requieren receta cuando se informa."),
    ] = None,
    laboratorio: Annotated[
        str | None,
        Query(description="Filtra por laboratorio titular con coincidencia parcial."),
    ] = None,
    actualizar: bool = False,
) -> MedicamentoSearchResponse:
    nombre_limpio = nombre.strip()
    if not nombre_limpio:
        raise HTTPException(
            status_code=422,
            detail="El parametro 'nombre' no puede estar vacio.",
        )

    try:
        options = {"refresh": True} if actualizar else {}
        items = await buscar_medicamentos(
            nombre_limpio,
            comercializado=comercializado,
            receta=receta,
            laboratorio=laboratorio,
            **options,
        )
    except CimaQueryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except CimaClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    return MedicamentoSearchResponse(items=items)


@router.get("/{nregistro}", response_model=Medicamento)
async def detalle(nregistro: str, actualizar: bool = False) -> Medicamento:
    nregistro_limpio = nregistro.strip()
    if not nregistro_limpio:
        raise HTTPException(
            status_code=422,
            detail="El parametro 'nregistro' no puede estar vacio.",
        )

    try:
        options = {"refresh": True} if actualizar else {}
        medicamento = await buscar_medicamento_por_nregistro(nregistro_limpio, **options)
    except CimaClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    if medicamento is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medicamento no encontrado en CIMA/AEMPS.",
        )

    return medicamento
