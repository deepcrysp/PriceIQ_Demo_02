"""Session and local SQLite state, import/export, holds, and audit helpers."""

from __future__ import annotations

from copy import deepcopy
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sqlite3
from typing import Any, MutableMapping

import pandas as pd

from core.engine import GuardrailSettings, settings_dict

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
STATE_DB_PATH = DATA_DIR / "state.db"
SCHEMA_VERSION = 1
ROLE_NAMES = {"Sales Admin", "Pricing Manager"}
STATE_FIELDS = ("settings", "holds", "batches", "posts", "audit", "draft", "role", "next_hold_num")
HOLD_REASONS = (
    "Customer contract renegotiation in progress",
    "Bid pricing locked through project completion",
    "Pending competitive price review",
    "Customer escalation: hold until District Manager review",
    "Large project quote already issued",
)


def _date(value: date | str) -> date:
    return pd.Timestamp(value).date()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _material_line(material: str) -> str:
    match = re.match(r"^([A-Z]{4})(\d{2})-\d_", material)
    return match.group(1) if match else re.sub(r"_(?:FIVES|ONES|QTS|SAMPLE|L_FIVES|MU_FIVES)$", "", material)


def build_seeded_holds(seed_rows: pd.DataFrame, as_of: date | str) -> list[dict[str, Any]]:
    """Decode deterministic hold records from the supplied synthetic seed rows."""
    reference = _date(as_of)
    records: list[dict[str, Any]] = []
    for number, seed in enumerate(seed_rows.to_dict(orient="records"), start=1):
        requester_kind = str(seed.get("requester_type", "Rep"))
        is_manager = requester_kind == "DSM"
        start = reference - timedelta(days=1 + ((number - 1) * 7) % 40)
        account = str(seed.get("account", ""))
        material = str(seed.get("material", ""))
        records.append({
            "id": f"H-{number:04d}",
            "scope": "agreement",
            "account": account,
            "material": material,
            "product_line": _material_line(material),
            "requester_type": "District Manager" if is_manager else "Sales Rep",
            "requester_name": "District 33 Manager" if is_manager else str(seed.get("rep", "Sales Rep")),
            "reason": HOLD_REASONS[(number - 1) % len(HOLD_REASONS)],
            "email_ref": f"Email {start:%m/%d/%Y}",
            "start": start.isoformat(),
            "end": "2027-03-31",
            "status": "Active",
            "created_by": "Sales Admin",
            "created_at": datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc).isoformat(timespec="seconds"),
            "seeded": True,
        })
    return records


def default_state(seeded_holds: list[dict[str, Any]]) -> dict[str, Any]:
    """Create the initial application state with defaults and demo hold seeds."""
    holds = deepcopy(seeded_holds)
    return {
        "settings": settings_dict(),
        "holds": holds,
        "batches": [],
        "posts": [],
        "audit": [],
        "draft": None,
        "role": "Sales Admin",
        "next_hold_num": len(holds) + 1,
    }


def validate_state(value: Any) -> dict[str, Any]:
    """Validate imported or persisted state before it reaches the app."""
    if not isinstance(value, dict):
        raise ValueError("State must be a JSON object")
    settings = value.get("settings")
    if not isinstance(settings, dict):
        raise ValueError("State is missing settings")
    clean_settings = settings_dict(GuardrailSettings(**settings))
    role = value.get("role", "Sales Admin")
    if role not in ROLE_NAMES:
        raise ValueError("State has an unsupported role")
    clean: dict[str, Any] = {"settings": clean_settings, "role": role}
    for name in ("holds", "batches", "posts", "audit"):
        items = value.get(name, [])
        if not isinstance(items, list) or len(items) > 100_000:
            raise ValueError(f"State field {name!r} must be a list of at most 100,000 records")
        if any(not isinstance(item, dict) for item in items):
            raise ValueError(f"State field {name!r} contains a non-object record")
        clean[name] = deepcopy(items)
    for hold in clean["holds"]:
        if hold.get("scope") not in {"agreement", "line", "customer"}:
            raise ValueError(f"Hold {hold.get('id', '')!r} has an unsupported scope")
        if hold.get("status") not in {"Active", "Released"}:
            raise ValueError(f"Hold {hold.get('id', '')!r} has an unsupported status")
        if not hold.get("account"):
            raise ValueError(f"Hold {hold.get('id', '')!r} has no account")
        if hold.get("scope") == "agreement" and not hold.get("material"):
            raise ValueError(f"Hold {hold.get('id', '')!r} has no material")
        if hold.get("scope") == "line" and not hold.get("product_line"):
            raise ValueError(f"Hold {hold.get('id', '')!r} has no product line")
    for event in clean["audit"]:
        if not all(isinstance(event.get(field), str) for field in ("ts", "who", "action", "detail")):
            raise ValueError("Every audit event needs string ts, who, action, and detail fields")
    draft = value.get("draft")
    if draft is not None and not isinstance(draft, dict):
        raise ValueError("State draft must be an object or null")
    clean["draft"] = deepcopy(draft)
    clean["next_hold_num"] = max(int(value.get("next_hold_num", len(clean["holds"]) + 1)), 1)
    return clean


def load_persisted_state(db_path: str | Path = STATE_DB_PATH) -> dict[str, Any] | None:
    """Read the single-state JSON payload from the local SQLite mirror."""
    path = Path(db_path)
    if not path.exists():
        return None
    with closing(sqlite3.connect(path)) as connection:
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='app_state'"
        ).fetchone()
        if not exists:
            return None
        row = connection.execute("SELECT payload FROM app_state WHERE singleton=1").fetchone()
    if not row:
        return None
    try:
        payload = json.loads(row[0])
    except json.JSONDecodeError as exc:
        raise ValueError("The local SQLite state contains invalid JSON") from exc
    return validate_state(payload)


def persist_state(state: dict[str, Any], db_path: str | Path = STATE_DB_PATH) -> None:
    """Mirror validated state into a local SQLite singleton record."""
    validated = validate_state(state)
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(validated, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    with closing(sqlite3.connect(path)) as connection:
        with connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS app_state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), payload TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            connection.execute(
                "INSERT INTO app_state(singleton,payload,updated_at) VALUES(1,?,?) "
                "ON CONFLICT(singleton) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at",
                (payload, _now()),
            )


def initialize_session_state(
    session: MutableMapping[str, Any],
    seeded_holds: list[dict[str, Any]],
    *,
    db_path: str | Path = STATE_DB_PATH,
) -> dict[str, Any]:
    """Load session state once from the SQLite mirror or initialize demo defaults."""
    if session.get("_piq_initialized") and isinstance(session.get("piq_state"), dict):
        return session["piq_state"]
    state = load_persisted_state(db_path) or default_state(seeded_holds)
    session["piq_state"] = state
    session["signed_in_role"] = state["role"]
    session["_piq_initialized"] = True
    persist_state(state, db_path)
    return state


def state_snapshot(state: dict[str, Any]) -> dict[str, Any]:
    """Return the user-data fields safe for persistence and export."""
    return validate_state({key: state.get(key) for key in STATE_FIELDS})


def export_state_json(state: dict[str, Any]) -> str:
    """Serialize a versioned state backup for the sidebar download."""
    document = {"schema_version": SCHEMA_VERSION, "state": state_snapshot(state)}
    return json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False)


def import_state_json(
    raw: bytes | str, actor: str, current_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Parse and validate a versioned backup, then append an import audit event."""
    raw_bytes = raw.encode("utf-8") if isinstance(raw, str) else raw
    if len(raw_bytes) > 25 * 1024 * 1024:
        raise ValueError("State backup is larger than the 25 MB import limit")
    try:
        document = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("The selected file is not valid UTF-8 JSON") from exc
    if not isinstance(document, dict) or document.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"Unsupported state backup schema; expected version {SCHEMA_VERSION}")
    imported = validate_state(document.get("state"))
    if current_state is not None:
        if actor != "Pricing Manager":
            if imported["settings"] != current_state["settings"]:
                raise PermissionError("Only a Pricing Manager can import changed guardrail settings")
            current_holds = {hold["id"]: hold for hold in current_state.get("holds", [])}
            incoming_holds = {hold["id"]: hold for hold in imported["holds"]}
            for hold_id, current_hold in current_holds.items():
                incoming_hold = incoming_holds.get(hold_id)
                if current_hold.get("status") == "Active" and (
                    incoming_hold is None or incoming_hold.get("status") == "Released"
                ):
                    raise PermissionError("Only a Pricing Manager can import a state that releases or removes active holds")
        events = []
        seen = set()
        for event in [*current_state.get("audit", []), *imported["audit"]]:
            signature = tuple(event.get(field) for field in ("ts", "who", "action", "detail"))
            if signature not in seen:
                seen.add(signature)
                events.append(event)
        imported["audit"] = events
    append_audit(imported, actor, "State imported", "Imported a JSON state backup")
    return imported


def append_audit(state: dict[str, Any], actor: str, action: str, detail: str, *, at: str | None = None) -> None:
    """Append an immutable audit record to the end of the event list."""
    state.setdefault("audit", []).append({"ts": at or _now(), "who": actor, "action": action, "detail": detail})


def record_and_persist(
    state: dict[str, Any], actor: str, action: str, detail: str,
    *, db_path: str | Path = STATE_DB_PATH,
) -> None:
    """Record a transition and persist its new state."""
    append_audit(state, actor, action, detail)
    persist_state(state, db_path)


def reset_demo_state(
    seeded_holds: list[dict[str, Any]], actor: str,
    *, current_state: dict[str, Any] | None = None,
    db_path: str | Path = STATE_DB_PATH,
) -> dict[str, Any]:
    """Reset settings, holds, batches, and posts while retaining the append-only audit."""
    if actor != "Pricing Manager":
        raise PermissionError("Only a Pricing Manager can reset the full demo state")
    state = default_state(seeded_holds)
    if current_state is not None:
        state["audit"] = deepcopy(current_state.get("audit", []))
    append_audit(state, actor, "Demo reset", "Reset demo settings, holds, batches, approvals, and posts")
    persist_state(state, db_path)
    return state


def create_hold(
    state: dict[str, Any], actor: str, *, scope: str, account: str, requester_type: str,
    requester_name: str, reason: str, email_ref: str, start: date | str, end: date | str,
    material: str = "", product_line: str = "", as_of: date | str,
) -> dict[str, Any]:
    """Create a scoped hold and append its audit event."""
    if scope not in {"agreement", "line", "customer"}:
        raise ValueError("Choose an agreement, product line, or customer hold scope")
    if not account.strip() or not reason.strip() or not requester_name.strip():
        raise ValueError("Account, requester name, and reason are required")
    if requester_type not in {"Sales Rep", "District Manager"}:
        raise ValueError("Requester type must be Sales Rep or District Manager")
    if scope == "agreement" and not material.strip():
        raise ValueError("Choose a material for an agreement hold")
    if scope == "line" and not product_line.strip():
        raise ValueError("Choose a product line for a line hold")
    start_date, end_date, reference = _date(start), _date(end), _date(as_of)
    if end_date < reference or end_date < start_date:
        raise ValueError("Hold end date must be today or later and cannot precede its start")
    number = int(state.get("next_hold_num", len(state.get("holds", [])) + 1))
    hold = {
        "id": f"H-{number:04d}", "scope": scope, "account": account.strip(),
        "material": material.strip() if scope == "agreement" else "",
        "product_line": product_line.strip() if scope == "line" else "",
        "requester_type": requester_type, "requester_name": requester_name.strip(),
        "reason": reason.strip(), "email_ref": email_ref.strip(),
        "start": start_date.isoformat(), "end": end_date.isoformat(),
        "status": "Active", "created_by": actor, "created_at": _now(), "seeded": False,
    }
    state.setdefault("holds", []).append(hold)
    state["next_hold_num"] = number + 1
    append_audit(state, actor, "Hold placed", f"{hold['id']} {account.strip()} · {scope} · {requester_name.strip()} · until {end_date.isoformat()} · {reason.strip()}")
    return hold


def update_guardrail_settings(
    state: dict[str, Any], actor: str, values: dict[str, Any], *, action: str = "Guardrails changed",
) -> list[str]:
    """Apply validated settings with manager-only access and audit the differences."""
    if actor != "Pricing Manager":
        raise PermissionError("Only a Pricing Manager can change guardrail settings")
    updated = settings_dict(GuardrailSettings(**values))
    changes = [f"{name}: {state['settings'].get(name)} → {value}" for name, value in updated.items() if state["settings"].get(name) != value]
    if changes:
        state["settings"] = updated
        append_audit(state, actor, action, "; ".join(changes))
    return changes


def hold_is_active(hold: dict[str, Any], as_of: date | str) -> bool:
    """Apply the prototype's active status/end-date rule."""
    return hold.get("status") == "Active" and _date(hold.get("end", "1900-01-01")) >= _date(as_of)


def hold_applies(
    hold: dict[str, Any], account: str, material: str, product_line: str, as_of: date | str,
) -> bool:
    """Check whether an active scope covers one agreement row."""
    if not hold_is_active(hold, as_of) or hold.get("account") != account:
        return False
    if hold.get("scope") == "customer":
        return True
    if hold.get("scope") == "line":
        return hold.get("product_line") == product_line
    return hold.get("material") == material


def held_agreement_count(state: dict[str, Any], frame: pd.DataFrame, as_of: date | str) -> int:
    """Count current/future agreement rows covered by at least one active hold."""
    live = frame[frame["is_live"]]
    holds = state.get("holds", [])
    account_scope = {hold["account"] for hold in holds if hold_is_active(hold, as_of) and hold.get("scope") == "customer"}
    material_scope = {(hold["account"], hold["material"]) for hold in holds if hold_is_active(hold, as_of) and hold.get("scope") == "agreement"}
    line_scope = {(hold["account"], hold["product_line"]) for hold in holds if hold_is_active(hold, as_of) and hold.get("scope") == "line"}
    count = 0
    for row in live[["account", "material", "product_line"]].itertuples(index=False, name=None):
        account, material, product_line = row
        if account in account_scope or (account, material) in material_scope or (account, product_line) in line_scope:
            count += 1
    return count


def release_hold(state: dict[str, Any], hold_id: str, actor: str, reason: str, as_of: date | str) -> dict[str, Any]:
    """Release an active hold; Sales Admin is explicitly denied."""
    if actor != "Pricing Manager":
        raise PermissionError("Only a Pricing Manager can release a hold")
    if not reason.strip():
        raise ValueError("A release reason is required")
    hold = next((item for item in state.get("holds", []) if item.get("id") == hold_id), None)
    if hold is None or not hold_is_active(hold, as_of):
        raise ValueError("That hold is no longer active")
    hold["status"] = "Released"
    hold["released_by"] = actor
    hold["released_at"] = _now()
    hold["release_reason"] = reason.strip()
    append_audit(state, actor, "Hold released", f"{hold_id} {hold['account']} · {reason.strip()}")
    return hold


def extend_hold(
    state: dict[str, Any], hold_id: str, actor: str, new_end: date | str,
    reason: str, as_of: date | str,
) -> dict[str, Any]:
    """Extend an active hold to a later date and append its audit event."""
    if not reason.strip():
        raise ValueError("An extension reason is required")
    hold = next((item for item in state.get("holds", []) if item.get("id") == hold_id), None)
    if hold is None or not hold_is_active(hold, as_of):
        raise ValueError("That hold is no longer active")
    new_date = _date(new_end)
    old_date = _date(hold["end"])
    if new_date <= old_date:
        raise ValueError("The new end date must be later than the current end date")
    hold.setdefault("extensions", []).append({"from": old_date.isoformat(), "to": new_date.isoformat(), "reason": reason.strip(), "by": actor, "at": _now()})
    hold["end"] = new_date.isoformat()
    append_audit(state, actor, "Hold extended", f"{hold_id} {hold['account']} · {old_date.isoformat()} → {new_date.isoformat()} · {reason.strip()}")
    return hold


\n