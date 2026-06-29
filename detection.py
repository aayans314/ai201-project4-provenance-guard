import os
import re
import math
from groq import Groq
from collections import Counter

# Initialize Groq client
client = Groq(api_key=os.environ.get("GROQ_API_KEY", ""))

def evaluate_llm(text):
    """
    Signal 1: LLM-based classification using Groq.
    Returns a score between 0.0 (Likely Human) and 1.0 (Likely AI).
    """
    if not client.api_key:
        print("Warning: GROQ_API_KEY not set. Mocking LLM score.")
        return 0.5  # Default to uncertain if no key
        
    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert AI detection system. Analyze the following text and determine if it is likely human-written or AI-generated based on semantic structure, predictability, and tone. Output ONLY a float between 0.0 and 1.0, where 0.0 means completely human-written and 1.0 means completely AI-generated. Do not output any other text."
                },
                {
                    "role": "user",
                    "content": text
                }
            ],
            temperature=0.1,
            max_tokens=10
        )
        score_str = response.choices[0].message.content.strip()
        # Extract first float found
        match = re.search(r"0\.\d+|1\.0|0|1", score_str)
        if match:
            return float(match.group())
        return 0.5
    except Exception as e:
        print(f"Groq API Error: {e}")
        return 0.5

def get_sentences(text):
    # Simple sentence tokenizer
    sentences = re.split(r'(?<=[.!?]) +', text)
    return [s for s in sentences if s.strip()]

def get_words(text):
    words = re.findall(r'\b\w+\b', text.lower())
    return words

def evaluate_stylometrics(text):
    """
    Signal 2: Stylometric heuristics.
    Combines Sentence Length Variance and Type-Token Ratio.
    Returns a score between 0.0 (Likely Human) and 1.0 (Likely AI).
    """
    sentences = get_sentences(text)
    words = get_words(text)
    
    if not words or not sentences:
        return 0.5

    # 1. Type-Token Ratio (TTR)
    # Higher TTR (diverse vocab) -> Human (lower score). Lower TTR -> AI (higher score).
    unique_words = set(words)
    ttr = len(unique_words) / len(words)
    
    # Map TTR to an AI score: Normal text TTR is around 0.4 to 0.7 for short snippets.
    # We will invert it: 1 - TTR. So a TTR of 0.8 (highly diverse) = 0.2 (human).
    ttr_score = max(0.0, min(1.0, 1.0 - ttr))

    # 2. Sentence Length Variance
    # AI tends to have consistent sentence lengths. Human text is more bursty.
    lengths = [len(get_words(s)) for s in sentences]
    mean_len = sum(lengths) / len(lengths)
    
    if len(lengths) > 1:
        variance = sum((l - mean_len) ** 2 for l in lengths) / len(lengths)
    else:
        variance = 0
        
    # If variance is low (< 10), it's highly uniform -> AI (1.0).
    # If variance is high (> 50), it's highly bursty -> Human (0.0).
    if variance < 10:
        var_score = 0.9
    elif variance > 50:
        var_score = 0.1
    else:
        # Scale between 10 and 50
        var_score = 1.0 - ((variance - 10) / 40)
        var_score = max(0.0, min(1.0, var_score))
        
    # Combine: AI writing often has low variance AND low TTR.
    combined_score = (ttr_score + var_score) / 2
    return round(combined_score, 2)

def evaluate_ngram(text):
    """
    Signal 3 (Stretch): N-gram repetitiveness.
    Counts repeating trigrams. AI often repeats structural phrases.
    Returns score 0.0 to 1.0.
    """
    words = get_words(text)
    if len(words) < 10:
        return 0.5
        
    trigrams = zip(words, words[1:], words[2:])
    trigram_counts = Counter(trigrams)
    
    # Calculate ratio of repeated trigrams
    total_trigrams = len(list(trigrams)) if 'trigrams' in locals() else len(words) - 2
    if total_trigrams <= 0:
        return 0.5
        
    repeated = sum(1 for count in trigram_counts.values() if count > 1)
    
    # A single repeated trigram in a short text is a strong AI signal
    repetition_ratio = repeated / max(1, len(trigram_counts))
    
    # Map to score
    score = repetition_ratio * 5.0 # Amplify the signal
    return max(0.0, min(1.0, round(score, 2)))

def get_confidence_score(text):
    """
    Ensemble detection of all three signals.
    """
    llm = evaluate_llm(text)
    stylo = evaluate_stylometrics(text)
    ngram = evaluate_ngram(text)
    
    # Weights: 50% LLM, 30% Stylometric, 20% N-gram
    final_score = (0.50 * llm) + (0.35 * stylo) + (0.20 * ngram)
    
    # Ensure it's bounded 0.0 to 1.0
    final_score = max(0.0, min(1.0, final_score))
    
    return {
        "final_score": round(final_score, 2),
        "signals": {
            "llm_score": round(llm, 2),
            "stylometric_score": round(stylo, 2),
            "ngram_score": round(ngram, 2)
        }
    }
