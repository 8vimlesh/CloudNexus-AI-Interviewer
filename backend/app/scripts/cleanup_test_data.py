"""Remove only UUID@example.org fixture accounts and their dependent records."""
import argparse
import json
import re
from datetime import datetime, UTC
from pathlib import Path

from sqlalchemy import create_engine, select, delete
from app.core.config import settings
from app.database.base import Base
import app.models  # noqa: F401

parser = argparse.ArgumentParser()
parser.add_argument('--apply', action='store_true')
args = parser.parse_args()
pattern = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}@example\.org$', re.I)
engine = create_engine(settings.sync_database_url)
tables = list(Base.metadata.sorted_tables)
with engine.begin() as db:
    rows = {t.name: [dict(r) for r in db.execute(select(t)).mappings()] for t in tables}
    chosen = {t.name: set() for t in tables}
    for name in ('candidates', 'users'):
        chosen[name] = {r['id'] for r in rows[name] if pattern.fullmatch(r['email'])}
    # Follow actual foreign keys. Abort if a fixture account owns real candidate data.
    changed = True
    while changed:
        changed = False
        all_ids = set().union(*chosen.values())
        for table in tables:
            for row in rows[table.name]:
                related = any(row[fk.parent.name] in chosen[fk.column.table.name] for fk in table.foreign_keys)
                related |= table.name == 'audit_logs' and row.get('entity_id') in all_ids
                if related and row['id'] not in chosen[table.name]:
                    chosen[table.name].add(row['id'])
                    changed = True
    for row in rows.get('applications', []):
        if row['id'] in chosen['applications'] and row['candidate_id'] not in chosen['candidates']:
            raise SystemExit('Stopped: a test-owned record is linked to a non-test candidate. Manual review required.')
    print(json.dumps({name: len(ids) for name, ids in chosen.items() if ids}, indent=2))
    if args.apply:
        backup = Path('test-data-backups')
        backup.mkdir(exist_ok=True)
        target = backup / (datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ') + '.json')
        target.write_text(json.dumps({name: [r for r in records if r['id'] in chosen[name]] for name, records in rows.items() if chosen[name]}, default=str, indent=2), encoding='utf-8')
        for table in reversed(tables):
            if chosen[table.name]:
                db.execute(delete(table).where(table.c.id.in_(chosen[table.name])))
        print('Deleted fixture records. Recovery snapshot: ' + str(target.resolve()))
