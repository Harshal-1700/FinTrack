from datetime import date
from decimal import Decimal

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    DecimalField,
    HiddenField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.fields import SelectChoice
from wtforms.validators import (
    DataRequired,
    EqualTo,
    InputRequired,
    Length,
    NumberRange,
    Optional,
    Regexp,
    ValidationError,
)


class RegistrationForm(FlaskForm):
    username = StringField(
        "Username",
        validators=[
            DataRequired(),
            Length(min=3, max=80),
            Regexp(
                r"^[A-Za-z0-9_]+$",
                message="Use only letters, numbers, and underscores.",
            ),
        ],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), Length(min=8, max=128)],
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match."),
        ],
    )
    submit = SubmitField("Create account")


class LoginForm(FlaskForm):
    user_id = StringField(
        "FinTrack User ID",
        validators=[
            DataRequired(),
            Length(min=11, max=11),
            Regexp(
                r"(?i)^FT-[A-Z0-9]{8}$",
                message="Enter a valid FinTrack User ID.",
            ),
        ],
    )
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Remember me")
    submit = SubmitField("Log in")


class TransactionForm(FlaskForm):
    transaction_type = SelectField(
        "Type",
        choices=[
            SelectChoice("income", "Income"),
            SelectChoice("expense", "Expense"),
        ],
        validators=[DataRequired()],
        default="expense",
    )
    amount = DecimalField(
        "Amount",
        places=2,
        validators=[
            InputRequired(),
            NumberRange(
                min=Decimal("0.01"),
                max=Decimal("9999999999.99"),
                message="Enter an amount greater than zero.",
            ),
        ],
    )
    category_id = SelectField("Category", coerce=int, validators=[DataRequired()])
    description = StringField("Description", validators=[Optional(), Length(max=255)])
    transaction_date = DateField(
        "Date",
        format="%Y-%m-%d",
        validators=[DataRequired()],
    )
    payment_method = SelectField(
        "Payment method",
        choices=[
            SelectChoice("", "Select a payment method"),
            SelectChoice("Cash", "Cash"),
            SelectChoice("Card", "Card"),
            SelectChoice("UPI", "UPI"),
            SelectChoice("Bank transfer", "Bank transfer"),
            SelectChoice("Other", "Other"),
        ],
    )
    submit = SubmitField("Save transaction")

    def validate_payment_method(self, field):
        if self.transaction_type.data == "expense" and not field.data:
            raise ValidationError("Select a payment method for this expense.")


class TransactionFilterForm(FlaskForm):
    description = StringField("Search description", validators=[Optional(), Length(max=255)])
    transaction_type = SelectField(
        "Type",
        choices=[
            SelectChoice("", "All types"),
            SelectChoice("income", "Income"),
            SelectChoice("expense", "Expense"),
        ],
        validators=[Optional()],
    )
    category_id = SelectField(
        "Category",
        coerce=int,
        choices=[SelectChoice("0", "All categories")],
        validators=[Optional()],
    )
    start_date = DateField("From", format="%Y-%m-%d", validators=[Optional()])
    end_date = DateField("To", format="%Y-%m-%d", validators=[Optional()])
    sort = SelectField(
        "Sort",
        choices=[
            SelectChoice("newest", "Newest first"),
            SelectChoice("oldest", "Oldest first"),
            SelectChoice("amount_desc", "Highest amount"),
            SelectChoice("amount_asc", "Lowest amount"),
        ],
        validators=[Optional()],
        default="newest",
    )

    def validate_end_date(self, field):
        if (
            field.data
            and self.start_date.data
            and field.data < self.start_date.data
        ):
            raise ValidationError("End date must be on or after the start date.")


class BudgetForm(FlaskForm):
    amount = DecimalField(
        "Monthly budget amount",
        places=2,
        validators=[
            InputRequired(),
            NumberRange(
                min=Decimal("0.01"),
                max=Decimal("9999999999.99"),
                message="Enter a budget amount greater than zero.",
            ),
        ],
    )
    budget_month = StringField(
        "Budget month",
        validators=[
            DataRequired(),
            Regexp(
                r"^\d{4}-(0[1-9]|1[0-2])$",
                message="Select a valid month and year.",
            ),
        ],
    )
    category_id = SelectField(
        "Budget type",
        coerce=int,
        validators=[InputRequired()],
        default=0,
    )
    submit = SubmitField("Save budget")

    def validate_budget_month(self, field):
        if not field.data:
            return
        try:
            year, month = (int(value) for value in field.data.split("-"))
            date(year, month, 1)
        except ValueError as error:
            raise ValidationError("Select a valid month and year.") from error


class BudgetMonthFilterForm(FlaskForm):
    month = StringField(
        "Month",
        validators=[
            DataRequired(),
            Regexp(
                r"^\d{4}-(0[1-9]|1[0-2])$",
                message="Select a valid month and year.",
            ),
        ],
    )

    def validate_month(self, field):
        if not field.data:
            return
        try:
            year, month = (int(value) for value in field.data.split("-"))
            date(year, month, 1)
        except ValueError as error:
            raise ValidationError("Select a valid month and year.") from error


class ReportFilterForm(FlaskForm):
    period = SelectField(
        "Report period",
        choices=[
            SelectChoice("weekly", "This week"),
            SelectChoice("monthly", "This month"),
            SelectChoice("yearly", "This year"),
            SelectChoice("custom", "Custom range"),
        ],
        default="monthly",
        validators=[DataRequired()],
    )
    start_date = DateField(
        "From",
        format="%Y-%m-%d",
        validators=[Optional()],
    )
    end_date = DateField(
        "To",
        format="%Y-%m-%d",
        validators=[Optional()],
    )

    def validate(self, extra_validators=None):
        valid = super().validate(extra_validators)
        if self.period.data != "custom":
            return valid

        if self.start_date.data is None:
            self.start_date.errors.append("Choose a start date for the custom range.")
        if self.end_date.data is None:
            self.end_date.errors.append("Choose an end date for the custom range.")
        if (
            self.start_date.data
            and self.end_date.data
            and self.end_date.data < self.start_date.data
        ):
            self.end_date.errors.append("End date must be on or after the start date.")
        if self.end_date.data and self.end_date.data > date.today():
            self.end_date.errors.append("Reports cannot include future dates.")
        return valid and not self.start_date.errors and not self.end_date.errors


class AccountSettingsForm(FlaskForm):
    username = StringField(
        "Username",
        validators=[
            DataRequired(),
            Length(min=3, max=80),
            Regexp(
                r"^[A-Za-z0-9_]+$",
                message="Use only letters, numbers, and underscores.",
            ),
        ],
    )
    currency = SelectField(
        "Preferred currency",
        choices=[
            SelectChoice("INR", "INR (₹)"),
            SelectChoice("USD", "USD ($)"),
            SelectChoice("EUR", "EUR (€)"),
            SelectChoice("GBP", "GBP (£)"),
        ],
        validators=[DataRequired()],
        default="INR",
    )
    theme_preference = SelectField(
        "Theme",
        choices=[
            SelectChoice("light", "Light mode"),
            SelectChoice("dark", "Dark mode"),
            SelectChoice("system", "System default"),
        ],
        validators=[DataRequired()],
        default="system",
    )
    submit = SubmitField("Save account settings")


class PasswordChangeForm(FlaskForm):
    current_password = PasswordField(
        "Current password",
        validators=[DataRequired()],
    )
    new_password = PasswordField(
        "New password",
        validators=[DataRequired(), Length(min=8, max=128)],
    )
    confirm_password = PasswordField(
        "Confirm new password",
        validators=[
            DataRequired(),
            EqualTo("new_password", message="Passwords must match."),
        ],
    )
    submit = SubmitField("Change password")


class AccountDeleteForm(FlaskForm):
    current_password = PasswordField(
        "Current password",
        validators=[DataRequired()],
    )
    submit = SubmitField("Delete my account")


class AdminUserActionForm(FlaskForm):
    current_password = PasswordField(
        "Confirm your Admin password",
        validators=[DataRequired()],
    )
    target_user_id = HiddenField(validators=[DataRequired()])
    submit = SubmitField("Confirm")


class ContactForm(FlaskForm):
    name = StringField(
        "Name",
        validators=[DataRequired(), Length(max=100)],
    )
    subject = StringField(
        "Subject",
        validators=[DataRequired(), Length(max=150)],
    )
    message = TextAreaField(
        "Message",
        validators=[DataRequired(), Length(min=10, max=5000)],
    )
    website = StringField()
    submit = SubmitField("Send message")
