"""Profile photos: saved by the owner, seen only through an approved connection."""
import base64

from test_account import purge_now
from test_workflow import connection, register, setup

JPEG = base64.b64encode(b'\xff\xd8\xff\xe0' + b'0' * 2000).decode()


def test_owner_saves_and_removes_a_photo(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'photo@example.test')
    assert c.get('/me', headers=p).json()['photo'] is None
    saved = c.put('/me/photo', headers=p, json={'image_base64': JPEG})
    assert saved.status_code == 200
    assert c.get('/me', headers=p).json()['photo'] == saved.json()['photo']
    assert c.get(f'/users/{pid}/photo', headers=p).json()['image_base64'] == JPEG
    assert c.delete('/me/photo', headers=p).json() == {'photo': None}
    assert c.get(f'/users/{pid}/photo', headers=p).status_code == 404


def test_only_jpeg_or_png_under_the_limit(tmp_path):
    c = setup(tmp_path)
    p, _ = register(c, 'bad@example.test')
    gif = base64.b64encode(b'GIF89a' + b'0' * 500).decode()
    assert c.put('/me/photo', headers=p, json={'image_base64': gif}).status_code == 422
    big = base64.b64encode(b'\xff\xd8\xff' + b'0' * 310_000).decode()
    assert c.put('/me/photo', headers=p, json={'image_base64': big}).status_code == 413


def test_photos_follow_the_approval_rules(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'pat@example.test')
    cg, cgid = register(c, 'care@example.test', 'caregiver')
    stranger, _ = register(c, 'stranger@example.test', 'caregiver')
    c.put('/me/photo', headers=p, json={'image_base64': JPEG})
    c.put('/me/photo', headers=cg, json={'image_base64': JPEG})
    # A pending request: the patient sees who is asking; the caregiver does not see the patient yet.
    cid = c.post('/connections', headers=cg, json={'patient_id': pid}).json()['id']
    assert c.get(f'/users/{cgid}/photo', headers=p).status_code == 200
    assert c.get(f'/users/{pid}/photo', headers=cg).status_code == 403
    row = c.get('/connections', headers=cg).json()[0]
    assert row['patient_photo'] is None and row['caregiver_photo']
    c.post(f'/connections/{cid}', headers=p, json={'action': 'accept'})
    assert c.get(f'/users/{pid}/photo', headers=cg).status_code == 200
    assert c.get('/connections', headers=cg).json()[0]['patient_photo']
    assert c.get(f'/users/{pid}/photo', headers=stranger).status_code == 403
    # Removing the caregiver ends access.
    c.post(f'/connections/{cid}', headers=p, json={'action': 'remove'})
    assert c.get(f'/users/{pid}/photo', headers=cg).status_code == 403


def test_photos_are_deleted_with_the_account(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'gone@example.test')
    c.put('/me/photo', headers=p, json={'image_base64': JPEG})
    c.post('/me/delete', headers=p, json={'confirm': 'DELETE'})
    purge_now(c)
    from app.database import ProfilePhoto
    with c.app.state.sessions() as s:
        assert s.get(ProfilePhoto, pid) is None
