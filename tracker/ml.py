"""Readiness-risk prediction.
Until enough history exists, a transparent logistic heuristic is used.
`python manage.py train_risk_model` fits scikit-learn LogisticRegression on past
checkpoints (label: did the group finish at 'presented') and replaces it automatically."""
import math
import pathlib
from django.utils import timezone
from .models import Checkpoint, Participation

MODEL_PATH = pathlib.Path(__file__).parent / 'risk_model.joblib'
KEYS = [k for k, _ in Participation.STAGES]
_cache = {}


def features(p, idle=None):
    if p.expo is None or p.expo.date is None:
        days_left = -30          # or 0, or skip this project
    else:
        days_left = max((p.expo.date - timezone.localdate()).days, -30)
    idle = (timezone.now() - p.updated).days if idle is None else idle
    return [KEYS.index(p.stage), days_left, idle, min(p.notes.count(), 10), p.group.student_count]


def record(p, idle):
    f = features(p, idle)
    Checkpoint.objects.create(participation=p, stage_idx=f[0], days_left=f[1], idle_days=f[2],
                              notes=f[3], students=f[4])


def _heuristic(f):
    stage, days_left, idle, notes, _ = f
    z = -1 + 0.9 * stage + 0.04 * days_left - 0.08 * idle + 0.15 * notes
    return 1 / (1 + math.exp(-z))


def _model():
    if MODEL_PATH.exists():
        if 'm' not in _cache:
            import joblib
            _cache['m'] = joblib.load(MODEL_PATH)
        return _cache['m']


def risk(p):
    """Return chance (0-100) that the group will NOT be ready, plus a level."""
    f = features(p)
    m = _model()
    on_track = m.predict_proba([f])[0][1] if m else _heuristic(f)
    pct = round((1 - on_track) * 100)
    level = 'high' if pct >= 60 else 'medium' if pct >= 35 else 'low'
    return {'pct': pct, 'level': level, 'source': 'ML model' if m else 'rule-based'}
