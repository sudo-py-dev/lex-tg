import asyncio
import contextlib
import re
from datetime import UTC, datetime, timedelta
from weakref import WeakValueDictionary
from zoneinfo import ZoneInfo

from apscheduler.jobstores.base import JobLookupError
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from loguru import logger

from src.core.context import AppContext

from .repository import SchedulerRepository
from .service import (
    _execute_lift_action,
    apply_night_lock,
    apply_shabbat_lock,
    execute_reminder,
    lift_night_lock,
    lift_shabbat_lock,
    run_group_cleaner,
    sync_shabbat_times_task,
)


class SchedulerManager:
    _sync_locks: WeakValueDictionary[int, asyncio.Lock] = WeakValueDictionary()
    TIME_PATTERN = re.compile(r"^([01]?[0-9]|2[0-3]):([0-5][0-9])$")

    @classmethod
    async def sync_all(cls, ctx: AppContext) -> None:
        """Initial sync for all scheduled items on bot startup."""
        try:
            logger.info("Scheduler: Syncing all jobs...")
            now = datetime.now(UTC).replace(tzinfo=None)

            tz_map = await SchedulerRepository.get_all_group_settings(ctx)

            actions = await SchedulerRepository.get_active_timed_actions(ctx, now)
            for action in actions:
                delay = (action.expiresAt - now).total_seconds()
                cls.schedule_timed_action(ctx, action.chatId, action.userId, action.action, delay)

            reminders = await SchedulerRepository.get_active_reminders(ctx)
            for rem in reminders:
                tz = tz_map.get(rem.chatId, "UTC")
                cls.schedule_reminder(ctx, rem.chatId, rem.id, rem.sendTime, tz)

            locks = await SchedulerRepository.get_active_night_locks(ctx)
            for lock in locks:
                tz = tz_map.get(lock.chatId, "UTC")
                cls.schedule_night_lock(ctx, lock.chatId, lock.startTime, lock.endTime, tz)

            cleaners = await SchedulerRepository.get_active_group_cleaners(ctx)
            for cleaner in cleaners:
                tz = tz_map.get(cleaner.chatId, "UTC")
                cls.schedule_cleaner(ctx, cleaner.chatId, tz, cleaner.cleanerRunTime)

            shabbat_locks = await SchedulerRepository.get_active_shabbat_locks(ctx)
            if shabbat_locks:
                # This task refreshes all chats, so schedule it once at startup.
                from .service import sync_shabbat_times_task as sync_shabbat

                ctx.scheduler.add_job(
                    sync_shabbat,
                    trigger="date",
                    run_date=datetime.now(UTC),
                    id="global_shabbat_initial_sync",
                    replace_existing=True,
                )

            ctx.scheduler.add_job(
                sync_shabbat_times_task,
                trigger="cron",
                hour=2,
                minute=0,
                id="global_shabbat_sync",
                replace_existing=True,
            )

            from .service import invalidate_all_admins_task

            ctx.scheduler.add_job(
                invalidate_all_admins_task,
                trigger="interval",
                hours=3,
                id="global_admin_refresh",
                replace_existing=True,
            )

            logger.info("Scheduler: Successfully synced all jobs.")
        except Exception as e:
            logger.error("Scheduler: Fatal error during sync_all: {}", e)

    @classmethod
    async def sync_group(cls, ctx: AppContext, chat_id: int) -> bool:
        """Reconcile a group's recurring jobs without clearing jobs before validation."""
        async with cls._sync_locks.setdefault(chat_id, asyncio.Lock()):
            return await cls._sync_group(ctx, chat_id)

    @classmethod
    async def _sync_group(cls, ctx: AppContext, chat_id: int) -> bool:
        tz, reminders, night_lock, shabbat_lock, cleaner = await SchedulerRepository.get_group_data(
            ctx, chat_id
        )
        if tz is None:
            return True

        scheduler = ctx.scheduler
        try:
            timezone = ZoneInfo(tz)
            desired = {}

            def add_cron(job_id, task, time_str, args):
                hour, minute = cls._parse_time(time_str)
                if hour is None:
                    raise ValueError(f"Invalid time for job {job_id}")
                desired[job_id] = (
                    task,
                    CronTrigger(hour=hour, minute=minute, timezone=timezone),
                    args,
                )

            for reminder in reminders or ():
                add_cron(
                    f"reminder:{reminder.id}",
                    execute_reminder,
                    reminder.sendTime,
                    [chat_id, reminder.id],
                )
            if night_lock:
                add_cron(
                    f"chatnightlock_on:{chat_id}", apply_night_lock, night_lock.startTime, [chat_id]
                )
                add_cron(
                    f"chatnightlock_off:{chat_id}", lift_night_lock, night_lock.endTime, [chat_id]
                )
            if cleaner:
                add_cron(
                    f"cleaner:{chat_id}",
                    run_group_cleaner,
                    cleaner.cleanerRunTime or "04:00",
                    [chat_id],
                )
            if shabbat_lock:
                desired[f"shabbat_sync:{chat_id}"] = (
                    sync_shabbat_times_task,
                    DateTrigger(run_date=datetime.now(UTC)),
                    [],
                )

            stale = []
            for job in scheduler.get_jobs():
                kind, _, target = job.id.partition(":")
                belongs = (
                    kind == "reminder"
                    and bool(job.args)
                    and job.args[0] == chat_id
                    or kind in {"cleaner", "chatnightlock_on", "chatnightlock_off", "shabbat_sync"}
                    and target == str(chat_id)
                    or kind in {"shabbat_lock", "shabbat_unlock"}
                    and not shabbat_lock
                    and target.partition(":")[0] == str(chat_id)
                )
                if belongs and job.id not in desired:
                    stale.append(job.id)

            for job_id, (task, trigger, args) in desired.items():
                scheduler.add_job(task, trigger, args=args, id=job_id, replace_existing=True)
            for job_id in stale:
                with contextlib.suppress(JobLookupError):
                    scheduler.remove_job(job_id)
        except Exception:
            logger.exception("Could not reconcile scheduled jobs for chat {}", chat_id)
            return False
        return True

    @classmethod
    def schedule_timed_action(
        cls, ctx: AppContext, chat_id: int, user_id: int, action: str, delay_seconds: float
    ) -> None:
        if delay_seconds <= 0:
            return
        run_at = datetime.now(UTC) + timedelta(seconds=delay_seconds)
        job_id = f"lift_{action}:{chat_id}:{user_id}"
        try:
            ctx.scheduler.add_job(
                _execute_lift_action,
                trigger="date",
                run_date=run_at,
                args=[chat_id, user_id, action],
                id=job_id,
                replace_existing=True,
            )
        except Exception as e:
            logger.error("Scheduler: Failed to schedule timed action {}: {}", job_id, e)

    @classmethod
    def schedule_reminder(
        cls, ctx: AppContext, chat_id: int, reminder_id: int, time_str: str, tz: str
    ) -> None:
        hour, minute = cls._parse_time(time_str)
        if hour is None:
            return

        job_id = f"reminder:{reminder_id}"
        try:
            ctx.scheduler.add_job(
                execute_reminder,
                trigger="cron",
                hour=hour,
                minute=minute,
                args=[chat_id, reminder_id],
                id=job_id,
                replace_existing=True,
                timezone=tz,
            )
        except Exception as e:
            logger.error("Scheduler: Failed to schedule reminder {}: {}", job_id, e)

    @classmethod
    def schedule_night_lock(
        cls, ctx: AppContext, chat_id: int, start_time: str, end_time: str, tz: str
    ) -> None:
        s_hour, s_min = cls._parse_time(start_time)
        e_hour, e_min = cls._parse_time(end_time)

        if s_hour is None or e_hour is None:
            return

        try:
            ctx.scheduler.add_job(
                apply_night_lock,
                trigger="cron",
                hour=s_hour,
                minute=s_min,
                args=[chat_id],
                id=f"chatnightlock_on:{chat_id}",
                replace_existing=True,
                timezone=tz,
            )
            ctx.scheduler.add_job(
                lift_night_lock,
                trigger="cron",
                hour=e_hour,
                minute=e_min,
                args=[chat_id],
                id=f"chatnightlock_off:{chat_id}",
                replace_existing=True,
                timezone=tz,
            )
        except Exception as e:
            logger.error("Scheduler: Failed to schedule night lock for {}: {}", chat_id, e)

    @classmethod
    def schedule_shabbat_events(
        cls, ctx: AppContext, chat_id: int, start_date: datetime, end_date: datetime
    ) -> None:
        """Schedules one-off lock and unlock tasks for a specific Shabbat/Holiday instance."""
        try:
            ctx.scheduler.add_job(
                apply_shabbat_lock,
                trigger="date",
                run_date=start_date,
                args=[chat_id],
                id=f"shabbat_lock:{chat_id}:{start_date.timestamp()}",
                replace_existing=True,
            )
            ctx.scheduler.add_job(
                lift_shabbat_lock,
                trigger="date",
                run_date=end_date,
                args=[chat_id],
                id=f"shabbat_unlock:{chat_id}:{end_date.timestamp()}",
                replace_existing=True,
            )
            logger.debug(
                f"Scheduler: Scheduled Shabbat events for {chat_id}: {start_date} - {end_date}"
            )
        except Exception as e:
            logger.error("Scheduler: Failed to schedule Shabbat events for {}: {}", chat_id, e)

    @classmethod
    def schedule_cleaner(
        cls, ctx: AppContext, chat_id: int, tz: str, run_time: str | None = None
    ) -> None:
        hour, minute = cls._parse_time(run_time) if run_time else (4, 0)
        if hour is None:
            hour, minute = 4, 0
        try:
            ctx.scheduler.add_job(
                run_group_cleaner,
                trigger="cron",
                hour=hour,
                minute=minute,
                args=[chat_id],
                id=f"cleaner:{chat_id}",
                replace_existing=True,
                timezone=tz,
            )
        except Exception as e:
            logger.error("Scheduler: Failed to schedule cleaner for {}: {}", chat_id, e)

    @classmethod
    def clear_group_jobs(cls, ctx: AppContext, chat_id: int) -> None:
        """Remove all jobs associated with a specific chat_id."""
        target_ids = []
        for job in ctx.scheduler.get_jobs():
            if str(chat_id) in job.id.split(":")[1:]:
                target_ids.append(job.id)

        for jid in target_ids:
            with contextlib.suppress(Exception):
                ctx.scheduler.remove_job(jid)

    @staticmethod
    def _parse_time(time_str: str) -> tuple[int | None, int | None]:
        """Safely parse HH:MM strings."""
        if not time_str:
            return None, None
        match = SchedulerManager.TIME_PATTERN.match(time_str)
        if not match:
            logger.warning("Scheduler: Invalid time format '{}'. Expected HH:MM.", time_str)
            return None, None
        return int(match.group(1)), int(match.group(2))
