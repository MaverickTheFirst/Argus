"""Custom exceptions raised by Argus core operations."""


class ArgusError(Exception):
    """The tool could not do its job (bad setup, missing file, etc.)."""


class TamperError(Exception):
    """The baseline failed authentication or structural integrity checks."""


class RootMissingError(ArgusError):
    """The monitored directory is missing or is no longer a directory."""


class BaselineExistsError(ArgusError):
    """Initialization was asked to create a baseline that already exists."""
