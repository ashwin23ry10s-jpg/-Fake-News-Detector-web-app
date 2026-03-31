# Fake News Detector

A Flask-based fake news detection prototype with a browser UI, JSON API, reusable backend scoring engine, and server-side saved history.

## Features

- Flask web app with a rendered dashboard
- Admin analytics dashboard with filters and source leaderboard
- `/api/analyze` endpoint for article scoring
- `/api/history` endpoint for recent saved analyses
- `/api/admin/analytics` endpoint for filtered admin insights
- Shared backend detector engine in Python
- Source review, credibility checklist, and explainable breakdown
- Saved analysis history persisted to SQLite in `data/detector.db`
- Sample data loader for quick demonstration

## Project Structure

- `app.py` - Flask app and API routes
- `detector.py` - scoring engine and response formatter
- `templates/index.html` - server-rendered page shell
- `templates/admin.html` - admin analytics dashboard
- `static/styles.css` - dashboard styling
- `static/app.js` - frontend logic and API integration
- `static/admin.js` - admin analytics interactions
- `data/detector.db` - saved backend analysis history

## Setup

1. Create a virtual environment:
   `python -m venv .venv`
2. Activate it on PowerShell:
   `.venv\Scripts\Activate.ps1`
3. Install dependencies:
   `pip install -r requirements.txt`
4. Start the server:
   `python app.py`
5. Open:
   `http://127.0.0.1:5000`

Admin view:
`http://127.0.0.1:5000/admin`

## API

### `POST /api/analyze`

Request body:

```json
{
  "source": "Daily World Viral",
  "url": "https://dailyworldviral.example/miracle-herb",
  "headline": "BREAKING: Miracle herb instantly cures diabetes and doctors hate it",
  "body": "Article text here",
  "checklist": {
    "evidence": false,
    "author": false,
    "date": false,
    "balance": false
  }
}
```

### `GET /api/history`

Returns the most recent analyses saved by the backend.

## Notes

This project still uses heuristics rather than a trained machine-learning model or live fact-checking service. The backend now uses SQLite for persistence, so it is ready for richer reporting, user accounts, and admin workflows without changing the storage model again.
