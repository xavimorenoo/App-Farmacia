import pytest
from fastapi.testclient import TestClient

from app.api import medicamentos
from app.main import app
from app.schemas.medicamento import Medicamento
from app.services.cima_client import CimaClientError


client = TestClient(app)


def test_health_returns_ok():
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_buscar_medicamentos_returns_items(monkeypatch):
    async def fake_buscar_medicamentos(
        nombre: str,
        comercializado: bool | None = None,
        receta: bool | None = None,
        laboratorio: str | None = None,
    ):
        assert nombre == "ibuprofeno"
        assert comercializado is None
        assert receta is None
        assert laboratorio is None
        return [
            Medicamento(
                nregistro="70039",
                nombre="IBUPROFENO CINFA 600 mg COMPRIMIDOS RECUBIERTOS CON PELICULA EFG",
                laboratorio="LABORATORIOS CINFA, S.A.",
                estado="Autorizado",
                comercializado=True,
                prospecto_url="https://cima.aemps.es/cima/dochtml/p/70039/Prospecto.html",
                ficha_tecnica_url="https://cima.aemps.es/cima/dochtml/ft/70039/FichaTecnica.html",
            )
        ]

    monkeypatch.setattr(medicamentos, "buscar_medicamentos", fake_buscar_medicamentos)

    response = client.get("/api/medicamentos/buscar", params={"nombre": " ibuprofeno "})

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["items"]) == 1
    assert payload["items"][0]["nregistro"] == "70039"
    assert payload["items"][0]["comercializado"] is True


def test_buscar_medicamentos_passes_filters(monkeypatch):
    async def fake_buscar_medicamentos(
        nombre: str,
        comercializado: bool | None = None,
        receta: bool | None = None,
        laboratorio: str | None = None,
    ):
        assert nombre == "ibuprofeno"
        assert comercializado is True
        assert receta is False
        assert laboratorio == "cinfa"
        return []

    monkeypatch.setattr(medicamentos, "buscar_medicamentos", fake_buscar_medicamentos)

    response = client.get(
        "/api/medicamentos/buscar",
        params={
            "nombre": "ibuprofeno",
            "comercializado": "true",
            "receta": "false",
            "laboratorio": "cinfa",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"items": []}


@pytest.mark.parametrize("params", [{}, {"nombre": ""}, {"nombre": "   "}])
def test_buscar_medicamentos_requires_nombre(params):
    response = client.get("/api/medicamentos/buscar", params=params)

    assert response.status_code == 422


def test_buscar_medicamentos_maps_cima_error(monkeypatch):
    async def fake_buscar_medicamentos(
        nombre: str,
        comercializado: bool | None = None,
        receta: bool | None = None,
        laboratorio: str | None = None,
    ):
        raise CimaClientError("No se ha podido conectar con CIMA/AEMPS.")

    monkeypatch.setattr(medicamentos, "buscar_medicamentos", fake_buscar_medicamentos)

    response = client.get("/api/medicamentos/buscar", params={"nombre": "ibuprofeno"})

    assert response.status_code == 502
    assert response.json()["detail"] == "No se ha podido conectar con CIMA/AEMPS."


def test_detalle_medicamento_returns_item(monkeypatch):
    async def fake_buscar_medicamento_por_nregistro(nregistro: str):
        assert nregistro == "70039"
        return Medicamento(
            nregistro="70039",
            nombre="IBUPROFENO CINFA 600 mg COMPRIMIDOS RECUBIERTOS CON PELICULA EFG",
            laboratorio="LABORATORIOS CINFA, S.A.",
            estado="Autorizado",
            comercializado=True,
            principios_activos="ibuprofeno",
            requiere_receta=True,
            afecta_conduccion=False,
            triangulo_negro=False,
        )

    monkeypatch.setattr(
        medicamentos,
        "buscar_medicamento_por_nregistro",
        fake_buscar_medicamento_por_nregistro,
    )

    response = client.get("/api/medicamentos/70039")

    assert response.status_code == 200
    assert response.json()["nregistro"] == "70039"
    assert response.json()["principios_activos"] == "ibuprofeno"
    assert response.json()["requiere_receta"] is True


def test_detalle_medicamento_returns_404(monkeypatch):
    async def fake_buscar_medicamento_por_nregistro(nregistro: str):
        return None

    monkeypatch.setattr(
        medicamentos,
        "buscar_medicamento_por_nregistro",
        fake_buscar_medicamento_por_nregistro,
    )

    response = client.get("/api/medicamentos/00000")

    assert response.status_code == 404
    assert response.json()["detail"] == "Medicamento no encontrado en CIMA/AEMPS."


def test_explicit_refresh_is_forwarded_to_cima(monkeypatch):
    async def search(_name, **options):
        assert options["refresh"] is True
        return []

    monkeypatch.setattr(medicamentos, "buscar_medicamentos", search)
    response = client.get("/api/medicamentos/buscar", params={"nombre": "prueba", "actualizar": True})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"


def test_overly_broad_search_requires_refinement(monkeypatch):
    from app.services.cima_client import CimaQueryError

    async def search(*args, **kwargs):
        raise CimaQueryError("Concreta la busqueda.")

    monkeypatch.setattr(medicamentos, "buscar_medicamentos", search)
    response = client.get("/api/medicamentos/buscar", params={"nombre": "a"})
    assert response.status_code == 422
    assert "Concreta" in response.json()["detail"]
