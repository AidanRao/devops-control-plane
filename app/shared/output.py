from __future__ import annotations


def append_limited_output(
    existing: str | None,
    chunk: str | None,
    max_chars: int,
) -> tuple[str, bool]:
    """Append command output while retaining a bounded diagnostic tail."""

    current = str(existing or "")
    addition = str(chunk or "")
    combined = current + addition
    if max_chars <= 0:
        return "", bool(combined)
    if len(combined) <= max_chars:
        return combined, False

    marker = "\n...[earlier command output truncated]...\n"
    tail_size = max(0, max_chars - len(marker))
    if tail_size == 0:
        return marker[-max_chars:], True
    return marker + combined[-tail_size:], True
