from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from extensions import db
from forms import ContactForm
from models import ContactMessage
from services.contact_limits import (
    is_contact_limited,
    record_contact_submission,
)
from services.public_content import ARTICLES, ARTICLE_CATEGORIES


public_bp = Blueprint("public", __name__)


@public_bp.get("/about")
def about():
    return render_template("public/about.html")


@public_bp.get("/privacy")
def privacy():
    return render_template("public/privacy.html")


@public_bp.get("/terms")
def terms():
    return render_template("public/terms.html")


@public_bp.get("/data-information")
def data_information():
    return render_template("public/data_information.html")


@public_bp.get("/blog/")
def blog():
    search = request.args.get("q", "").strip()[:80]
    requested_category = request.args.get("category", "").strip()
    category = (
        requested_category
        if requested_category in ARTICLE_CATEGORIES
        else ""
    )
    articles = ARTICLES
    if category:
        articles = [article for article in articles if article["category"] == category]
    if search:
        search_lower = search.casefold()
        articles = [
            article
            for article in articles
            if search_lower in article["title"].casefold()
            or search_lower in article["summary"].casefold()
        ]
    return render_template(
        "public/blog.html",
        articles=articles,
        categories=ARTICLE_CATEGORIES,
        search=search,
        selected_category=category,
    )


@public_bp.get("/blog/<string:slug>")
def article(slug: str):
    article = next((item for item in ARTICLES if item["slug"] == slug), None)
    if article is None:
        abort(404)
    return render_template("public/article.html", article=article)


@public_bp.route("/contact", methods=["GET", "POST"])
def contact():
    form = ContactForm()
    client_key = request.remote_addr or "unknown"
    if request.method == "POST" and is_contact_limited(client_key):
        flash("Too many messages were submitted. Please try again later.", "error")
        return render_template("public/contact.html", form=form), 429

    if form.validate_on_submit():
        if form.website.data:
            flash("We could not accept this submission. Please review the form.", "error")
            return render_template("public/contact.html", form=form), 400

        message = ContactMessage(
            name=form.name.data.strip(),
            subject=form.subject.data.strip(),
            message=form.message.data.strip(),
        )
        db.session.add(message)
        db.session.commit()
        record_contact_submission(client_key)
        flash(
            "Your message was saved for Admin review. No email is sent.",
            "success",
        )
        return redirect(url_for("public.contact"))

    return (
        render_template("public/contact.html", form=form),
        400 if request.method == "POST" else 200,
    )
