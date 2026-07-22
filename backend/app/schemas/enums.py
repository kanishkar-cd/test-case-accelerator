from enum import Enum

class Category(str, Enum):
    POSITIVE = "positive"
    EXCEPTION_INTEGRATION = "exception/integration"
    # Legacy values remain parseable for saved runs and existing clients.
    FUNCTIONAL = "functional"
    NEGATIVE = "negative"
    BOUNDARY = "boundary"
    EDGE_CASE = "edge_case"
    SECURITY = "security"
    PERFORMANCE = "performance"
    VALIDATION = "validation"
    INTEGRATION = "integration"
    REGRESSION = "regression"

class Priority(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"

class Severity(str, Enum):
    BLOCKER = "blocker"
    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"
    TRIVIAL = "trivial"
