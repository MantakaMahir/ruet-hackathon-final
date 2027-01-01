"""Types that many files share."""
from typing import Any

# One database row or JSON object: field names and their values.
Row = dict[str, Any]
