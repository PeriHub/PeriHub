import os

import numpy as np
from exodusreader import exodusreader

from backend.app.routers.results import node_history, point_values

FILE = os.path.join(os.path.dirname(__file__), "..", "image_export", "Dogbone_Output1.e")


def _slow(variable, xyz):
    """The old node probe: every step read whole."""
    points = np.asarray(exodusreader.read_timestep(FILE, 0)[0])
    node = int(np.argmin(np.sum((points - list(xyz)) ** 2, axis=1)))
    values = []
    for step in range(exodusreader.get_number_of_steps(FILE) + 1):
        data = exodusreader.read_timestep(FILE, step)[1]
        magnitude = variable + "x" in data and variable + "y" in data
        values.append(float(point_values(variable, magnitude, data, len(points))[node]))
    return node, values


def test_node_history_matches_reading_every_step():
    names = list(exodusreader.read_timestep(FILE, 0)[1])
    xyz = np.asarray(exodusreader.read_timestep(FILE, 0)[0])[7]
    scalar = next(n for n in names if not n.endswith(("x", "y", "z")))
    for variable in (scalar, "Displacements", "missing"):
        history = node_history(FILE, variable, xyz)
        node, values = _slow(variable, xyz)
        assert history.node == node
        assert np.allclose(history.values, values), variable
        assert len(history.times) == len(values)
