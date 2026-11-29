from datetime import datetime, timezone

from extensions import db


class ContactMessage(db.Model):
    __tablename__ = "contact_messages"
    __table_args__ = (
        db.CheckConstraint("length(trim(name)) > 0", name="ck_contact_name_nonempty"),
        db.CheckConstraint(
            "length(trim(subject)) > 0",
            name="ck_contact_subject_nonempty",
        ),
        db.CheckConstraint(
            "length(trim(message)) > 0",
            name="ck_contact_message_nonempty",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    subject = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    submitted_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
