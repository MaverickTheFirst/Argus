"""Plain data structures returned by Argus core operations."""

import dataclasses


@dataclasses.dataclass
class Changes:
    """The differences found by comparing a directory scan against a baseline."""

    modified: list = dataclasses.field(default_factory=list)
    added: list = dataclasses.field(default_factory=list)
    deleted: list = dataclasses.field(default_factory=list)
    renamed: list = dataclasses.field(default_factory=list)
    meta: dict = dataclasses.field(default_factory=dict)
    unreadable: dict = dataclasses.field(default_factory=dict)

    @property
    def has_changes(self):
        """Return True if any content, structural, or metadata change was detected."""
        return bool(self.modified or self.added or self.deleted or self.renamed or self.meta)


@dataclasses.dataclass
class InitResult:
    """Summary of what baseline initialization did."""

    entries: int
    unreadable: dict
    key_created: bool
