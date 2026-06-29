from flask import Flask, request, jsonify
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import sqlite3
import uuid
import datetime
import os
from dotenv import load_dotenv

from detection import get_confidence_score

# Load environment variables
load_dotenv()

app = Flask(__name__)

# Setup Rate Limiting
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)

# SQLite Database Setup
DB_FILE = "db.sqlite"

def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content_id TEXT UNIQUE,
                creator_id TEXT,
                timestamp TEXT,
                attribution TEXT,
                confidence REAL,
                llm_score REAL,
                stylometric_score REAL,
                ngram_score REAL,
                status TEXT,
                appeal_reasoning TEXT,
                is_verified_creator BOOLEAN DEFAULT 0
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS verified_creators (
                creator_id TEXT PRIMARY KEY,
                verified_at TEXT
            )
        """)
        conn.commit()

init_db()

def get_label_text(confidence, is_verified=False):
    if is_verified and confidence < 0.35:
        return "✓ Verified Human: This content was written by a verified creator and natural writing patterns were detected."
    
    if confidence < 0.35:
        return "This content appears to be written by a human. Our system detected natural variations in structure and vocabulary."
    elif confidence <= 0.65:
        return "We are uncertain about the origin of this content. It exhibits a mix of both human and AI writing characteristics."
    else:
        return "This content appears to be AI-generated. Our system found highly uniform sentence structure and vocabulary typical of AI tools."

def get_attribution(confidence):
    if confidence < 0.35:
        return "likely_human"
    elif confidence <= 0.65:
        return "uncertain"
    else:
        return "likely_ai"

@app.route("/", methods=["GET"])
def index():
    return jsonify({
        "message": "Welcome to Provenance Guard API!",
        "endpoints": {
            "POST /submit": "Submit text for attribution analysis",
            "POST /appeal": "Appeal a classification decision",
            "GET /log": "View the audit log",
            "GET /analytics": "View system analytics",
            "POST /verify": "Verify a creator for Provenance Certificates"
        }
    }), 200


@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute;100 per day")
def submit():
    data = request.json
    if not data or "text" not in data or "creator_id" not in data:
        return jsonify({"error": "Missing 'text' or 'creator_id'"}), 400
    
    text = data["text"]
    creator_id = data["creator_id"]
    content_id = str(uuid.uuid4())
    timestamp = datetime.datetime.utcnow().isoformat() + "Z"
    
    # Check if creator is verified
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM verified_creators WHERE creator_id = ?", (creator_id,))
        is_verified = cursor.fetchone() is not None

    # Run detection pipeline
    result = get_confidence_score(text)
    confidence = result["final_score"]
    signals = result["signals"]
    
    attribution = get_attribution(confidence)
    label = get_label_text(confidence, is_verified)
    status = "classified"
    
    # Log to SQLite
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO audit_log (
                content_id, creator_id, timestamp, attribution, confidence, 
                llm_score, stylometric_score, ngram_score, status, is_verified_creator
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (content_id, creator_id, timestamp, attribution, confidence, 
              signals["llm_score"], signals["stylometric_score"], signals["ngram_score"], status, is_verified))
        conn.commit()
    
    return jsonify({
        "content_id": content_id,
        "attribution": attribution,
        "confidence": confidence,
        "signals": signals,
        "label": label,
        "status": status,
        "is_verified_creator": is_verified
    }), 200

@app.route("/appeal", methods=["POST"])
def appeal():
    data = request.json
    if not data or "content_id" not in data or "creator_reasoning" not in data:
        return jsonify({"error": "Missing 'content_id' or 'creator_reasoning'"}), 400
        
    content_id = data["content_id"]
    creator_reasoning = data["creator_reasoning"]
    
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM audit_log WHERE content_id = ?", (content_id,))
        if not cursor.fetchone():
            return jsonify({"error": "Content not found"}), 404
            
        cursor.execute("""
            UPDATE audit_log 
            SET status = 'under_review', appeal_reasoning = ? 
            WHERE content_id = ?
        """, (creator_reasoning, content_id))
        conn.commit()
        
    return jsonify({
        "message": "Appeal submitted successfully",
        "content_id": content_id,
        "status": "under_review"
    }), 200

@app.route("/log", methods=["GET"])
def get_log():
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 10")
        rows = cursor.fetchall()
        
    entries = [dict(row) for row in rows]
    return jsonify({"entries": entries}), 200

# STRETCH 2: Provenance Certificate
@app.route("/verify", methods=["POST"])
def verify_creator():
    data = request.json
    if not data or "creator_id" not in data:
        return jsonify({"error": "Missing 'creator_id'"}), 400
        
    creator_id = data["creator_id"]
    timestamp = datetime.datetime.utcnow().isoformat() + "Z"
    
    # In a real app, this would involve OAuth or ID verification. We just mock it here.
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR IGNORE INTO verified_creators (creator_id, verified_at)
            VALUES (?, ?)
        """, (creator_id, timestamp))
        conn.commit()
        
    return jsonify({
        "message": f"Creator {creator_id} is now verified. Future human-written submissions will carry the Provenance Certificate label.",
        "creator_id": creator_id
    }), 200

# STRETCH 3: Analytics Dashboard
@app.route("/analytics", methods=["GET"])
def get_analytics():
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        
        # Metric 1: Detection Pattern
        cursor.execute("SELECT attribution, COUNT(*) FROM audit_log GROUP BY attribution")
        detection_patterns = {row[0]: row[1] for row in cursor.fetchall()}
        
        # Metric 2: Appeal Rate
        cursor.execute("SELECT COUNT(*) FROM audit_log")
        total_submissions = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM audit_log WHERE status = 'under_review'")
        total_appeals = cursor.fetchone()[0]
        
        appeal_rate = (total_appeals / total_submissions * 100) if total_submissions > 0 else 0
        
        # Metric 3: Average Confidence Score
        cursor.execute("SELECT AVG(confidence) FROM audit_log")
        avg_confidence = cursor.fetchone()[0] or 0.0
        
    return jsonify({
        "total_submissions": total_submissions,
        "detection_patterns": detection_patterns,
        "total_appeals": total_appeals,
        "appeal_rate_percentage": round(appeal_rate, 2),
        "average_confidence_score": round(avg_confidence, 2)
    }), 200

if __name__ == "__main__":
    app.run(debug=True, port=5000)
