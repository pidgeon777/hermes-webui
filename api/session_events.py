"""Lightweight in-process invalidation events for session sidebar state."""

import queue
import threading
import logging
import uuid

logger = logging.getLogger(__name__)

_SESSION_EVENTS_LOCK = threading.Lock()
_SESSION_EVENTS_SUBSCRIBERS: set[queue.Queue] = set()
_SESSION_EVENTS_VERSION = 0
_SESSION_LIST_CHANGED_LISTENERS: set[callable] = set()
_SESSION_ACTIVITY_EPOCH = uuid.uuid4().hex
_SESSION_ACTIVITY_REVISION = 0
_SESSION_ACTIVITY_PATCH_FIELDS = frozenset({
    "message_count",
    "last_message_at",
    "updated_at",
    "is_streaming",
    "active_stream_id",
    "title",
    "model",
    "pinned",
    "archived",
})


def _profile_is_root_alias(profile: str | None) -> bool:
    name = str(profile or "").strip()
    if not name:
        return False
    if name == "default":
        return True
    try:
        from api.profiles import _is_root_profile

        return bool(_is_root_profile(name))
    except Exception:
        return False


def _sessions_changed_payload(
    *,
    reason: str,
    version: int,
    profile: str | None = None,
    session_id: str | None = None,
) -> dict:
    payload = {
        "type": "sessions_changed",
        "version": version,
        "reason": reason,
    }
    normalized_profile = str(profile or "").strip()
    # Root/default aliases must stay unscoped: browser tabs cannot infer every
    # renamed-root alias, and an unscoped refresh preserves the old fail-safe.
    if normalized_profile and not _profile_is_root_alias(normalized_profile):
        payload["profile"] = normalized_profile
    normalized_session_id = str(session_id or "").strip()
    if normalized_session_id:
        payload["session_id"] = normalized_session_id
    return payload


def _payload_profile(payload: dict | None) -> str | None:
    value = payload.get("profile") if isinstance(payload, dict) else None
    value = str(value or "").strip()
    return value or None


def _payload_session_id(payload: dict | None) -> str | None:
    value = payload.get("session_id") if isinstance(payload, dict) else None
    value = str(value or "").strip()
    return value or None


def _coalesced_sessions_changed_payload(pending: dict | None, incoming: dict) -> dict:
    """Merge one bounded queue slot without dropping scoped session patches."""
    if pending is None:
        return incoming
    if pending.get("activity_epoch") != incoming.get("activity_epoch") and incoming.get("activity_epoch"):
        return incoming
    pending_patches = pending.get("patches") if isinstance(pending.get("patches"), dict) else {}
    incoming_patches = incoming.get("patches") if isinstance(incoming.get("patches"), dict) else {}
    merged_patches = dict(pending_patches)
    for session_id, patch in incoming_patches.items():
        previous = merged_patches.get(session_id)
        if not isinstance(previous, dict) or int(patch.get("revision") or 0) >= int(previous.get("revision") or 0):
            merged_patches[session_id] = patch

    merged = dict(incoming)
    pending_profile = _payload_profile(pending)
    incoming_profile = _payload_profile(incoming)
    if pending_profile == incoming_profile:
        if _payload_session_id(pending) != _payload_session_id(incoming):
            merged.pop("session_id", None)
    else:
        merged.pop("profile", None)
        merged.pop("session_id", None)
        merged.pop("patches", None)
        merged.pop("activity_epoch", None)
        return merged
    if merged_patches:
        merged["patches"] = merged_patches
    return merged


def _next_session_activity_revision_locked() -> int:
    global _SESSION_ACTIVITY_REVISION
    _SESSION_ACTIVITY_REVISION += 1
    return _SESSION_ACTIVITY_REVISION


def session_activity_epoch() -> str:
    return _SESSION_ACTIVITY_EPOCH


def _validated_session_activity_patch(patch: dict | None) -> dict:
    if not isinstance(patch, dict) or not patch:
        raise ValueError("session activity patch must be a non-empty object")
    unexpected = set(patch) - _SESSION_ACTIVITY_PATCH_FIELDS
    if unexpected:
        raise ValueError(f"unsupported session activity fields: {sorted(unexpected)}")
    return dict(patch)


def _deliver_session_event(
    payload: dict,
    subscribers: list,
    listeners: list,
    profile: str | None,
    *,
    notify_listeners: bool,
) -> None:
    for q in subscribers:
        try:
            q.put_nowait(payload)
        except queue.Full:
            pending = None
            try:
                pending = q.get_nowait()
            except queue.Empty:
                pass
            try:
                q.put_nowait(_coalesced_sessions_changed_payload(pending, payload))
            except queue.Full:
                pass
    if notify_listeners:
        for listener in listeners:
            try:
                listener(profile)
            except Exception:
                logger.debug("Session-list changed listener failed", exc_info=True)


def publish_session_activity(
    session_id: str,
    *,
    patch: dict,
    reason: str = "session_activity",
    profile: str | None = None,
) -> int:
    """Publish a bounded, versioned, per-session sidebar patch."""
    normalized_session_id = str(session_id or "").strip()
    if not normalized_session_id:
        raise ValueError("session_id is required")
    validated = _validated_session_activity_patch(patch)
    global _SESSION_EVENTS_VERSION
    with _SESSION_EVENTS_LOCK:
        _SESSION_EVENTS_VERSION += 1
        revision = _next_session_activity_revision_locked()
        payload = _sessions_changed_payload(
            reason=reason,
            version=_SESSION_EVENTS_VERSION,
            profile=profile,
            session_id=normalized_session_id,
        )
        payload["patches"] = {normalized_session_id: {"revision": revision, **validated}}
        payload["activity_epoch"] = _SESSION_ACTIVITY_EPOCH
        subscribers = list(_SESSION_EVENTS_SUBSCRIBERS)
        listeners = list(_SESSION_LIST_CHANGED_LISTENERS)
    _deliver_session_event(payload, subscribers, listeners, profile, notify_listeners=False)
    return revision


def publish_session_activity_from_payload(
    payload: dict,
    *,
    reason: str = "session_activity",
    profile: str | None = None,
    overrides: dict | None = None,
) -> int:
    """Project an existing session payload onto the safe sidebar patch schema."""
    if not isinstance(payload, dict):
        raise ValueError("session payload must be an object")
    session_id = str(payload.get("session_id") or "").strip()
    if not session_id:
        raise ValueError("session_id is required")
    patch = {key: payload[key] for key in _SESSION_ACTIVITY_PATCH_FIELDS if key in payload}
    if overrides:
        unexpected = set(overrides) - _SESSION_ACTIVITY_PATCH_FIELDS
        if unexpected:
            raise ValueError(f"unsupported session activity overrides: {sorted(unexpected)}")
        patch.update(overrides)
    return publish_session_activity(
        session_id,
        patch=patch,
        reason=reason,
        profile=profile,
    )


def publish_terminal_session_activity(event: str, data) -> bool:
    """Publish a settled sidebar patch only from terminal events with snapshots."""
    normalized_event = str(event or "").strip().lower()
    if normalized_event not in {"done", "apperror", "cancel"}:
        return False
    session = data.get("session") if isinstance(data, dict) else None
    if not isinstance(session, dict) or not session.get("session_id"):
        return False
    publish_session_activity_from_payload(
        session,
        reason=f"chat_{normalized_event}",
        profile=session.get("profile"),
        overrides={"is_streaming": False, "active_stream_id": None},
    )
    return True


def _reset_session_activity_revisions_for_tests(new_epoch: str | None = None) -> None:
    global _SESSION_ACTIVITY_EPOCH, _SESSION_ACTIVITY_REVISION
    with _SESSION_EVENTS_LOCK:
        _SESSION_ACTIVITY_REVISION = 0
        if new_epoch is not None:
            _SESSION_ACTIVITY_EPOCH = new_epoch


def publish_session_list_changed(
    reason: str = "session_changed",
    profile: str | None = None,
    session_id: str | None = None,
) -> None:
    """Notify connected browsers that the session sidebar may be stale."""
    global _SESSION_EVENTS_VERSION
    with _SESSION_EVENTS_LOCK:
        _SESSION_EVENTS_VERSION += 1
        payload = _sessions_changed_payload(
            reason=reason,
            version=_SESSION_EVENTS_VERSION,
            profile=profile,
            session_id=session_id,
        )
        subscribers = list(_SESSION_EVENTS_SUBSCRIBERS)
        listeners = list(_SESSION_LIST_CHANGED_LISTENERS)
    _deliver_session_event(payload, subscribers, listeners, profile, notify_listeners=True)


def add_session_list_changed_listener(listener) -> None:
    """Register a callback for /api/sessions cache invalidation hooks."""
    if not callable(listener):
        return
    with _SESSION_EVENTS_LOCK:
        _SESSION_LIST_CHANGED_LISTENERS.add(listener)


def remove_session_list_changed_listener(listener) -> None:
    """Unregister a callback previously added for session cache invalidation."""
    with _SESSION_EVENTS_LOCK:
        _SESSION_LIST_CHANGED_LISTENERS.discard(listener)


def subscribe_session_events() -> queue.Queue:
    q: queue.Queue = queue.Queue(maxsize=1)
    with _SESSION_EVENTS_LOCK:
        _SESSION_EVENTS_SUBSCRIBERS.add(q)
    return q


def unsubscribe_session_events(q: queue.Queue) -> None:
    with _SESSION_EVENTS_LOCK:
        _SESSION_EVENTS_SUBSCRIBERS.discard(q)
