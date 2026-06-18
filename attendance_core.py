from __future__ import annotations

import threading
from datetime import date
from pathlib import Path
from typing import Callable, Optional

import numpy as np

import db
import face_engine as fe


class AttendanceSystem:
    """
    Pure backend logic layer.
    No API, no CLI, no external services.
    """

    def __init__(self) -> None:
        db.init_db()
        self._session_thread: Optional[threading.Thread] = None
        self._stop_event: Optional[threading.Event] = None

    # ───────────── Registration ─────────────
    def register(
        self,
        roll_no: str,
        user_id: str,
        name: str,
        camera_index: int = 0,
        samples: int = 5,
    ) -> bool:
        ok = fe.register_person(roll_no, user_id, name, camera_index, samples)
        if ok:
            fe.refresh_roster()
        return ok

    # ───────────── Session Control ─────────────
    def start_session(
        self,
        event: str = "SCAN",
        camera_index: int = 0,
        on_marked: Optional[Callable] = None,
        on_frame: Optional[Callable] = None,
        blocking: bool = False,
    ) -> None:
        if event not in ("IN", "OUT", "SCAN"):
            raise ValueError("event must be IN, OUT, or SCAN")

        fe.refresh_roster()
        self._stop_event = threading.Event()

        kwargs = dict(
            event=event,
            camera_index=camera_index,
            on_marked=on_marked,
            on_frame=on_frame,
            stop_event=self._stop_event,
        )

        if blocking:
            fe.run_attendance_session(**kwargs)
        else:
            self._session_thread = threading.Thread(
                target=fe.run_attendance_session,
                kwargs=kwargs,
                daemon=True,
            )
            self._session_thread.start()

    def stop_session(self) -> None:
        if self._stop_event:
            self._stop_event.set()
        if self._session_thread and self._session_thread.is_alive():
            self._session_thread.join(timeout=5)

    def is_session_running(self) -> bool:
        return (
            self._session_thread is not None
            and self._session_thread.is_alive()
            and self._stop_event is not None
            and not self._stop_event.is_set()
        )

    # ───────────── Queries ─────────────
    def list_persons(self) -> list[dict]:
        persons = db.get_all_persons(active_only=True)
        return [{k: v for k, v in p.items() if k != "embedding"} for p in persons]

    def attendance_today(self) -> list[dict]:
        return db.fetch_attendance(day=date.today().isoformat())

    def attendance_range(self, start: str, end: str, event: str = "") -> list[dict]:
        return db.fetch_attendance_range(start, end, event or None)

    # ───────────── Export ─────────────
    def export_excel(self, path: str = "attendance.xlsx") -> Path:
        return db.export_to_excel(path)

    def export_excel_today(self, path: str = "attendance_today.xlsx") -> Path:
        return db.export_today_excel(path)

    # ───────────── Backup ─────────────
    def backup(self) -> Path:
        return db.backup_db()

    # ───────────── Maintenance ─────────────
    def delete_person(self, roll_no: str) -> None:
        db.deactivate_person(roll_no)
        fe.refresh_roster()

    def rebuild_roster_from_npy(self) -> int:
        count = 0
        for npy in sorted(fe.ENCODING_DIR.glob("*.npy")):
            parts = npy.stem.split("_", 1)
            if len(parts) != 2:
                continue
            roll_no, user_id = parts
            emb = np.load(str(npy))
            db.upsert_person(roll_no, user_id, name=user_id, embedding=emb)
            count += 1
        fe.refresh_roster()
        return count
