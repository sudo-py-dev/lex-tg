import asyncio
import json
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pyrogram.enums import ChatMemberStatus

from src.core.constants import CacheKeys
from src.db.repositories.warns import warning_lock
from src.plugins import captcha, rules, welcome
from src.utils.local_cache import AsyncSnapshotCache


@pytest.mark.asyncio
async def test_captcha_timeout_claims_only_its_challenge(tmp_path, monkeypatch):
    cache = AsyncSnapshotCache(snapshot_path=str(tmp_path / "cache.json"))
    monkeypatch.setattr(captcha, "get_context", lambda: SimpleNamespace(cache=cache))
    client = SimpleNamespace(ban_chat_member=AsyncMock(), delete_messages=AsyncMock())
    key = CacheKeys.captcha(-100, 5)
    current = json.dumps({"msg_id": 12, "deadline": 0})
    await cache.set(key, current)

    await captcha._enforce_captcha_timeout(client, -100, 5, 11, "old challenge", 0)
    assert await cache.get(key) == current
    client.ban_chat_member.assert_not_awaited()

    await asyncio.gather(
        captcha._enforce_captcha_timeout(client, -100, 5, 12, current, 0),
        captcha._enforce_captcha_timeout(client, -100, 5, 12, current, 0),
    )
    assert await cache.get(key) is None
    client.ban_chat_member.assert_awaited_once()
    client.delete_messages.assert_awaited_once_with(-100, 12)


@pytest.mark.asyncio
async def test_solved_captcha_cancels_timeout(tmp_path, monkeypatch):
    cache = AsyncSnapshotCache(snapshot_path=tmp_path / "cache.json")
    monkeypatch.setattr(captcha, "get_context", lambda: SimpleNamespace(cache=cache))
    monkeypatch.setattr(welcome, "send_welcome_goodbye", AsyncMock())
    client = SimpleNamespace(
        ban_chat_member=AsyncMock(),
        restrict_chat_member=AsyncMock(),
        delete_messages=AsyncMock(),
    )
    challenge = {"msg_id": 12, "deadline": monotonic() + 60}
    raw = json.dumps(challenge)
    await cache.set(CacheKeys.captcha(-100, 5), raw, persist=False)

    assert await captcha._handle_captcha_success(
        client, -100, SimpleNamespace(id=5), raw, challenge
    )
    await captcha._enforce_captcha_timeout(client, -100, 5, 12, raw, 0)

    client.restrict_chat_member.assert_awaited_once()
    client.ban_chat_member.assert_not_awaited()
    client.delete_messages.assert_awaited_once_with(-100, 12)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "is_member", "allowed"),
    [
        (ChatMemberStatus.MEMBER, None, True),
        (ChatMemberStatus.RESTRICTED, True, True),
        (ChatMemberStatus.RESTRICTED, False, False),
        (ChatMemberStatus.LEFT, None, False),
    ],
)
async def test_rules_deep_link_requires_membership(monkeypatch, status, is_member, allowed):
    get_rules = AsyncMock(return_value=SimpleNamespace(content="Group rules"))
    monkeypatch.setattr(rules, "get_rules", get_rules)
    monkeypatch.setattr(rules, "get_context", lambda: object())
    monkeypatch.setattr(rules, "at", AsyncMock(side_effect=lambda _, key: key))
    client = SimpleNamespace(
        get_chat_member=AsyncMock(return_value=SimpleNamespace(status=status, is_member=is_member))
    )
    message = SimpleNamespace(
        from_user=SimpleNamespace(id=5),
        matches=[SimpleNamespace(group=lambda _: "-100")],
        reply=AsyncMock(),
    )

    await rules.start_rules_deeplink_handler(client, message)

    client.get_chat_member.assert_awaited_once_with(-100, 5)
    if allowed:
        get_rules.assert_awaited_once()
        message.reply.assert_awaited_once_with("rules.header\n\nGroup rules")
    else:
        get_rules.assert_not_awaited()
        message.reply.assert_awaited_once_with("common.err_access_denied")


@pytest.mark.asyncio
async def test_warning_lock_serializes_only_the_same_member():
    entered = asyncio.Event()

    async def next_warning():
        async with warning_lock(-100, 5):
            entered.set()

    async with warning_lock(-100, 5):
        task = asyncio.create_task(next_warning())
        await asyncio.sleep(0)
        assert not entered.is_set()
        async with warning_lock(-100, 6):
            assert not entered.is_set()

    await task
    assert entered.is_set()
