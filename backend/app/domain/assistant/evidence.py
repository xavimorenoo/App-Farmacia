from dataclasses import asdict, dataclass
from typing import Literal


@dataclass(frozen=True)
class Evidence:
    id: str
    kind: Literal["calendar", "catalog", "document"]
    title: str
    text: str
    source_url: str
    source_label: str
    retrieved_at: str

    def to_dict(self) -> dict:
        return asdict(self)


class AssistantError(RuntimeError):
    """Only fixed, public messages may cross the assistant boundary."""


NO_EVIDENCE = (
    "No puedo confirmar esa informacion con los datos consultados del calendario "
    "o una fuente oficial de CIMA/AEMPS. Consulta a tu medico o farmaceutico."
)
READ_ONLY_NOTICE = (
    "Esta consulta no decide ni modifica tu pauta. Sigue siempre la pauta indicada por tu medico o farmaceutico."
)
