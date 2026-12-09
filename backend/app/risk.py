"""Adherence-risk estimate for one patient, from their own recorded doses.

The model is the project's logistic regression, trained on SYNTHETIC
CareLink dose histories (see ML/synthetic). It estimates the chance that the
patient reports skipping at least one dose today, from seven counts of the
last 14 and 3 days. It is an experimental support signal for the patient and
their approved caregivers, never a diagnosis, and never proof that a medicine
was or was not swallowed.
"""
import hashlib
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

MODEL_PATH = Path(__file__).resolve().parent.parent / 'research' / 'model_parameters_SYNTHETIC.json'
REPORT_PATH = Path(__file__).resolve().parent.parent / 'research' / 'validation_report.json'

FEATURES = ['scheduled_doses_14d', 'taken_reports_14d', 'skipped_reports_14d',
            'unconfirmed_doses_14d', 'taken_reports_3d', 'skipped_reports_3d',
            'unconfirmed_doses_3d']

# Below MIN_DAYS of history there is too little to say anything.
MIN_DAYS = 7
# Display bands. The model's own decision threshold (0.5) marks "high".
MODERATE_FROM = 0.30

DISCLAIMER = ('Experimental estimate from a model trained on simulated data. '
              'It is not a medical assessment. Follow your doctor\'s advice.')

_WORDS = {
    'skipped_reports_14d': ('{n} dose{s} reported skipped in the last 14 days', 'skip'),
    'skipped_reports_3d': ('{n} dose{s} reported skipped in the last 3 days', 'skip'),
    'unconfirmed_doses_14d': ('{n} dose{s} not recorded in the last 14 days', 'record'),
    'unconfirmed_doses_3d': ('{n} dose{s} not recorded in the last 3 days', 'record'),
    'scheduled_doses_14d': ('Many doses to manage: {n} in the last 14 days', 'load'),
    'taken_reports_14d': ('{n} dose{s} recorded as taken in the last 14 days', 'taken'),
    'taken_reports_3d': ('{n} dose{s} recorded as taken in the last 3 days', 'taken'),
}


def load_model():
    raw = MODEL_PATH.read_bytes()
    model = json.loads(raw)
    if model.get('is_synthetic') is not True or model.get('feature_order') != FEATURES:
        raise ValueError('Unexpected model file')
    metrics = json.loads(REPORT_PATH.read_text())['metrics']['logistic_regression']
    return model, {
        'name': 'CareLink adherence risk',
        'version': 'synthetic-v1',
        'algorithm': 'Logistic regression (scikit-learn), standardised inputs',
        'trained_on': 'synthetic',
        'sha256': hashlib.sha256(raw).hexdigest(),
        'threshold': model['threshold'],
        'validation': {k: round(metrics[k], 3) for k in ('roc_auc', 'precision', 'recall', 'balanced_accuracy')},
    }


def features_from_doses(doses, cutoff):
    """The seven training features, counted exactly as in ML/synthetic.

    A dose with no report by the cutoff counts as not confirmed, never as skipped.
    """
    history = [d for d in doses if cutoff - timedelta(days=14) <= datetime.fromisoformat(d['scheduled_at']) < cutoff]
    recent = [d for d in history if datetime.fromisoformat(d['scheduled_at']) >= cutoff - timedelta(days=3)]

    def status(dose):
        report = dose.get('report')
        return report['outcome'] if report else 'not_confirmed'

    result = {'scheduled_doses_14d': len(history)}
    for suffix, rows in (('14d', history), ('3d', recent)):
        statuses = [status(d) for d in rows]
        result[f'taken_reports_{suffix}'] = statuses.count('taken')
        result[f'skipped_reports_{suffix}'] = statuses.count('skipped')
        result[f'unconfirmed_doses_{suffix}'] = statuses.count('not_confirmed')
    days = {datetime.fromisoformat(d['scheduled_at']).astimezone(cutoff.tzinfo).date() for d in history}
    return result, len(days)


def _suggestions(level, feats):
    tips = []
    if feats['unconfirmed_doses_3d'] or feats['unconfirmed_doses_14d'] >= 3:
        tips.append('Tap "I took it" each time you take a medicine, so your record is complete.')
    if feats['skipped_reports_14d'] >= 2:
        tips.append('If a medicine is hard to take or causes problems, talk to your doctor. Do not stop it on your own.')
    if level == 'high':
        tips.append('Your caregiver can see this and may check in with you.')
    if not tips:
        tips.append('Keep going. Recording every dose keeps this estimate accurate.')
    return tips


def estimate(doses, now=None, tz='Asia/Karachi'):
    """Risk for today, from the doses before today began (patient's local time)."""
    model, info = load_model()
    zone = ZoneInfo(tz)
    now = now or datetime.now(zone)
    cutoff = now.astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    feats, days = features_from_doses(doses, cutoff)
    base = {'model': info, 'features': feats, 'history_days': days,
            'for_day': cutoff.date().isoformat(), 'disclaimer': DISCLAIMER}
    if days < MIN_DAYS:
        return dict(base, status='not_enough_data', days_needed=MIN_DAYS - days,
                    message=f'Keep recording your doses. Your estimate appears after {MIN_DAYS} days of history.')

    z = [(feats[name] - mean) / scale
         for name, mean, scale in zip(FEATURES, model['scaler_mean'], model['scaler_scale'], strict=True)]
    logit = model['intercept'] + sum(c * v for c, v in zip(model['coefficients'], z, strict=True))
    score = 1 / (1 + math.exp(-logit))
    level = 'high' if score >= model['threshold'] else 'moderate' if score >= MODERATE_FROM else 'low'

    # Explanation: each input's push on the score (coefficient x standardised value).
    pushes = sorted(((c * v, name) for c, v, name in zip(model['coefficients'], z, FEATURES)), reverse=True)
    factors = []
    for push, name in pushes:
        n = feats[name]
        text, kind = _WORDS[name]
        if level == 'low' or push <= 0.05 or n == 0 or kind == 'taken':
            continue
        factors.append({'feature': name, 'text': text.format(n=n, s='' if n == 1 else 's'), 'weight': round(push, 3)})
    return dict(base, status='ok', score=round(score, 3), percent=round(score * 100), level=level,
                flagged=score >= model['threshold'], factors=factors[:3],
                outside_training_range=any(abs(v) > 3 for v in z),
                suggestions=_suggestions(level, feats))
