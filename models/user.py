import secrets
from datetime import datetime, timezone

from flask_login import UserMixin

from extensions import db


def generate_public_user_id() -> str:
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    return "FT-" + "".join(secrets.choice(alphabet) for _ in range(8))


class User(UserMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (
        db.CheckConstraint("role IN ('admin', 'user')", name="ck_user_role"),
        db.CheckConstraint(
            "theme_preference IN ('light', 'dark', 'system')",
            name="ck_user_theme",
        ),
        db.Index(
            "uq_single_admin",
            "role",
            unique=True,
            sqlite_where=db.text("role = 'admin'"),
            postgresql_where=db.text("role = 'admin'"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    public_user_id = db.Column(
        db.String(11),
        nullable=False,
        unique=True,
        index=True,
        default=generate_public_user_id,
    )
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(255), unique=True, nullable=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="user")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    currency_preference = db.Column(
        db.String(3),
        nullable=False,
        default="INR",
    )
    theme_preference = db.Column(
        db.String(10),
        nullable=False,
        default="system",
    )
    date_format = db.Column(db.String(32), nullable=False, default="DD/MM/YYYY")
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    categories = db.relationship(
        "Category",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    transactions = db.relationship(
        "Transaction",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    budgets = db.relationship(
        "Budget",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    @property
    def currency(self) -> str:
        return self.currency_preference

    @currency.setter
    def currency(self, value: str) -> None:
        self.currency_preference = value
