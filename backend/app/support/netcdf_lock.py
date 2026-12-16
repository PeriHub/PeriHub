"""One lock around every netCDF4 (Exodus) read.

Why: netCDF4/HDF5 is not thread-safe, and FastAPI runs the sync result endpoints in a thread pool. Several reads of the
same file at once (the results view prefetching frames, a few node-probe clicks) crashed the worker process without a
Python traceback. `exodusreader`'s readers are wrapped here once, at import (main.py imports this module), so every
caller - built-in routers and user `@analysis` code alike - is serialized; direct netCDF4 users take `lock` themselves.
Phase 1. ponytail: one process-wide lock, reads queue up behind each other; a process pool if that gets slow.
"""

import functools
import os
import threading

import netCDF4
from exodusreader import exodusreader

lock = threading.RLock()

if os.name == "nt":
    # netCDF4 passes paths as UTF-8 but the C library reads them in the system code page: no file below e.g.
    # C:\Users\Jürgen would open. ponytail: characters outside that code page (Chinese on a German Windows) still fail.
    netCDF4.Dataset = functools.partial(netCDF4.Dataset, encoding="mbcs")


def _locked(read):
    @functools.wraps(read)
    def wrapper(*args, **kwargs):
        with lock:
            return read(*args, **kwargs)

    return wrapper


for _name in ("read_timestep", "get_number_of_steps"):
    setattr(exodusreader, _name, _locked(getattr(exodusreader, _name)))
