"""A small client for the ZOO-Project server of this module (OGC API - Processes).

The notebooks explain each function as they use it. Settings can be changed with
environment variables, or by editing the three lines below.
"""
import os
import shutil
import time
from pathlib import Path

import requests

MODULE = Path(__file__).resolve().parent
SERVICES_SOURCE = MODULE / "services"

# Where ZOO answers, seen from the PyGILE-Plus container. On Docker Desktop (Windows, macOS),
# host.docker.internal is the computer itself; port 8090 is the one given to "docker run -p".
ZOO_URL = os.environ.get("ZOO_URL", "http://host.docker.internal:8090/ogc-api")
# The shared folder as the PyGILE-Plus container sees it: this module's shared/ folder, which
# "docker run -v" also mounts into the ZOO container (notebook 2). It is not stored in git.
LOCAL_SHARED = Path(os.environ.get("ZOO_LOCAL_SHARED", MODULE / "shared"))
# The data part of the shared folder as the ZOO container sees it ("docker run -v ...:/data").
ZOO_DATA = "/data"

LOCAL_SERVICES = LOCAL_SHARED / "services"      # mounted in ZOO at /usr/lib/cgi-bin/PyGILE
LOCAL_DATA = LOCAL_SHARED / "data"              # mounted in ZOO at /data


class ZooError(RuntimeError):
    """A request that ZOO refused or could not run, with ZOO's own explanation."""


def to_zoo(local_path):
    """The path of a file in the shared data folder, as ZOO sees it."""
    relative = Path(local_path).resolve().relative_to(LOCAL_DATA.resolve())
    return ZOO_DATA + "/" + relative.as_posix()


def to_local(zoo_path):
    """The path of a file that ZOO names (/data/...), as this container sees it."""
    if not zoo_path.startswith(ZOO_DATA + "/"):
        raise ValueError(f"{zoo_path} is not inside {ZOO_DATA}")
    return LOCAL_DATA / zoo_path[len(ZOO_DATA) + 1:]


def install(*names):
    """Copy service files from the module's services/ folder into the shared services folder."""
    LOCAL_SERVICES.mkdir(parents=True, exist_ok=True)
    for name in names:
        shutil.copy(SERVICES_SOURCE / name, LOCAL_SERVICES / name)
        print("installed", name)


def describe(process_id):
    """The description of one process: title, inputs and outputs."""
    r = requests.get(f"{ZOO_URL}/processes/{process_id}", timeout=60)
    if r.status_code != 200:
        raise ZooError(f"{r.status_code}: {r.text[:500]}")
    return r.json()


def execute(process_id, inputs, timeout=600):
    """Run a process synchronously and return its outputs as a dictionary.

    Raises ZooError with ZOO's message if the server refuses the request or the service fails.
    """
    start = time.time()
    r = requests.post(f"{ZOO_URL}/processes/{process_id}/execution", json={"inputs": inputs}, timeout=timeout)
    seconds = time.time() - start
    try:
        body = r.json()
    except ValueError:
        body = {"detail": r.text[:500]}
    if r.status_code != 200:
        raise ZooError(f"{process_id} failed ({r.status_code}): {body.get('detail', body)}")
    print(f"{process_id}: done in {seconds:.1f} s")
    return body
