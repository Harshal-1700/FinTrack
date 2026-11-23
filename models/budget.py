from datetime import datetime, timezone

from extensions import db


class Budget(db.Model):
    __tablename__ = "budgets"
    __table_args__ = (
        db.CheckConstraint("amount > 0", name="ck_budget_amount_positive"),
        db.UniqueConstraint(
            "user_id",
            "category_id",
            "budget_month",
            name="uq_budget_user_category_month",
        ),
        db.Index(
            "uq_budget_overall_user_month",
            "user_id",
            "budget_month",
            unique=True,
            sqlite_where=db.text("category_id IS NULL"),
            postgresql_where=db.text("category_id IS NULL"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category_id = db.Column(
        db.Integer,
        db.ForeignKey("categories.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    budget_month = db.Column(db.Date, nullable=False)
    amount = db.Column(db.Numeric(12, 2, asdecimal=True), nullable=False)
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

    user = db.relationship("User", back_populates="budgets")
    category = db.relationship("Category", back_populates="budgets")
