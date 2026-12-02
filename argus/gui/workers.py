"""Background thread workers for running Argus scans and baseline writes without blocking the UI."""

from PySide6.QtCore import QThread, Signal


class TaskWorker(QThread):
    """Execute a callable on a background QThread and emit its result or raised exception."""

    succeeded = Signal(object)
    failed = Signal(object)

    def __init__(self, fn, *args, parent=None, **kwargs):
        super().__init__(parent)
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self):
        try:
            result = self._fn(*self._args, **self._kwargs)
        except Exception as exc:
            self.failed.emit(exc)
        else:
            self.succeeded.emit(result)
