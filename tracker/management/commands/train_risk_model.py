from django.core.management.base import BaseCommand
from tracker.ml import MODEL_PATH
from tracker.models import Checkpoint


class Command(BaseCommand):
    help = 'Train the readiness-risk model from checkpoints of completed expos'

    def handle(self, *a, **k):
        import joblib
        from sklearn.linear_model import LogisticRegression
        rows = Checkpoint.objects.filter(participation__expo__status='completed').select_related('participation')
        X = [[c.stage_idx, c.days_left, c.idle_days, c.notes, c.students] for c in rows]
        y = [int(c.participation.stage == 'completed') for c in rows]
        if len(X) < 30 or len(set(y)) < 2:
            return self.stdout.write(f'Need 30+ checkpoints with both outcomes (have {len(X)}). Keeping rule-based scoring.')
        joblib.dump(LogisticRegression(max_iter=1000).fit(X, y), MODEL_PATH)
        self.stdout.write(f'Model trained on {len(X)} checkpoints.')
