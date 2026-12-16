# Votely — Online Voting & Polling Platform

## Requirements
- Python 3.10+
- MongoDB local server or MongoDB Atlas connection string
- VS Code (recommended)

## Setup (Windows PowerShell)
```powershell
cd online_voting_platform
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```
Edit `.env` and set a long random `SECRET_KEY` and your MongoDB `MONGO_URI`.

For local MongoDB, the default URI is `mongodb://localhost:27017/`.
For Atlas, use your Atlas connection string and allow your machine's IP in Network Access.

## Create the first administrator
```powershell
flask --app app create-admin
```
Enter the admin name, email and password when prompted. Public registration always creates regular user accounts.

## Run
```powershell
python app.py
```
Open http://127.0.0.1:5000

## Main features
- Flask-Login authentication and role-protected admin routes
- MongoDB users, polls and votes collections
- Unique compound index on `(user_id, poll_id)` to prevent duplicate votes
- Poll opening and closing date enforcement on the server
- Admin poll create/edit/delete and statistics
- User dashboard, voting history and Chart.js results

## Important notes before deployment
- This is a university-project starter implementation. Before public deployment, add CSRF protection (for example Flask-WTF), rate limiting, HTTPS, secure cookie settings, audit logging, and a production WSGI server.
- Datetimes entered in the admin form are interpreted as UTC; the form labels this explicitly. Adapt timezone handling if your institution needs local time.
- Results are visible to anyone with the poll results URL. If results should be restricted until a poll closes, add that policy in the results route.
- Do not expose `.env` or commit it to Git. Use `.env.example` as a template.
