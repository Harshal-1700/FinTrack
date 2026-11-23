from extensions import db
from .category import Category


DEFAULT_CATEGORIES = {
    "income": ("Salary", "Freelance", "Investment", "Other income"),
    "expense": (
        "Food",
        "Transport",
        "Housing",
        "Utilities",
        "Healthcare",
        "Entertainment",
        "Shopping",
        "Other expense",
    ),
}


def seed_default_categories(user_id=None):
    """Create shared defaults or user-specific defaults without duplicates."""
    created = []
    for category_type, names in DEFAULT_CATEGORIES.items():
        for name in names:
            category = db.session.scalar(
                db.select(Category).where(
                    Category.user_id == user_id,
                    Category.name == name,
                    Category.category_type == category_type,
                )
            )
            if category is None:
                category = Category(
                    user_id=user_id,
                    name=name,
                    category_type=category_type,
                )
                db.session.add(category)
                created.append(category)
    if created:
        db.session.commit()
    return created
