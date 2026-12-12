"""One game process per save: an OS lock on a file beside the save.

The operating system drops the lock when the holder exits, even after a crash,
so a stale lock can never block the next start. The lock file holds no game
data and is left in place: deleting it could let two processes lock different
files of the same name.
"""

import os
from pathlib import Path

if os.name == "nt":
    import msvcrt
else:
    import fcntl

ALREADY_RUNNING = (
    "NEBULA is already running in another window (the terminal game or the server). "
    "Close it first, then try again."
)


class SaveLockError(RuntimeError):
    """Another process holds the lock for this save."""


class SaveLock:
    def __init__(self, save_path: str | Path) -> None:
        save_path = Path(save_path)
        self.path = save_path.with_name(save_path.name + ".lock")
        self._fd: int | None = None

    @property
    def held(self) -> bool:
        return self._fd is not None

    def acquire(self) -> "SaveLock":
        if self._fd is not None:
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            if os.name == "nt":
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise SaveLockError(ALREADY_RUNNING) from None
        self._fd = fd
        return self

    def release(self) -> None:
        if self._fd is None:
            return
        fd, self._fd = self._fd, None
        try:
            if os.name == "nt":
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def __enter__(self) -> "SaveLock":
        return self.acquire()

    def __exit__(self, *exc_info) -> None:
        self.release()
