import io

import pytest
import requests
from fastapi import HTTPException

from backend.app.support.perilab_api_client import PeriLabApiClient, PeriLabApiError


def test_offline_api_raises_503():
    # Nothing listens on port 1 - connection refused.
    client = PeriLabApiClient("http://127.0.0.1:1", timeout=2)
    assert client.health() is False
    with pytest.raises(HTTPException) as exc_info:
        client.get_job("x")
    assert exc_info.value.status_code == 503


def test_inspect_posts_program_and_type(monkeypatch, tmp_path):
    program = tmp_path / "p.gcode"
    program.write_text("G1 X1\n")
    seen = {}
    response = requests.Response()
    response.status_code = 200
    response._content = b'{"layer_count": 3}'

    def fake(method, url, **kw):
        seen.update(method=method, url=url, name=kw["files"]["program"][0], data=kw["data"])
        return response

    monkeypatch.setattr(requests, "request", fake)
    assert PeriLabApiClient("http://perilab").inspect(str(program), "Gcode") == {"layer_count": 3}
    assert seen == {"method": "POST", "url": "http://perilab/inspect", "name": "p.gcode", "data": {"type": "Gcode"}}


def test_inspect_is_none_without_endpoint(monkeypatch, tmp_path):
    program = tmp_path / "p.gcode"
    program.write_text("G1 X1\n")
    response = requests.Response()
    response.status_code = 404
    monkeypatch.setattr(requests, "request", lambda *a, **kw: response)
    assert PeriLabApiClient("http://perilab").inspect(str(program), "Gcode") is None


def test_broken_download_keeps_previous_copy(monkeypatch, tmp_path):
    # A running job's Exodus file grows while PeriLab sends it: the stream ends short (IncompleteRead).
    dest = tmp_path / "out.e"
    dest.write_bytes(b"old")
    response = requests.Response()
    response.status_code = 200
    response.headers["etag"] = "new"
    response.raw = io.BytesIO()  # closed by the `with` block

    def broken(*a, **kw):
        yield b"partial"
        raise requests.exceptions.ChunkedEncodingError("Connection broken: IncompleteRead")

    response.iter_content = broken
    monkeypatch.setattr(requests, "request", lambda *a, **kw: response)
    with pytest.raises(PeriLabApiError):
        PeriLabApiClient("http://perilab").download_file("j", "out.e", str(dest), known_version="old-v")
    assert dest.read_bytes() == b"old"
    assert not (tmp_path / "out.e.part").exists()


def test_unknown_job_is_lost(monkeypatch):
    # PeriLab 404s jobs it no longer knows (e.g. after a restart).
    response = requests.Response()
    response.status_code = 404
    monkeypatch.setattr(requests, "request", lambda *a, **kw: response)
    job = PeriLabApiClient("http://perilab").get_job("x")
    assert job.status == "lost" and job.is_failed and not job.is_active


def test_token_and_license_go_to_the_local_solver_only(monkeypatch):
    from backend.app.support import solver_backend

    sent = []
    response = type("R", (), {"status_code": 200, "json": lambda self: []})()
    monkeypatch.setattr(requests, "request", lambda *_a, headers, **_k: sent.append(headers) or response)
    monkeypatch.setattr(solver_backend, "local_perilab_api_token", "secret")
    monkeypatch.setattr(solver_backend, "entered_license", lambda: ("KEY", "SIGN"))
    monkeypatch.setattr(solver_backend, "_external_perilab_url", lambda: "http://external")
    solver_backend.get_solver_backend("local").client().list_files("j")
    solver_backend.get_solver_backend("external").client().list_files("j")
    license = {"X-License-Key": "KEY", "X-Content-Signing-Secret": "SIGN"}
    assert sent == [{"X-PeriLab-Token": "secret", **license}, {}]
