"""TLS preflight and bounded, redacted response capture. No import-time network."""
import http.client
import json
import re
import ssl
import urllib.parse
import urllib.request
from pathlib import Path
import hashlib

HOST = 'generativelanguage.googleapis.com'
MODEL = 'gemini-3-pro-image'
REVISION = '2026-05-20'

def save(path, value):
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)

def connection():
    proxy = urllib.request.getproxies().get('https')
    if proxy:
        url = urllib.parse.urlsplit(proxy if '://' in proxy else 'http://' + proxy)
        if url.scheme != 'http' or url.hostname not in ('localhost', '127.0.0.1', '::1') or url.username or url.password:
            raise ValueError('Unsupported existing proxy; no route changes')
        conn = http.client.HTTPSConnection(url.hostname, url.port or 80, context=ssl.create_default_context(), timeout=20)
        conn.set_tunnel(HOST, 443)
    else:
        conn = http.client.HTTPSConnection(HOST, 443, context=ssl.create_default_context(), timeout=20)
    return conn

def ready(key, factory=connection):
    conn = factory()
    try:
        conn.connect()
        sock = conn.sock
        if sock is None:
            raise ValueError('Missing TLS socket')
        conn.request('GET', '/v1beta/models', headers={'x-goog-api-key': key, 'Api-Revision': REVISION, 'Connection': 'keep-alive'})
        response = conn.getresponse()
        body = response.read(2_000_001)
        if len(body) > 2_000_000 or response.status != 200 or response.will_close or conn.sock is not sock:
            raise ValueError('Preflight GET did not leave verified TLS connection')
        if not any(m.get('name') == 'models/' + MODEL for m in json.loads(body).get('models', [])):
            raise ValueError('Configured model is not listed')
        conn.auto_open = 0
        return conn
    except Exception:
        conn.close()
        raise

def leading_metadata(raw):
    text = raw.decode('utf-8', errors='replace')
    decoder = json.JSONDecoder()
    i = 0
    result = {}
    def ws(n):
        while n < len(text) and text[n].isspace(): n += 1
        return n
    i = ws(i)
    if i == len(text) or text[i] != '{': return result
    i += 1
    while True:
        try:
            key, i = decoder.raw_decode(text, ws(i))
            i = ws(i)
            if text[i] != ':': return result
            value, i = decoder.raw_decode(text, ws(i + 1))
            if key in ('id', 'model', 'status') and isinstance(value, str): result[key] = value
            i = ws(i)
            if text[i] == '}': return result
            if text[i] != ',': return result
            i += 1
        except (ValueError, IndexError): return result

def capture(response, destination, key, on_metadata, max_bytes=20_000_000):
    destination.mkdir(exist_ok=False)
    save(destination / 'headers.json', {'http_status': response.status})
    body = bytearray()
    pending = b''
    secret = key.encode() if key else b''
    count = 0
    error = None
    with (destination / 'response.partial').open('xb') as f:
        def accept(chunk, final=False):
            nonlocal pending
            pending += chunk
            if secret: pending = pending.replace(secret, b'[REDACTED]')
            cut = len(pending) if final else max(0, len(pending) - max(0, len(secret) - 1))
            safe, pending = pending[:cut], pending[cut:]
            f.write(safe); f.flush(); body.extend(safe)
            on_metadata(leading_metadata(bytes(body[:262144])))
        try:
            while True:
                try: chunk = response.read1(65536)
                except http.client.IncompleteRead as exc:
                    if exc.partial:
                        count += len(exc.partial)
                        if count <= max_bytes: accept(exc.partial)
                    raise
                if not chunk: break
                count += len(chunk)
                if count > max_bytes: raise ValueError('Response size bound exceeded')
                accept(chunk)
        except Exception as exc: error = exc
        finally: accept(b'', True)
    obj = None
    if error is None:
        try:
            obj = json.loads(body)
            if not isinstance(obj, dict): raise ValueError('Expected object response')
            on_metadata(obj)
        except Exception as exc: error = exc
    save(destination / 'capture.json', {'status': 'COMPLETE' if error is None else 'INCOMPLETE', 'received_bytes': count, 'sha256': hashlib.sha256(body).hexdigest(), 'error_type': type(error).__name__ if error else None})
    return obj if error is None else None
