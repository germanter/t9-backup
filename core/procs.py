"""
Child processes (pg_dump, psql …) never outlive T9.

Windows: T9 puts itself in a job object that kills every process in it when T9's last handle
closes, which happens however T9 ends (X, Ctrl+C, os._exit, a crash). Children join the job
automatically.
Linux: each child asks the kernel for SIGKILL when its parent goes away (PR_SET_PDEATHSIG).

    procs.bind_to_this_process()          once, at startup
    subprocess.Popen(cmd, **procs.child_kw())
"""
from __future__ import annotations

import logging
import subprocess
import sys

log = logging.getLogger("t9.procs")
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
_job = None                                  # kept for the life of the process: closing it kills the children


def bind_to_this_process() -> bool:
    """Windows: create the kill-on-close job and join it. Elsewhere a no-op (see child_kw)."""
    global _job
    if sys.platform != "win32" or _job is not None:
        return _job is not None
    import ctypes
    from ctypes import wintypes as wt

    class _Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wt.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wt.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wt.DWORD), ("SchedulingClass", wt.DWORD)]

    class _IO(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOps", "WriteOps", "OtherOps",
                                                     "ReadBytes", "WriteBytes", "OtherBytes")]

    class _Extended(ctypes.Structure):
        _fields_ = [("Basic", _Basic), ("Io", _IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wt.HANDLE
    k32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wt.LPCWSTR)
    k32.SetInformationJobObject.argtypes = (wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD)
    k32.AssignProcessToJobObject.argtypes = (wt.HANDLE, wt.HANDLE)
    k32.GetCurrentProcess.restype = wt.HANDLE

    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
    JobObjectExtendedLimitInformation = 9
    job = k32.CreateJobObjectW(None, None)
    info = _Extended()
    info.Basic.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not k32.SetInformationJobObject(job, JobObjectExtendedLimitInformation,
                                                  ctypes.byref(info), ctypes.sizeof(info)) \
            or not k32.AssignProcessToJobObject(job, k32.GetCurrentProcess()):
        log.warning("child processes are not tied to T9 (job object error %s)", ctypes.get_last_error())
        return False
    _job = job
    return True


def _die_with_parent() -> None:              # runs in the child, between fork and exec (Linux)
    import ctypes
    import signal
    PR_SET_PDEATHSIG = 1
    ctypes.CDLL(None).prctl(PR_SET_PDEATHSIG, signal.SIGKILL)


def child_kw() -> dict:
    """Popen / run keyword arguments for a child that must not outlive T9."""
    if sys.platform == "win32":
        return {"creationflags": NO_WINDOW}
    if sys.platform.startswith("linux"):
        return {"preexec_fn": _die_with_parent}
    return {}
