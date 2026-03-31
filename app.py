from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template, request

from detector import analyze_submission


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
HISTORY_FILE = DATA_DIR / "history.json"
DATABASE_FILE = DATA_DIR / "detector.db"

SAMPLE_CONTENT: dict[str, Any] = {
    "source": "Daily World Viral",
    "url": "https://dailyworldviral.example/miracle-herb",
    "headline": "BREAKING: Miracle herb instantly cures diabetes and doctors hate it",
    "body": (
        "A shocking new secret herb is guaranteed to cure diabetes in just two days. "
        "Experts say the medical industry does not want you to know the truth because "
        "profits would disappear overnight. Many people believe this remedy has already "
        "saved thousands, and you must share this before the post gets deleted."
    ),
    "checklist": {
        "evidence": False,
        "author": False,
        "date": False,
        "balance": False,
    },
}


app = Flask(__name__)


def ensure_data_files() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not HISTORY_FILE.exists():
        HISTORY_FILE.write_text("[]", encoding="utf-8")


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DATABASE_FILE)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database() -> None:
    ensure_data_files()
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                headline TEXT NOT NULL,
                label TEXT NOT NULL,
                score INTEGER NOT NULL,
                source TEXT NOT NULL,
                url TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        has_rows = connection.execute("SELECT COUNT(*) FROM analyses").fetchone()[0]

        if has_rows == 0:
            try:
                legacy_rows = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                legacy_rows = []

            for row in legacy_rows:
                connection.execute(
                    """
                    INSERT INTO analyses (headline, label, score, source, url, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row.get("headline", "(Untitled analysis)"),
                        row.get("label", "Unknown"),
                        int(row.get("score", 0)),
                        row.get("source", ""),
                        row.get("url", ""),
                        row.get("createdAt", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                    ),
                )


def load_history() -> list[dict[str, Any]]:
    initialize_database()
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT headline, label, score, source, url, created_at
            FROM analyses
            ORDER BY id DESC
            LIMIT 8
            """
        ).fetchall()

    return [
        {
            "headline": row["headline"],
            "label": row["label"],
            "score": row["score"],
            "source": row["source"],
            "url": row["url"],
            "createdAt": row["created_at"],
        }
        for row in rows
    ]


def load_all_history(label: str | None = None, source_query: str | None = None) -> list[dict[str, Any]]:
    initialize_database()
    clauses: list[str] = []
    params: list[Any] = []

    if label:
      clauses.append("label = ?")
      params.append(label)

    if source_query:
      clauses.append("LOWER(source) LIKE ?")
      params.append(f"%{source_query.lower()}%")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with get_connection() as connection:
        rows = connection.execute(
            f"""
            SELECT headline, label, score, source, url, created_at
            FROM analyses
            {where_sql}
            ORDER BY id DESC
            LIMIT 50
            """,
            params,
        ).fetchall()

    return [
        {
            "headline": row["headline"],
            "label": row["label"],
            "score": row["score"],
            "source": row["source"],
            "url": row["url"],
            "createdAt": row["created_at"],
        }
        for row in rows
    ]


def build_analytics(entries: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(entries)
    average_score = round(sum(entry["score"] for entry in entries) / total) if total else 0
    high_risk = sum(1 for entry in entries if entry["label"] == "High risk")
    medium_risk = sum(1 for entry in entries if entry["label"] == "Medium risk")
    low_risk = sum(1 for entry in entries if entry["label"] == "Low risk")

    source_counts: dict[str, int] = {}
    for entry in entries:
        source_name = entry["source"] or "Unknown source"
        source_counts[source_name] = source_counts.get(source_name, 0) + 1

    top_sources = sorted(source_counts.items(), key=lambda item: (-item[1], item[0]))[:5]
    max_source_count = top_sources[0][1] if top_sources else 1

    return {
        "total": total,
        "averageScore": average_score,
        "riskCounts": {
            "high": high_risk,
            "medium": medium_risk,
            "low": low_risk,
        },
        "topSources": [
            {
                "name": name,
                "count": count,
                "width": round((count / max_source_count) * 100) if max_source_count else 0,
            }
            for name, count in top_sources
        ],
    }


def save_analysis(result: dict[str, Any]) -> None:
    initialize_database()
    submitted_input = result["submittedInput"]
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO analyses (headline, label, score, source, url, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                result["headline"],
                result["label"],
                result["score"],
                submitted_input["source"],
                submitted_input["url"],
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )


@app.get("/")
def index() -> str:
    return render_template("index.html", sample_content=SAMPLE_CONTENT)


@app.get("/admin")
def admin() -> str:
    return render_template("admin.html")


@app.get("/api/history")
def get_history():
    return jsonify(load_history())


@app.get("/api/admin/analytics")
def get_admin_analytics():
    label = request.args.get("label", "").strip() or None
    source_query = request.args.get("source", "").strip() or None
    entries = load_all_history(label=label, source_query=source_query)
    return jsonify({"entries": entries, "analytics": build_analytics(entries)})


@app.post("/api/analyze")
def analyze():
    payload = request.get_json(silent=True) or {}
    has_input = any(str(payload.get(key, "")).strip() for key in ("source", "url", "headline", "body"))

    if not has_input:
        return jsonify({"error": "Provide at least one text field to analyze."}), 400

    result = analyze_submission(payload)
    save_analysis(result)

    return jsonify({"result": result, "history": load_history()})


if __name__ == "__main__":
    initialize_database()
    app.run(debug=True)
