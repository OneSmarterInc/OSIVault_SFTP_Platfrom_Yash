"""
Multi-Threaded Transfer Queue Engine.
Manages concurrent background upload/download tasks with:
  - Per-task session affinity (multi-tab switching never routes to wrong server)
  - Per-worker SFTP channel pooling for fast bulk & recursive folder transfers
  - Pause, Resume, Pause All, Resume All, Cancel, Retry, ETA, Speed (MB/s), SHA-256 & Move
"""

import os
import queue
import time
import uuid
import threading
from enum import Enum
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional
from .sftp_engine import SFTPClientSession


class TransferStatus(Enum):
    QUEUED = "Queued"
    RUNNING = "Transferring"
    PAUSED = "Paused"
    COMPLETED = "Completed"
    FAILED = "Failed"
    CANCELLED = "Cancelled"


@dataclass
class TransferTask:
    id: str
    direction: str  # "UPLOAD" | "DOWNLOAD"
    filename: str
    local_path: str
    remote_path: str
    total_bytes: int = 0
    transferred_bytes: int = 0
    speed_bps: float = 0.0
    status: TransferStatus = TransferStatus.QUEUED
    sha256: str = ""
    error: str = ""
    move_source: bool = False
    session: Optional[SFTPClientSession] = field(default=None, repr=False)
    started_at: float = 0.0
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)
    pause_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def __post_init__(self):
        # Set means unpaused/running; cleared means paused
        self.pause_event.set()

    @property
    def percent(self) -> float:
        if self.total_bytes <= 0:
            return 100.0 if self.status == TransferStatus.COMPLETED else 0.0
        return min(100.0, (self.transferred_bytes / self.total_bytes) * 100.0)

    @property
    def eta_str(self) -> str:
        if self.status != TransferStatus.RUNNING or self.speed_bps <= 0 or self.total_bytes <= self.transferred_bytes:
            return "-"
        rem = int((self.total_bytes - self.transferred_bytes) / self.speed_bps)
        m, s = divmod(rem, 60)
        h, m = divmod(m, 60)
        return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


class TransferQueue:
    """Thread-pool worker queue executing concurrent SFTP file transfers."""

    def __init__(
        self,
        session_getter: Callable[[], Optional[SFTPClientSession]],
        max_workers: int = 2,
        on_update: Optional[Callable[[TransferTask], None]] = None,
        settings_getter: Optional[Callable[[], Any]] = None,
        overwrite_prompt: Optional[Callable[[str, str, int, int], str]] = None,
    ):
        self._session_getter = session_getter
        self._max_workers = max(1, min(4, int(max_workers)))
        self._on_update = on_update
        self._settings_getter = settings_getter
        self._overwrite_prompt = overwrite_prompt
        self._tasks: Dict[str, TransferTask] = {}
        self._order: List[str] = []
        self._q: "queue.Queue[Optional[str]]" = queue.Queue()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._workers: List[threading.Thread] = []
        self._start_workers()

    def _start_workers(self):
        for idx in range(self._max_workers):
            t = threading.Thread(target=self._worker_loop, name=f"OneSmarterTransfer-{idx}", daemon=True)
            t.start()
            self._workers.append(t)

    def _emit(self, task: TransferTask):
        if self._on_update:
            try:
                self._on_update(task)
            except Exception:
                pass

    def _enqueue(
        self,
        direction: str,
        filename: str,
        local_path: str,
        remote_path: str,
        total_bytes: int,
        move_source: bool = False,
        session: Optional[SFTPClientSession] = None,
    ) -> TransferTask:
        task = TransferTask(
            id=uuid.uuid4().hex[:10],
            direction=direction,
            filename=filename,
            local_path=local_path,
            remote_path=remote_path,
            total_bytes=total_bytes,
            move_source=move_source,
            session=session or self._session_getter(),
        )
        with self._lock:
            self._tasks[task.id] = task
            self._order.append(task.id)
        self._q.put(task.id)
        self._emit(task)
        return task

    def enqueue_upload(
        self,
        local_path: str,
        remote_dir: str,
        filename: str,
        total_bytes: int,
        move_source: bool = False,
        session: Optional[SFTPClientSession] = None,
    ) -> TransferTask:
        return self._enqueue("UPLOAD", filename, local_path, remote_dir, total_bytes, move_source=move_source, session=session)

    def enqueue_download(
        self,
        remote_path: str,
        local_dir: str,
        filename: str,
        total_bytes: int,
        move_source: bool = False,
        session: Optional[SFTPClientSession] = None,
    ) -> TransferTask:
        return self._enqueue("DOWNLOAD", filename, local_dir, remote_path, total_bytes, move_source=move_source, session=session)

    def pause(self, task_id: str):
        with self._lock:
            t = self._tasks.get(task_id)
            if t and t.status == TransferStatus.RUNNING:
                t.pause_event.clear()
                t.status = TransferStatus.PAUSED
                self._emit(t)

    def resume(self, task_id: str):
        with self._lock:
            t = self._tasks.get(task_id)
            if t and t.status == TransferStatus.PAUSED:
                t.status = TransferStatus.RUNNING
                t.pause_event.set()
                self._emit(t)

    def pause_all(self):
        for t in self.list_tasks():
            if t.status == TransferStatus.RUNNING:
                self.pause(t.id)

    def resume_all(self):
        for t in self.list_tasks():
            if t.status == TransferStatus.PAUSED:
                self.resume(t.id)

    def cancel(self, task_id: str):
        with self._lock:
            t = self._tasks.get(task_id)
            if t and t.status in (TransferStatus.QUEUED, TransferStatus.RUNNING, TransferStatus.PAUSED):
                t.cancel_event.set()
                t.pause_event.set()
                t.status = TransferStatus.CANCELLED
                self._emit(t)

    def retry(self, task_id: str):
        with self._lock:
            t = self._tasks.get(task_id)
            if not t or t.status not in (TransferStatus.FAILED, TransferStatus.CANCELLED):
                return
            t.cancel_event.clear()
            t.pause_event.set()
            t.transferred_bytes = 0
            t.speed_bps = 0.0
            t.error = ""
            t.status = TransferStatus.QUEUED
        self._q.put(task_id)
        self._emit(t)

    def clear_finished(self):
        with self._lock:
            keep = [
                tid for tid in self._order
                if self._tasks[tid].status in (TransferStatus.QUEUED, TransferStatus.RUNNING, TransferStatus.PAUSED)
            ]
            for tid in list(self._tasks.keys()):
                if tid not in keep:
                    del self._tasks[tid]
            self._order = keep

    def list_tasks(self) -> List[TransferTask]:
        with self._lock:
            return [self._tasks[tid] for tid in self._order if tid in self._tasks]

    @staticmethod
    def _close_quiet(ch):
        if ch is not None:
            try:
                ch.close()
            except Exception:
                pass

    def _worker_loop(self):
        pooled_sess_id: Optional[int] = None
        pooled_ch = None

        while not self._stop_event.is_set():
            try:
                task_id = self._q.get(timeout=0.5)
            except queue.Empty:
                continue
            if task_id is None:
                break

            with self._lock:
                task = self._tasks.get(task_id)
            if not task or task.cancel_event.is_set() or task.status == TransferStatus.CANCELLED:
                self._q.task_done()
                continue

            session = task.session or self._session_getter()
            if not session or not session.is_connected:
                task.status = TransferStatus.FAILED
                task.error = "No active SFTP session."
                self._emit(task)
                self._q.task_done()
                continue

            # Acquire / reuse pooled SFTP channel cleanly when session is unchanged
            if pooled_sess_id != id(session) or pooled_ch is None:
                self._close_quiet(pooled_ch)
                pooled_ch = None
                pooled_sess_id = id(session)
            try:
                if pooled_ch is None:
                    pooled_ch = session.open_worker_sftp()
            except Exception:
                pooled_ch = None

            task.status = TransferStatus.RUNNING
            task.started_at = time.time()
            self._emit(task)

            def _progress(done: int, total: int):
                task.transferred_bytes = done
                if total > 0:
                    task.total_bytes = total
                elapsed = max(0.05, time.time() - task.started_at)
                task.speed_bps = done / elapsed
                self._emit(task)

            try:
                cfg = self._settings_getter() if self._settings_getter else None
                ov_mode = getattr(cfg, "overwrite_mode", "overwrite")
                kbps = int(getattr(cfg, "speed_limit_kbps", 0) or 0)
                keep_mtime = bool(getattr(cfg, "preserve_mtime", True))

                if task.direction == "UPLOAD":
                    sha = session.upload_file(
                        local_path=task.local_path,
                        remote_dir=task.remote_path,
                        remote_filename=task.filename,
                        progress_cb=_progress,
                        cancel_flag=task.cancel_event,
                        pause_event=task.pause_event,
                        sftp_channel=pooled_ch,
                        overwrite_mode=ov_mode,
                        speed_limit_kbps=kbps,
                        preserve_mtime=keep_mtime,
                        overwrite_prompt=self._overwrite_prompt,
                    )
                    task.sha256 = sha
                    if task.move_source and not task.cancel_event.is_set() and os.path.isfile(task.local_path):
                        os.remove(task.local_path)
                else:
                    _, sha = session.download_file(
                        remote_path=task.remote_path,
                        local_dest_dir=task.local_path,
                        local_filename=task.filename,
                        progress_cb=_progress,
                        cancel_flag=task.cancel_event,
                        pause_event=task.pause_event,
                        sftp_channel=pooled_ch,
                        overwrite_mode=ov_mode,
                        speed_limit_kbps=kbps,
                        preserve_mtime=keep_mtime,
                        overwrite_prompt=self._overwrite_prompt,
                    )
                    task.sha256 = sha
                    if task.move_source and not task.cancel_event.is_set():
                        session.delete_path(task.remote_path, is_dir=False)
                if task.cancel_event.is_set():
                    task.status = TransferStatus.CANCELLED
                else:
                    task.transferred_bytes = task.total_bytes
                    task.status = TransferStatus.COMPLETED
            except InterruptedError:
                task.status = TransferStatus.CANCELLED
            except Exception as exc:
                self._close_quiet(pooled_ch)
                pooled_ch = None
                task.status = TransferStatus.FAILED
                task.error = str(exc)
            finally:
                self._emit(task)
                self._q.task_done()

        self._close_quiet(pooled_ch)

    def shutdown(self):
        self._stop_event.set()
        for t in self.list_tasks():
            t.cancel_event.set()
            t.pause_event.set()
        for _ in self._workers:
            self._q.put(None)
