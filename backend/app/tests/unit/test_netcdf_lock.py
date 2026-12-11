from exodusreader import exodusreader

from backend.app.support import netcdf_lock


def test_exodus_reads_are_serialized():
    # Parallel netCDF4 reads of one file crash the process (Bus error), so every exodusreader read takes the lock.
    for name in ("read_timestep", "get_number_of_steps"):
        assert getattr(exodusreader, name).__wrapped__  # set by functools.wraps in netcdf_lock._locked
    assert netcdf_lock.lock.acquire(blocking=False)
    netcdf_lock.lock.release()
