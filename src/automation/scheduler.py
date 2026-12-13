#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║     TASK SCHEDULER — Heartbeat + Cron-Style Automation       ║
║     Schedule recurring tasks, proactive checks, workflows    ║
╚══════════════════════════════════════════════════════════════╝

OpenClaw-style dual scheduling:
  - Heartbeat: Ambient awareness pulse (check for things to do)
  - Cron Jobs: Precise scheduled tasks (run at specific times)
  - Workflows: Multi-step chained actions
"""

import os
import json
import time
import logging
import threading
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Callable, Any
from pathlib import Path

logger = logging.getLogger("aven")


# ══════════════════════════════════════════════════════════════
#                   TASK DATA TYPES
# ══════════════════════════════════════════════════════════════

@dataclass
class ScheduledTask:
    """A single scheduled/recurring task."""
    id: str
    name: str
    description: str
    action_type: str          # shell, message, web, computer_use, reminder, workflow
    action_data: Dict = field(default_factory=dict)

    # Schedule
    interval_minutes: int = 0       # 0 = one-shot
    cron_expression: str = ""       # "0 9 * * *" = 9am daily
    next_run: float = 0.0           # Unix timestamp
    last_run: float = 0.0

    # State
    enabled: bool = True
    run_count: int = 0
    max_runs: int = 0               # 0 = unlimited
    created_at: float = field(default_factory=time.time)

    # Error handling
    retry_count: int = 0
    max_retries: int = 3
    last_error: str = ""

    @property
    def is_due(self) -> bool:
        return self.enabled and time.time() >= self.next_run

    @property
    def is_expired(self) -> bool:
        return self.max_runs > 0 and self.run_count >= self.max_runs

    def schedule_next(self):
        """Calculate next run time."""
        if self.interval_minutes > 0:
            self.next_run = time.time() + (self.interval_minutes * 60)
        elif self.cron_expression:
            self.next_run = self._next_cron_time()
        else:
            # One-shot: disable after running
            self.enabled = False

    def _next_cron_time(self) -> float:
        """Simple cron parser for common patterns."""
        parts = self.cron_expression.strip().split()
        if len(parts) != 5:
            return time.time() + 3600  # fallback: 1 hour

        minute, hour, day, month, dow = parts
        now = datetime.now()

        # Handle simple cases
        try:
            target_hour = int(hour) if hour != "*" else now.hour
            target_minute = int(minute) if minute != "*" else 0

            next_time = now.replace(hour=target_hour, minute=target_minute, second=0, microsecond=0)

            if next_time <= now:
                if hour != "*":
                    next_time += timedelta(days=1)
                elif minute != "*":
                    next_time += timedelta(hours=1)
                else:
                    next_time += timedelta(minutes=1)

            return next_time.timestamp()
        except (ValueError, TypeError):
            return time.time() + 3600

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict) -> 'ScheduledTask':
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class WorkflowStep:
    """A single step in a multi-step workflow."""
    action_type: str          # shell, message, web, computer_use, wait, speak
    action_data: Dict = field(default_factory=dict)
    description: str = ""
    condition: str = ""       # Optional: only run if previous step succeeded
    delay_seconds: float = 0  # Wait before executing


@dataclass
class Workflow:
    """A multi-step chained workflow."""
    id: str
    name: str
    steps: List[WorkflowStep] = field(default_factory=list)
    description: str = ""
    created_at: float = field(default_factory=time.time)


# ══════════════════════════════════════════════════════════════
#                   TASK STORE (Persistent)
# ══════════════════════════════════════════════════════════════

class TaskStore:
    """Persistent JSON storage for scheduled tasks and workflows."""

    def __init__(self, filepath: str = "tasks.json"):
        self.filepath = filepath
        self.tasks: Dict[str, ScheduledTask] = {}
        self.workflows: Dict[str, Workflow] = {}
        self._lock = threading.Lock()
        self._load()

    def _load(self):
        try:
            if os.path.exists(self.filepath):
                with open(self.filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for td in data.get("tasks", []):
                    task = ScheduledTask.from_dict(td)
                    self.tasks[task.id] = task
                logger.info(f"📋 Loaded {len(self.tasks)} scheduled tasks")
            else:
                self._save()
        except Exception as e:
            logger.error(f"Task store load error: {e}")

    def _save(self):
        try:
            with self._lock:
                data = {
                    "tasks": [t.to_dict() for t in self.tasks.values()],
                    "updated": datetime.now().isoformat(),
                }
                with open(self.filepath, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Task store save error: {e}")

    def add_task(self, task: ScheduledTask):
        self.tasks[task.id] = task
        self._save()
        logger.info(f"📋 Task added: {task.name}")

    def remove_task(self, task_id: str) -> bool:
        if task_id in self.tasks:
            del self.tasks[task_id]
            self._save()
            return True
        return False

    def get_due_tasks(self) -> List[ScheduledTask]:
        return [t for t in self.tasks.values() if t.is_due and not t.is_expired]

    def get_all_tasks(self) -> List[ScheduledTask]:
        return list(self.tasks.values())

    def update_task(self, task: ScheduledTask):
        self.tasks[task.id] = task
        self._save()


# ══════════════════════════════════════════════════════════════
#                   HEARTBEAT SCHEDULER
# ══════════════════════════════════════════════════════════════

class HeartbeatScheduler:
    """
    OpenClaw-style heartbeat + task execution engine.

    - Heartbeat: Runs every N seconds, checks for due tasks
    - Task Execution: Dispatches tasks to action handlers
    - Workflow Engine: Executes multi-step workflows
    """

    HEARTBEAT_INTERVAL = 30   # seconds between heartbeat checks
    TASK_CHECK_INTERVAL = 1   # seconds between task due-checks (a reminder fires on time, not up to 10 s late)

    def __init__(self, task_store: TaskStore, action_handlers: Dict[str, Callable] = None):
        self.store = task_store
        self.handlers = action_handlers or {}
        self._running = False
        self._heartbeat_thread = None
        self._task_thread = None
        self._on_task_due: Optional[Callable] = None       # Callback when a task fires
        self._on_heartbeat: Optional[Callable] = None       # Callback for heartbeat pulse
        self._task_counter = 0

    def register_handler(self, action_type: str, handler: Callable):
        """Register a handler for a specific action type."""
        self.handlers[action_type] = handler
        logger.info(f"⚙️  Handler registered: {action_type}")

    def set_callbacks(self, on_task_due: Callable = None, on_heartbeat: Callable = None):
        """Set callbacks for task events."""
        self._on_task_due = on_task_due
        self._on_heartbeat = on_heartbeat

    # ── Start/Stop ────────────────────────────────────────────

    def start(self):
        """Start the scheduler."""
        self._running = True

        self._task_thread = threading.Thread(
            target=self._task_loop, daemon=True, name="task_scheduler"
        )
        self._task_thread.start()

        self._heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop, daemon=True, name="heartbeat"
        )
        self._heartbeat_thread.start()

        logger.info("⏰ Heartbeat Scheduler started")

    def stop(self):
        """Stop the scheduler."""
        self._running = False

    # ── Task Loop ─────────────────────────────────────────────

    def _task_loop(self):
        """Check for due tasks periodically."""
        while self._running:
            try:
                due_tasks = self.store.get_due_tasks()
                for task in due_tasks:
                    self._execute_task(task)
            except Exception as e:
                logger.error(f"Task loop error: {e}")
            time.sleep(self.TASK_CHECK_INTERVAL)

    def _execute_task(self, task: ScheduledTask):
        """Execute a single scheduled task."""
        logger.info(f"⏰ Executing task: {task.name} ({task.action_type})")

        try:
            handler = self.handlers.get(task.action_type)
            if handler:
                # Run the handler
                result = handler(task.action_data)
                task.last_run = time.time()
                task.run_count += 1
                task.retry_count = 0
                task.last_error = ""

                # Notify
                if self._on_task_due:
                    self._on_task_due(task, result)
            else:
                logger.warning(f"No handler for action type: {task.action_type}")
                task.last_error = f"No handler for {task.action_type}"

            # Schedule next run; a finished one-shot is removed so tasks.json doesn't grow forever
            task.schedule_next()
            if task.is_expired or (not task.enabled and not task.interval_minutes and not task.cron_expression):
                self.store.remove_task(task.id)
            else:
                self.store.update_task(task)

        except Exception as e:
            logger.error(f"Task execution error: {e}")
            task.retry_count += 1
            task.last_error = str(e)

            if task.retry_count >= task.max_retries:
                task.enabled = False
                logger.warning(f"Task disabled after {task.max_retries} retries: {task.name}")

            task.schedule_next()
            self.store.update_task(task)

    # ── Heartbeat Loop ────────────────────────────────────────

    def _heartbeat_loop(self):
        """Ambient awareness pulse — periodic check-in."""
        while self._running:
            try:
                if self._on_heartbeat:
                    self._on_heartbeat()
            except Exception as e:
                logger.error(f"Heartbeat error: {e}")
            time.sleep(self.HEARTBEAT_INTERVAL)

    # ── Task Creation Helpers ─────────────────────────────────

    def create_reminder(self, message: str, minutes: int = 0, at_time: str = "") -> ScheduledTask:
        """Create a one-shot reminder."""
        self._task_counter += 1
        task_id = f"reminder_{self._task_counter}_{int(time.time())}"

        if at_time:
            # Parse time like "9:00", "14:30"
            try:
                parts = at_time.split(":")
                target = datetime.now().replace(
                    hour=int(parts[0]), minute=int(parts[1]) if len(parts) > 1 else 0,
                    second=0, microsecond=0
                )
                if target <= datetime.now():
                    target += timedelta(days=1)
                next_run = target.timestamp()
            except Exception:
                next_run = time.time() + (minutes or 5) * 60
        else:
            next_run = time.time() + (minutes or 5) * 60

        task = ScheduledTask(
            id=task_id,
            name=f"Reminder: {message[:50]}",
            description=message,
            action_type="reminder",
            action_data={"message": message},
            next_run=next_run,
            max_runs=1,
        )

        self.store.add_task(task)
        return task

    def create_recurring(self, name: str, action_type: str, action_data: Dict,
                         interval_minutes: int = 0, cron: str = "") -> ScheduledTask:
        """Create a recurring task."""
        self._task_counter += 1
        task_id = f"recurring_{self._task_counter}_{int(time.time())}"

        task = ScheduledTask(
            id=task_id,
            name=name,
            description=name,
            action_type=action_type,
            action_data=action_data,
            interval_minutes=interval_minutes,
            cron_expression=cron,
        )
        # A daily (cron) task first runs at its time of day, not a minute from now
        task.next_run = time.time() + interval_minutes * 60 if interval_minutes else task._next_cron_time()

        self.store.add_task(task)
        return task

    def create_task(self, name: str, action_type: str, action_data: Dict, next_run: float = 0.0,
                    interval_minutes: int = 0, cron: str = "", max_runs: int = 0) -> ScheduledTask:
        """Create any task: one-shot (max_runs=1), every N minutes, or daily via a "M H * * *" cron."""
        self._task_counter += 1
        task = ScheduledTask(
            id=f"task_{self._task_counter}_{int(time.time())}",
            name=name,
            description=name,
            action_type=action_type,
            action_data=action_data,
            interval_minutes=interval_minutes,
            cron_expression=cron,
            max_runs=max_runs,
        )
        if next_run:
            task.next_run = next_run
        elif interval_minutes:
            task.next_run = time.time() + interval_minutes * 60
        elif cron:
            task.next_run = task._next_cron_time()
        else:
            task.next_run = time.time() + 60
        self.store.add_task(task)
        return task

    def create_workflow_task(self, name: str, steps: List[Dict],
                            interval_minutes: int = 0, cron: str = "") -> ScheduledTask:
        """Create a multi-step workflow task."""
        self._task_counter += 1
        task_id = f"workflow_{self._task_counter}_{int(time.time())}"

        task = ScheduledTask(
            id=task_id,
            name=name,
            description=f"Workflow: {name}",
            action_type="workflow",
            action_data={"steps": steps},
            interval_minutes=interval_minutes,
            cron_expression=cron,
            next_run=time.time() + (interval_minutes * 60 if interval_minutes else 60),
        )

        self.store.add_task(task)
        return task

    # ── Task Management ───────────────────────────────────────

    def list_tasks(self) -> List[Dict]:
        """List all tasks with human-readable info."""
        tasks = self.store.get_all_tasks()
        result = []
        for t in tasks:
            next_str = datetime.fromtimestamp(t.next_run).strftime("%H:%M %b %d") if t.next_run else "N/A"
            result.append({
                "id": t.id,
                "name": t.name,
                "type": t.action_type,
                "enabled": t.enabled,
                "next_run": next_str,
                "run_count": t.run_count,
                "interval": f"{t.interval_minutes}m" if t.interval_minutes else (t.cron_expression or "one-shot"),
            })
        return result

    def cancel_task(self, task_id_or_name: str) -> bool:
        """Cancel a task by ID or name."""
        # Try by ID first
        if self.store.remove_task(task_id_or_name):
            return True

        # Try by name match
        for task in self.store.get_all_tasks():
            if task_id_or_name.lower() in task.name.lower():
                return self.store.remove_task(task.id)

        return False

    def pause_task(self, task_id: str) -> bool:
        """Pause a task."""
        if task_id in self.store.tasks:
            self.store.tasks[task_id].enabled = False
            self.store._save()
            return True
        return False

    def resume_task(self, task_id: str) -> bool:
        """Resume a paused task."""
        if task_id in self.store.tasks:
            task = self.store.tasks[task_id]
            task.enabled = True
            if task.next_run < time.time():
                task.schedule_next()
            self.store._save()
            return True
        return False

