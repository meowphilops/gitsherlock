from uuid import uuid4


class FindingIdGenerator:
    """Generate unique identifiers for GitSherlock findings."""

    def generate(self) -> str:
        unique_part = uuid4().hex[:12].upper()
        return f"GS-{unique_part}"

