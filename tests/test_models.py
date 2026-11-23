import unittest
from datetime import date
from decimal import Decimal

from app import create_app
from extensions import db
from models import Budget, Category, Transaction, User


class ModelCrudTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            }
        )
        self.context = self.app.app_context()
        self.context.push()
        db.session.remove()
        db.drop_all()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()

    def test_create_read_update_delete_records(self):
        user = User(
            username="owner",
            email="owner@example.com",
            password_hash="test-hash",
        )
        db.session.add(user)
        db.session.commit()

        category = Category(
            user_id=user.id,
            name="Food",
            category_type="expense",
        )
        db.session.add(category)
        db.session.commit()

        transaction = Transaction(
            user_id=user.id,
            category_id=category.id,
            transaction_type="expense",
            description="Lunch",
            amount="250.50",
            transaction_date=date(2026, 11, 23),
            payment_method="UPI",
        )
        budget = Budget(
            user_id=user.id,
            category_id=category.id,
            budget_month=date(2026, 11, 1),
            amount="5000",
        )
        db.session.add_all([transaction, budget])
        db.session.commit()

        stored_transaction = db.session.get(Transaction, transaction.id)
        self.assertEqual(stored_transaction.amount, Decimal("250.50"))
        self.assertEqual(stored_transaction.category.name, "Food")
        self.assertEqual(budget.amount, Decimal("5000.00"))

        stored_transaction.description = "Updated lunch"
        db.session.delete(budget)
        db.session.commit()

        self.assertEqual(
            db.session.get(Transaction, transaction.id).description,
            "Updated lunch",
        )
        self.assertIsNone(db.session.get(Budget, budget.id))

        db.session.delete(stored_transaction)
        db.session.delete(category)
        db.session.delete(user)
        db.session.commit()
        self.assertIsNone(db.session.get(User, user.id))


if __name__ == "__main__":
    unittest.main()
