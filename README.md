# SmartRead

SmartRead is a Flask-based book recommendation and reading-management application.

## Main features
- Popular books homepage
- Similar-book recommendations using the supplied recommendation model files
- User registration and login with hashed passwords
- Goal-based learning path generation using `Data/learning_books.json`
- Save, view, and delete personal learning paths
- Personal book library with reading-status tracking
- Reading progress dashboard

## Requirements
Python 3.10 or newer is recommended. Install the packages in `requirements.txt` in a virtual environment.

```bash
python -m pip install -r requirements.txt
```

The supplied `.pkl` model files were generated in a particular Python/pandas/numpy environment. If a pickle compatibility error appears after installing fresh packages, use the same package versions from the environment in which the supplied project successfully ran.

## Run on Windows
Open PowerShell or the PyCharm terminal in this project folder:

```powershell
python database.py
python app.py
```

Then open `http://127.0.0.1:5000`.

## First use
1. Open `/register` and create an account.
2. Log in at `/login`.
3. Use Recommend to find similar books.
4. Add recommended books to My Library.
5. Change reading status and view Dashboard.
6. Generate a Learning Path and save it.
7. View saved paths at `/my-learning-paths`.

## Important notes
- The SQLite database `smartread.db` is created automatically beside `database.py` when the application starts.
- Do not upload a real user's database, passwords, API keys, or other private data with the source code.
- The fallback Flask secret key in `app.py` is for local development only. Set the `SMARTREAD_SECRET_KEY` environment variable to a long random value before public deployment.
- Flask's built-in server with debug mode is for local development, not production deployment.
