from types import SimpleNamespace

import numpy as np
import pytest
from fastapi import HTTPException

from backend.app.ee import am
from backend.app.routers import config
from backend.app.support import entitlements
from backend.app.support.perilab_api_client import PeriLabApiClient

from .conftest import set_instance_setting


def test_presets_carry_hdt_band_defaults():
    from backend.app.support.am_presets import AM_PRESETS

    assert {p["name"] for p in AM_PRESETS} == {"PLA", "PETG", "ABS"}
    for p in AM_PRESETS:
        add = p["properties"]["am"]["additive"]
        assert (add["HDT Overprints"], add["HDT Band Lower"], add["HDT Band Upper"]) == (2, 20.0, 10.0)


@pytest.fixture(autouse=True)
def licensed(monkeypatch):
    """A license server granting additive, whatever LICENSE_SERVER_URL the developer's .env sets."""
    monkeypatch.setattr(entitlements, "license_server_url", "https://lic.example.com")
    monkeypatch.setattr(entitlements, "get_status", lambda: SimpleNamespace(features=["additive"]))


def test_am_is_strictly_gated(client, monkeypatch):
    auth = _member(client)
    monkeypatch.setattr(entitlements, "license_server_url", "")  # no license server: AM is off, the rest open
    assert client.post("/am/inspect", headers=auth, json=BODY).status_code == 402
    assert not entitlements.has_feature("additive") and entitlements.has_feature("oauth_login")
    monkeypatch.setattr(entitlements, "license_server_url", "https://lic.example.com")
    monkeypatch.setattr(entitlements, "get_status", lambda: SimpleNamespace(features=[]))
    assert client.post("/am/inspect", headers=auth, json=BODY).status_code == 402
    assert client.get("/config/public").json()["am_enabled"] is False


def _member(client):
    r = client.post("/auth/signup", json={"email": "a@x.de", "password": "password123", "display_name": "a"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_am_routes_need_the_license(client, monkeypatch):
    auth = _member(client)

    def missing(feature):
        raise HTTPException(402)

    monkeypatch.setattr(am, "require_feature", missing)
    assert client.post("/am/inspect", headers=auth, json=BODY).status_code == 402


def test_am_routes_refuse_guests(client):
    set_instance_setting("guest_access", True)
    guest = client.post("/auth/guest").json()
    r = client.post("/am/inspect", headers={"Authorization": f"Bearer {guest['token']}"}, json=BODY)
    assert r.status_code == 403


def test_am_routes_need_login(client):
    assert client.post("/am/inspect", json=BODY).status_code == 401


INFO = {
    "layer_heights": {"dominant": 0.2, "min": 0.2, "max": 0.2},
    "strand_width_hint": 0.45,
    "path_length": 1000.0,
    "print_time": 600.0,
    "layer_count": 10,
    "bbox": {},
    "paths": [],
}


def test_recommend_uses_program_values():
    r = am.recommend(INFO, max_nodes=100_000)
    assert (r.height, r.width, r.sampling) == (0.2, 0.45, 0.225)
    assert r.horizon == pytest.approx(3 * 0.45)
    assert r.final_time == pytest.approx(660.0)
    assert r.output_steps == 100 and not r.width_guessed and not r.capped


def test_recommend_fixed_dt_is_one_node_per_step():
    r = am.recommend(INFO, max_nodes=100_000)
    assert r.fixed_dt == pytest.approx(600.0 * 0.225 / 1000.0)  # print_time * sampling / path_length
    assert r.output_steps == 100  # 660 s / 0.135 s = 4889 steps, clamped to 100


def test_recommend_output_steps_never_exceed_steps():
    r = am.recommend({**INFO, "print_time": 1.0, "path_length": 0.45}, max_nodes=100_000)
    assert r.fixed_dt == pytest.approx(0.5) and r.output_steps == 3  # ceil(1.1 / 0.5)


def test_recommend_guesses_width_and_caps_nodes():
    r = am.recommend({**INFO, "strand_width_hint": None}, max_nodes=1000)
    assert r.width == pytest.approx(0.3) and r.width_guessed
    assert r.sampling == pytest.approx(1.0) and r.capped and r.expected_nodes <= 1000


def test_recommend_refuses_empty_program():
    with pytest.raises(HTTPException) as e:
        am.recommend({**INFO, "path_length": 0.0}, max_nodes=1000)
    assert e.value.status_code == 422


@pytest.mark.parametrize(
    "patch", [{"print_time": 0}, {"print_time": None}, {"layer_heights": {}}, {"layer_heights": {"dominant": None}}]
)
def test_recommend_refuses_incomplete_info_with_422(patch):
    with pytest.raises(HTTPException) as e:
        am.recommend({**INFO, **patch}, max_nodes=1000)
    assert e.value.status_code == 422


def test_summarize_layers_ignores_nan_layers():
    nan = np.nan
    report = am.summarize_layers(
        np.array([1.0, nan, 1.0]), np.array([5.0, 6.0, 7.0]), np.array([1, 1, 0]), np.array([2.0, 9.0, 0.0])
    )
    assert [(s.layer, s.nodes, s.flagged) for s in report.layers] == [(1, 2, 1)]
    assert report.total_nodes == 3 and report.flagged_nodes == 1


@pytest.fixture
def uploaded(tmp_path, monkeypatch):
    (tmp_path / "part.gcode").write_text("G1 X1 E1\n")
    (tmp_path / "part.txt").write_text("x")
    monkeypatch.setattr(am.FileHandler, "get_local_model_folder_path", lambda *a: str(tmp_path))


BODY = {"model_name": "m", "file_name": "part.gcode"}


def test_inspect_returns_recommendation(client, uploaded, monkeypatch):
    seen = {}

    def inspect(self, path, program_type):
        seen["type"] = program_type
        return INFO

    monkeypatch.setattr(PeriLabApiClient, "inspect", inspect)
    r = client.post("/am/inspect", headers=_member(client), json=BODY)
    assert r.status_code == 200, r.text
    assert seen["type"] == "Gcode" and r.json()["recommendation"]["height"] == 0.2


def test_inspect_rejects_unknown_suffix_and_missing_file(client, uploaded):
    auth = _member(client)
    assert client.post("/am/inspect", headers=auth, json={**BODY, "file_name": "part.txt"}).status_code == 422
    assert client.post("/am/inspect", headers=auth, json={**BODY, "file_name": "nope.gcode"}).status_code == 404


def test_inspect_without_perilab_endpoint_says_which_version(client, uploaded, monkeypatch):
    monkeypatch.setattr(PeriLabApiClient, "inspect", lambda self, p, t: None)
    monkeypatch.setattr(PeriLabApiClient, "version", lambda self: "3.0.0")
    response = client.post("/am/inspect", headers=_member(client), json=BODY)
    assert response.status_code == 502 and "/inspect" in response.json()["detail"]
    assert "3.0.0" in response.json()["detail"] and am.MIN_PERILAB in response.json()["detail"]


def test_summarize_layers_groups_flagged_lines():
    layer = np.array([1, 1, 1, 2, 2, 2])
    line = np.array([10, 11, 30, 40, 41, 42])
    critical = np.array([1, 1, 1, 0, 1, 1])
    exceed = np.array([2.0, 5.0, 1.0, 0.0, 3.0, 4.0])
    report = am.summarize_layers(layer, line, critical, exceed)
    assert [(s.layer, s.nodes, s.flagged) for s in report.layers] == [(1, 3, 3), (2, 3, 2)]
    assert [(r.layer, r.first_line, r.last_line) for r in report.ranges] == [(1, 10, 11), (2, 41, 42), (1, 30, 30)]
    assert report.flagged_nodes == 5


def test_summarize_layers_merges_alternating_print_lines():
    line = np.array([198, 200, 202, 210])
    report = am.summarize_layers(np.ones(4), line, np.ones(4), np.array([1.0, 2.0, 3.0, 0.5]))
    assert sorted((r.first_line, r.last_line) for r in report.ranges) == [(198, 202), (210, 210)]


def _report(tmp_path, monkeypatch, point_data):
    (tmp_path / "M_Output1.e").write_bytes(b"")
    (tmp_path / "Hot_Spots.csv").write_text("x")
    (tmp_path / "other.txt").write_text("x")
    monkeypatch.setattr(am, "_result_folder", lambda *a, **k: str(tmp_path))
    monkeypatch.setattr(am.exodusreader, "get_number_of_steps", lambda f: 3)
    pts = np.zeros((2, 3))
    monkeypatch.setattr(am.exodusreader, "read_timestep", lambda f, s: (pts, point_data, None, None, None, None, 0.0))
    return am.get_am_report(model_name="M", output="Output1", request=None)


def test_report_reads_last_step(tmp_path, monkeypatch):
    data = {
        "Layer": np.array([1.0, 1.0]),
        "Source_Line": np.array([5.0, 6.0]),
        "HDT Exceedance": np.array([1.0, 2.0]),
        "HDT Critical": np.array([0.0, 1.0]),
    }
    report = _report(tmp_path, monkeypatch, data)
    assert report.total_nodes == 2 and report.flagged_nodes == 1 and report.files == ["Hot_Spots.csv"]
    assert [(r.first_line, r.last_line) for r in report.ranges] == [(6, 6)]


def test_report_without_fields_is_empty(tmp_path, monkeypatch):
    report = _report(tmp_path, monkeypatch, {"Temperature": np.zeros(2)})
    assert (report.layers, report.ranges, report.total_nodes, report.flagged_nodes) == ([], [], 2, 0)


def test_report_rejects_traversal_and_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(am, "_result_folder", lambda *a, **k: str(tmp_path))
    for kw in ({"model_name": "../x/M", "output": "Output1"}, {"model_name": "M", "output": "../Output1"}):
        with pytest.raises(HTTPException) as e:
            am.get_am_report(request=None, **kw)
        assert e.value.status_code == 400
    with pytest.raises(HTTPException) as e:
        am.get_am_report(model_name="M", output="Output1", request=None)
    assert e.value.status_code == 404


def test_public_config_advertises_am(client, monkeypatch):
    monkeypatch.setattr(config, "has_feature", lambda f: f == "additive")
    assert client.get("/config/public").json()["am_enabled"] is True
