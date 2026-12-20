"""SQLAlchemy database models for CAP - Smart Hostel Attendance Management System."""

from __future__ import annotations

from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utc_now() -> datetime:
    """Return a timezone-naive UTC datetime for consistent SQLite storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def format_utc_iso(dt: datetime | None) -> str | None:
    """Format a UTC datetime as an ISO-8601 string with explicit Z suffix."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.isoformat(timespec="seconds") + "Z"


class Student(db.Model):
    """Registered hostel student and stored SFace facial embedding."""

    __tablename__ = "student"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    roll_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    room_number = db.Column(db.String(20), nullable=True)
    face_embedding = db.Column(db.LargeBinary, nullable=False)
    registered_on = db.Column(db.DateTime, default=utc_now, nullable=False)

    attendance_records = db.relationship(
        "AttendanceRecord",
        back_populates="student",
        cascade="all, delete-orphan",
        lazy=True,
    )

    def to_dict(self) -> dict[str, object]:
        """Serialize student metadata without raw binary embedding."""
        return {
            "id": self.id,
            "name": self.name,
            "roll_number": self.roll_number,
            "room_number": self.room_number or "",
            "registered_on": format_utc_iso(self.registered_on),
        }


class AttendanceRecord(db.Model):
    """Confirmed student recognition event logged at the hostel monitoring point."""

    __tablename__ = "attendance_record"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("student.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    timestamp = db.Column(db.DateTime, default=utc_now, nullable=False, index=True)
    status = db.Column(db.String(20), default="recognized", nullable=False)
    confidence = db.Column(db.Float, nullable=True)

    student = db.relationship("Student", back_populates="attendance_records")

    def to_dict(self) -> dict[str, object]:
        """Serialize attendance entry for dashboard and JSON API consumers."""
        return {
            "id": self.id,
            "student_id": self.student_id,
            "student": self.student.name if self.student else "Unknown",
            "roll_number": self.student.roll_number if self.student else "",
            "room_number": (self.student.room_number or "") if self.student else "",
            "timestamp": format_utc_iso(self.timestamp),
            "status": self.status,
            "confidence": round(self.confidence, 4) if self.confidence is not None else None,
        }
