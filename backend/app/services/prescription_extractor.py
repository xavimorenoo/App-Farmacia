import re
import unicodedata

from app.schemas.receta import PrescriptionItemDraft


FIELD_PATTERNS = {
    "nombre_medicamento": re.compile(
        r"^(?:medicamento|farmaco|fármaco|producto)\s*[:\-]\s*(?P<value>.+)$",
        re.IGNORECASE,
    ),
    "dosis": re.compile(r"^(?:dosis|dosificacion|dosificación)\s*[:\-]\s*(?P<value>.+)$", re.IGNORECASE),
    "frecuencia": re.compile(r"^(?:frecuencia|pauta)\s*[:\-]\s*(?P<value>.+)$", re.IGNORECASE),
    "duracion": re.compile(r"^(?:duracion|duración|durante)\s*[:\-]\s*(?P<value>.+)$", re.IGNORECASE),
    "instrucciones": re.compile(
        r"^(?:instrucciones|indicaciones|observaciones)\s*[:\-]\s*(?P<value>.+)$",
        re.IGNORECASE,
    ),
}

DOSE_INLINE_PATTERN = re.compile(r"\b\d+(?:[,.]\d+)?\s*(?:mg|g|mcg|µg|ml|ui|%)\b", re.IGNORECASE)
FREQUENCY_INLINE_PATTERN = re.compile(
    r"\b(?:cada\s+\d+\s*(?:h|horas)|\d+\s+veces\s+al\s+dia|una\s+vez\s+al\s+dia|"
    r"\d+\s+veces\s+al\s+día|una\s+vez\s+al\s+día|dos\s+veces\s+al\s+día|"
    r"tres\s+veces\s+al\s+dia|tres\s+veces\s+al\s+día)\b",
    re.IGNORECASE,
)
DURATION_INLINE_PATTERN = re.compile(
    r"\b(?:durante\s+)?\d+\s*(?:dias|días|semanas|meses)\b",
    re.IGNORECASE,
)
METADATA_LINE_PATTERN = re.compile(
    r"^(?:paciente|fecha|receta|medico|médico|dni|nif|sip|hospital|centro|concentracion|concentración|composicion|composición|presentacion|presentación|envase|principio activo)\s*[:\-]",
    re.IGNORECASE,
)


def extract_prescription_items(ocr_text: str) -> list[PrescriptionItemDraft]:
    lines = [_clean_line(line) for line in ocr_text.splitlines()]
    lines = [line for line in lines if line]

    blocks: list[list[str]] = []
    current: list[str] = []
    has_name = False
    for line in lines:
        name = FIELD_PATTERNS["nombre_medicamento"].search(line) or _inline_medicine_name(line)
        if name and has_name:
            blocks.append(current)
            current = []
        current.append(line)
        has_name = has_name or bool(name)
    if current:
        blocks.append(current)
    return [_extract_block(block) for block in blocks] or [PrescriptionItemDraft(confidence=0)]


def _extract_block(lines: list[str]) -> PrescriptionItemDraft:
    lines = [line for line in lines if not METADATA_LINE_PATTERN.search(line)]
    item_data: dict[str, str | None] = {}
    ambiguous_fields: set[str] = set()
    body_lines: list[str] = []
    for line in lines:
        named = False
        for field, pattern in FIELD_PATTERNS.items():
            match = pattern.search(line)
            if match:
                value = _clean_line(match.group("value"))
                if field in ambiguous_fields or (item_data.get(field) and item_data[field] != value):
                    item_data[field] = None
                    ambiguous_fields.add(field)
                else:
                    item_data[field] = value
                named = named or field == "nombre_medicamento"
        inline_name = _inline_medicine_name(line) if not named else None
        if inline_name:
            item_data.setdefault("nombre_medicamento", inline_name)
        if not named and not inline_name:
            body_lines.append(line)

    joined_text = " ".join(lines)
    item_data.setdefault("dosis", _first_match(DOSE_INLINE_PATTERN, " ".join(body_lines)))
    item_data.setdefault("frecuencia", _first_match(FREQUENCY_INLINE_PATTERN, joined_text))
    item_data.setdefault("duracion", _first_match(DURATION_INLINE_PATTERN, joined_text))

    if "instrucciones" not in item_data:
        item_data["instrucciones"] = _guess_instructions(body_lines)

    item_data = {
        key: value
        for key, value in item_data.items()
        if value and len(value) <= (5000 if key == "instrucciones" else 300)
    }
    confidence = _calculate_confidence(item_data)
    return PrescriptionItemDraft(**item_data, confidence=confidence)


def _clean_line(value: str) -> str:
    value = re.sub(r"^(?:\d+[.)]|[-*])\s+", "", unicodedata.normalize("NFC", value).strip())
    return re.sub(r"\s+", " ", value).strip(" .;\t")


def _first_match(pattern: re.Pattern, text: str) -> str | None:
    match = pattern.search(text)
    return _clean_line(match.group(0)) if match else None


def _inline_medicine_name(line: str) -> str | None:
    if any(pattern.search(line) for pattern in FIELD_PATTERNS.values()):
        return None
    if re.match(
        r"^(?:paciente|fecha|receta|medico|médico|dni|nif|sip|hospital|centro|tomar|administrar|aplicar|durante|cada)\b",
        line,
        re.IGNORECASE,
    ):
        return None
    match = DOSE_INLINE_PATTERN.search(line)
    if not match or ":" in line[: match.start()] or not re.search(r"[^\W\d_]", line[: match.start()], re.UNICODE):
        return None
    return _clean_line(line[: match.end()])


def _guess_instructions(lines: list[str]) -> str | None:
    for line in lines:
        if re.match(r"^(?:tomar|administrar|aplicar|antes|despues|después)\b", line, re.IGNORECASE):
            return line
    return None


def _calculate_confidence(item_data: dict[str, str | None]) -> float:
    fields = ("nombre_medicamento", "dosis", "frecuencia", "duracion", "instrucciones")
    detected = sum(1 for field in fields if item_data.get(field))
    return round(detected / len(fields), 2)
