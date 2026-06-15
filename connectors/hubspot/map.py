"""Pure HubSpot-contact -> dlt-row mapping (stdlib only, unit-testable, no network).

A HubSpot CRM v3 contact object (from the API) is flattened into a row whose ``content``
is a display name plus the populated contact properties as ``Field: value`` lines. The
dlt-LongMem destination embeds ``content`` and keeps the contact id, email, company, and
update time as metadata.
"""

from __future__ import annotations

# Human labels for the properties we surface in content (order preserved).
_FIELD_LABELS = [
    ("jobtitle", "Title"),
    ("company", "Company"),
    ("email", "Email"),
    ("phone", "Phone"),
    ("lifecyclestage", "Lifecycle stage"),
    ("hs_lead_status", "Lead status"),
]


def _display_name(props: dict) -> str:
    """Best-effort contact name: first+last, else email, else a generic label."""
    first = (props.get("firstname") or "").strip()
    last = (props.get("lastname") or "").strip()
    name = " ".join(p for p in (first, last) if p)
    return name or (props.get("email") or "").strip() or "Contact"


def hubspot_contact_to_row(contact: dict) -> dict:
    """Flatten a HubSpot contact into a dlt row for the LongMem destination."""
    props = contact.get("properties") or {}
    lines = [_display_name(props)]
    for key, label in _FIELD_LABELS:
        val = (props.get(key) or "").strip() if isinstance(props.get(key), str) else props.get(key)
        if val:
            lines.append(f"{label}: {val}")

    return {
        "content": "\n".join(lines).strip(),
        "contact_id": contact.get("id"),
        "email": (props.get("email") or None),
        "company": (props.get("company") or None),
        "lifecycle_stage": (props.get("lifecyclestage") or None),
        "updated_at": props.get("lastmodifieddate"),
        "created_at": props.get("createdate"),
    }
