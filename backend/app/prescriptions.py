"""Prescription photo -> editable medicine drafts.

Safety rules for this module:
* Nothing here creates or changes a medication schedule. The app shows every
  draft to the patient, who must confirm each medicine before it is saved.
* The vision model is asked to copy what is written and to say "unreadable"
  instead of guessing. Names are then checked against a drug list, and dose
  times are worked out by plain rules (not by the model) so they are testable.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from difflib import SequenceMatcher
from typing import Callable

import httpx

# --------------------------------------------------------------------------
# Drug list
# --------------------------------------------------------------------------
# Starter list focused on hypertension and diabetes plus medicines that often
# appear on the same prescription. For production, replace or extend it with
# the DRAP registered-drug export (https://eapp.dra.gov.pk/WebProductIndex.php).
FORMULARY: list[dict] = [
    # Blood pressure
    {'generic': 'Amlodipine', 'brands': ['Norvasc']},
    {'generic': 'Nifedipine', 'brands': []},
    {'generic': 'Diltiazem', 'brands': []},
    {'generic': 'Verapamil', 'brands': []},
    {'generic': 'Losartan', 'brands': ['Cozaar']},
    {'generic': 'Valsartan', 'brands': ['Diovan']},
    {'generic': 'Telmisartan', 'brands': ['Micardis']},
    {'generic': 'Irbesartan', 'brands': []},
    {'generic': 'Olmesartan', 'brands': []},
    {'generic': 'Candesartan', 'brands': []},
    {'generic': 'Lisinopril', 'brands': []},
    {'generic': 'Enalapril', 'brands': []},
    {'generic': 'Captopril', 'brands': []},
    {'generic': 'Ramipril', 'brands': []},
    {'generic': 'Perindopril', 'brands': []},
    {'generic': 'Bisoprolol', 'brands': ['Concor']},
    {'generic': 'Atenolol', 'brands': ['Tenormin']},
    {'generic': 'Metoprolol', 'brands': []},
    {'generic': 'Propranolol', 'brands': []},
    {'generic': 'Carvedilol', 'brands': []},
    {'generic': 'Nebivolol', 'brands': []},
    {'generic': 'Hydrochlorothiazide', 'brands': []},
    {'generic': 'Chlorthalidone', 'brands': []},
    {'generic': 'Indapamide', 'brands': []},
    {'generic': 'Furosemide', 'brands': ['Lasix']},
    {'generic': 'Spironolactone', 'brands': ['Aldactone']},
    {'generic': 'Hydralazine', 'brands': []},
    {'generic': 'Methyldopa', 'brands': []},
    {'generic': 'Clonidine', 'brands': []},
    # Diabetes
    {'generic': 'Metformin', 'brands': ['Glucophage']},
    {'generic': 'Glimepiride', 'brands': ['Amaryl']},
    {'generic': 'Gliclazide', 'brands': ['Diamicron']},
    {'generic': 'Glibenclamide', 'brands': []},
    {'generic': 'Sitagliptin', 'brands': ['Januvia']},
    {'generic': 'Vildagliptin', 'brands': ['Galvus']},
    {'generic': 'Linagliptin', 'brands': []},
    {'generic': 'Empagliflozin', 'brands': ['Jardiance']},
    {'generic': 'Dapagliflozin', 'brands': ['Forxiga']},
    {'generic': 'Pioglitazone', 'brands': []},
    {'generic': 'Acarbose', 'brands': []},
    {'generic': 'Insulin glargine', 'brands': ['Lantus']},
    {'generic': 'Insulin aspart', 'brands': ['NovoRapid']},
    # Often prescribed alongside
    {'generic': 'Atorvastatin', 'brands': ['Lipitor']},
    {'generic': 'Rosuvastatin', 'brands': ['Crestor']},
    {'generic': 'Simvastatin', 'brands': []},
    {'generic': 'Aspirin', 'brands': ['Disprin']},
    {'generic': 'Clopidogrel', 'brands': ['Plavix']},
    {'generic': 'Omeprazole', 'brands': ['Risek']},
    {'generic': 'Esomeprazole', 'brands': ['Nexium']},
    {'generic': 'Pantoprazole', 'brands': []},
    {'generic': 'Paracetamol', 'brands': ['Panadol']},
    {'generic': 'Ibuprofen', 'brands': ['Brufen']},
    {'generic': 'Amoxicillin', 'brands': []},
    {'generic': 'Co-amoxiclav', 'brands': ['Augmentin']},
    {'generic': 'Azithromycin', 'brands': []},
    {'generic': 'Ciprofloxacin', 'brands': []},
    {'generic': 'Cetirizine', 'brands': []},
    {'generic': 'Loratadine', 'brands': []},
]

_PREFIX = re.compile(r'^(tab|tabs|tablet|cap|caps|capsule|syp|syrup|susp|inj|injection|drops?)\.?\s+', re.I)
_STRENGTH = re.compile(r'\b\d+(\.\d+)?\s*(mg|mcg|g|ml|iu|units?|%)\b.*$', re.I)


def clean_name(text: str) -> str:
    """'Tab. Amlodipin 5mg' -> 'amlodipin'."""
    value = _PREFIX.sub('', (text or '').strip())
    value = _STRENGTH.sub('', value)
    return re.sub(r'[^a-z\- ]', '', value.lower()).strip()


def match_drug(read_name: str) -> dict:
    """Compare a read name with the drug list.

    Returns status 'matched' (confident), 'check' (close; patient should pick)
    or 'unknown' (not on the list; patient must type or confirm it).
    """
    name = clean_name(read_name)
    if not name or name == 'unreadable':
        return {'status': 'unknown', 'generic': None, 'display': None, 'score': 0.0, 'suggestions': []}
    scored = []
    for entry in FORMULARY:
        for candidate in [entry['generic'], *entry['brands']]:
            score = SequenceMatcher(None, name, candidate.lower()).ratio()
            scored.append((score, candidate, entry['generic']))
    scored.sort(key=lambda row: row[0], reverse=True)
    best_score, best_name, generic = scored[0]
    suggestions = []
    for score, candidate, gen in scored:
        label = candidate if candidate == gen else f'{candidate} ({gen})'
        if score >= 0.72 and label not in suggestions:
            suggestions.append(label)
        if len(suggestions) == 3:
            break
    display = best_name if best_name == generic else f'{best_name} ({generic})'
    if best_score >= 0.9:
        status = 'matched'
    elif best_score >= 0.72:
        status = 'check'
    else:
        return {'status': 'unknown', 'generic': None, 'display': None,
                'score': round(best_score, 2), 'suggestions': suggestions}
    return {'status': status, 'generic': generic, 'display': display,
            'score': round(best_score, 2), 'suggestions': suggestions}


# --------------------------------------------------------------------------
# Frequency and duration rules
# --------------------------------------------------------------------------
_SLOTS = {3: ['08:00', '14:00', '20:00'], 4: ['08:00', '13:00', '18:00', '22:00']}
_WORDS = [
    (r'\b(stat|single dose|one dose|once only|one time)\b', 'one_time', []),
    (r'\b(sos|prn|as needed|when needed|if needed)\b', 'as_needed', []),
    (r'\b(qid|qds|four times)\b', 'four times a day', ['08:00', '12:00', '16:00', '20:00']),
    (r'\b(tds|tid|thrice|three times)\b', 'three times a day', ['08:00', '14:00', '20:00']),
    (r'\b(bd|bid|twice|two times)\b', 'twice a day', ['08:00', '20:00']),
    (r'\b(hs|at night|bed ?time|night)\b', 'at night', ['22:00']),
    (r'\b(od|once|daily|morning|qam)\b', 'once a day', ['08:00']),
]


# Urdu wording often used on Pakistani prescriptions.
_URDU_COUNTS = [
    (('تین بار', 'تین مرتبہ', 'تین دفعہ'), 'three times a day', ['08:00', '14:00', '20:00']),
    (('دو بار', 'دو مرتبہ', 'دو دفعہ'), 'twice a day', ['08:00', '20:00']),
    (('ایک بار', 'ایک مرتبہ', 'ایک دفعہ', 'ایک خوراک'), 'once a day', ['08:00']),
]
_URDU_SLOTS = [('صبح', '08:00'), ('دوپہر', '14:00'), ('شام', '20:00'), ('رات', '22:00')]
_URDU_AS_NEEDED = ('ضرورت', 'تکلیف ہو')
_URDU_DAILY = ('روزانہ', 'ہر روز', 'روز')
_QUANTITY = {'½': 'half', '1/2': 'half'}


def parse_frequency(text: str) -> dict:
    """Turn '1+0+1', 'BD', 'TDS', 'HS' or Urdu wording into suggested daily times.

    The times are suggestions only; the patient confirms or changes them.
    'per_dose' is the amount written in a 4+4+4 style pattern (when not 1).
    """
    raw = (text or '').strip()
    lowered = raw.lower()
    pattern = re.search(r'(\d|½|1/2)\s*[+\-x×]\s*(\d|½|1/2)\s*[+\-x×]\s*(\d|½|1/2)(?:\s*[+\-x×]\s*(\d|½|1/2))?', lowered)
    if pattern:
        parts = [p for p in pattern.groups() if p is not None]
        slots = _SLOTS[len(parts)]
        times = [slot for part, slot in zip(parts, slots) if part != '0']
        amounts = {p for p in parts if p != '0'}
        per_dose = None
        if len(amounts) == 1:
            amount = amounts.pop()
            if amount != '1':
                per_dose = _QUANTITY.get(amount, amount)
        return {'times': times, 'label': '+'.join(parts), 'as_needed': False,
                'needs_check': not times, 'per_dose': per_dose}
    for regex, label, times in _WORDS:
        if re.search(regex, lowered):
            return {'times': list(times), 'label': label, 'as_needed': label == 'as_needed',
                    'needs_check': label == 'as_needed', 'per_dose': None,
                    'one_time': label == 'one_time'}
    if any(word in raw for word in _URDU_AS_NEEDED):
        return {'times': [], 'label': 'as_needed', 'as_needed': True, 'needs_check': True, 'per_dose': None}
    slots = [time for word, time in _URDU_SLOTS if word in raw]
    if slots:
        return {'times': slots, 'label': raw, 'as_needed': False, 'needs_check': False, 'per_dose': None}
    for words, label, times in _URDU_COUNTS:
        if any(word in raw for word in words):
            return {'times': list(times), 'label': label, 'as_needed': False, 'needs_check': False, 'per_dose': None}
    if any(word in raw for word in _URDU_DAILY):
        return {'times': ['08:00'], 'label': 'once a day', 'as_needed': False, 'needs_check': False, 'per_dose': None}
    return {'times': [], 'label': raw or None, 'as_needed': False, 'needs_check': True, 'per_dose': None}


def _per_dose_text(amount: str, form: str) -> str:
    form = form.lower()
    unit = ('tablets' if 'tab' in form else 'capsules' if 'cap' in form
            else 'drops' if 'drop' in form else 'ml' if 'syr' in form or 'syp' in form else '')
    if amount == 'half':
        return f'Half {unit[:-1] if unit.endswith("s") else unit} each time'.replace('  ', ' ').strip()
    return f'{amount} {unit} each time'.replace('  ', ' ')


def parse_duration_days(text: str) -> int | None:
    match = re.search(r'(\d+)\s*(day|d\b|week|wk|month|mon)', (text or '').lower())
    if not match:
        return None
    count, unit = int(match.group(1)), match.group(2)
    return count * (7 if unit.startswith('w') else 30 if unit.startswith('mon') else 1)


# --------------------------------------------------------------------------
# Vision model
# --------------------------------------------------------------------------
PROMPT = """You are reading a photo of a doctor's prescription from Pakistan for a patient app.
Copy exactly what is written for each medicine. Do NOT guess, correct, or add medicines.
If a word is not clearly legible, write "unreadable" for that field and give low confidence.
Common notation: Tab./Cap./Syp./Inj. prefixes; OD, BD, TDS, QID, HS, SOS; the
"1+0+1" style means morning + afternoon + night; durations like "x 5 days" or "1/12" (one month).
Directions are often in Urdu (e.g. روزانہ, صبح, شام, رات, دن میں دو بار): copy Urdu text in Urdu
script exactly as written; do not translate it.
Ignore patient names, phone numbers, doctor details, diagnoses and notes that are not medicines.
Return JSON only."""

SCHEMA = {
    'type': 'object',
    'properties': {
        'is_prescription': {'type': 'boolean'},
        'medicines': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'name': {'type': 'string', 'description': 'Medicine name as written, or "unreadable"'},
                    'strength': {'type': 'string', 'description': 'For example 5 mg, 500 mg; empty if not written'},
                    'form': {'type': 'string', 'description': 'tablet, capsule, syrup, injection or empty'},
                    'frequency': {'type': 'string', 'description': 'Exactly as written, e.g. 1+0+1, BD, TDS, HS'},
                    'duration': {'type': 'string', 'description': 'Exactly as written, e.g. x 5 days; empty if absent'},
                    'instructions': {'type': 'string', 'description': 'e.g. after meal, before breakfast; empty if absent'},
                    'line_text': {'type': 'string', 'description': 'The whole line as written'},
                    'confidence': {'type': 'number', 'description': '0 to 1: how clearly the name was legible'},
                },
                'required': ['name', 'frequency', 'confidence'],
            },
        },
    },
    'required': ['is_prescription', 'medicines'],
}


class ReaderUnavailable(Exception):
    """The server has no vision-model key configured."""


class ReaderFailed(Exception):
    """The vision model could not read the image."""


log = logging.getLogger('carelink.prescriptions')

FIELDS_HINT = (
    'Answer with one JSON object: {"is_prescription": true|false, "medicines": [{"name", "strength", '
    '"form", "frequency", "duration", "instructions", "line_text", "confidence"}]}. '
    'Use empty strings for missing text and a number from 0 to 1 for confidence.'
)


def _request_configs() -> list[tuple[str, dict]]:
    """Structured-output settings, most widely accepted format first.

    Google has renamed these fields over time, so other formats are kept as
    fallbacks. The last option asks for JSON in the prompt only.
    """
    schema = {'responseMimeType': 'application/json', 'responseJsonSchema': SCHEMA}
    return [
        # Low thinking is much faster and enough for copying a prescription.
        ('schema+low-thinking', {'temperature': 0, **schema, 'thinkingConfig': {'thinkingLevel': 'low'}}),
        ('responseJsonSchema', {'temperature': 0, **schema}),
        ('json-only', {'temperature': 0, 'responseMimeType': 'application/json'}),
        ('responseFormat', {'temperature': 0, 'responseFormat': {
            'text': {'mimeType': 'application/json', 'schema': SCHEMA}}}),
    ]


def _google_error(response: httpx.Response) -> str:
    try:
        return str(response.json().get('error', {}).get('message', ''))[:300]
    except ValueError:
        return response.text[:300]


def gemini_reader(api_key: str | None = None, model: str | None = None,
                  post: Callable[..., httpx.Response] | None = None) -> Callable[[bytes, str], dict]:
    key = api_key or os.getenv('GEMINI_API_KEY', '').strip()
    first = model or os.getenv('GEMINI_MODEL', 'gemini-3.6-flash').strip()
    # Free-tier quotas (CareLink project, Dec 2026): 3.6/3.8/3 Flash 20 requests
    # a day each; 3.5 and 3.1 Flash Lite 500 a day each. The best reader is
    # tried first; when it is over its quota the next one is used.
    fallbacks = [m.strip() for m in os.getenv(
        'GEMINI_FALLBACK_MODELS',
        'gemini-3.8-flash,gemini-3-flash,gemini-3.5-flash-lite,gemini-3.1-flash-lite').split(',') if m.strip()]
    models = list(dict.fromkeys([first, *fallbacks]))
    send = post or httpx.post

    def read(image: bytes, mime: str) -> dict:
        if not key:
            raise ReaderUnavailable()
        parts = [
            {'text': PROMPT + '\n' + FIELDS_HINT},
            {'inline_data': {'mime_type': mime, 'data': base64.b64encode(image).decode()}},
        ]
        busy = overloaded = False
        for name in models:
            for label, config in _request_configs():
                call_started = time.monotonic()
                try:
                    response = send(
                        f'https://generativelanguage.googleapis.com/v1beta/models/{name}:generateContent',
                        headers={'x-goog-api-key': key, 'Content-Type': 'application/json'},
                        json={'contents': [{'role': 'user', 'parts': parts}], 'generationConfig': config},
                        timeout=httpx.Timeout(40.0, connect=10.0),
                    )
                except httpx.HTTPError as error:
                    log.warning('Gemini request failed: %s', type(error).__name__)
                    raise ReaderFailed('The reading service could not be reached. Please try again.') from error
                if response.status_code == 200:
                    log.warning('Gemini answered in %.1f s (model=%s config=%s)',
                                time.monotonic() - call_started, name, label)
                    return _parse(response)
                detail = _google_error(response)
                log.warning('Gemini %s with model=%s config=%s: %s', response.status_code, name, label, detail)
                if 'location is not supported' in detail.lower():
                    raise ReaderFailed('The reading service does not accept requests from this server\'s region.')
                if response.status_code == 404:
                    break  # Model not available for this key: try the next model.
                if response.status_code == 400 and 'API key' not in detail:
                    continue  # Request format not accepted: try the next format.
                if response.status_code in (401, 403) or 'API key' in detail:
                    raise ReaderFailed('Prescription reading is not set up correctly on the server (API key).')
                if response.status_code == 429:
                    # Each model has its own free quota: try the next one.
                    busy = True
                    break
                # Overloaded or failing (5xx): another model may still answer.
                overloaded = True
                break
        if overloaded:
            raise ReaderFailed('The reading service is busy right now. Please try again in a few minutes or enter the medicines manually.')
        if busy:
            raise ReaderFailed('Prescription reading has reached its limit for now. Please try again later or enter the medicines manually.')
        raise ReaderFailed('The reading service did not accept the request. Please try again later.')

    return read


def _parse(response: httpx.Response) -> dict:
    try:
        parts = response.json()['candidates'][0]['content']['parts']
        text = ''.join(part.get('text', '') for part in parts if not part.get('thought'))
        text = re.sub(r'^```(json)?|```$', '', text.strip()).strip()
        data = json.loads(text)
    except (KeyError, IndexError, TypeError, ValueError) as error:
        log.warning('Gemini returned an unexpected answer: %s', type(error).__name__)
        raise ReaderFailed('The reading service returned an unexpected answer. Please try again.') from error
    if not isinstance(data, dict):
        raise ReaderFailed('The reading service returned an unexpected answer. Please try again.')
    data.setdefault('medicines', [])
    return data


# --------------------------------------------------------------------------
# Draft building
# --------------------------------------------------------------------------
def _key(item: dict) -> str:
    return clean_name(item.get('name', ''))


_INJECTION = re.compile(r'^\s*(inj|injection)\b', re.I)


def is_injection(item: dict) -> bool:
    form = (item.get('form') or '').lower()
    return 'inj' in form or any(
        _INJECTION.match(item.get(field) or '') for field in ('name', 'line_text'))


def build_drafts(first: dict, second: dict | None = None) -> dict:
    """Combine one or two readings into reviewable drafts.

    When two readings are available, any medicine whose name differs between
    them is marked for checking, because disagreement signals uncertainty.
    """
    medicines = first.get('medicines') or []
    others = (second or {}).get('medicines') or []
    drafts, warnings = [], []
    if first.get('is_prescription') is False:
        warnings.append('This photo may not be a prescription. Check the medicines carefully.')
    for index, item in enumerate(medicines):
        read_name = (item.get('name') or '').strip()
        match = match_drug(read_name)
        frequency = parse_frequency(item.get('frequency', ''))
        confidence = float(item.get('confidence') or 0)
        notes = []
        status = match['status']
        if second is not None:
            names = {_key(other) for other in others}
            if _key(item) not in names and not any(
                SequenceMatcher(None, _key(item), n).ratio() >= 0.9 for n in names
            ):
                notes.append('Two readings of the photo disagreed on this name.')
                status = 'check' if status == 'matched' else status
        if confidence < 0.6 and status == 'matched':
            status = 'check'
            notes.append('The handwriting was not clear.')
        injection = is_injection(item)
        insulin = (match['generic'] or '').lower().startswith('insulin')
        # Most injections on a prescription are given once at the hospital or
        # clinic. They are kept apart and are only added if the patient chooses.
        clinic = injection and not insulin
        if clinic:
            notes.append('Injection: usually given at a hospital or clinic. Add it only if you inject it yourself at home.')
        elif insulin and injection:
            notes.append('Insulin injection you may give yourself at home. Check the units with your prescription.')
        if frequency.get('one_time'):
            notes.append('One-time dose ("stat"), usually given by the doctor or nurse. It does not need daily reminders.')
        elif frequency['as_needed']:
            notes.append('Marked "as needed". CareLink reminders need fixed times, so add times only if your doctor gave them.')
        elif frequency['needs_check'] and not clinic:
            notes.append('How often to take it could not be read. Enter the times yourself.')
        if status == 'unknown' and read_name and read_name.lower() != 'unreadable':
            notes.append('Not in CareLink\'s drug list (for example a homeopathic or less common medicine). Check the name carefully.')
        instructions = (item.get('instructions') or '').strip()
        if frequency.get('per_dose'):
            amount = _per_dose_text(frequency['per_dose'], item.get('form') or '')
            instructions = f'{amount}, {instructions}' if instructions else amount
        drafts.append({
            'id': f'draft-{index + 1}',
            'read_name': read_name or 'unreadable',
            'name': match['display'] or ('' if read_name.lower() == 'unreadable' else read_name),
            'generic': match['generic'],
            'match': status,
            'match_score': match['score'],
            'suggestions': match['suggestions'],
            'strength': (item.get('strength') or '').strip(),
            'form': (item.get('form') or '').strip() or ('injection' if injection else ''),
            'injection': injection,
            'clinic': clinic or bool(frequency.get('one_time')),
            'frequency_text': (item.get('frequency') or '').strip(),
            'times': frequency['times'],
            'as_needed': frequency['as_needed'],
            'duration_text': (item.get('duration') or '').strip(),
            'duration_days': parse_duration_days(item.get('duration', '')),
            'instructions': instructions,
            'line_text': (item.get('line_text') or '').strip(),
            'confidence': round(confidence, 2),
            'notes': notes,
        })
    if not drafts:
        warnings.append('No medicines could be read. Try a clearer, well-lit photo or enter the medicines manually.')
    return {'items': drafts, 'warnings': warnings}


def read_prescription(reader: Callable[[bytes, str], dict], image: bytes, mime: str, passes: int = 2,
                      grace: float = 6.0, deadline: float = 45.0) -> dict:
    """Read the photo once or twice (in parallel) and build drafts.

    Two readings let us flag names they disagree on, but the patient should not
    wait for a slow one: once the first reading arrives, the second gets only
    `grace` more seconds. Nothing is returned after `deadline` seconds.
    """
    started = time.monotonic()
    if passes <= 1:
        result = build_drafts(reader(image, mime))
        result['passes'] = 1
        _log_time(started, 1)
        return result
    pool = ThreadPoolExecutor(max_workers=2)
    try:
        futures = [pool.submit(reader, image, mime) for _ in range(2)]
        readings: list[dict] = []
        failures: list[str] = []
        pending = set(futures)
        end_at = started + deadline
        while pending:
            wait_for = end_at - time.monotonic()
            if readings:
                wait_for = min(wait_for, grace)
            if wait_for <= 0:
                break
            done, pending = wait(pending, timeout=wait_for, return_when=FIRST_COMPLETED)
            if not done:
                break
            for future in done:
                try:
                    readings.append(future.result())
                except ReaderUnavailable:
                    raise
                except ReaderFailed as error:
                    failures.append(str(error))
            if readings and pending:
                end_at = min(end_at, time.monotonic() + grace)
    finally:
        # Do not wait for a slow reading; it finishes (or times out) on its own.
        pool.shutdown(wait=False, cancel_futures=True)
    if not readings:
        # Show the reason the reading service gave (limit, busy, key problem).
        if failures:
            raise ReaderFailed(failures[0])
        if time.monotonic() - started >= deadline - 0.05:
            raise ReaderFailed('Reading the photo took too long. Please try again.')
        raise ReaderFailed('The photo could not be read. Please try again.')
    result = build_drafts(readings[0], readings[1] if len(readings) > 1 else None)
    result['passes'] = len(readings)
    if len(readings) == 1:
        result['warnings'].append('Only one reading of the photo was used, so names could not be '
                                  'double-checked. Check each medicine carefully.')
    _log_time(started, len(readings))
    return result


def _log_time(started: float, readings: int) -> None:
    log.warning('Prescription read in %.1f s using %d reading(s)', time.monotonic() - started, readings)
