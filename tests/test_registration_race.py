import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pyrogram.enums import ChatType

from src.plugins import admin_sync
from src.plugins.channels import ChannelsPlugin


@pytest.fixture(autouse=True)
def reset_registration_state():
    admin_sync._REGISTERED_CHATS.clear()
    admin_sync._REGISTRATION_LOCKS.clear()
    yield
    admin_sync._REGISTERED_CHATS.clear()
    admin_sync._REGISTRATION_LOCKS.clear()


async def test_concurrent_registration_writes_settings_once(mocker):
    """Two overlapping registrations for one chat must not duplicate the DB write."""
    stored = SimpleNamespace(chatType="group", title="Old title", linkedChatId=None, isActive=True)

    async def slow_get_chat_settings(ctx, chat_id):
        await asyncio.sleep(0.01)  # hold the await so both callers overlap
        return stored

    mocker.patch("src.db.repositories.chats.get_chat_settings", side_effect=slow_get_chat_settings)
    update_mock = mocker.patch("src.db.repositories.chats.update_settings", new_callable=AsyncMock)

    chat = SimpleNamespace(
        id=-1001, type=ChatType.SUPERGROUP, title="New title", linked_chat_id=None
    )
    await asyncio.gather(
        admin_sync.ensure_chat_identity(object(), chat),
        admin_sync.ensure_chat_identity(object(), chat),
    )

    assert update_mock.await_count == 1
    assert chat.id in admin_sync._REGISTERED_CHATS
    assert admin_sync._REGISTRATION_LOCKS == {}


async def test_failed_registration_can_be_retried(mocker):
    """A chat whose registration raised must stay unregistered for the next attempt."""
    mocker.patch(
        "src.db.repositories.chats.get_chat_settings",
        new_callable=AsyncMock,
        side_effect=RuntimeError("db down"),
    )
    chat = SimpleNamespace(id=-1002, type=ChatType.SUPERGROUP, title="Title", linked_chat_id=None)

    with pytest.raises(RuntimeError, match="db down"):
        await admin_sync.ensure_chat_identity(object(), chat)

    assert chat.id not in admin_sync._REGISTERED_CHATS


async def test_teardown_keeps_jobs_registered_during_drain():
    """teardown must not drop an album job that appears while cancelled jobs drain."""
    plugin = ChannelsPlugin.__new__(ChannelsPlugin)
    plugin._worker_task = None
    plugin._album_jobs = {}

    async def late_register():
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            plugin._album_jobs["late"] = asyncio.create_task(asyncio.sleep(0))
            raise

    plugin._album_jobs["early"] = asyncio.create_task(late_register())
    await asyncio.sleep(0)  # let the job start so the cancel lands in its handler
    await plugin.teardown()

    assert "early" not in plugin._album_jobs
    assert "late" in plugin._album_jobs
    await plugin._album_jobs["late"]
