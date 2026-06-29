# Provenance Guard: Planning Document

## 1. Detection Signals

We are implementing an ensemble of **3 distinct signals** to capture genuinely different properties of the submitted text:

1. **LLM-based Classification (Groq)**: This signal uses `llama-3.3-70b-versatile` to semantically assess whether the text reads as human or AI-generated. It looks for holistic hallmarks like predictable transitions, lack of personal grounding, or unnaturally sterile tone.
   - *Output*: A float score between 0.0 (Likely Human) and 1.0 (Likely AI).
   - *Blind spot*: Struggles with heavily edited human text or highly formal/academic human writing, as it may sound "too perfect" to the model.

2. **Stylometric Heuristics**: Computes measurable structural properties. Specifically, it combines Type-Token Ratio (vocabulary diversity) and Sentence Length Variance. AI text tends to have uniform sentence lengths and standard vocabulary, while human text exhibits burstiness (variable sentence lengths) and more unique vocabulary variations.
   - *Output*: A float score between 0.0 (Likely Human) and 1.0 (Likely AI) normalized from raw variance and TTR values.
   - *Blind spot*: Cannot understand the semantic meaning. A random string of diverse gibberish would score as highly human.

3. **N-gram Repetitiveness (Stretch)**: Measures the recurrence of specific multi-word phrases (e.g., "It is important to note"). AI models often reuse transitional phrases. 
   - *Output*: A float score between 0.0 and 1.0.
   - *Blind spot*: Struggles with human poetry or rhetorical devices that intentionally use repetition (e.g., anaphora).

## 2. Uncertainty Representation

The final confidence score is a weighted ensemble of the three signals:
`Combined Score = (0.50 * LLM) + (0.35 * Stylometric) + (0.15 * N-gram)`

A combined score of 0.6 means the system detects some AI characteristics (perhaps uniform structure and common AI transitions) but not enough to be definitive. We map these scores to the following thresholds:
- `< 0.35`: **Likely Human-Written**
- `0.35 to 0.65`: **Uncertain / Mixed**
- `> 0.65`: **Likely AI-Generated**

This ensures we acknowledge uncertainty rather than forcing binary classifications at 0.5.

## 3. Transparency Label Design

The label will vary depending on the confidence score thresholds defined above. 

| Category | Text |
|---|---|
| **High-Confidence AI** | "This content appears to be AI-generated. Our system found highly uniform sentence structure and vocabulary typical of AI tools." |
| **Uncertain** | "We are uncertain about the origin of this content. It exhibits a mix of both human and AI writing characteristics." |
| **High-Confidence Human** | "This content appears to be written by a human. Our system detected natural variations in structure and vocabulary." |

*Note: For the Provenance Certificate stretch feature, users who verify their identity will receive an enhanced human label.*

## 4. Appeals Workflow

- **Who can appeal**: Any creator whose submitted work was classified.
- **Information provided**: The `content_id` of the original submission and a `creator_reasoning` text field explaining why the classification is incorrect.
- **System action**: The `POST /appeal` endpoint updates the `status` of the corresponding entry in the audit log (SQLite database) to `"under review"` and records the `appeal_reasoning`.
- **Human reviewer view**: A reviewer querying the `/log` or analytics dashboard would see the contested classification, the original signal scores, the confidence score, and the creator's written reasoning, flagged as `under review`.

## 5. Anticipated Edge Cases

1. **Poetry or Lyrical Prose**: Human poetry often uses repetitive sentence lengths and refrains. Our stylometric and N-gram signals might misinterpret this intentional repetition as AI uniformity, leading to a false positive.
2. **Academic or Technical Papers**: Highly formal human writing often avoids contractions, uses standardized vocabulary, and follows rigid paragraph structures. The LLM signal might interpret this generic, sterile tone as AI-generated.

## 6. Stretch Features

To exceed the core requirements, we will implement the following 3 stretch features:
1. **Ensemble Detection**: Instead of just 2 signals, we will implement 3 independent signals (Groq LLM, Stylometric Heuristics, and N-gram Repetitiveness) and ensemble them with a weighted average `(0.60 * LLM + 0.25 * Stylometric + 0.15 * N-gram)` to produce a robust final score.
2. **Provenance Certificate**: We will build a `POST /verify` endpoint to allow creators to verify their identity (mocked OAuth/ID). Once verified, any human-written content they submit (`confidence < 0.35`) will receive an enhanced "Verified Human" Transparency Label.
3. **Analytics Dashboard**: We will build a `GET /analytics` endpoint that aggregates the SQLite audit log to show platform-wide detection patterns, appeal rates, and average confidence scores.

## Architecture

**Submission Flow:**
`POST /submit` -> Signal 1 (LLM) & Signal 2 (Stylometric) & Signal 3 (N-gram) -> Confidence Scoring -> Transparency Label generation -> Audit Log (SQLite) -> JSON Response

**Appeal Flow:**
`POST /appeal` -> Update status in Database -> Audit Log update -> JSON Response

```text
       +-------------------+
       |   POST /submit    |
       +---------+---------+
                 |
        +--------v--------+
        |  Text Payload   |
        +--------+--------+
                 |
   +-------------+-------------+
   |             |             |
+--v--+       +--v--+       +--v--+
| LLM |       |Stylo|       |Ngram|
+--+--+       +--+--+       +--+--+
   |             |             |
   +------> +----v----+ <------+
            | Scoring |
            +----+----+
                 |
         +-------v--------+
         | Label Generator|
         +-------+--------+
                 |
            +----v----+        +-----------------+
            | Database| <------|  POST /appeal   |
            +----+----+        +-----------------+
                 |
        +--------v--------+
        |  JSON Response  |
        +-----------------+
```

## AI Tool Plan

- **M3 (submission endpoint + first signal)**: I will provide the AI (Claude) with the "Detection Signals" section and the architecture diagram. I will ask it to generate the Flask app skeleton, SQLite setup, and the Groq LLM signal function. I will verify by running a curl POST request to ensure the LLM score is logged and returned correctly.
- **M4 (second signal + confidence scoring)**: I will provide the AI with the "Uncertainty Representation" and "Detection Signals" sections. I will ask it to implement the Stylometric and N-gram heuristics in Python, and the ensemble scoring logic. I will verify by running 4 distinct examples (Clear AI, Clear Human, Borderline) and verifying the scores map correctly.
- **M5 (production layer)**: I will provide the "Transparency Label Design", "Appeals Workflow", and "Architecture" sections. I will ask it to build the label generation logic, `/appeal` endpoint, and integrate Flask-Limiter for rate limiting. I will verify by hitting the rate limit with a loop and submitting an appeal to verify the database updates.
