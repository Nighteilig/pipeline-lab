from app import app


def test_index_returns_200():
    assert app.test_client().get('/').status_code == 200


def test_index_contains_version():
    payload = app.test_client().get('/').get_json()
    assert payload['service'] == 'demo-app'
    assert 'version' in payload


def test_health_is_ok():
    assert app.test_client().get('/health').get_json() == {'status': 'ok'}
