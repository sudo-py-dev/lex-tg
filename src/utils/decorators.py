"""Reusable handler decorators for all plugins."""

from __future__ import annotations

import asyncio
import functools
import time
from collections.abc import Awaitable, Callable
from typing import Any

from loguru import logger
from pyrogram import Client, ContinuePropagation, StopPropagation
from pyrogram.enums import ChatType
from pyrogram.errors import (
    FloodWait,
    Forbidden,
    PeerIdInvalid,
    RPCError,
    UserIdInvalid,
    UsernameInvalid,
    UsernameNotOccupied,
)
from pyrogram.types import CallbackQuery, Message

from src.utils.i18n import at
from src.utils.permissions import Permission, check_user_permission, is_admin


def get_sender_id(message: Message) -> int | None:
    """Resolve the effective user/chat ID of the message sender."""
    if message.from_user:
        return message.from_user.id
    if message.sender_chat:
        return message.sender_chat.id
    return None


Handler = Callable[..., Awaitable[None]]


def admin_only(func: Handler) -> Handler:
    """Silently ignore the command if the sender is not a group admin."""

    @functools.wraps(func)
    async def wrapper(client: Client, message: Message, *args: Any, **kwargs: Any) -> None:
        sender_id = get_sender_id(message)
        if sender_id is None:
            return

        if message.chat.type == ChatType.PRIVATE:
            await func(client, message, *args, **kwargs)
            return

        if not await is_admin(client, message.chat.id, sender_id):
            return

        await func(client, message, *args, **kwargs)

    return wrapper


def admin_permission_required(permission: Permission) -> Callable[[Handler], Handler]:
    """Silently ignore if sender is NOT admin, OR reply with error if admin lacks permission."""

    def decorator(func: Handler) -> Handler:
        @functools.wraps(func)
        async def wrapper(client: Client, message: Message, *args: Any, **kwargs: Any) -> None:
            sender_id = get_sender_id(message)
            if sender_id is None:
                return

            if message.chat.type == ChatType.PRIVATE:
                await func(client, message, *args, **kwargs)
                return

            # 1. First check if user is admin at all (uses local cache)
            if not await is_admin(client, message.chat.id, sender_id):
                return

            # 2. Then check for specific privilege (API call)
            if not await check_user_permission(client, message.chat.id, sender_id, permission):
                await message.reply(await at(message.chat.id, "error.admin_no_permission"))
                return

            await func(client, message, *args, **kwargs)

        return wrapper

    return decorator


def safe_handler(func: Handler) -> Handler:
    """Catch unhandled handler exceptions to keep the bot running."""

    @functools.wraps(func)
    async def wrapper(*args: Any, **kwargs: Any) -> None:
        try:
            await func(*args, **kwargs)
        except (StopPropagation, ContinuePropagation):
            raise
        except Forbidden as e:
            # Handle cases where the bot was kicked, blocked, or lacks permissions
            chat_id = None
            # Attempt to extract chat_id from common argument patterns
            for arg in args:
                if hasattr(arg, "chat") and hasattr(arg.chat, "id"):
                    chat_id = arg.chat.id
                    break
                if (
                    hasattr(arg, "message")
                    and hasattr(arg.message, "chat")
                    and hasattr(arg.message.chat, "id")
                ):
                    chat_id = arg.message.chat.id
                    break

            handler_name = func.__name__
            if chat_id:
                from src.core.context import get_context
                from src.db.repositories.chats import set_chat_active_status

                logger.warning(f"Forbidden in {handler_name} for chat {chat_id}: {e}")
                # We use create_task to avoid blocking the handler worker
                asyncio.create_task(set_chat_active_status(get_context(), chat_id, False))
            else:
                logger.warning(f"Forbidden in {handler_name}: {e}")

        except Exception as e:
            logger.exception(f"Unhandled error in {func.__name__}: {e}")

    return wrapper


def resolve_target(func: Handler) -> Handler:
    """
    Inject ``target_user`` from reply or first argument (@username / user_id).
    The wrapped function receives ``target_user`` as a keyword argument.
    """

    @functools.wraps(func)
    async def wrapper(client: Client, message: Message, **kwargs: Any) -> None:
        target_user = None

        if message.reply_to_message and message.reply_to_message.from_user:
            target_user = message.reply_to_message.from_user
        elif len(message.command) > 1:
            from pyrogram.enums import MessageEntityType

            if message.entities:
                for ent in message.entities:
                    if ent.type == MessageEntityType.TEXT_MENTION and ent.user:
                        target_user = ent.user
                        break

            if not target_user:
                try:
                    cmd_arg = message.command[1]
                    if cmd_arg.isdigit() or (cmd_arg.startswith("-") and cmd_arg[1:].isdigit()):
                        cmd_arg = int(cmd_arg)
                    target_user = await client.get_users(cmd_arg)
                except (UsernameInvalid, UsernameNotOccupied, PeerIdInvalid, UserIdInvalid):
                    await message.reply(await at(message.chat.id, "error.resolve_user_failed"))
                    return
                except FloodWait as e:
                    await asyncio.sleep(e.value + 1)
                    return await wrapper(client, message, **kwargs)
                except RPCError as e:
                    logger.error(f"RPC Error in resolve_target: {e}")
                    await message.reply(await at(message.chat.id, "error.resolve_user_failed"))
                    return
                except Exception as e:
                    logger.exception(f"Unexpected error in resolve_target: {e}")
                    await message.reply(await at(message.chat.id, "error.resolve_user_failed"))
                    return

        if target_user is None:
            await message.reply(await at(message.chat.id, "error.provide_user"))
            return

        await func(client, message, target_user=target_user, **kwargs)

    return wrapper


def rate_limit(seconds: float = 2.0) -> Callable[[Handler], Handler]:
    """Per-chat rate limiter. Silently drops calls within the cooldown window."""
    _last_call: dict[int, float] = {}

    def decorator(func: Handler) -> Handler:
        @functools.wraps(func)
        async def wrapper(client: Client, message: Message, **kwargs: Any) -> None:
            chat_id = message.chat.id
            now = time.monotonic()
            if now - _last_call.get(chat_id, 0) < seconds:
                return
            _last_call[chat_id] = now
            await func(client, message, **kwargs)

        return wrapper

    return decorator


def user_rate_limit(seconds: float = 60.0) -> Callable[[Handler], Handler]:
    """Per-user rate limiter. Replies with a cooldown message if the user is on cooldown."""
    _last_call: dict[int, float] = {}

    def decorator(func: Handler) -> Handler:
        @functools.wraps(func)
        async def wrapper(client: Client, message: Message, **kwargs: Any) -> None:
            sender_id = get_sender_id(message)
            if sender_id is None:
                return

            now = time.monotonic()
            last_call = _last_call.get(sender_id, 0.0)
            elapsed = now - last_call

            if elapsed < seconds:
                remaining = int(seconds - elapsed)
                await message.reply(
                    await at(message.chat.id, "tts.error_rate_limit", seconds=remaining)
                )
                return

            _last_call[sender_id] = now
            await func(client, message, **kwargs)

        return wrapper

    return decorator


def callback_admin_only(func: Callable[..., Awaitable[None]]) -> Callable[..., Awaitable[None]]:
    """Show an alert when a non-admin invokes a protected callback."""

    @functools.wraps(func)
    async def wrapper(client: Client, callback: CallbackQuery, **kwargs: Any) -> None:
        if not callback.message or not callback.from_user:
            return
        if not await is_admin(client, callback.message.chat.id, callback.from_user.id):
            await callback.answer(
                await at(callback.message.chat.id, "error.no_membership_admin"), show_alert=True
            )
            return
        await func(client, callback, **kwargs)

    return wrapper


def sudo_only(func: Handler) -> Handler:
    """Ignore command if sender is not bot owner or a sudo user."""
    from src.config import config
    from src.core.context import get_context
    from src.db.repositories.gban import is_sudo

    @functools.wraps(func)
    async def wrapper(client: Client, message: Message, *args: Any, **kwargs: Any) -> None:
        sender_id = get_sender_id(message)
        if sender_id is None:
            return

        if sender_id == config.OWNER_ID:
            await func(client, message, *args, **kwargs)
            return

        if await is_sudo(get_context(), sender_id):
            await func(client, message, *args, **kwargs)
            return

    return wrapper
