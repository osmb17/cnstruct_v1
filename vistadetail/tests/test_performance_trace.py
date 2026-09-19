"""Timing must observe responses without changing payloads or leaking inputs."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

from api import performance_trace as perf


def test_trace_thread_context_headers_and_body(monkeypatch):
    monkeypatch.setattr(perf, 'ENABLED', True)
    events = []
    monkeypatch.setattr(perf, 'emit', lambda event, **fields: events.append((event, fields)))
    sent = []

    def render():
        with perf.stage('diagram_route'):
            perf.flag('response_cache_hit', False)

    async def app(scope, receive, send):
        with ThreadPoolExecutor(1) as pool:
            pool.submit(copy_context().run, render).result()
        await send({'type': 'http.response.start', 'status': 200, 'headers': []})
        await send({'type': 'http.response.body', 'body': b'{"views":[]}'})

    async def send(message):
        sent.append(message)

    asyncio.run(perf.TimingMiddleware(app)(
        {'type': 'http', 'path': '/api/diagram', 'headers': [(b'authorization', b'SECRET')]},
        None, send))
    assert sent[1]['body'] == b'{"views":[]}'
    assert b'diagram_route;dur=' in dict(sent[0]['headers'])[b'server-timing']
    complete = events[-1][1]
    assert complete['wire_body_bytes'] == 12
    assert complete['spans'][0]['name'] == 'diagram_route'
    assert complete['response_cache_hit'] is False
    assert 'SECRET' not in str(events)
    assert perf._STATE.get() is None


def test_disabled_is_transparent(monkeypatch):
    monkeypatch.setattr(perf, 'ENABLED', False)
    monkeypatch.setattr(perf, 'emit', lambda *a, **kw: (_ for _ in ()).throw(AssertionError()))
    messages = [{'type': 'http.response.start', 'status': 200, 'headers': []},
                {'type': 'http.response.body', 'body': b'unchanged'}]
    sent = []

    async def app(scope, receive, send):
        for message in messages:
            await send(message)

    async def send(message):
        sent.append(message)

    asyncio.run(perf.TimingMiddleware(app)({'type': 'http', 'path': '/api/diagram'}, None, send))
    assert sent == messages


def test_error_resets_request_context(monkeypatch):
    monkeypatch.setattr(perf, 'ENABLED', True)
    events = []
    monkeypatch.setattr(perf, 'emit', lambda event, **fields: events.append(event))

    async def app(*args):
        raise RuntimeError('renderer failed')

    async def run():
        try:
            await perf.TimingMiddleware(app)({'type': 'http', 'path': '/api/diagram'}, None, None)
        except RuntimeError:
            pass
        else:
            assert False
        assert perf._STATE.get() is None

    asyncio.run(run())
    assert events == ['asgi_arrival', 'asgi_complete']


def test_lifespan_records_ready(monkeypatch):
    monkeypatch.setattr(perf, 'ENABLED', True)
    events, sent = [], []
    monkeypatch.setattr(perf, 'emit', lambda event, **fields: events.append(event))

    async def app(scope, receive, send):
        await send({'type': 'lifespan.startup.complete'})

    async def send(message):
        sent.append(message)

    asyncio.run(perf.TimingMiddleware(app)({'type': 'lifespan'}, None, send))
    assert events == ['app_startup_enter', 'lifespan.startup.complete']
    assert sent == [{'type': 'lifespan.startup.complete'}]
