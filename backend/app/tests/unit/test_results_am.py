"""Range filter on /results/points and /results/node-history (AM workflow, core part)."""

import json

import netCDF4
import numpy as np
import pytest
from fastapi import HTTPException

from backend.app.routers import results

POINTS = np.array([[0.0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0]])
N_STEPS = 2  # last valid step index


def fake_step(step):
    point_data = {
        "Layer": np.array([1.0, 2.0, 3.0, 4.0]),
        "Temperature": np.array([10.0, 20.0, 30.0, 40.0]) + step,
        "Displacementsx": np.array([3.0, 0, 0, 0]) * (step + 1),
        "Displacementsy": np.array([4.0, 0, 0, 0]) * (step + 1),
        "Displacementsz": np.array([12.0, 0, 0, 0]) * (step + 1),
    }
    return POINTS, point_data, None, None, None, None, 0.5 * step


@pytest.fixture
def exodus(tmp_path, monkeypatch):
    (tmp_path / "M_Output1.e").write_bytes(b"")
    monkeypatch.setattr(results, "_result_folder", lambda *a, **k: str(tmp_path))
    monkeypatch.setattr(results.exodusreader, "get_number_of_steps", lambda f: N_STEPS)
    monkeypatch.setattr(results.exodusreader, "read_timestep", lambda f, s: fake_step(s))


def decode(content):
    n = int.from_bytes(content[:4], "little")
    header = json.loads(content[4 : 4 + n])
    body = np.frombuffer(content[4 + n :], dtype="<f4")
    c = header["count"]
    return header, body[: 3 * c].reshape(c, 3), body[3 * c :]


def points(**kw):
    return results.get_data(model_name="M", variable="Layer", step=0, displ_factor=0, **kw)


def test_range_filter(exodus):
    _, nodes, values = decode(points(range_variable="Layer", range_min=2, range_max=3).body)
    assert values.tolist() == [2, 3]
    assert nodes[:, 0].tolist() == [1, 2]


def test_range_open_bound_and_filter_combined(exodus):
    _, _, values = decode(points(range_variable="Layer", range_min=2).body)
    assert values.tolist() == [2, 3, 4]
    _, _, values = decode(points(range_variable="Layer", range_min=2, filter="Temperature").body)
    assert values.tolist() == [2, 3, 4]


def test_range_no_match_404(exodus):
    with pytest.raises(HTTPException) as e:
        points(range_variable="Layer", range_min=5)
    assert e.value.status_code == 404
    assert "All nodes are filtered out" in e.value.detail


def write_exodus(path):
    """fake_step's data as a real Exodus file: get_node_history reads netCDF directly, not through exodusreader."""
    names = ["Layer", "Temperature", "Displacementsx", "Displacementsy", "Displacementsz"]
    with netCDF4.Dataset(path, "w") as nc:
        nc.createDimension("num_nodes", len(POINTS))
        nc.createDimension("time_step", None)
        nc.createDimension("num_nod_var", len(names))
        nc.createDimension("len_name", 33)
        for i, axis in enumerate("xyz"):
            nc.createVariable(f"coord{axis}", "f8", ("num_nodes",))[:] = POINTS[:, i]
        time = nc.createVariable("time_whole", "f8", ("time_step",))
        name_var = nc.createVariable("name_nod_var", "S1", ("num_nod_var", "len_name"))
        name_var[:] = netCDF4.stringtochar(np.array(names, dtype="S33"))
        values = [
            nc.createVariable(f"vals_nod_var{i + 1}", "f8", ("time_step", "num_nodes")) for i in range(len(names))
        ]
        for step in range(N_STEPS + 1):
            _, data, *_, t = fake_step(step)
            time[step] = t
            for var, name in zip(values, names):
                var[step, :] = data[name]


def test_node_history(exodus, tmp_path):
    write_exodus(tmp_path / "M_Output1.e")
    h = results.get_node_history(model_name="M", variable="Temperature", x=2.1, y=0, z=0)
    assert h.node == 2
    assert h.position == [2.0, 0.0, 0.0]
    assert h.times == [0.0, 0.5, 1.0]
    assert h.values == [30.0, 31.0, 32.0]


def test_node_history_vector_magnitude(exodus, tmp_path):
    write_exodus(tmp_path / "M_Output1.e")
    h = results.get_node_history(model_name="M", variable="Displacements", x=0, y=0, z=0)
    assert h.node == 0
    assert h.values == [13.0, 26.0, 39.0]


def test_magnitude_includes_z(exodus):
    _, _, values = decode(results.get_data(model_name="M", variable="Displacements", step=0, displ_factor=0).body)
    assert values.tolist() == [13, 0, 0, 0]


def test_vectors_are_detected_from_their_components(exodus, monkeypatch):
    def with_velocity(_file, step):
        points, data, *rest = fake_step(step)
        data |= {"Velocityx": np.full(4, 3.0), "Velocityy": np.full(4, 4.0)}
        return (points, data, *rest)

    monkeypatch.setattr(results.exodusreader, "read_timestep", with_velocity)
    frame = dict(model_name="M", variable="Velocity", step=0, displ_factor=0)
    header, _, values = decode(results.get_data(**frame).body)
    assert header["vectors"] == ["Displacements", "Velocity"]
    assert values.tolist() == [5, 5, 5, 5]
    _, _, values = decode(results.get_data(**frame, axis="Y").body)
    assert values.tolist() == [4, 4, 4, 4]
