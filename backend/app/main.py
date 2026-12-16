"""CareLink teaching MVP API. No treatment decisions or clinical ML claims."""
import base64, json, os, secrets, uuid
from datetime import datetime, timezone, timedelta, date
from zoneinfo import ZoneInfo
from fastapi import FastAPI, Depends, HTTPException, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from sqlalchemy import select, or_, delete, func
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from .database import (database, User, CaregiverProfile, SessionToken, Connection, Record, Audit,
                       SocialIdentity, SocialFlow, ProfilePhoto)
from .schemas import (Registration, Credentials, Profile, CaregiverProfileUpdate, Schedule, StopSchedule,
                      DoseReport, Reading, RequestConnection, Decision, Note, AccountStatus, Assignment,
                      PrescriptionPhoto, ImportantFlag, ConsentChange, DeleteRequest,
                      PhotoUpload)
from . import lifecycle
from .privacy import render_html as privacy_html
from . import risk as risk_model
from .prescriptions import gemini_reader, read_prescription, ReaderUnavailable, ReaderFailed
from .security import password_hash, verify_password, digest, RateLimit
from .social_auth import register_social_routes
from .native_auth import register_native_routes

def now(): return datetime.now(timezone.utc).isoformat()
def uid(): return str(uuid.uuid4())
def public(user): return {k: getattr(user, k) for k in ('id', 'name', 'role', 'condition')}
def unpack(record): return dict(json.loads(record.body), id=record.id, version=record.version, received_at=record.created)

def create_app(url=None):
    app = FastAPI(title='CareLink', version='0.3.0')
    sessions = database(url)
    app.state.sessions = sessions
    # Replaceable in tests; reads GEMINI_API_KEY / GEMINI_MODEL from the environment.
    app.state.prescription_reader = gemini_reader()
    limiter = RateLimit()
    app.add_middleware(CORSMiddleware,
        allow_origins=os.getenv('CORS_ORIGINS', 'http://localhost:4200').split(','),
        allow_methods=['GET', 'POST', 'PUT', 'DELETE'], allow_headers=['Authorization', 'Content-Type'])

    def db():
        with sessions() as session:
            yield session

    def signed_in(authorization: str = Header(default=''), s=Depends(db)):
        """Any valid sign-in, including an account waiting to be deleted."""
        token = authorization.removeprefix('Bearer ')
        row = s.get(SessionToken, digest(token))
        if not row or row.expires < now(): raise HTTPException(401, 'Please sign in again')
        result = s.get(User, row.user_id)
        if not result or not result.enabled: raise HTTPException(401, 'Account unavailable')
        return result

    def user(u=Depends(signed_in), s=Depends(db)):
        if lifecycle.closure(s, u.id):
            raise HTTPException(423, 'This account is scheduled for deletion. Restore it to continue.')
        return u

    def patient(u=Depends(user)):
        if u.role != 'patient': raise HTTPException(403, 'Only patients can change their records')
        return u

    def caregiver(u=Depends(user)):
        if u.role != 'caregiver':
            raise HTTPException(403, 'Caregiver account required')
        return u

    def admin(u=Depends(user)):
        if u.role != 'admin': raise HTTPException(403, 'Administrator required')
        return u

    def audit(s, u, action, target, previous=''):
        s.add(Audit(id=uid(), actor=u.id, action=action, target=target, at=now(), previous=previous))

    def connection_access(s, u, patient_id):
        if u.id == patient_id and u.role == 'patient': return None
        row = s.scalar(select(Connection).where(Connection.patient == patient_id,
                Connection.caregiver == u.id, Connection.state == 'active'))
        if not row: raise HTTPException(403, 'No active patient-approved connection')
        return row

    def login_result(s, u):
        token = secrets.token_urlsafe(40)
        s.add(SessionToken(digest=digest(token), user_id=u.id,
            expires=(datetime.now(timezone.utc) + timedelta(days=int(os.getenv('SESSION_DAYS', '30')))).isoformat()))
        s.commit()
        result = {'token': token, 'user': public(u)}
        closing = lifecycle.closure(s, u.id)
        if closing:
            # Signed in, but only to restore the account or sign out again.
            result['closing'] = lifecycle.closing_info(closing)
        return result

    def purge_due():
        """Permanently delete accounts whose 30 days are over. Runs at start-up
        and at most every few hours while the server is busy."""
        app.state.last_purge = datetime.now(timezone.utc)
        with sessions() as s:
            return lifecycle.purge_due(s, lambda pid, start, end: build_doses(s, pid, start, end))

    def purge_if_due():
        last = getattr(app.state, 'last_purge', None)
        if last is None or datetime.now(timezone.utc) - last > timedelta(hours=6):
            try: purge_due()
            except Exception: pass   # never block a request because of cleanup

    register_social_routes(app, sessions, limiter, login_result)
    register_native_routes(app, sessions, limiter, login_result)

    @app.get('/health')
    def health():
        purge_if_due()
        return {'status': 'ok', 'mode': 'FYP demonstration; fictional data only'}

    @app.get('/research/synthetic-example')
    def synthetic_example(u=Depends(user)):
        if u.role not in ('caregiver','coordinator','admin'): raise HTTPException(403,'Portal account required')
        from .research import example_prediction
        return example_prediction()

    @app.post('/auth/register', status_code=201)
    def register(data: Registration, request: Request, s=Depends(db)):
        limiter.check(('register', request.client.host), 10)
        u = User(id='CL-' + secrets.token_hex(8).upper(), email=data.email,
                 password=password_hash(data.password), name=data.name, role=data.role)
        s.add(u)
        try: s.commit()
        except IntegrityError:
            s.rollback()
            raise HTTPException(409, 'Unable to register that email. Try signing in.')
        return login_result(s, u)

    @app.post('/auth/login')
    def login(data: Credentials, request: Request, s=Depends(db)):
        limiter.check(('login', request.client.host), 30)
        u = s.scalar(select(User).where(User.email == data.email))
        if not u or not u.enabled or not verify_password(data.password, u.password):
            raise HTTPException(401, 'Email or password is incorrect')
        return login_result(s, u)

    @app.post('/auth/logout')
    def logout(authorization: str = Header(), u=Depends(signed_in), s=Depends(db)):
        row = s.get(SessionToken, digest(authorization.removeprefix('Bearer ')))
        if row: s.delete(row)
        s.commit()
        return {'signed_out': True}

    def photo_version(s, user_id):
        row = s.get(ProfilePhoto, user_id)
        return row.updated if row else None

    @app.get('/me')
    def me(u=Depends(user), s=Depends(db)): return public(u) | {'photo': photo_version(s, u.id)}

    @app.put('/me/photo')
    def save_photo(data: PhotoUpload, u=Depends(user), s=Depends(db)):
        """Save a small profile photo. The phone shrinks it to about 512 px first."""
        try:
            image = base64.b64decode(data.image_base64, validate=True)
        except ValueError:
            raise HTTPException(422, 'The photo could not be opened. Please choose another.')
        if len(image) > 300_000:
            raise HTTPException(413, 'The photo is too large. Please choose another.')
        if image[:3] == b'\xff\xd8\xff':
            mime = 'image/jpeg'
        elif image[:8] == b'\x89PNG\r\n\x1a\n':
            mime = 'image/png'
        else:
            raise HTTPException(422, 'Use a JPEG or PNG photo.')
        row = s.get(ProfilePhoto, u.id)
        if row is None:
            row = ProfilePhoto(user_id=u.id, data='', mime=mime, updated='')
            s.add(row)
        row.data, row.mime, row.updated = data.image_base64, mime, now()
        audit(s, u, 'photo.update', u.id)
        s.commit()
        return {'photo': row.updated}

    @app.delete('/me/photo')
    def remove_photo(u=Depends(user), s=Depends(db)):
        row = s.get(ProfilePhoto, u.id)
        if row:
            s.delete(row); audit(s, u, 'photo.remove', u.id); s.commit()
        return {'photo': None}

    def can_see_photo(s, viewer, owner_id):
        """Your own photo; a patient you care for (approved); a caregiver who asked or was approved."""
        if viewer.id == owner_id:
            return True
        if viewer.role == 'patient':
            states = ('active', 'pending')
            match = (Connection.patient == viewer.id, Connection.caregiver == owner_id)
        else:
            states = ('active',)
            match = (Connection.caregiver == viewer.id, Connection.patient == owner_id)
        return s.scalar(select(Connection.id).where(*match, Connection.state.in_(states)).limit(1)) is not None

    @app.get('/users/{user_id}/photo')
    def photo(user_id: str, u=Depends(user), s=Depends(db)):
        if not can_see_photo(s, u, user_id):
            raise HTTPException(403, 'No approved connection')
        row = s.get(ProfilePhoto, user_id)
        if not row or lifecycle.closure(s, user_id):
            raise HTTPException(404, 'No photo')
        return {'image_base64': row.data, 'mime': row.mime, 'photo': row.updated}

    @app.put('/me')
    def update_profile(data: Profile, u=Depends(user), s=Depends(db)):
        if not data.name.strip(): raise HTTPException(422, 'Name required')
        audit(s, u, 'profile.update', u.id)
        u.name, u.condition = data.name.strip(), data.condition
        s.commit()
        return public(u)

    @app.get('/me/caregiver-profile')
    def caregiver_profile(u=Depends(caregiver), s=Depends(db)):
        profile = s.get(CaregiverProfile, u.id)
        return {'clinic_name': profile.clinic_name if profile else ''}

    @app.put('/me/caregiver-profile')
    def save_caregiver_profile(data: CaregiverProfileUpdate, u=Depends(caregiver), s=Depends(db)):
        insert = sqlite_insert if s.get_bind().dialect.name == 'sqlite' else postgres_insert
        change = insert(CaregiverProfile).values(user_id=u.id, clinic_name=data.clinic_name)
        s.execute(change.on_conflict_do_update(
            index_elements=[CaregiverProfile.user_id],
            set_={'clinic_name': change.excluded.clinic_name},
        ))
        audit(s, u, 'caregiver_profile.update', u.id)
        s.commit()
        return {'clinic_name': data.clinic_name}

    @app.get('/patients/{patient_id}/schedules')
    def schedules(patient_id: str, u=Depends(user), s=Depends(db)):
        connection_access(s, u, patient_id)
        return [unpack(r) for r in s.scalars(select(Record).where(Record.owner == patient_id, Record.kind == 'schedule'))]

    @app.post('/schedules', status_code=201)
    def add_schedule(data: Schedule, u=Depends(patient), s=Depends(db)):
        today = datetime.now(ZoneInfo(data.timezone)).date()
        if data.start < today: raise HTTPException(422, 'New schedules start today or later')
        key = uid()
        row = Record(id=key, owner=u.id, kind='schedule', key=key,
                     body=data.model_dump_json(), created=now())
        s.add(row); audit(s, u, 'schedule.create', key); s.commit()
        return unpack(row)

    @app.post('/schedules/{schedule_id}/stop')
    def stop_schedule(schedule_id: str, data: StopSchedule, u=Depends(patient), s=Depends(db)):
        row = s.get(Record, schedule_id)
        if not row or row.owner != u.id or row.kind != 'schedule': raise HTTPException(404, 'Schedule not found')
        body = json.loads(row.body)
        today = datetime.now(ZoneInfo(body['timezone'])).date()
        if data.end < today or data.end < date.fromisoformat(body['start']): raise HTTPException(422, 'Cannot change historical schedule days')
        if body.get('end') and data.end.isoformat() > body['end']: raise HTTPException(409, 'Create a new schedule to extend it')
        audit(s, u, 'schedule.stop', row.id, row.body)
        body['end'] = data.end.isoformat(); row.body = json.dumps(body); row.version += 1
        s.commit(); return unpack(row)

    def build_doses(s, patient_id, start, end):
        schedules = s.scalars(select(Record).where(Record.owner == patient_id, Record.kind == 'schedule')).all()
        reports = {r.key: unpack(r) for r in s.scalars(select(Record).where(Record.owner == patient_id, Record.kind == 'report'))}
        result = []
        for row in schedules:
            schedule = json.loads(row.body)
            day = max(start, date.fromisoformat(schedule['start']))
            finish = min(end, date.fromisoformat(schedule['end'])) if schedule.get('end') else end
            while day <= finish:
                for clock in schedule['times']:
                    key = f'{row.id}|{day}|{clock}'
                    at = datetime.fromisoformat(f'{day}T{clock}').replace(tzinfo=ZoneInfo(schedule['timezone']))
                    report = reports.get(key)
                    result.append({'key': key, 'schedule_id': row.id, 'day': str(day), 'time': clock,
                        'name': schedule['name'], 'instructions': schedule['instructions'], 'timezone': schedule['timezone'],
                        'important': bool(schedule.get('important')),
                        'scheduled_at': at.isoformat(), 'report': report,
                        'status': report['outcome'] if report else ('upcoming' if at > datetime.now(timezone.utc) else 'not_confirmed')})
                day += timedelta(days=1)
        return sorted(result, key=lambda d: datetime.fromisoformat(d['scheduled_at']))

    def risk_for(s, patient_id, store=True):
        """Today's adherence-risk estimate; saved once per day as a prediction record."""
        zone = 'Asia/Karachi'
        first = s.scalar(select(Record.body).where(Record.owner == patient_id, Record.kind == 'schedule').limit(1))
        if first: zone = json.loads(first).get('timezone', zone)
        today = datetime.now(ZoneInfo(zone)).date()
        result = risk_model.estimate(build_doses(s, patient_id, today - timedelta(days=15), today), tz=zone)
        if store and result['status'] == 'ok':
            body = json.dumps({k: result[k] for k in ('for_day', 'score', 'level', 'flagged', 'features')}
                              | {'model_sha256': result['model']['sha256'], 'computed_at': now()})
            row = s.scalar(select(Record).where(Record.owner == patient_id, Record.kind == 'risk', Record.key == result['for_day']))
            if row:
                if json.loads(row.body)['score'] != result['score']:
                    row.body = body; row.version += 1; row.created = now()
            else:
                s.add(Record(id=uid(), owner=patient_id, kind='risk', key=result['for_day'], body=body, created=now()))
            try: s.commit()
            except IntegrityError: s.rollback()
        return result

    @app.get('/patients/{patient_id}/risk')
    def adherence_risk(patient_id: str, u=Depends(user), s=Depends(db)):
        connection_access(s, u, patient_id)
        return risk_for(s, patient_id)

    @app.get('/patients/{patient_id}/risk/history')
    def adherence_risk_history(patient_id: str, days: int = 30, u=Depends(user), s=Depends(db)):
        connection_access(s, u, patient_id)
        rows = s.scalars(select(Record).where(Record.owner == patient_id, Record.kind == 'risk')).all()
        items = sorted((json.loads(r.body) for r in rows), key=lambda b: b['for_day'], reverse=True)
        return [{k: b[k] for k in ('for_day', 'score', 'level', 'flagged')} for b in items[:max(1, min(days, 90))]]

    @app.get('/patients/{patient_id}/doses')
    def doses(patient_id: str, start: date, end: date, u=Depends(user), s=Depends(db)):
        connection_access(s, u, patient_id)
        if end < start or (end-start).days > 90: raise HTTPException(422, 'Choose at most 90 days')
        return build_doses(s, patient_id, start, end)

    @app.delete('/schedules/{schedule_id}')
    def delete_schedule(schedule_id: str, u=Depends(patient), s=Depends(db)):
        """Remove a medicine added by mistake. Medicines with dose records are
        stopped instead (end date), so the patient's history is never lost."""
        row = s.get(Record, schedule_id)
        if not row or row.owner != u.id or row.kind != 'schedule': raise HTTPException(404, 'Schedule not found')
        used = s.scalar(select(Record.id).where(Record.owner == u.id, Record.kind == 'report',
                                                Record.key.like(schedule_id + '|%')).limit(1))
        if used: raise HTTPException(409, 'This medicine has dose records. Use Stop taking instead, so your history is kept.')
        audit(s, u, 'schedule.delete', row.id, row.body)
        s.delete(row); s.commit()
        return {'deleted': schedule_id}

    @app.get('/me/delete-summary')
    def delete_summary(u=Depends(user), s=Depends(db)):
        """What deleting this account would remove, shown before confirming."""
        links = s.scalars(select(Connection).where(
            or_(Connection.patient == u.id, Connection.caregiver == u.id),
            Connection.state.in_(('active', 'pending')))).all()
        def count(kind):
            return s.scalar(select(func.count()).select_from(Record).where(
                Record.owner == u.id, Record.kind == kind)) or 0
        notes = 0
        for link in links:
            if link.caregiver == u.id:
                notes += s.scalar(select(func.count()).select_from(Record).where(
                    Record.kind == 'note', Record.key.like(link.id + '|%'))) or 0
        return {
            'role': u.role,
            'connections': len(links),
            'medicines': count('schedule'),
            'reports': count('report'),
            'readings': count('reading'),
            'notes_written': notes,
        }

    @app.post('/me/delete')
    def delete_account(data: DeleteRequest, u=Depends(user), s=Depends(db)):
        """Deactivate the account now and delete it permanently after the grace period.

        Google Play requires account deletion for apps that let people create
        accounts. The owner can restore it by signing in before the date shown.
        """
        if data.confirm != 'DELETE':
            raise HTTPException(422, 'Type DELETE to confirm.')
        if data.keep_anonymous is not None:
            lifecycle.record_consent(s, u.id, 'research', data.keep_anonymous, lifecycle.POLICY_VERSION, 'delete')
        audit(s, u, 'account.close', u.id)
        row = lifecycle.close_account(s, u)
        s.commit()
        if lifecycle.grace_days() == 0:
            purge_due()
        return {'deleted': True, 'delete_on': row.purge_after[:10], 'grace_days': lifecycle.grace_days()}

    @app.post('/me/restore')
    def restore_account(u=Depends(signed_in), s=Depends(db)):
        """Undo a deletion request during the grace period."""
        if not lifecycle.restore_account(s, u):
            raise HTTPException(409, 'This account is not scheduled for deletion.')
        audit(s, u, 'account.restore', u.id)
        s.commit()
        return {'restored': True, 'user': public(u)}

    @app.get('/me/consents')
    def consents(u=Depends(user), s=Depends(db)):
        return lifecycle.consent_status(s, u.id)

    @app.post('/me/consents')
    def save_consent(data: ConsentChange, u=Depends(user), s=Depends(db)):
        """Record a privacy choice. Every change is kept, so there is proof of what was agreed."""
        if data.kind == 'terms' and not data.granted:
            raise HTTPException(422, 'The privacy policy must be accepted to use CareLink.')
        lifecycle.record_consent(s, u.id, data.kind, data.granted, data.policy_version, data.source)
        s.commit()
        return lifecycle.consent_status(s, u.id)

    @app.post('/schedules/{schedule_id}/important')
    def mark_important(schedule_id: str, data: ImportantFlag, u=Depends(patient), s=Depends(db)):
        """The patient decides which medicines alert their approved caregivers."""
        row = s.get(Record, schedule_id)
        if not row or row.owner != u.id or row.kind != 'schedule': raise HTTPException(404, 'Schedule not found')
        body = json.loads(row.body)
        audit(s, u, 'schedule.important', row.id, row.body)
        body['important'] = data.important; row.body = json.dumps(body); row.version += 1
        s.commit(); return unpack(row)

    @app.get('/caregiver/alerts')
    def caregiver_alerts(u=Depends(caregiver), s=Depends(db)):
        """Important doses that need attention, for patients who approved this caregiver.

        A dose is listed when it was reported skipped, or when it is still not
        confirmed ALERT_AFTER_MINUTES after its time. "Not confirmed" is not
        "missed": the patient may have taken it offline, so the patient's last
        upload time is included.
        """
        grace = timedelta(minutes=int(os.getenv('ALERT_AFTER_MINUTES', '60')))
        current = datetime.now(timezone.utc)
        today = datetime.now(ZoneInfo('Asia/Karachi')).date()
        alerts = []
        rows = s.scalars(select(Connection).where(Connection.caregiver == u.id, Connection.state == 'active')).all()
        for connection in rows:
            account = s.get(User, connection.patient)
            last = s.scalar(select(Audit.at).where(Audit.actor == connection.patient).order_by(Audit.at.desc()).limit(1))
            estimate = risk_for(s, connection.patient)
            if estimate['status'] == 'ok' and estimate['flagged']:
                alerts.append({'key': f"risk|{connection.patient}|{estimate['for_day']}", 'patient_id': connection.patient,
                               'patient_name': account.name, 'medicine': '', 'reason': 'high_risk',
                               'scheduled_at': datetime.combine(date.fromisoformat(estimate['for_day']), datetime.min.time(),
                                                                ZoneInfo('Asia/Karachi')).isoformat(),
                               'score': estimate['score'], 'factors': [f['text'] for f in estimate['factors']],
                               'patient_last_update': last})
            for dose in build_doses(s, connection.patient, today - timedelta(days=1), today):
                if not dose['important']:
                    continue
                at = datetime.fromisoformat(dose['scheduled_at'])
                if current - at > timedelta(hours=24):
                    continue
                if dose['status'] == 'skipped':
                    reason = 'skipped'
                elif dose['status'] == 'not_confirmed' and current - at >= grace:
                    reason = 'not_confirmed'
                else:
                    continue
                alerts.append({'key': dose['key'], 'patient_id': connection.patient, 'patient_name': account.name,
                               'medicine': dose['name'], 'scheduled_at': dose['scheduled_at'], 'reason': reason,
                               'patient_last_update': last})
        return sorted(alerts, key=lambda a: a['scheduled_at'], reverse=True)

    @app.post('/reports')
    def save_report(data: DoseReport, u=Depends(patient), s=Depends(db)):
        schedule_row = s.get(Record, data.schedule_id)
        if not schedule_row or schedule_row.owner != u.id or schedule_row.kind != 'schedule': raise HTTPException(404, 'Schedule not found')
        schedule = json.loads(schedule_row.body)
        if str(data.day) < schedule['start'] or (schedule.get('end') and str(data.day) > schedule['end']) or data.time not in schedule['times']:
            raise HTTPException(422, 'Dose is outside this schedule')
        if data.day > datetime.now(ZoneInfo(schedule['timezone'])).date(): raise HTTPException(422, 'Cannot report a future day')
        key = f'{data.schedule_id}|{data.day}|{data.time}'
        row = s.scalar(select(Record).where(Record.owner == u.id, Record.kind == 'report', Record.key == key).with_for_update())
        if row and json.loads(row.body)['request_id'] == data.request_id:
            old = json.loads(row.body)
            if any(old.get(k) != v for k,v in data.model_dump(mode='json').items()): raise HTTPException(409, 'Request ID was reused with different content')
            return unpack(row)
        if (row.version if row else 0) != data.expected_version: raise HTTPException(409, 'Report changed on another device. Refresh and review before correcting.')
        if row:
            audit(s, u, 'report.correct', row.id, row.body)
            row.body = data.model_dump_json(); row.version += 1; row.created = now()
        else:
            row = Record(id=uid(), owner=u.id, kind='report', key=key, body=data.model_dump_json(), created=now())
            s.add(row); audit(s, u, 'report.create', row.id)
        try: s.commit()
        except IntegrityError:
            s.rollback(); raise HTTPException(409, 'Another report was saved. Refresh and review.')
        return unpack(row)

    @app.get('/patients/{patient_id}/readings')
    def readings(patient_id: str, u=Depends(user), s=Depends(db)):
        connection_access(s, u, patient_id)
        rows = [unpack(r) for r in s.scalars(select(Record).where(Record.owner == patient_id, Record.kind == 'reading'))]
        # Newest measurement first, even when an older reading is entered later.
        return sorted(rows, key=lambda r: datetime.fromisoformat(r['measured_at']), reverse=True)

    def scan_quota(s, u):
        """Scans this patient has used today (Pakistan time) and the daily limit.

        Reading a photo uses the shared Gemini quota (free tier: a few hundred
        requests a day across all models), so each patient gets a fair share.
        """
        limit = max(1, int(os.getenv('PRESCRIPTION_DAILY_LIMIT', '5')))
        local = datetime.now(ZoneInfo('Asia/Karachi'))
        midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
        start = midnight.astimezone(timezone.utc).isoformat()
        used = len(s.scalars(select(Audit.id).where(
            Audit.actor == u.id, Audit.action == 'prescription.read', Audit.at >= start)).all())
        return {'limit': limit, 'used': used, 'left': max(0, limit - used)}

    @app.get('/privacy', response_class=HTMLResponse, include_in_schema=False)
    def privacy_policy():
        """Public privacy policy (Google Play requires a non-PDF web page)."""
        return HTMLResponse(privacy_html())

    @app.get('/prescriptions/quota')
    def prescription_quota(u=Depends(patient), s=Depends(db)):
        return scan_quota(s, u)

    @app.post('/prescriptions/extract')
    def extract_prescription(data: PrescriptionPhoto, u=Depends(patient), s=Depends(db)):
        """Read a prescription photo into editable drafts. Saves no schedule and no photo."""
        limiter.check(('prescription', u.id), 15)
        quota = scan_quota(s, u)
        if quota['left'] == 0:
            raise HTTPException(429, f"You can scan up to {quota['limit']} prescriptions a day. "
                                     'Please try again tomorrow or enter the medicines manually.')
        try:
            image = base64.b64decode(data.image_base64, validate=True)
        except ValueError:
            raise HTTPException(422, 'The photo could not be opened. Please take it again.')
        if len(image) > 8_000_000:
            raise HTTPException(413, 'The photo is too large. Please take it again.')
        passes = 2 if os.getenv('PRESCRIPTION_PASSES', '2') != '1' else 1
        try:
            result = read_prescription(app.state.prescription_reader, image, data.mime_type, passes)
        except ReaderUnavailable:
            raise HTTPException(503, 'Prescription reading is not set up on this server yet.')
        except ReaderFailed as error:
            raise HTTPException(502, str(error))
        audit(s, u, 'prescription.read', f"{len(result['items'])} drafts")
        s.commit()
        result['notice'] = 'These are drafts read from a photo. Check every medicine against your prescription before adding it.'
        result['scans_left'] = quota['left'] - 1
        return result

    @app.post('/readings', status_code=201)
    def add_reading(data: Reading, u=Depends(patient), s=Depends(db)):
        key = uid(); row = Record(id=key, owner=u.id, kind='reading', key=key, body=data.model_dump_json(), created=now())
        s.add(row); audit(s,u,'reading.create', key); s.commit(); return unpack(row)

    @app.get('/connections')
    def connections(u=Depends(user), s=Depends(db)):
        rows = s.execute(
            select(Connection, CaregiverProfile.clinic_name)
            .outerjoin(CaregiverProfile, CaregiverProfile.user_id == Connection.caregiver)
            .where(or_(Connection.patient == u.id, Connection.caregiver == u.id),
                   Connection.state != 'closed')
        ).all()
        result = []
        for row, clinic_name in rows:
            patient_account = s.get(User, row.patient)
            caregiver_account = s.get(User, row.caregiver)
            result.append(dict(
                id=row.id, patient=row.patient, caregiver=row.caregiver, state=row.state,
                patient_name=patient_account.name, caregiver_name=caregiver_account.name,
                caregiver_role=caregiver_account.role,
                caregiver_clinic_name=(clinic_name or None) if row.state in ('pending', 'active') else None,
                # Photo versions, only where the other person may see the photo.
                patient_photo=photo_version(s, row.patient) if row.state == 'active' else None,
                caregiver_photo=photo_version(s, row.caregiver) if row.state in ('pending', 'active') else None,
            ))
        return result

    @app.post('/connections', status_code=201)
    def request_connection(data: RequestConnection, u=Depends(caregiver), s=Depends(db)):
        limiter.check(('connection', u.id), 10)
        p = s.get(User, data.patient_id.removeprefix('carelink:patient:'))
        if not p or p.role != 'patient': raise HTTPException(404, 'Patient ID not found')
        existing = s.scalar(select(Connection).where(Connection.patient==p.id, Connection.caregiver==u.id, Connection.state.in_(['pending','active'])))
        if existing: raise HTTPException(409, 'A request or connection already exists')
        row=Connection(id=uid(),patient=p.id,caregiver=u.id,state='pending',created=now())
        s.add(row); audit(s,u,'connection.request',row.id); s.commit()
        return {'id':row.id,'state':row.state}

    @app.post('/connections/{connection_id}')
    def decide(connection_id: str, data: Decision, u=Depends(user), s=Depends(db)):
        row=s.get(Connection,connection_id)
        if not row or u.id not in (row.patient,row.caregiver): raise HTTPException(404,'Connection not found')
        if data.action in ('accept','decline'):
            if u.id != row.patient or row.state != 'pending': raise HTTPException(409,'Only the patient can decide a pending request')
            row.state='active' if data.action=='accept' else 'declined'
        else:
            required = row.patient if data.action=='remove' else row.caregiver
            if u.id != required or row.state != 'active': raise HTTPException(403,'Cannot perform this action')
            row.state='removed'
        audit(s,u,'connection.'+data.action,row.id); s.commit(); return {'state':row.state}

    @app.get('/connections/{connection_id}/notes')
    def notes(connection_id: str, u=Depends(user), s=Depends(db)):
        row=s.get(Connection,connection_id)
        if not row or row.state!='active' or u.id not in (row.patient,row.caregiver): raise HTTPException(403,'No active connection')
        return [unpack(r) for r in s.scalars(select(Record).where(Record.owner==row.patient,Record.kind=='note',Record.key.like(connection_id+'|%')).order_by(Record.created.desc()))]

    @app.post('/connections/{connection_id}/notes', status_code=201)
    def add_note(connection_id: str, data: Note, u=Depends(user), s=Depends(db)):
        row=s.get(Connection,connection_id)
        if not row or row.state!='active' or u.id!=row.caregiver: raise HTTPException(403,'Only this connected caregiver can add a note')
        if not data.text.strip(): raise HTTPException(422,'Note required')
        key=uid(); note=Record(id=key,owner=row.patient,kind='note',key=connection_id+'|'+key,
            body=json.dumps({'text':data.text.strip(),'author':u.name,'connection_id':connection_id}),created=now())
        s.add(note); audit(s,u,'note.create',key); s.commit(); return unpack(note)

    @app.get('/patients/{patient_id}/summary')
    def summary(patient_id: str, start: date, end: date, u=Depends(user), s=Depends(db)):
        rows = doses(patient_id,start,end,u,s)
        elapsed = [d for d in rows if datetime.fromisoformat(d['scheduled_at']) <= datetime.now(timezone.utc)]
        counts = {status: sum(d['status']==status for d in elapsed) for status in ('taken','skipped','not_confirmed')}
        return dict(counts, expected=len(elapsed), reporting_coverage=(counts['taken']+counts['skipped'])/len(elapsed) if elapsed else None,
                    received_at=now(), ml=(lambda e: {'status': 'experimental', 'level': e.get('level'), 'score': e.get('score'),
                    'estimate_status': e['status'], 'note': risk_model.DISCLAIMER})(risk_for(s, patient_id, store=False)),
                    definition='Elapsed scheduled doses only. No response is not a skipped dose.')

    @app.get('/patients/{patient_id}/profile')
    def shared_profile(patient_id: str, u=Depends(user), s=Depends(db)):
        connection_access(s,u,patient_id)
        p=s.get(User,patient_id)
        if not p: raise HTTPException(404,'Patient not found')
        return public(p)

    @app.get('/admin/accounts')
    def accounts(u=Depends(admin),s=Depends(db)):
        # Administrators see account metadata, never patients' health records here.
        return [dict(id=r.id,name=r.name,role=r.role,enabled=bool(r.enabled)) for r in s.scalars(select(User))]

    @app.put('/admin/accounts/{account_id}')
    def status(account_id: str,data: AccountStatus,u=Depends(admin),s=Depends(db)):
        row=s.get(User,account_id)
        if not row: raise HTTPException(404,'Account not found')
        if row.id==u.id: raise HTTPException(409,'Cannot disable your own administrator account')
        row.enabled=int(data.enabled);audit(s,u,'account.status',row.id);s.commit()
        return {'enabled':bool(row.enabled)}

    @app.post('/admin/assignments',status_code=201)
    def assign(data: Assignment,u=Depends(admin),s=Depends(db)):
        p=s.get(User,data.patient_id);co=s.get(User,data.coordinator_id)
        if not p or p.role!='patient' or not co or co.role!='coordinator': raise HTTPException(422,'Choose a patient and a coordinator')
        old=s.scalar(select(Connection).where(Connection.patient==p.id,Connection.caregiver==co.id,Connection.state.in_(['active','pending'])))
        if old: raise HTTPException(409,'Assignment already exists')
        row=Connection(id=uid(),patient=p.id,caregiver=co.id,state='pending',created=now())
        s.add(row);audit(s,u,'coordinator.assign.pending',row.id);s.commit()
        return {'id':row.id,'state':'pending','message':'Patient approval is required'}

    @app.get('/admin/activity')
    def activity(u=Depends(admin),s=Depends(db)):
        # Correction bodies may contain health information; never expose them to admins.
        return [dict(id=r.id,actor=r.actor,action=r.action,target=r.target,at=r.at)
                for r in s.scalars(select(Audit).order_by(Audit.at.desc()).limit(100))]

    @app.get('/connections/{connection_id}/alerts')
    def alerts(connection_id: str,u=Depends(user),s=Depends(db)):
        relation=s.get(Connection,connection_id)
        if not relation or relation.state!='active' or u.id not in (relation.patient,relation.caregiver): raise HTTPException(403,'No active connection')
        # One deterministic review item per explicit skipped report. No inferred skips or ML alarms.
        reports=s.scalars(select(Record).where(Record.owner==relation.patient,Record.kind=='report')).all()
        acknowledged={r.key for r in s.scalars(select(Record).where(Record.owner==u.id,Record.kind=='ack'))}
        result=[]
        for r in reports:
            body=json.loads(r.body)
            if body['outcome']=='skipped':
                key=f'{connection_id}|{r.id}|{r.version}'
                result.append({'id':key,'day':body['day'],'message':'Patient reported a skipped dose. Review the record; do not infer treatment changes.',
                               'acknowledged':key in acknowledged,'report_id':r.id})
        return result

    @app.post('/connections/{connection_id}/alerts/{report_id}/ack')
    def acknowledge(connection_id: str,report_id: str,u=Depends(user),s=Depends(db)):
        relation=s.get(Connection,connection_id)
        if not relation or relation.state!='active' or u.id!=relation.caregiver: raise HTTPException(403,'Active caregiver or coordinator required')
        report=s.get(Record,report_id)
        if not report or report.kind!='report' or report.owner!=relation.patient: raise HTTPException(404,'Report not found')
        key=f'{connection_id}|{report.id}|{report.version}'
        old=s.scalar(select(Record).where(Record.owner==u.id,Record.kind=='ack',Record.key==key))
        if not old:
            s.add(Record(id=uid(),owner=u.id,kind='ack',key=key,body='{}',created=now()))
            audit(s,u,'alert.acknowledge',key);s.commit()
        return {'acknowledged':True}

    # Used by the training export (python -m app.research_export).
    app.state.doses_for = lambda s, pid, start, end: build_doses(s, pid, start, end)
    purge_if_due()
    return app

app = create_app()
