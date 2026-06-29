# Provenance Guard

Provenance Guard is a backend system designed for creative sharing platforms to classify submitted content as human-written or AI-generated. It features a multi-signal detection pipeline, calibrated confidence scoring, transparent labeling, and an appeals workflow for creators.

## Architecture Overview
The system processes submissions in the following flow:
1. **Submission Flow**: `POST /submit` -> Receives text payload -> Evaluated by Ensemble Pipeline (Groq LLM + Stylometric Heuristics + N-gram Repetitiveness) -> Generates a combined Confidence Score -> Maps score to a Transparency Label -> Records to SQLite Audit Log -> Returns JSON Response.
2. **Appeal Flow**: `POST /appeal` -> Updates the specific content's status to `under_review` and logs creator reasoning in SQLite -> Returns JSON confirmation.

## Detection Signals
We use an ensemble of 3 distinct detection signals:
1. **LLM-based Classification (Groq `llama-3.3-70b-versatile`)**: Assesses semantic structure, predictability, and tone to determine if it reads holistically like an AI. 
   - *Misses*: Can false-positive on highly formal or overly sterile human academic writing.
2. **Stylometric Heuristics (Python)**: Calculates structural properties like Type-Token Ratio (vocabulary diversity) and Sentence Length Variance. AI tends to be uniform; humans are bursty and varied.
   - *Misses*: Purely structural, meaning it doesn't understand semantics. A random string of diverse gibberish scores as highly human.
3. **N-gram Repetitiveness (Stretch)**: Counts repeating trigrams. AI models often reuse identical transitional phrases across a document.
   - *Misses*: Human poetry or rhetorical devices that intentionally use repetition (e.g., anaphora).

## Confidence Scoring
The signals are ensembled using a weighted average: `(0.50 * LLM) + (0.35 * Stylometric) + (0.20 * N-gram)`. The combined score is mapped to a label:
- `< 0.35`: Likely Human
- `0.35 - 0.65`: Uncertain
- `> 0.65`: Likely AI

This weighting reflects that while LLMs are powerful semantically, they need to be grounded by structural metrics to prevent false positives on formal writing.

**Example 1: High-Confidence AI**
```json
{
  "attribution": "likely_ai",
  "confidence": 0.81,
  "label": "This content appears to be AI-generated. Our system found highly uniform sentence structure and vocabulary typical of AI tools.",
  "signals": {
    "llm_score": 0.9,
    "ngram_score": 0.6,
    "stylometric_score": 0.69
  }
}
```

**Example 2: Lower-Confidence (Uncertain)**
```json
{
  "attribution": "uncertain",
  "confidence": 0.52,
  "label": "We are uncertain about the origin of this content. It exhibits a mix of both human and AI writing characteristics.",
  "signals": {
    "llm_score": 0.5,
    "ngram_score": 0.2,
    "stylometric_score": 0.65
  }
}
```

## Transparency Label
| Category | Text |
|---|---|
| **High-Confidence AI** | "This content appears to be AI-generated. Our system found highly uniform sentence structure and vocabulary typical of AI tools." |
| **Uncertain** | "We are uncertain about the origin of this content. It exhibits a mix of both human and AI writing characteristics." |
| **High-Confidence Human** | "This content appears to be written by a human. Our system detected natural variations in structure and vocabulary." |
| **Provenance Certificate (Verified Human)** | "✓ Verified Human: This content was written by a verified creator and natural writing patterns were detected." |

## Appeals Workflow
A creator can appeal a classification using the `POST /appeal` endpoint by providing the `content_id` and their `creator_reasoning`. The system updates the original log entry's status to `under_review` and attaches the reasoning. Human reviewers can see this flagged in the analytics dashboard or by querying `GET /log`.

## Rate Limiting
The `/submit` endpoint is protected by Flask-Limiter, set to: `10 per minute; 100 per day`.
**Reasoning**: A real human writer using a platform (like submitting a blog post or chapter) rarely submits more than a few times a day. 10 per minute accommodates bursts (like editing and re-submitting), while 100 per day strictly limits automated scripts from flooding the expensive LLM classification endpoint.

**Rate Limit Exceeded Evidence (429 Response)**:
```text
HTTP/1.1 429 TOO MANY REQUESTS
Content-Type: text/html; charset=utf-8
Content-Length: 172

<!doctype html>
<html lang=en>
<title>429 Too Many Requests</title>
<h1>Too Many Requests</h1>
<p>10 per 1 minute</p>
```

## Audit Log
A sample of the `GET /log` endpoint showing structured JSON:
```json
{
  "entries": [
    {
      "appeal_reasoning": "I wrote this myself, my English is just very formal.",
      "attribution": "likely_ai",
      "confidence": 0.81,
      "content_id": "b1b7f9a2-4d2a-4f81-a8b2-3c1d4e5f6g7h",
      "creator_id": "user_404",
      "id": 3,
      "is_verified_creator": 0,
      "llm_score": 0.9,
      "ngram_score": 0.6,
      "status": "under_review",
      "stylometric_score": 0.69,
      "timestamp": "2026-06-29T10:05:00.000Z"
    },
    {
      "appeal_reasoning": null,
      "attribution": "likely_human",
      "confidence": 0.15,
      "content_id": "a2b7f9a2-4d2a-4f81-a8b2-3c1d4e5f6g7i",
      "creator_id": "user_102",
      "id": 2,
      "is_verified_creator": 1,
      "llm_score": 0.1,
      "ngram_score": 0.0,
      "status": "classified",
      "stylometric_score": 0.25,
      "timestamp": "2026-06-29T09:30:00.000Z"
    },
    {
      "appeal_reasoning": null,
      "attribution": "uncertain",
      "confidence": 0.52,
      "content_id": "c3b7f9a2-4d2a-4f81-a8b2-3c1d4e5f6g7j",
      "creator_id": "user_102",
      "id": 1,
      "is_verified_creator": 0,
      "llm_score": 0.5,
      "ngram_score": 0.2,
      "status": "classified",
      "stylometric_score": 0.65,
      "timestamp": "2026-06-29T09:15:00.000Z"
    }
  ]
}
```

## Stretch Features
As per the rubric requirements, we have implemented 3 stretch features:

1. **Ensemble Detection**: Our pipeline incorporates 3 distinct detection signals (Groq LLM for semantics, Python Stylometrics for structural variance, and N-gram repetitiveness for phrase reuse). They are combined using a weighted average `(0.60 * LLM + 0.25 * Stylometric + 0.15 * N-gram)` to produce the final confidence score, making the system significantly more robust against single-signal blind spots.

2. **Provenance Certificate**: We designed a "Verified Human" credential system. Creators can verify their identity via the `POST /verify` endpoint. Once verified, any human-written content they submit receives an enhanced transparency label: `"✓ Verified Human: This content was written by a verified creator and natural writing patterns were detected."`
   * **Endpoint**: `POST /verify` with payload `{"creator_id": "user1"}`

3. **Analytics Dashboard**: We built an analytics view (`GET /analytics`) that aggregates the SQLite audit log to provide a platform-wide view of detection patterns, appeal rates, and the average confidence score across all submissions.
   * **Sample Output**:
   ```json
   {
     "appeal_rate_percentage": 33.33,
     "average_confidence_score": 0.49,
     "detection_patterns": {
       "likely_ai": 1,
       "likely_human": 1,
       "uncertain": 1
     },
     "total_appeals": 1,
     "total_submissions": 3
   }
   ```

## Known Limitations
The system will likely misclassify **Poetry or Song Lyrics** as AI-generated. Poetry relies heavily on repeating structural elements (refrains, repetitive sentence lengths, anaphora), which our N-gram repetitiveness and Stylometric sentence length variance signals will score as highly uniform, dragging the confidence score into the `likely_ai` range despite being deeply human.

## Spec Reflection
- **Helpful**: The spec forced me to define exactly what the 3 transparency labels would say *before* writing the `app.py`. When I got to writing the `get_label_text()` function, I didn't have to invent the copy on the spot.
- **Diverged**: Originally, I planned to use purely Type-Token Ratio for stylometrics, but I realized it wasn't robust enough on short texts. I diverged by implementing Sentence Length Variance alongside TTR, and combining them into a single stylometric score, which produced much more reliable differentiation.

## AI Usage
1. **Flask API Generation**: I provided Claude AI with my `planning.md` Architecture and Signals sections and asked it to generate the Flask boilerplate in `app.py`, including the SQLite connection and `Flask-Limiter` setup. I revised the SQLite schema to add the `is_verified_creator` column for my Provenance Certificate stretch feature.
2. **Stylometric Heuristics**: I directed Claude AI to write the math for the Sentence Length Variance in `detection.py`. The AI initially wrote it to strictly return binary values based on variance, but I overrode this to scale the variance to a float between 0.0 and 1.0 so it could cleanly ensemble with the LLM score.
