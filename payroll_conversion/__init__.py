"""Payroll Conversion Assistant — CEN4010 final project prototype.

A bounded prototype of the Epiuse legacy payroll data conversion tool designed
in Assignments 1 and 2. It implements components 1 through 6 of that design:
File Ingestion, Document Store, Column Matching Service, Mapping Store, Human
Review Workbench, and the Approval Log and Gate.

Validation, Export, and Implementation Team Review (components 7 to 9) are
designed but not built. See docs/scope.md.
"""

__version__ = "1.0.0"

from .models import (  # noqa: F401
    ApprovalRecord,
    ApprovalRequiredError,
    ConversionError,
    FileRecord,
    FileState,
    Match,
    MatchStatus,
    NotAuthenticatedError,
    ReviewIncompleteError,
    Sensitivity,
    TemplateField,
    UnsupportedFileError,
)
from .pipeline import ConversionPipeline  # noqa: F401

__all__ = [
    "ConversionPipeline",
    "FileRecord",
    "FileState",
    "Match",
    "MatchStatus",
    "Sensitivity",
    "TemplateField",
    "ApprovalRecord",
    "ConversionError",
    "UnsupportedFileError",
    "NotAuthenticatedError",
    "ApprovalRequiredError",
    "ReviewIncompleteError",
    "__version__",
]
