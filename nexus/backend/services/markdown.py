import re


def extract_wikilinks(content: str) -> list[str]:
    """Extract all [[Title]] or [[Title|Alias]] from markdown content."""
    pattern = r'\[\[([^\]|]+)(?:\|[^\]]+)?\]\]'
    return list(set(re.findall(pattern, content)))
