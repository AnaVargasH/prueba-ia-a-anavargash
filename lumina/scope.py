"""Contraste del alcance del documento con el perfil declarado."""

from dataclasses import dataclass
import re

from .facts import Evidence, Passage, normalized
from .profile import Profile


ROLE_TERMS = {
    "acquirer": r"acquir(?:ers?|ing (?:banks?|institutions?|members?|participants?|entities))|adquirentes?",
    "issuer": r"issuers?|issuing (?:banks?|institutions?|members?|entities)|emisores?",
    "payment facilitator": r"payment facilitators?|payfacs?|facilitadores? (?:de )?pagos?",
    "processor": r"(?:(?:transaction|payment|acquiring|issuer|issuing|third[- ]party) )?processors?|procesadores?",
    "merchant": r"merchants?|comercios?",
    "gateway": r"(?:payment )?gateways?|pasarelas?(?: de pago)?",
    "service provider": r"(?:technical |payment |third[- ]party )?service providers?|proveedores? de servicios?",
    "third-party agent": r"third[- ]party agents?|agentes? (?:de )?terceros?",
    "wallet provider": r"(?:digital )?wallet providers?|proveedores? de billeteras?",
    "bin sponsor": r"bin sponsors?|patrocinadores? de bin",
}
ROLE_PATTERNS = {key: re.compile(rf"\b(?:{terms})\b") for key, terms in ROLE_TERMS.items()}
ROLE_ALIASES = {
    "merchant acquiring": "acquirer", "adquirencia": "acquirer", "acquiring": "acquirer",
    "issuing": "issuer", "emision": "issuer", "paymentfacilitator": "payment facilitator",
    "paymentfacilitators": "payment facilitator", "procesamiento": "processor",
}
MODAL = re.compile(r"\s+\b(?:must|shall|(?:are|is) required to|may choose to|deben?|deberan?)\b")
DIRECTED_TO = re.compile(r"\b(?:appl(?:y|ies|icable) (?:only )?to|aplican? (?:solo )?(?:a|para))\s+")
PAIRED_SEPARATORS = re.compile(r"[;.!?](?:\s+|$)|\s+(?:and|or|y|o)\s+(?=(?:the |los |las )?(?:" + "|".join(ROLE_TERMS.values()) + r")\b)")

COUNTRIES = {
    "AR": "argentina", "AU": "australia", "AT": "austria", "BE": "belgium|belgica",
    "BO": "bolivia", "BR": "brazil|brasil", "BZ": "belize|belice", "BS": "bahamas",
    "BB": "barbados", "CA": "canada", "CL": "chile", "CN": "china",
    "CO": "colombia", "CR": "costa rica", "CU": "cuba", "CZ": "czechia|czech republic|republica checa",
    "DE": "germany|alemania", "DK": "denmark|dinamarca", "DO": "dominican republic|republica dominicana",
    "EC": "ecuador", "ES": "spain|espana", "FI": "finland|finlandia", "FR": "france|francia",
    "GB": "united kingdom|reino unido|great britain|gran bretana|u\\.k\\.|uk",
    "GR": "greece|grecia", "GT": "guatemala", "GY": "guyana", "HT": "haiti", "HN": "honduras",
    "HK": "hong kong", "ID": "indonesia", "IE": "ireland|irlanda", "IL": "israel", "IN": "india",
    "IS": "iceland|islandia", "IT": "italy|italia", "JM": "jamaica", "JP": "japan|japon",
    "KE": "kenya|kenia", "KR": "south korea|corea del sur", "MX": "mexico", "MY": "malaysia|malasia",
    "NG": "nigeria", "NI": "nicaragua", "NL": "netherlands|paises bajos|holanda", "NO": "norway|noruega",
    "NZ": "new zealand|nueva zelanda", "PA": "panama", "PE": "peru", "PH": "philippines|filipinas",
    "PL": "poland|polonia", "PR": "puerto rico", "PT": "portugal", "PY": "paraguay",
    "RO": "romania|rumania", "SA": "saudi arabia|arabia saudita|arabia saudi", "SE": "sweden|suecia",
    "SG": "singapore|singapur", "SR": "suriname|surinam", "SV": "el salvador",
    "TH": "thailand|tailandia", "TR": "turkey|turkiye|turquia", "TT": "trinidad and tobago|trinidad y tobago",
    "TW": "taiwan", "AE": "united arab emirates|emiratos arabes unidos",
    "US": "united states(?: of america)?|estados unidos(?: de america)?|u\\.s\\.(?:a\\.)?|usa|ee\\.? ?uu\\.?",
    "UY": "uruguay", "VE": "venezuela", "VN": "vietnam", "ZA": "south africa|sudafrica",
    "CH": "switzerland|suiza",
}
COUNTRY_PATTERNS = {key: re.compile(rf"(?<!\w)(?:{terms})(?!\w)") for key, terms in COUNTRIES.items()}
ISO3 = {
    "ARG": "AR", "AUS": "AU", "BOL": "BO", "BRA": "BR", "CAN": "CA", "CHL": "CL", "COL": "CO",
    "CRI": "CR", "DEU": "DE", "DOM": "DO", "ECU": "EC", "ESP": "ES", "FRA": "FR", "GBR": "GB",
    "GTM": "GT", "HND": "HN", "ITA": "IT", "MEX": "MX", "NIC": "NI", "PAN": "PA", "PER": "PE",
    "PRT": "PT", "PRY": "PY", "SLV": "SV", "USA": "US", "URY": "UY", "VEN": "VE",
}
ISO2 = frozenset("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ
CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR
GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP
KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT
MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW
SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG
UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW
""".split())
AMBIGUOUS_CODES = frozenset("AM AS AT BE BY DO ID IN IS IT ME MY NO SO TO".split())
LATAM = frozenset("AR BO BR CL CO CR CU DO EC GT HT HN MX NI PA PE PR PY SV UY VE".split())
LAC = LATAM | frozenset("AG AW BB BS BZ DM GD GY JM KN LC SR TT VC".split())
EU = frozenset("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split())
REGIONS = (
    (r"\b(?:latin america and (?:the )?caribbean|latinoamerica y (?:el )?caribe|lac)\b", LAC),
    (r"\b(?:latin america|latam|latinoamerica|america latina)\b(?! and (?:the )?caribbean)", LATAM),
    (r"\b(?:european union|union europea|eu|ue)\b", EU),
)

SYSTEM_TERMS = {
    "authorization": r"authori[sz]ation|autorizacion",
    "clearing": r"clearing|compensacion",
    "settlement": r"settlement|liquidacion",
    "disputes": r"chargebacks?|disputes?|contracargos?|disputas?",
    "fraud monitoring": r"fraud(?: monitoring| detection| prevention)?|monitoreo de fraude|deteccion de fraude|riesgo de fraude",
    "e-commerce": r"e[- ]?commerce|card[- ]not[- ]present|cnp|comercio electronico",
    "point of sale": r"point[- ]of[- ]sale|pos|punto(?:s)? de venta|card[- ]present",
    "3-D Secure": r"3[- ]?d[- ]?secure|3ds",
    "tokenization": r"tokeni[sz]ation|tokenizacion",
    "merchant onboarding": r"merchant onboarding|alta de comercios|vinculacion de comercios",
}
EXCLUDE = re.compile(
    r"\b(?:exclud(?:e[sd]?|ing)|except(?: for)?|exempt(?:ions?|ed)?|out of scope|"
    r"(?:does|do) not (?:apply|cover|include)(?: to)?|not (?:required for|applicable to|covered)|"
    r"excluy[ea]\w*|excluid[ao]s?|excepto(?: a| en)?|salvo|no (?:aplica|aplican)(?: a| en)?|fuera de alcance)\b"
)
POSTPOSED_EXCLUSION = re.compile(
    r"\b(?:(?:is|are) (?:excluded|exempt|out of scope)|(?:queda[n]?|esta[n]?) (?:excluid[ao]s?|fuera de alcance))\b"
)
SCOPE_CUE = re.compile(
    r"\b(?:appl(?:y|ies|icable) (?:only )?to|scope|affect(?:s|ed)|covers?|participants?|must|shall|required|mandated|"
    r"aplican? (?:solo )?(?:a|en|para)|alcance|cubre|afecta|deben?|deberan|incluye|excluye)\b"
)
GLOBAL = re.compile(r"\b(?:globally|global|worldwide|world[- ]wide|all (?:countries|markets|regions)|mundial|todos los (?:paises|mercados))\b")
ALL_ROLES = re.compile(r"\b(?:all (?:roles|participants|members|entities)|todos los (?:roles|participantes|miembros))\b")
SYSTEM_GATE = re.compile(
    r"\b(?:(?:appl(?:y|ies|icable) (?:only )?to|in scope|aplica (?:solo )?(?:a|para))\b.{0,65}\b(?:using|running|operating|with|that (?:use|operate|run|process)|que (?:usan|operan|utilizan))|"
    r"(?:only for|limited to|only applies|exclusiv[oa]|solo (?:aplica|para))|"
    r"(?:acquirers|issuers|processors|merchants|adquirentes|emisores|procesadores|comercios) (?:that |who |que )?(?:use|operate|run|process|usan|operan|procesan))\b"
)
TECH_CONTEXT = re.compile(r"\b(?:systems?|platforms?|interfaces?|channels?|rails?|protocols?|gateways?|plataformas?|interfaces?|pasarelas?|sistemas?|canales?)\b")


def role_names(text: str, allow_alias: bool = False) -> set[str]:
    value = normalized(text).replace("_", " ")
    if allow_alias and value.strip() in ROLE_ALIASES:
        return {ROLE_ALIASES[value.strip()]}
    matches = []
    for role, pattern in ROLE_PATTERNS.items():
        matches.extend((match.start(), match.end(), role) for match in pattern.finditer(value))
    return {
        role for start, end, role in matches
        if not any(other_start <= start and end <= other_end and other_end - other_start > end - start
                   for other_start, other_end, _ in matches)
    }


def country_codes(text: str, allow_codes: bool = False) -> set[str]:
    value = normalized(text)
    matches = {code for code, pattern in COUNTRY_PATTERNS.items() if pattern.search(value)}
    for term, codes in REGIONS:
        if re.search(term, value):
            matches.update(codes)
    if allow_codes:
        list_tokens = re.split(r"\s*(?:[,;/|]|\s+(?:and|or|y|o)\s+)\s*", text.strip().strip(".[]()"), flags=re.I)
        list_codes = [token.upper() for token in list_tokens]
        if all(code in ISO2 or code in ISO3 for code in list_codes):
            matches.update(ISO3.get(code, code) for code in list_codes)
        else:
            for code in re.findall(r"(?<![\w-])[A-Z]{2,3}(?![\w-])", text):
                if (code in ISO2 and code not in AMBIGUOUS_CODES) or code in ISO3:
                    matches.add(ISO3.get(code, code))
    return matches


def systems_named(text: str, company_systems: tuple[str, ...] | None) -> set[str]:
    value = normalized(text).replace("_", " ")
    names = {name for name, regex in SYSTEM_TERMS.items() if re.search(rf"\b(?:{regex})\b", value)}
    for system in company_systems or ():
        name = normalized(system).replace("_", " ")
        if len(name) > 1 and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", value):
            names.add(system)
    return names


def friendly_systems(value: str) -> set[str]:
    return {
        part.strip(" .") for part in re.split(r"[,;/]|\s+[|•]\s+", value)
        if 2 <= len(part.strip()) <= 65 and len(part.split()) <= 8
        and not re.fullmatch(r"(?:tbd|n/a|unknown|none|not stated|sin definir|ninguno)\.?", part.strip(), re.I)
    }


def split_scope(value: str, kind: str) -> tuple[str, str]:
    if kind == "exclude":
        return "", value
    key = normalized(value)
    postposed = POSTPOSED_EXCLUSION.search(key)
    if postposed:
        before = value[:postposed.start()]
        delimiter = max(before.rfind(";"), before.rfind(". "))
        return before[:delimiter + 1], before[delimiter + 1:]
    exclusion = EXCLUDE.search(key)
    if exclusion:
        return value[:exclusion.start()], value[exclusion.end():]
    return value, ""


def paired_targets(text: str) -> list[tuple[set[str], set[str]]]:
    """Conserva la asociación cuando cada cláusula nombra rol y mercado."""
    pieces = PAIRED_SEPARATORS.split(text.strip().rstrip(".;"))
    pairs = [(role_names(piece), country_codes(piece, allow_codes=True)) for piece in pieces]
    if len(pairs) > 1 and all(roles and markets for roles, markets in pairs):
        return pairs
    return []


@dataclass
class Scope:
    status: str
    reason: str
    audience: list[str]
    countries: list[str]
    systems: list[str]
    questions: list[dict[str, str]]


def determine_scope(items: list[Passage], brand: str | None, profile: Profile, evidence: Evidence) -> Scope:
    brand_scope = next((part for part in profile.brand_scopes if normalized(part.brand) == normalized(brand or "")), None)
    profile_roles = brand_scope.roles if brand_scope and brand_scope.roles is not None else profile.roles
    profile_countries = brand_scope.countries if brand_scope and brand_scope.countries is not None else profile.countries
    profile_systems = brand_scope.systems if brand_scope and brand_scope.systems is not None else profile.systems
    roles: set[str] = set()
    denied_roles: set[str] = set()
    markets: set[str] = set()
    denied_markets: set[str] = set()
    systems: set[str] = set()
    gated_systems: set[str] = set()
    unknown_gate = False
    role_market_pairs: list[tuple[set[str], set[str]]] = []
    worldwide = all_roles = False
    explicit_roles = any(item.kind == "role" and role_names(item.value) for item in items)
    explicit_markets = any(item.kind == "country" and (country_codes(item.value, True) or GLOBAL.search(normalized(item.value)))
                           for item in items)
    for item in items:
        if item.kind not in {"", "role", "country", "scope", "exclude", "system", "required"}:
            continue
        value = item.value if item.kind and item.value else item.text
        key = normalized(value)
        if (item.kind == "" and not SCOPE_CUE.search(key) and not EXCLUDE.search(key)
                and not SYSTEM_GATE.search(key)):
            continue
        if item.kind != "system":
            included, excluded = split_scope(value, item.kind)
            removed_markets = country_codes(excluded, item.kind != "")
            if item.kind in {"role", "scope", ""}:
                role_market_pairs.extend(paired_targets(included))
            if item.kind != "country":
                subject = normalized(included)
                if item.kind == "":
                    clauses = [part for part in re.split(r"[.!?;]\s+", subject) if SCOPE_CUE.search(part)]
                    subject = " ".join(MODAL.split(DIRECTED_TO.split(part)[-1], maxsplit=1)[0] for part in clauses)
                found_roles = role_names(subject) if item.kind == "role" or not explicit_roles else set()
                removed_roles = role_names(excluded) if not removed_markets else set()
                has_all_roles = bool(ALL_ROLES.search(normalized(included)))
                if found_roles or removed_roles or has_all_roles:
                    evidence.add("audience", item.text)
                roles.update(found_roles)
                denied_roles.update(removed_roles)
                all_roles = all_roles or has_all_roles
            if item.kind != "required":
                use_codes = item.kind in {"country", "scope", "role", "exclude"}
                found_markets = (country_codes(included, use_codes)
                                 if item.kind == "country" or not explicit_markets else set())
                has_global = bool(GLOBAL.search(normalized(included)) and (item.kind == "country" or not explicit_markets))
                if found_markets or removed_markets or has_global:
                    evidence.add("countries_in_footprint", item.text)
                markets.update(found_markets)
                denied_markets.update(removed_markets)
                worldwide = worldwide or has_global
        found_systems = systems_named(value, profile_systems)
        if item.kind == "system":
            found_systems = friendly_systems(value) or found_systems
        if found_systems:
            evidence.add("systems_impacted", item.text)
            systems.update(found_systems)
            if SYSTEM_GATE.search(key):
                gated_systems.update(found_systems)
        elif SYSTEM_GATE.search(key) and TECH_CONTEXT.search(key):
            evidence.add("systems_impacted", item.text)
            unknown_gate = True

    company_roles = {
        role for value in profile_roles or () for role in role_names(value, allow_alias=True)
    }
    company_markets = {
        code for country in profile_countries or () for code in country_codes(country, allow_codes=True)
    }
    matching_roles = (company_roles if all_roles else company_roles & roles) - denied_roles
    matching_markets = (company_markets if worldwide else company_markets & markets) - denied_markets
    if role_market_pairs and matching_roles and matching_markets and not (worldwide or all_roles):
        paired_roles = set()
        paired_markets = set()
        for target_roles, target_markets in role_market_pairs:
            if target_roles & matching_roles and target_markets & matching_markets:
                paired_roles.update(target_roles & matching_roles)
                paired_markets.update(target_markets & matching_markets)
        if not paired_roles:
            return Scope("no", "Ninguna combinación expresa de rol y país coincide con el perfil.",
                         sorted(roles), [], sorted(systems), [])
        matching_roles, matching_markets = paired_roles, paired_markets
    questions: list[dict[str, str]] = []

    def question(text: str, owner: str = "Schemes") -> None:
        questions.append({"question": text, "ask_to": owner})

    if not brand or profile.brands is None:
        question("¿Qué marca emite el mandato y está habilitada para la empresa?")
    elif normalized(brand) not in {normalized(name).replace("master card", "mastercard") for name in profile.brands}:
        return Scope("no", f"El perfil no incluye la marca {brand}.", sorted(roles), [], sorted(systems), [])

    if profile_roles == () or (company_roles and company_roles <= denied_roles) or (
        roles and company_roles and not matching_roles and not all_roles
    ):
        return Scope("no", "Los roles explícitos del mandato no coinciden con los roles del perfil.",
                     sorted(roles), sorted(matching_markets), sorted(systems), [])
    if profile_countries == () or (company_markets and company_markets <= denied_markets) or (
        markets and company_markets and not matching_markets and not worldwide
    ):
        return Scope("no", "El alcance geográfico explícito está fuera de los mercados del perfil.",
                     sorted(roles), [], sorted(systems), [])

    if not company_roles or (not roles and not all_roles):
        question("¿Qué roles están dentro del alcance y cuáles ejerce la empresa para esta marca?")
    if not company_markets or (not markets and not worldwide):
        question("¿En qué mercados aplica el mandato y en cuáles opera la empresa para esta marca?")
    if roles & denied_roles or markets & denied_markets:
        question("¿Cómo se delimitan los roles o mercados que aparecen tanto incluidos como excluidos?")
    if unknown_gate:
        question("¿Qué plataforma o canal condiciona el alcance y cuál es su equivalente en el perfil?", "Tecnología")
    if gated_systems:
        company_system_names = {
            normalized(name) for value in profile_systems or ()
            for name in ({value} | systems_named(value, None))
        }
        target_system_names = {
            normalized(name) for value in gated_systems for name in ({value} | systems_named(value, None))
        }
        if profile_systems is not None and not company_system_names & target_system_names:
            return Scope("no", "El texto condiciona el alcance a sistemas ausentes en el perfil.",
                         sorted(roles), sorted(matching_markets), sorted(systems), [])
        if profile_systems is None:
            question("¿Opera la empresa los sistemas que el mandato usa para delimitar su alcance?", "Tecnología")

    countries = sorted(matching_markets)
    if questions:
        return Scope("pending", "Falta confirmar información de alcance entre el documento y el perfil.",
                     sorted(roles), countries, sorted(systems), questions)
    outside_brand = set() if worldwide else markets - denied_markets - company_markets
    if outside_brand or matching_markets != company_markets or matching_roles != company_roles:
        reason = f"Coincide parte de la operación en {', '.join(countries)} para {', '.join(sorted(matching_roles))}."
        if outside_brand:
            outside = sorted(outside_brand)
            labels = ", ".join(outside[:6])
            if len(outside) > 6:
                labels += f" y {len(outside) - 6} más"
            reason += f" El mandato también abarca mercados fuera del alcance de la marca en el perfil ({labels})."
        return Scope("partial", reason, sorted(roles), countries, sorted(systems), [])
    return Scope("yes", "La marca, los roles y los mercados expresos coinciden con el perfil.",
                 sorted(roles), countries, sorted(systems), [])
