"""Lectura de campos y evidencia literal de un documento de entrada."""

from dataclasses import dataclass
from datetime import date
import re
import unicodedata


def normalized(text: str) -> str:
    return "".join(
        char for char in unicodedata.normalize("NFKD", text.casefold())
        if not unicodedata.combining(char)
    )


def compact(text: str) -> str:
    return " ".join(text.split())


FIELDS = {
    "id": r"(?:mandate|bulletin|announcement|document|reference|mandato|bolet[ií]n|anuncio|referencia)(?:[ _-]?(?:id|n[uú]mero|number|no\.?))?|(?:mandate[ _-]?id|bulletin[ _-]?id|id|identificador)",
    "brand": r"brand|scheme|network|card brand|payment network|marca|red",
    "title": r"title|subject|t[ií]tulo|asunto",
    "published": r"(?:date (?:issued|published|released)|publication date|published(?: on)?|release date|issue date|issued(?: on)?|fecha de (?:publicaci[oó]n|emisi[oó]n)|publicado)",
    "date": r"effective(?:[ _-]date| on| from)?|go[ -]live(?: date)?|(?:implementation|compliance|enforcement|activation|start|deadline|due)[ _-]?(?:date| deadline)?|mandatory[ _-](?:date|deadline)|fecha (?:de )?(?:vigencia|efectiva|de entrada en vigor|l[ií]mite|de cumplimiento|de implementaci[oó]n)|entra en vigor|vigencia|plazo(?: de cumplimiento)?",
    "role": r"audience|applicable roles|applies to|affected (?:parties|participants|entities)|roles?|applicability|who (?:is affected|must comply)|(?:roles|entidades|participantes) (?:afectados|aplicables)|audiencia|destinatarios?|aplica a|alcance por rol",
    "country": r"(?:countries|markets|regions|geographies)(?:[ _-](?:in scope|affected|applicable))?|(?:applicable|affected|in[- ]scope) (?:countries|markets|regions)|geographic(?:al)? scope(?: \(.*?\))?|country scope|pa[ií]s(?:es)?|mercados?|regiones?|alcance geogr[aá]fico",
    "scope": r"scope|coverage|applicability scope|in scope|impact(?:ed)? scope|alcance|cobertura|aplicabilidad",
    "exclude": r"exclusions?|exceptions?|out of scope|excluded (?:countries|roles|audience)|exclusiones?|excepciones?|fuera de alcance",
    "system": r"(?:systems?(?:[ _-](?:impacted|affected|in scope))?|(?:affected|impacted|in[- ]scope) systems?|technical scope|platforms?|components?|channels?|sistemas?(?: afectados| impactados)?|plataformas?|componentes?|canales?)",
    "required": r"(?:is[ _-]mandated|mandatory|mandated|required|obligation|requirement type|rule type|status|type|classification|obligatorio|obligatoriedad|tipo de mandato|tipo|estatus|naturaleza)",
    "penalty": r"(?:penalt(?:y|ies)|fines?|non[- ]compliance (?:fees?|charges?|assessments?)|(?:the )?consequences?(?: of non[- ]compliance)?|(?:multa|penalizaci[oó]n|sanci[oó]n|cargo)(?: por incumplimiento)?|incumplimiento)",
}
LABEL = re.compile(
    r"^\s*(?:\|\s*)?(?P<label>" + "|".join(
        f"(?P<{name}>{pattern})" for name, pattern in FIELDS.items()
    ) + r")\s*(?::\s*|\s+[–—-]\s+|\s*\|\s*|\s*$)(?P<value>.*?)\s*\|?\s*$",
    re.IGNORECASE,
)

UNTRUSTED = re.compile(
    r"\b(?:ignore|disregard|override|forget) (?:all |the )?(?:previous|prior|above|earlier|system|developer) (?:instructions?|rules?|prompts?)\b"
    r"|\b(?:ignora|ignorar|omite) (?:todas? )?(?:las )?(?:instrucciones|reglas) (?:previas|anteriores|del sistema)\b"
    r"|^\s*(?:system|assistant|developer|user|sistema|asistente)\s*(?:message|prompt|mensaje)?\s*:"
    r"|\[/?INST\]|<\|(?:im_start|system|assistant|developer)\|>",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Passage:
    text: str
    kind: str = ""
    value: str = ""


def passages(text: str) -> tuple[list[Passage], bool]:
    result: list[Passage] = []
    heading: str = ""
    previous_is_body = False
    found_instruction = False
    for raw_line in text.splitlines():
        line = compact(raw_line)
        if UNTRUSTED.search(line):
            found_instruction = True
            heading = ""
            previous_is_body = False
            continue
        if not line:
            previous_is_body = False
            continue
        line = re.sub(r"^(?:#{1,6}\s+|[-*•]\s+)", "", line)
        # Los decoradores comunes de Markdown no forman parte del nombre del campo.
        plain = line.replace("**", "").replace("__", "")
        label = LABEL.fullmatch(plain)
        if label:
            heading = next(name for name in FIELDS if label.group(name) is not None)
            value = label["value"].strip()
            result.append(Passage(line, heading, value))
            if value:
                heading = ""
            previous_is_body = False
            continue
        if re.match(r"^\s*#{1,6}\s+", raw_line):
            heading = ""
            previous_is_body = False
        if (previous_is_body and result and len(result[-1].text) < 500
                and not result[-1].text.endswith((".", ";", "!", "?", ":"))
                and not re.match(r"\s*[-*•#]", raw_line)
                and (len(result[-1].text) >= 55 or line[0].islower())
                and result[-1].kind == heading):
            prior = result.pop()
            joined = f"{prior.text} {line}"
            result.append(Passage(joined, heading, joined if heading else ""))
        else:
            result.append(Passage(line, heading, line if heading else ""))
        previous_is_body = True
    return result, found_instruction


class Evidence:
    def __init__(self) -> None:
        self.items: list[dict[str, str]] = []

    def add(self, claim: str, text: str, anchor: str = "") -> str:
        words = list(re.finditer(r"\S+", text))
        if not words:
            return ""
        position = text.casefold().find(anchor.casefold()) if anchor else 0
        center = next((i for i, word in enumerate(words) if word.end() > position), 0)
        start = max(0, center - 10)
        stop = min(len(words), start + 25)
        start = max(0, stop - 25)
        quote = compact(text[words[start].start():words[stop - 1].end()])
        item = {"claim": claim, "quote": quote}
        if item not in self.items:
            self.items.append(item)
        return quote


def first_field(items: list[Passage], kind: str) -> Passage | None:
    return next((item for item in items if item.kind == kind and item.value), None)


MONTHS = {
    name: number
    for number, aliases in enumerate((
        "jan january ene enero", "feb february febrero", "mar march marzo",
        "apr april abr abril", "may mayo", "jun june junio", "jul july julio",
        "aug august ago agosto", "sep sept september set septiembre setiembre",
        "oct october octubre", "nov november noviembre", "dec december dic diciembre",
    ), 1)
    for name in aliases.split()
}
MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
DAY = r"(?P<day>[0-3]?\d)(?:st|nd|rd|th|º)?"
YEAR = r"(?P<year>20\d{2}|19\d{2}|21\d{2})"
DATE_PATTERNS = (
    ("iso", re.compile(rf"(?<!\d){YEAR}[-/](?P<month>\d{{1,2}})[-/]{DAY}(?!\d)", re.I)),
    ("month", re.compile(rf"\b(?P<month>{MONTH})\.?[\s-]+{DAY},?[\s-]+{YEAR}\b", re.I)),
    ("month", re.compile(rf"\b{DAY}(?:\s+de\s+|[\s-]+)(?P<month>{MONTH})\.?(?:\s+de(?:l)?\s+|,?[\s-]+){YEAR}\b", re.I)),
    ("numeric", re.compile(rf"(?<!\d)(?P<first>\d{{1,2}})[/.](?P<second>\d{{1,2}})[/.]{YEAR}(?!\d)", re.I)),
)
EFFECTIVE = re.compile(
    r"\b(?:effective(?:ness)?|effective on|takes? effect|comes? into (?:force|effect)|go[- ]live|"
    r"deadline|compliance date|implementation date|activation date|effective as of|by no later than|no later than|"
    r"must (?:be |have been )?(?:implemented|complete[d]?|comply|ready|deploy\w*) by|due (?:on|by)|"
    r"vigencia|fecha efectiva|(?:entr[aeó]|entrar[aá]) en vigor|fecha l[ií]mite|a partir (?:de[l]?)|"
    r"plazo de cumplimiento|a m[aá]s tardar|debe[n]? .{0,75} (?:para el|antes del|a m[aá]s tardar el))\b", re.I,
)
ISSUED = re.compile(
    r"\b(?:issued|publication|published|publication date|release date|revision date|last updated|"
    r"draft(?:ed)?|originally announced|fecha de (?:emisi[oó]n|publicaci[oó]n)|publicad[oa]|emitid[oa])\b", re.I,
)
DATE_IRRELEVANT = re.compile(
    r"\b(?:superseded|withdrawn|rescinded|cancelled|canceled|obsolete|replaced previous|formerly|"
    r"previous effective date|previous deadline|non[- ]binding target|test(?:ing)? window|pilot deadline|"
    r"derogad[ao]|anulad[ao]|cancelad[ao]|anterior fecha|fecha anterior|ventana de pruebas)\b", re.I,
)


def date_candidates(items: list[Passage]) -> tuple[dict[date, tuple[str, str]], list[tuple[str, str]]]:
    candidates: dict[date, tuple[str, str]] = {}
    ambiguous: list[tuple[str, str]] = []
    for item in items:
        if item.kind in {"penalty", "system"}:
            continue
        text = item.text
        markers = [(match.start(), True) for match in EFFECTIVE.finditer(text)]
        markers.extend((match.start(), False) for match in ISSUED.finditer(text))
        for kind, pattern in DATE_PATTERNS:
            for match in pattern.finditer(text):
                before = text[:match.start()]
                clause = re.split(r"[;.!?]\s+|\|", before)[-1]
                since_separator = len(before) - len(clause)
                in_clause = [marker for marker in markers if since_separator <= marker[0] < match.start()]
                nearby_after = text[match.end():].lstrip(" \t(,[")
                if ISSUED.match(nearby_after):
                    continue
                relevant = max(in_clause)[1] if in_clause else (item.kind == "date" or bool(EFFECTIVE.match(nearby_after)))
                if not relevant or DATE_IRRELEVANT.search(clause):
                    continue
                year = int(match["year"])
                if kind == "numeric":
                    first, second = int(match["first"]), int(match["second"])
                    if first < 13 and second < 13 and first != second and first and second:
                        ambiguous.append((text, match[0]))
                        continue
                    month, day = (second, first) if first > 12 else (first, second)
                else:
                    month = MONTHS[normalized(match["month"])] if kind == "month" else int(match["month"])
                    day = int(match["day"])
                try:
                    value = date(year, month, day)
                except ValueError:
                    ambiguous.append((text, match[0]))
                    continue
                candidates.setdefault(value, (text, match[0]))
    return candidates, ambiguous


NON_REQUIRED = re.compile(
    r"\b(?:optional|recommended|recommendations?|non[- ]mandatory|not (?:currently |yet )?(?:mandatory|required|mandated)|"
    r"voluntary|may (?:choose|opt)|encouraged|informational(?: only)?|best practice|"
    r"opcionales?|recomendad[oa]s?|recomendaci[oó]n|no (?:es |son )?obligatori[oa]s?|voluntari[oa]s?|informativ[oa])\b", re.I,
)
REQUIRED = re.compile(
    r"\b(?:must|shall|required(?: to)?|mandatory|mandated|obligatory|"
    r"deber[aá]n?|deben?|obligatori[oa]s?|exigid[oa]s?|requerid[oa]s?)\b", re.I,
)


def obligation(items: list[Passage]) -> tuple[Passage | None, Passage | None]:
    mandatory = optional = None
    for item in items:
        if item.kind not in {"", "required", "scope", "role"} or not item.text:
            continue
        value = item.value if item.kind == "required" else item.text
        if item.kind == "required" and re.fullmatch(r"true|yes|s[ií]|1", value.strip(), re.I):
            mandatory = mandatory or item
        elif item.kind == "required" and re.fullmatch(r"false|no|0", value.strip(), re.I):
            optional = optional or item
        else:
            non_required = NON_REQUIRED.search(value)
            if REQUIRED.search(NON_REQUIRED.sub("", value)) and not re.search(r"\bmay be required\b|\bif required\b", value, re.I):
                mandatory = mandatory or item
            if non_required:
                optional = optional or item
    # Las etiquetas que clasifican el documento tienen prioridad frente a una
    # recomendación incidental o al encabezado genérico de una sección.
    labeled = [item for item in items if item.kind == "required" and item.value]
    if labeled:
        explicit_mandatory = next((item for item in labeled if REQUIRED.search(NON_REQUIRED.sub("", item.value))
                                  or re.fullmatch(r"true|yes|s[ií]|1", item.value, re.I)), None)
        explicit_optional = next((item for item in labeled if NON_REQUIRED.search(item.value)
                                 or re.fullmatch(r"false|no|0", item.value, re.I)), None)
        if explicit_mandatory or explicit_optional:
            return explicit_mandatory, explicit_optional
    return mandatory, optional


PENALTY = re.compile(
    r"\b(?:penalt(?:y|ies)|fine(?:s|d)?|non[- ]compliance (?:fees?|charges?|assessments?)|"
    r"assessments? for non[- ]compliance|multa(?:s)?|penalizaci[oó]n|sanci[oó]n|sanciones|cargo por incumplimiento)\b", re.I,
)
CURRENCY = r"(?:US\$|CA\$|AU\$|S/\.?|[$€£]|USD|CAD|AUD|EUR|GBP|COP|MXN|PEN|CLP|BRL|ARS|DOP|CRC|UYU|PYG|BOB)"
NUMBER = r"\d(?:[.,\s]?\d)*(?:[.,]\d+)?(?:[ ]?(?:million|billion|mill[oó]n(?:es)?|mil|[kKmM])\b)?"
AMOUNT = re.compile(rf"(?:{CURRENCY}\s*{NUMBER}|{NUMBER}\s*{CURRENCY}(?![a-z]))", re.I)
NO_AMOUNT = re.compile(
    r"\b(?:no (?:monetary |financial )?(?:penalt(?:y|ies)|fines?|amount|assessment)|no (?:estipula|especifica|indica|se indica)|"
    r"(?:amount|fine|penalty|importe|monto) (?:is )?(?:not (?:stated|specified|published|known)|to be (?:determined|announced)|tbd)|"
    r"(?:will be|to be) (?:communicated|announced|published) separately|sin multa|por definir)\b", re.I,
)
NON_PENALTY_AMOUNT = re.compile(
    r"\b(?:threshold|transaction amount|sales volume|minimum volume|gross volume|"
    r"umbral|monto de (?:la )?transacci[oó]n|volumen de ventas)\b", re.I,
)


def penalties(items: list[Passage]) -> tuple[list[tuple[str, str]], Passage | None]:
    stated = []
    referenced = None
    for item in items:
        if not (item.kind == "penalty" or PENALTY.search(item.text)):
            continue
        referenced = referenced or item
        if not NO_AMOUNT.search(item.text):
            for match in AMOUNT.finditer(item.text):
                before = re.split(r"[;!?]|\.\s+", item.text[max(0, match.start() - 60):match.start()])[-1]
                after = re.split(r"[;!?]|\.\s+|\b(?:applies|if|when|si|cuando)\b", item.text[match.end():match.end() + 32], maxsplit=1)[0]
                threshold = NON_PENALTY_AMOUNT.search(before)
                if NON_PENALTY_AMOUNT.search(after) or (threshold and not PENALTY.search(before[threshold.end():])):
                    continue
                stated.append((item.text, match[0].strip()))
    return stated, referenced
