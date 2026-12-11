"""Read the company's declared scope and fixed date from its JSON profile."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from unicodedata import normalize


_COMPANY = ("company", "company_name", "organization", "organization_name", "empresa", "nombre_empresa", "organizacion", "name", "nombre")
_BRANDS = ("brands", "card_brands", "card_networks", "schemes", "supported_brands", "active_brands", "marcas", "marcas_activas", "redes", "esquemas")
_ROLES = ("roles", "role", "company_roles", "company_role", "participant_roles", "roles_empresa", "rol", "rol_empresa")
_COUNTRIES = ("countries", "countries_in_footprint", "country_codes", "operating_countries", "markets", "paises", "paises_en_operacion", "paises_operacion", "mercados")
_SYSTEMS = ("systems", "platforms", "technology_systems", "tech_stack", "stack", "sistemas", "plataformas", "sistemas_tecnologicos")
_REFERENCE = ("reference_date", "fecha_referencia", "fecha_referencia_mandatos", "as_of_date")
_NESTED = ("company", "empresa", "organization", "organizacion", "profile", "perfil", "footprint", "operations", "operaciones", "operating_footprint", "presencia", "alcance")
_LABELS = ("name", "nombre", "label", "value", "valor", "id", "code", "codigo")
_ACTIVE = ("active", "enabled", "supported", "in_scope", "activo", "habilitado", "aplica")
_BRAND_LABELS = ("brand", "scheme", "network", "marca", "red") + _LABELS
_ROLE_LABELS = ("role", "rol") + _LABELS
_COUNTRY_LABELS = ("iso2", "iso_alpha2", "alpha2", "iso", "country_code", "code", "codigo", "country", "pais") + _LABELS
_SYSTEM_LABELS = ("system", "platform", "sistema", "plataforma") + _LABELS


class ProfileError(ValueError):
    """A company profile is missing required data or has an invalid shape."""


@dataclass(frozen=True)
class BrandScope:
    brand: str
    roles: tuple[str, ...] | None = None
    countries: tuple[str, ...] | None = None
    systems: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Profile:
    reference_date: date | None
    company: str
    brands: tuple[str, ...] | None
    roles: tuple[str, ...] | None
    countries: tuple[str, ...] | None
    systems: tuple[str, ...] | None
    brand_scopes: tuple[BrandScope, ...] = ()


def load_profile(path: Path) -> Profile:
    """Preserve the distinction between undeclared scope and an empty scope."""

    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise ProfileError(f"No se puede leer el perfil {path}: {exc}") from exc
    except UnicodeError as exc:
        raise ProfileError("El perfil debe estar codificado en UTF-8.") from exc
    except json.JSONDecodeError as exc:
        raise ProfileError(f"Perfil JSON inválido en la línea {exc.lineno}, columna {exc.colno}.") from exc
    if not isinstance(data, dict):
        raise ProfileError("El perfil debe ser un objeto JSON.")

    sources = _profile_sources(data)
    reference = _pick(sources, _REFERENCE)
    if not isinstance(reference, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", reference):
        raise ProfileError("El perfil necesita reference_date con el formato ISO YYYY-MM-DD.")
    try:
        reference_date = date.fromisoformat(reference)
    except ValueError as exc:
        raise ProfileError(f"La fecha de referencia no es válida: {reference}.") from exc

    company_value = _pick(sources, _COMPANY)
    company = _label(company_value, ("company_name", "nombre_empresa") + _LABELS)
    brands_value = _pick(sources, _BRANDS)
    countries_value = _pick(sources, _COUNTRIES)
    if countries_value is None:
        footprint = _pick(sources, ("footprint", "market_footprint", "presencia_geografica"))
        if isinstance(footprint, (list, str)):
            countries_value = footprint

    return Profile(
        reference_date=reference_date,
        company=company or "",
        brands=_values(brands_value, _BRAND_LABELS, "brands"),
        roles=_values(_pick(sources, _ROLES), _ROLE_LABELS, "roles"),
        countries=_values(countries_value, _COUNTRY_LABELS, "countries"),
        systems=_values(_pick(sources, _SYSTEMS), _SYSTEM_LABELS, "systems"),
        brand_scopes=_brand_scopes(brands_value),
    )


def _profile_sources(data: dict[str, Any]) -> list[dict[str, Any]]:
    sources = [_normalized(data)]
    # Accept an explicit company/profile envelope and its declared scope containers.
    parents = sources[:]
    for _ in range(2):
        children = [
            _normalized(parent[key])
            for parent in parents
            for key in _NESTED
            if isinstance(parent.get(key), dict)
        ]
        sources.extend(children)
        parents = children
    return sources


def _normalized(data: dict[str, Any]) -> dict[str, Any]:
    fields = {}
    for key, value in data.items():
        ascii_key = normalize("NFKD", key).encode("ascii", "ignore").decode("ascii")
        snake_key = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", ascii_key)
        normalized_key = re.sub(r"[^a-z0-9]+", "_", snake_key.casefold()).strip("_")
        fields[normalized_key] = value
    return fields


def _pick(sources: list[dict[str, Any]], aliases: tuple[str, ...]) -> Any:
    for source in sources:
        for alias in aliases:
            if alias in source:
                return source[alias]
    return None


def _label(value: Any, aliases: tuple[str, ...]) -> str | None:
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, dict):
        fields = _normalized(value)
        for key in aliases:
            label = fields.get(key)
            if isinstance(label, str) and label.strip():
                return label.strip()
    return None


def _enabled(details: Any) -> bool:
    if isinstance(details, bool):
        return details
    if isinstance(details, dict):
        return _pick([_normalized(details)], _ACTIVE) is not False
    return True


def _entries(value: Any, labels: tuple[str, ...], field: str) -> list[tuple[str, Any]]:
    if isinstance(value, dict) and _label(value, labels) is None:
        return [(name.strip(), details) for name, details in value.items() if name.strip()]

    entries = []
    for entry in value if isinstance(value, list) else [value]:
        name = _label(entry, labels)
        if name is None:
            raise ProfileError(f"Cada valor de {field} necesita un nombre o código explícito.")
        entries.append((name, entry))
    return entries


def _values(value: Any, labels: tuple[str, ...], field: str) -> tuple[str, ...] | None:
    if value is None:
        return None
    names = {}
    for name, details in _entries(value, labels, field):
        if _enabled(details):
            names.setdefault(name.casefold(), name)
    return tuple(names.values())


def _brand_scopes(brands: Any) -> tuple[BrandScope, ...]:
    if brands is None:
        return ()
    scopes = []
    for brand, details in _entries(brands, _BRAND_LABELS, "brands"):
        if not isinstance(details, dict) or not _enabled(details):
            continue
        sources = _profile_sources(details)
        roles = _values(_pick(sources, _ROLES), _ROLE_LABELS, f"roles de {brand}")
        countries = _values(_pick(sources, _COUNTRIES), _COUNTRY_LABELS, f"countries de {brand}")
        systems = _values(_pick(sources, _SYSTEMS), _SYSTEM_LABELS, f"systems de {brand}")
        if any(value is not None for value in (roles, countries, systems)):
            scopes.append(BrandScope(brand, roles, countries, systems))
    return tuple(scopes)
