import os
import pickle
import json
from pathlib import Path

import numpy as np
from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)
from werkzeug.security import generate_password_hash, check_password_hash

from database import (
    create_user,
    initialize_database,
    get_connection,
    add_book,
    get_user_books,
    update_book_status,
    delete_book,
    save_learning_path,
    get_saved_learning_paths,
    delete_learning_path,
)

# -------------------- APPLICATION SETUP --------------------

BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__, template_folder=str(BASE_DIR / "Templates"))
app.secret_key = os.environ.get(
    "SMARTREAD_SECRET_KEY",
    "smartread-local-development-key-change-before-deployment"
)

initialize_database()


def find_project_file(filename):
    """Find a project data file without depending on the terminal's working directory."""
    candidates = [
        BASE_DIR / filename,
        BASE_DIR / filename.lower(),
        BASE_DIR / filename.capitalize(),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate

    # Handle Windows/Linux folder-name case differences.
    wanted = filename.replace("\\", "/").lower()
    for candidate in BASE_DIR.rglob("*"):
        if candidate.is_file() and str(candidate.relative_to(BASE_DIR)).replace("\\", "/").lower() == wanted:
            return candidate
    raise FileNotFoundError(
        f"Required project file '{filename}' was not found in {BASE_DIR}"
    )


def load_pickle(filename):
    with open(find_project_file(filename), "rb") as file:
        return pickle.load(file)


# -------------------- LOAD RECOMMENDER DATA --------------------

popular_df = load_pickle("popular.pkl")
pt = load_pickle("pt.pkl")
books = load_pickle("books.pkl")
similarity_scores = load_pickle("similarity_scores.pkl")

learning_books_path = find_project_file("data/learning_books.json")
with open(learning_books_path, "r", encoding="utf-8") as file:
    learning_books = json.load(file)


# -------------------- AUTHENTICATION --------------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            return render_template("register.html", error="All fields are required.")
        if len(password) < 8:
            return render_template(
                "register.html",
                error="Password must contain at least 8 characters."
            )

        success = create_user(name, email, generate_password_hash(password))
        if success:
            flash("Registration successful. Please log in.")
            return redirect(url_for("login"))

        return render_template(
            "register.html",
            error="This email is already registered."
        )

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            return render_template(
                "login.html",
                error="Please enter email and password."
            )

        connection = get_connection()
        try:
            user = connection.execute(
                "SELECT * FROM users WHERE email = ?", (email,)
            ).fetchone()
        finally:
            connection.close()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return redirect(url_for("index"))

        return render_template("login.html", error="Invalid email or password.")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.")
    return redirect(url_for("index"))


# -------------------- HOME AND RECOMMENDATIONS --------------------

@app.route("/")
def index():
    return render_template(
        "index.html",
        book_name=list(popular_df["Book-Title"].values),
        author=list(popular_df["Book-Author"].values),
        image=list(popular_df["Image-URL-M"].values),
        votes=list(popular_df["num_ratings"].values),
        rating=list(popular_df["avg_rating"].values),
    )


@app.route("/recommend")
def recommend_ui():
    return render_template("recommend.html", data=[])


@app.route("/recommend_books", methods=["POST"])
def recommend():
    user_input = request.form.get("user_input", "").strip()

    if not user_input:
        return render_template(
            "recommend.html", data=[], error="Please enter a book title."
        )

    matching_indices = np.where(pt.index == user_input)[0]
    if len(matching_indices) == 0:
        return render_template(
            "recommend.html",
            data=[],
            error="Book not found. Please check the exact book title and try again.",
        )

    index = int(matching_indices[0])
    similar_items = sorted(
        enumerate(similarity_scores[index]),
        key=lambda item: item[1],
        reverse=True,
    )[1:5]

    recommendations = []
    for item in similar_items:
        book_title = pt.index[item[0]]
        matching_books = books[books["Book-Title"] == book_title]
        matching_books = matching_books.drop_duplicates("Book-Title")

        if not matching_books.empty:
            book = matching_books.iloc[0]
            recommendations.append([
                str(book["Book-Title"]),
                str(book["Book-Author"]),
                str(book["Image-URL-M"]),
            ])

    return render_template("recommend.html", data=recommendations)


# -------------------- LEARNING PATH GENERATOR --------------------

@app.route("/learning-path")
def learning_path():
    goal = request.args.get("goal", "")
    level = request.args.get("level", "Beginner")
    hours = request.args.get("hours", "5")

    topics = sorted({book["topic"] for book in learning_books})
    learning_path_books = []

    level_rank = {"Beginner": 0, "Intermediate": 1, "Advanced": 2}
    selected_rank = level_rank.get(level, 0)

    if goal and goal in topics:
        visited = set()

        def add_books(topic):
            if topic in visited:
                return
            visited.add(topic)

            matching_books = [
                book for book in learning_books if book["topic"] == topic
            ]
            if not matching_books:
                return

            selected_book = matching_books[0]
            for prerequisite in selected_book.get("prerequisites", []):
                add_books(prerequisite)

            book_rank = level_rank.get(selected_book.get("difficulty"), 0)
            if book_rank >= selected_rank or topic == goal:
                learning_path_books.append(selected_book)

        add_books(goal)

    total_hours = sum(
        int(book.get("estimated_hours", 0))
        for book in learning_path_books
    )

    weekly_hours = int(hours) if hours.isdigit() and int(hours) > 0 else 0
    estimated_weeks = (
        (total_hours + weekly_hours - 1) // weekly_hours
        if weekly_hours else 0
    )

    return render_template(
        "learning_path.html",
        topics=topics,
        learning_path_books=learning_path_books,
        selected_goal=goal,
        selected_level=level,
        study_hours=hours,
        total_hours=total_hours,
        estimated_weeks=estimated_weeks,
    )


@app.route("/save-learning-path", methods=["POST"])
def save_learning_path_route():
    if "user_id" not in session:
        flash("Please log in before saving a learning path.")
        return redirect(url_for("login"))

    goal = request.form.get("goal", "").strip()
    level = request.form.get("level", "Beginner").strip()
    hours = request.form.get("hours", "5").strip()
    path_json = request.form.get("path_data", "")

    try:
        path_data = json.loads(path_json)
        if not goal or not isinstance(path_data, list) or not path_data:
            flash("Please generate a valid learning path before saving.")
        else:
            study_hours = int(hours) if hours.isdigit() and int(hours) > 0 else None
            saved = save_learning_path(
                session["user_id"], goal, level, study_hours, path_data
            )
            flash(
                "Learning path saved successfully!"
                if saved else "Unable to save the learning path. Please try again."
            )
    except (ValueError, TypeError, json.JSONDecodeError):
        flash("The learning path data was invalid. Please generate it again.")

    # Keep the generated path visible after saving.
    return redirect(url_for(
        "learning_path", goal=goal, level=level, hours=hours
    ))


@app.route("/my-learning-paths")
def my_learning_paths():
    if "user_id" not in session:
        flash("Please log in to view your saved learning paths.")
        return redirect(url_for("login"))

    rows = get_saved_learning_paths(session["user_id"])
    saved_paths = []

    for row in rows:
        path_info = dict(row)
        try:
            path_info["books"] = json.loads(path_info.get("path_data", "[]"))
        except (TypeError, json.JSONDecodeError):
            path_info["books"] = []
        saved_paths.append(path_info)

    return render_template(
        "my_learning_paths.html",
        saved_paths=saved_paths,
    )


@app.route("/delete-learning-path/<int:path_id>", methods=["POST"])
def remove_learning_path(path_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    deleted = delete_learning_path(session["user_id"], path_id)
    flash("Learning path deleted." if deleted else "Learning path could not be found.")
    return redirect(url_for("my_learning_paths"))


# -------------------- PERSONAL LIBRARY --------------------

@app.route("/my-library")
def my_library():
    if "user_id" not in session:
        flash("Please log in to access your personal library.")
        return redirect(url_for("login"))

    saved_books = get_user_books(session["user_id"])
    return render_template(
        "my_library.html",
        saved_books=saved_books,
        session_user_name=session.get("user_name", "Reader"),
    )


@app.route("/add-book", methods=["POST"])
def save_book():
    if "user_id" not in session:
        flash("Please log in before adding books to your library.")
        return redirect(url_for("login"))

    title = request.form.get("title", "").strip()
    author = request.form.get("author", "").strip()
    image = request.form.get("image", "").strip()

    if not title:
        flash("Book title is missing.")
    elif add_book(session["user_id"], title, author, image):
        flash("Book added to your library.")
    else:
        flash("This book is already in your library.")

    return redirect(url_for("my_library"))


@app.route("/update-status/<int:book_id>", methods=["POST"])
def change_status(book_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    status = request.form.get("status", "")
    updated = update_book_status(session["user_id"], book_id, status)
    flash("Reading status updated." if updated else "Unable to update reading status.")
    return redirect(url_for("my_library"))


@app.route("/delete-book/<int:book_id>", methods=["POST"])
def remove_book(book_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    deleted = delete_book(session["user_id"], book_id)
    flash("Book removed from your library." if deleted else "Book could not be found.")
    return redirect(url_for("my_library"))


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        flash("Please log in to view your dashboard.")
        return redirect(url_for("login"))

    saved_books = get_user_books(session["user_id"])
    total_books = len(saved_books)
    want_to_read = sum(book["status"] == "Want to Read" for book in saved_books)
    currently_reading = sum(
        book["status"] == "Currently Reading" for book in saved_books
    )
    completed = sum(book["status"] == "Completed" for book in saved_books)
    progress = round(completed / total_books * 100) if total_books else 0

    return render_template(
        "dashboard.html",
        total_books=total_books,
        want_to_read=want_to_read,
        currently_reading=currently_reading,
        completed=completed,
        progress=progress,
    )


if __name__ == "__main__":
    app.run(debug=True)
