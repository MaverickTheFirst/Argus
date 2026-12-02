"""Display and escaping helpers for safe terminal and log output."""


def safe(text):
    """Quote text so control characters in file names cannot fake lines in a report."""
    return repr(str(text))


def fmt(field, value):
    """Format a metadata value for display; permission bits are shown in octal (0644)."""
    return format(value, "04o") if field == "mode" else str(value)
