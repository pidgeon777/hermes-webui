import queue
from pathlib import Path


ROUTES = Path("api/routes.py").read_text(encoding="utf-8")
SESSION_EVENTS = Path("api/session_events.py").read_text(encoding="utf-8")
PROFILES = Path("api/profiles.py").read_text(encoding="utf-8")


def test_session_events_endpoint_and_bus_are_defined():
    assert "_SESSION_EVENTS_SUBSCRIBERS" in SESSION_EVENTS
    assert "def publish_session_list_changed" in SESSION_EVENTS
    assert "def _handle_session_events_stream" in ROUTES
    assert "parsed.path == '/api/sessions/events'" in ROUTES
    assert "Content-Type', 'text/event-stream; charset=utf-8'" in ROUTES


def test_session_events_publish_for_minimal_sidebar_mutations():
    for reason in (
        "session_new",
        "session_delete",
        "session_duplicate",
        "session_import",
        "session_import_cli",
        "session_archive",
        "session_move",
        "session_pin",
        "session_rename",
        "session_title_regenerate",
        "session_branch",
    ):
        if reason == "session_import_cli":
            assert f'publish_session_list_changed(\n        "{reason}",' in ROUTES, reason
        elif reason == "session_title_regenerate":
            assert '_persist_generated_session_title(s, next_title, event_reason="session_title_regenerate")' in ROUTES
        elif reason == "session_import":
            assert f'publish_session_list_changed("{reason}")' in ROUTES, reason
        else:
            assert f'"{reason}",' in ROUTES, reason

    assert 'if worktree_info:\n            publish_session_list_changed(\n                "session_new",' in ROUTES
    assert "was_hidden_empty_session = _is_hidden_empty_session(s)" in ROUTES
    assert 'if was_hidden_empty_session:\n        publish_session_list_changed(\n            "session_new",' in ROUTES
    assert 'publish_session_list_changed(\n                "session_duplicate",' in ROUTES
    assert 'publish_session_list_changed(\n            "session_rename",' in ROUTES
    assert '_persist_generated_session_title(s, next_title, event_reason="session_title_regenerate")' in ROUTES
    assert "session_id=sid" in ROUTES
    assert 'event_profile = getattr(get_session(sid, metadata_only=True), "profile", None)' in ROUTES
    assert "Failed to resolve profile for deleted session" in ROUTES
    assert '_publish_session_list_changed("session_delete", profile=event_profile)' in ROUTES
    assert 'publish_session_list_changed(\n                "session_branch",' in ROUTES
    assert 'publish_session_list_changed(\n            "session_pin",' in ROUTES
    assert 'publish_session_list_changed(\n            "session_archive",' in ROUTES
    assert 'publish_session_list_changed(\n            "session_move",' in ROUTES
    assert 'session_id=getattr(' in ROUTES
    assert 'publish_session_list_changed("chat_start")' not in ROUTES
    assert '_publish_session_list_changed("cron_complete",' in ROUTES
    assert 'publish_session_list_changed("cron_complete",' in PROFILES


def test_session_event_queue_same_profile_is_bounded_and_latest_wins():
    from api import session_events

    q = session_events.subscribe_session_events()
    try:
        session_events.publish_session_list_changed("first", profile="profile-a")
        session_events.publish_session_list_changed("second", profile="profile-a")
        payload = q.get_nowait()
        assert payload["type"] == "sessions_changed"
        assert payload["reason"] == "second"
        assert payload["profile"] == "profile-a"
        assert q.empty()
    finally:
        session_events.unsubscribe_session_events(q)


def test_session_events_payload_tracks_session_id_when_available():
    from api import session_events

    q = session_events.subscribe_session_events()
    try:
        session_events.publish_session_list_changed(
            "session_rename",
            profile="profile-a",
            session_id="session-123",
        )
        payload = q.get_nowait()
        assert payload["type"] == "sessions_changed"
        assert payload["reason"] == "session_rename"
        assert payload["profile"] == "profile-a"
        assert payload["session_id"] == "session-123"
    finally:
        session_events.unsubscribe_session_events(q)


def test_session_event_queue_same_profile_different_sessions_coalesces_to_profile_refresh():
    from api import session_events

    q = session_events.subscribe_session_events()
    try:
        session_events.publish_session_list_changed(
            "session_rename",
            profile="profile-a",
            session_id="session-a",
        )
        session_events.publish_session_list_changed(
            "session_pin",
            profile="profile-a",
            session_id="session-b",
        )
        payload = q.get_nowait()
        assert payload["type"] == "sessions_changed"
        assert payload["reason"] == "session_pin"
        assert payload["profile"] == "profile-a"
        assert "session_id" not in payload
        assert q.empty()
    finally:
        session_events.unsubscribe_session_events(q)


def test_session_event_queue_profile_mismatch_coalesces_to_unscoped_refresh_all():
    from api import session_events

    q = session_events.subscribe_session_events()
    try:
        session_events.publish_session_list_changed(
            "profile_a",
            profile="profile-a",
            session_id="session-a",
        )
        session_events.publish_session_list_changed(
            "profile_b",
            profile="profile-b",
            session_id="session-b",
        )
        payload = q.get_nowait()
        assert payload["type"] == "sessions_changed"
        assert payload["reason"] == "profile_b"
        assert "profile" not in payload
        assert "session_id" not in payload
        assert q.empty()
    finally:
        session_events.unsubscribe_session_events(q)


def test_session_event_queue_unscoped_pending_stays_unscoped_when_followed_by_scoped():
    from api import session_events

    q = session_events.subscribe_session_events()
    try:
        session_events.publish_session_list_changed("all_profiles")
        session_events.publish_session_list_changed("profile_b", profile="profile-b")
        payload = q.get_nowait()
        assert payload["type"] == "sessions_changed"
        assert payload["reason"] == "profile_b"
        assert "profile" not in payload
        assert q.empty()
    finally:
        session_events.unsubscribe_session_events(q)


def test_session_event_queue_drain_race_preserves_incoming_profile():
    from api import session_events

    class DrainedQueue:
        def __init__(self):
            self.payloads = []
            self.put_attempts = 0

        def put_nowait(self, payload):
            self.put_attempts += 1
            if self.put_attempts == 1:
                raise queue.Full()
            self.payloads.append(payload)

        def get_nowait(self):
            raise queue.Empty()

    q = DrainedQueue()
    with session_events._SESSION_EVENTS_LOCK:
        session_events._SESSION_EVENTS_SUBSCRIBERS.add(q)
    try:
        session_events.publish_session_list_changed("profile_b", profile="profile-b")
        assert len(q.payloads) == 1
        payload = q.payloads[0]
        assert payload["type"] == "sessions_changed"
        assert payload["reason"] == "profile_b"
        assert payload["profile"] == "profile-b"
    finally:
        with session_events._SESSION_EVENTS_LOCK:
            session_events._SESSION_EVENTS_SUBSCRIBERS.discard(q)


def test_session_events_payload_tracks_profile_when_available():
    from api import session_events

    q = session_events.subscribe_session_events()
    try:
        session_events.publish_session_list_changed("no_profile")
        payload = q.get_nowait()
        assert payload["type"] == "sessions_changed"
        assert payload["reason"] == "no_profile"
        assert "profile" not in payload

        session_events.publish_session_list_changed("with_profile", profile="profile-b")
        payload = q.get_nowait()
        assert payload["type"] == "sessions_changed"
        assert payload["reason"] == "with_profile"
        assert payload["profile"] == "profile-b"
    finally:
        session_events.unsubscribe_session_events(q)


def test_session_activity_patches_have_monotonic_per_session_revisions():
    from api import session_events

    session_events._reset_session_activity_revisions_for_tests()
    q = session_events.subscribe_session_events()
    try:
        first = session_events.publish_session_activity(
            "session-a",
            reason="chat_start",
            profile="profile-a",
            patch={"message_count": 2, "is_streaming": True, "active_stream_id": "stream-a"},
        )
        other = session_events.publish_session_activity(
            "session-b",
            reason="chat_start",
            profile="profile-a",
            patch={"message_count": 4},
        )
        second = session_events.publish_session_activity(
            "session-a",
            reason="chat_done",
            profile="profile-a",
            patch={"message_count": 3, "is_streaming": False, "active_stream_id": None},
        )

        payload = q.get_nowait()
        assert first < other < second
        assert payload["activity_epoch"] == session_events.session_activity_epoch()
        assert payload["type"] == "sessions_changed"
        assert payload["profile"] == "profile-a"
        assert payload["patches"]["session-a"]["revision"] == second
        assert payload["patches"]["session-a"]["message_count"] == 3
        assert payload["patches"]["session-a"]["is_streaming"] is False
        assert payload["patches"]["session-a"]["active_stream_id"] is None
        assert payload["patches"]["session-b"]["revision"] == other
        assert payload["patches"]["session-b"]["message_count"] == 4
        assert q.empty()
    finally:
        session_events.unsubscribe_session_events(q)


def test_session_activity_patch_rejects_identity_and_unknown_fields():
    from api import session_events

    for patch in (
        {"session_id": "other"},
        {"revision": 99},
        {"messages": []},
        {"unexpected": "value"},
    ):
        try:
            session_events.publish_session_activity("session-a", patch=patch)
        except ValueError:
            pass
        else:
            raise AssertionError(f"unsafe patch was accepted: {patch}")


def test_cross_profile_coalescing_drops_scoped_patches_epoch_and_session_identity():
    from api import session_events

    session_events._reset_session_activity_revisions_for_tests(new_epoch="epoch-a")
    q = session_events.subscribe_session_events()
    try:
        session_events.publish_session_activity(
            "same-id",
            reason="profile_a_start",
            profile="profile-a",
            patch={"title": "Secret A", "is_streaming": True},
        )
        session_events.publish_session_activity(
            "same-id",
            reason="profile_b_start",
            profile="profile-b",
            patch={"title": "Secret B", "is_streaming": True},
        )

        payload = q.get_nowait()
        assert payload["type"] == "sessions_changed"
        assert payload["reason"] == "profile_b_start"
        assert "profile" not in payload
        assert "session_id" not in payload
        assert "patches" not in payload
        assert "activity_epoch" not in payload
        assert q.empty()
    finally:
        session_events.unsubscribe_session_events(q)


def test_session_activity_epoch_changes_make_low_revisions_authoritative(monkeypatch):
    from api import session_events

    old_epoch = session_events.session_activity_epoch()
    session_events._reset_session_activity_revisions_for_tests(new_epoch="new-authority")
    try:
        assert session_events.session_activity_epoch() == "new-authority"
        assert session_events.publish_session_activity("session-a", patch={"message_count": 1}) == 1
    finally:
        session_events._reset_session_activity_revisions_for_tests(new_epoch=old_epoch)


def test_semantic_session_activity_does_not_invalidate_global_session_cache():
    from api import session_events

    calls = []
    session_events.add_session_list_changed_listener(calls.append)
    q = session_events.subscribe_session_events()
    try:
        session_events.publish_session_activity(
            "session-a",
            profile="profile-a",
            patch={"message_count": 3, "is_streaming": True},
        )
        assert q.get_nowait()["patches"]["session-a"]["message_count"] == 3
        assert calls == []
    finally:
        session_events.unsubscribe_session_events(q)
        session_events.remove_session_list_changed_listener(calls.append)


def test_session_activity_from_payload_projects_only_sidebar_fields_and_preserves_null_override(monkeypatch):
    from api import session_events

    published = []
    monkeypatch.setattr(
        session_events,
        "publish_session_activity",
        lambda session_id, **kwargs: published.append((session_id, kwargs)) or 7,
    )

    revision = session_events.publish_session_activity_from_payload(
        {
            "session_id": "session-a",
            "message_count": 12,
            "last_message_at": 123.0,
            "updated_at": 124.0,
            "title": "Current title",
            "messages": [{"role": "user", "content": "must not leak"}],
            "input_tokens": 999,
        },
        reason="chat_done",
        profile="profile-a",
        overrides={"is_streaming": False, "active_stream_id": None},
    )

    assert revision == 7
    assert published == [(
        "session-a",
        {
            "reason": "chat_done",
            "profile": "profile-a",
            "patch": {
                "message_count": 12,
                "last_message_at": 123.0,
                "updated_at": 124.0,
                "title": "Current title",
                "is_streaming": False,
                "active_stream_id": None,
            },
        },
    )]


def test_terminal_stream_event_publishes_idle_patch_but_tokens_do_not(monkeypatch):
    from api import session_events

    published = []
    monkeypatch.setattr(
        session_events,
        "publish_session_activity_from_payload",
        lambda payload, **kwargs: published.append((payload, kwargs)) or 9,
    )
    session = {
        "session_id": "session-a",
        "profile": "profile-a",
        "message_count": 5,
        "last_message_at": 321.0,
    }

    assert session_events.publish_terminal_session_activity("token", {"text": "x"}) is False
    assert session_events.publish_terminal_session_activity("done", {"session": session}) is True
    assert published == [(
        session,
        {
            "reason": "chat_done",
            "profile": "profile-a",
            "overrides": {"is_streaming": False, "active_stream_id": None},
        },
    )]


def test_terminal_stream_event_without_session_snapshot_is_a_noop(monkeypatch):
    from api import session_events

    published = []
    monkeypatch.setattr(session_events, "publish_session_activity_from_payload", published.append)

    assert session_events.publish_terminal_session_activity("apperror", {"message": "failed"}) is False
    assert session_events.publish_terminal_session_activity("cancel", None) is False
    assert published == []


def test_session_events_payload_omits_profile_for_default_root_alias(monkeypatch):
    from api import session_events

    monkeypatch.setattr(session_events, "_profile_is_root_alias", lambda profile: profile == "kinni")

    q = session_events.subscribe_session_events()
    try:
        session_events.publish_session_list_changed("renamed_root", profile="kinni")
        payload = q.get_nowait()
        assert payload["type"] == "sessions_changed"
        assert payload["reason"] == "renamed_root"
        assert "profile" not in payload
    finally:
        session_events.unsubscribe_session_events(q)
