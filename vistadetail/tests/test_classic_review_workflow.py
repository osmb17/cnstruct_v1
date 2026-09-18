"""The UI composes existing CSV/evidence/confirmation APIs, with no new store."""
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient
from api import main, history, db, classic_evidence as bank


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(history, '_DB_PATH', tmp_path / 'history.db')
    monkeypatch.setattr(db, 'HAS_DB', False)
    return TestClient(main.app)


def prepare(client, source, rows):
    response = client.post('/api/export/csv', json={
        'template': 'Flat Slab', 'inputs': {}, 'bars': rows,
        'source_run_id': source['source_run_id'],
        'source_input_revision': source['source_input_revision'],
    })
    assert response.status_code == 200, response.text
    return client.get('/api/classic/evidence/' + response.headers['X-CNSTRUCT-Evidence-ID']).json()


def test_checking_unchanged_schedule_does_not_confirm(client):
    source = client.post('/api/generate', json={'template': 'Flat Slab'}).json()
    receipt = prepare(client, source, source['bars'])
    assert all(r['trust_state'] == 'ENGINE_GENERATED' for r in receipt['rows'])
    assert client.get('/api/classic/candidates').json()['candidates'] == []
    assert bank.read(None, kind='confirmation') == []


def test_review_api_composition_reorder_repeat_confirm_export_and_new_revision(client):
    source = client.post('/api/generate', json={'template': 'Flat Slab'}).json()
    rows = deepcopy(source['bars'])
    rows[0]['qty'] += 1
    rows[0]['notes'] += ' Detailer revision'
    rows[1]['qty'] += 2
    first_id, second_id = rows[0]['source_row_id'], rows[1]['source_row_id']
    rows.reverse()
    receipt = prepare(client, source, rows)
    assert [r['source_row_id'] for r in receipt['rows']] == [r['source_row_id'] for r in rows]
    candidates = client.get('/api/classic/candidates').json()['candidates']
    assert len(candidates) == 2
    correction = next(c for c in candidates if c['source_row_id'] == first_id)
    assert correction['changed_fields'] == ['notes', 'qty']
    assert correction['original_row']['qty'] == source['bars'][0]['qty']
    confirmation = None
    for _ in range(2):
        response = client.post('/api/classic/confirmations', json={
            'source_run_id': source['source_run_id'], 'source_row_id': first_id,
            'correction_id': correction['id'],
        })
        assert response.status_code == 200
        assert response.json()['gold'] is False
        if confirmation is not None:
            assert response.json()['id'] == confirmation['id']
        confirmation = response.json()
        prepare(client, source, rows)
    assert len(bank.read(None, kind='confirmation')) == 1
    assert len(bank.read(None, kind='correction')) == 2
    reviewed = client.get('/api/classic/candidates?reviewed=true').json()['candidates']
    assert [c['id'] for c in reviewed] == [correction['id']]
    assert reviewed[0]['candidate_state'] == 'REGRESSION_CANDIDATE'
    assert reviewed[0]['gold'] is False
    other = next(c for c in candidates if c['source_row_id'] == second_id)
    newer = client.post('/api/generate', json={'template': 'Flat Slab'}).json()
    response = client.post('/api/classic/confirmations', json={
        'source_run_id': newer['source_run_id'], 'source_row_id': newer['bars'][0]['source_row_id'],
        'correction_id': other['id'],
    })
    assert response.status_code == 422
