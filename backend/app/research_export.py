"""Export anonymous training data to a CSV file.

    python -m app.research_export training.csv

Includes:
  * research_records: anonymous copies kept from deleted accounts that agreed;
  * current patients who have "Help improve CareLink" switched on, anonymised
    on the fly with a new random ID on every export.
Nobody else's data is read. The file has no names, emails, account IDs,
medicine names, notes or calendar dates. Keep it out of the repository.
"""
import csv, sys
from sqlalchemy import select
from .database import User, ResearchRecord
from . import lifecycle

FIELDS = ['research_id', 'condition', 'day', 'hour', 'kind', 'outcome', 'value', 'secondary']


def export(path: str) -> int:
    from .main import create_app
    app = create_app()
    count = 0
    with app.state.sessions() as s, open(path, 'w', newline='') as handle:
        out = csv.DictWriter(handle, fieldnames=FIELDS)
        out.writeheader()
        for r in s.scalars(select(ResearchRecord)):
            out.writerow({k: getattr(r, k) for k in FIELDS}); count += 1
        for u in s.scalars(select(User).where(User.role == 'patient', User.enabled == 1)):
            if lifecycle.closure(s, u.id) or not lifecycle.research_opt_in(s, u.id):
                continue
            doses = lambda pid, start, end: app.state.doses_for(s, pid, start, end)
            for row in lifecycle.anonymous_rows(s, u, doses):
                out.writerow({k: row.get(k) for k in FIELDS}); count += 1
    return count


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python -m app.research_export training.csv')
    print(f'{export(sys.argv[1])} anonymous rows written to {sys.argv[1]}')
