"""Contrato de salida del enunciado y verificación de los reportes guardados."""

from datetime import date
from hashlib import sha256
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator


class _Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Penalty(_Strict):
    stated: bool
    text: str | None


class Question(_Strict):
    question: str
    ask_to: str


class Citation(_Strict):
    claim: str
    quote: str

    @field_validator("quote")
    @classmethod
    def bounded_quote(cls, quote: str) -> str:
        if not 0 < len(quote.split()) <= 25:
            raise ValueError("La cita debe tener entre 1 y 25 palabras.")
        return quote


class Mandate(_Strict):
    mandate_id: str
    brand: str | None
    title: str | None
    effective_date: str | None
    days_to_effective: int | None
    audience: list[str]
    is_mandated: bool
    applies_to_company: Literal["yes", "no", "partial", "pending"]
    applies_reason: str
    countries_in_footprint: list[str]
    systems_impacted: list[str]
    penalty: Penalty
    alert_level: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
    alert_reason: str
    discrepancies: list[str]
    open_questions: list[Question]
    evidence: list[Citation]
    recommended_actions: list[str]

    @field_validator("effective_date")
    @classmethod
    def iso_date(cls, value: str | None) -> str | None:
        if value is not None and date.fromisoformat(value).isoformat() != value:
            raise ValueError("La fecha debe tener formato ISO YYYY-MM-DD.")
        return value


def validate_records(records, *, without_reference: bool = False) -> None:
    if not isinstance(records, list):
        raise ValueError("mandatos.json debe contener una lista.")
    for index, record in enumerate(records, 1):
        try:
            validated = Mandate.model_validate(record)
        except ValidationError:
            raise ValueError(f"El mandato {index} no cumple el contrato de 18 campos y citas de hasta 25 palabras.") from None
        if (validated.effective_date is None and validated.days_to_effective is not None
                or not without_reference and validated.effective_date is not None and validated.days_to_effective is None):
            raise ValueError(f"El mandato {index} tiene valores de vigencia incompletos.")
        if validated.penalty.stated != bool(validated.penalty.text):
            raise ValueError(f"El mandato {index} no tiene una penalización coherente con su importe.")


def records_digest(records: list[dict]) -> str:
    payload = json.dumps(records, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()
