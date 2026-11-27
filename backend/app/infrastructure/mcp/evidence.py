from datetime import UTC, datetime
from urllib.parse import urlencode
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.domain.assistant.evidence import Evidence
from app.schemas.medicamento import Medicamento
from app.schemas.treatment import Dose, Treatment
from app.services.cima_urls import is_official_document_url


def _text(value, limit=3000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("Invalid evidence field")
    if any(ord(c) < 32 and c not in "\n\t\r" for c in value):
        raise ValueError("Invalid evidence control")
    return value.strip()


def _entry(kind, title, text, url, label):
    return Evidence(uuid4().hex, kind, _text(title, 350), _text(text, 8000), url, label, datetime.now(UTC).isoformat())


def build_evidence(name: str, arguments: dict, result: dict, timezone: str) -> list[Evidence]:
    """Render typed scoped fields, never tool instructions or free-form sources."""
    data = result["data"]
    if name in {"get_upcoming_doses", "get_daily_schedule"}:
        if not isinstance(data, list) or len(data) > 1000:
            raise ValueError
        label = "Proximas tomas" if name == "get_upcoming_doses" else f"Agenda del {arguments['date']}"
        if not data:
            return [
                _entry(
                    "calendar", label, "No hay tomas en el rango consultado.", "/calendario", "Calendario confirmado"
                )
            ]
        values = []
        statuses = {"pending": "Pendiente", "missed": "Atrasada", "taken": "Tomada", "skipped": "Omitida"}
        for raw in data[:20]:
            dose = Dose.model_validate(raw)
            if dose.scheduled_at.tzinfo is None:
                raise ValueError
            instant = dose.scheduled_at.astimezone(ZoneInfo(timezone))
            text = f"Fecha y hora: {instant:%d/%m/%Y %H:%M} ({timezone})\n"
            text += f"Dosis confirmada: {_text(dose.dosage_text, 300)}\nEstado: {statuses[dose.status.value]}"
            if dose.instructions:
                text += f"\nInstrucciones introducidas por ti: {_text(dose.instructions)}"
            values.append(
                _entry("calendar", _text(dose.medicine_name, 300), text, "/calendario", "Calendario confirmado")
            )
        return values
    if name in {"get_treatment", "get_active_treatments"}:
        rows = [data] if name == "get_treatment" else data
        if not isinstance(rows, list) or len(rows) > 1000:
            raise ValueError
        if not rows:
            return [
                _entry(
                    "calendar",
                    "Tratamientos",
                    "No hay tratamientos activos en la consulta.",
                    "/tratamientos",
                    "Pauta confirmada",
                )
            ]
        values = []
        for row in rows[:20]:
            item = Treatment.model_validate(row)
            text = f"Dosis confirmada: {_text(item.dosage_text, 300)}\nDesde {item.start_date:%d/%m/%Y} hasta {item.end_date:%d/%m/%Y}\n"
            status = {"active": "Activo", "paused": "Pausado", "completed": "Completado", "cancelled": "Cancelado"}[
                item.status.value
            ]
            text += f"Estado registrado: {status}\nZona de la pauta: {item.timezone}"
            if item.frequency_type.value == "every_hours" and item.frequency_value is not None:
                text += f"\nIntervalo confirmado: {item.frequency_value} horas"
            if item.frequency_type.value == "times_per_day" and item.times_per_day is not None:
                text += f"\nTomas al dia confirmadas: {item.times_per_day}"
            if item.specific_times:
                text += f"\nHoras confirmadas: {', '.join(item.specific_times)}"
            if item.instructions:
                text += f"\nInstrucciones introducidas por ti: {_text(item.instructions)}"
            values.append(_entry("calendar", _text(item.medicine_name, 300), text, "/tratamientos", "Pauta confirmada"))
        return values
    if name in {"search_medicines", "get_medicine"}:
        rows = data if name == "search_medicines" else [data]
        if not isinstance(rows, list) or len(rows) > 10:
            raise ValueError
        values = []
        for raw in rows:
            medicine = Medicamento.model_validate(raw)
            registration = _text(medicine.nregistro, 40)
            if name == "get_medicine" and registration != arguments["nregistro"]:
                raise ValueError
            url = "https://cima.aemps.es/cima/publico/detalle.html?" + urlencode({"nregistro": registration})
            text = f"Numero de registro: {registration}"
            for label, value in (
                ("Laboratorio", medicine.laboratorio),
                ("Principios activos", medicine.principios_activos),
                ("Estado", medicine.estado),
            ):
                if value:
                    text += f"\n{label}: {_text(value, 1000)}"
            if medicine.comercializado is not None:
                text += "\nComercializado: " + ("Si" if medicine.comercializado else "No")
            for label, link in (("Prospecto", medicine.prospecto_url), ("Ficha tecnica", medicine.ficha_tecnica_url)):
                if link and is_official_document_url(str(link)):
                    text += f"\n{label}: {link}"
            values.append(_entry("catalog", _text(medicine.nombre, 300), text, url, "Catalogo CIMA/AEMPS"))
        return values
    if name == "get_official_document_excerpt":
        if (
            not isinstance(data, dict)
            or data.get("nregistro") != arguments["nregistro"]
            or data.get("document_type") != arguments["document_type"]
        ):
            raise ValueError
        url = _text(data.get("source_url"), 2000)
        if not is_official_document_url(url):
            raise ValueError
        sources = result.get("sources")
        if not isinstance(sources, list) or not any(
            s.get("url") == url and s.get("type") == "cima" for s in sources if isinstance(s, dict)
        ):
            raise ValueError
        excerpts = data.get("excerpts")
        if not isinstance(excerpts, list) or len(excerpts) > 5:
            raise ValueError
        title = f"{_text(data.get('medicine_name'), 300)} - {arguments['document_type']}"
        return [_entry("document", title, _text(excerpt), url, "Fragmento oficial CIMA/AEMPS") for excerpt in excerpts]
    raise ValueError
