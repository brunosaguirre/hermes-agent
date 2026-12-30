"""The credentials a user configured for an MCP server, handed to the exact-value redactor.

A server that prints its own key gives the pattern rules nothing to go on when the key has no vendor
prefix. ``agent.redact_secret_sources`` masks registered values in logs, tool results and errors.
"""

import re
import urllib.parse
from collections.abc import Mapping
from typing import Any

from agent.redact_secret_sources import publish_secret_source_values
from hermes_constants import get_hermes_home

# A registered value is masked wherever it appears, so a value that also reads as ordinary text never
# registers: short ones, words and slugs (``postgres``, ``my-test-token``), names, paths, URLs, references.
_MIN_CHARS = 12
_PLAIN_TEXT_RE = re.compile(r"(?:[A-Za-z][a-z]*|[A-Z]+)(?:[-_. ](?:[A-Za-z][a-z]*|[A-Z]+|\d{1,4}))*|[\d.,:+-]+")


def _is_credential(name: str, value: str) -> bool:
    from agent.redact import _is_sensitive_url_param  # health: allow PLC0415 -- agent.redact reads security.redact_secrets when first imported
    if name.lower() not in ("authorization", "proxy-authorization") and not _is_sensitive_url_param(name):
        return False
    return (len(value) >= _MIN_CHARS and "://" not in value and value[0] not in "/~.$<{%"
            and not _PLAIN_TEXT_RE.fullmatch(value))


def server_credentials(fields: Mapping[str, Any], url: str = "") -> list[str]:
    """The credential values among a server's configured env or headers, and in its URL query."""
    pairs = [(str(name), value.strip()) for name, value in fields.items() if isinstance(value, str)]
    _, _, query = url.partition("?")
    pairs += urllib.parse.parse_qsl(query.partition("#")[0])
    # ``Bearer <token>``: the server prints the token without its scheme word.
    pairs = [(name, value.split(None, 1)[1] if re.match(r"[A-Za-z][\w-]*\s+\S+$", value) else value)
             for name, value in pairs]
    return list(dict.fromkeys(value for name, value in pairs if _is_credential(name, value)))


def publish_server_credentials(server_name: str, fields: Mapping[str, Any], url: str = "") -> None:
    """Register them for the current profile, replacing what this server registered before. Off with
    ``security.redact_secrets: false``."""
    from agent.redact import _redact_enabled  # health: allow PLC0415 -- agent.redact reads security.redact_secrets when first imported
    values = server_credentials(fields, url) if _redact_enabled() else []
    publish_secret_source_values(get_hermes_home(), {f"MCP_SECRET_{i}": value for i, value in enumerate(values)},
                                 origin=f"mcp:{server_name}")
