import os

from dotenv import load_dotenv
from groq import Groq


load_dotenv()

api_key = os.getenv("GROQ_API_KEY")

if not api_key:
    raise RuntimeError("GROQ_API_KEY is not configured.")

client = Groq(api_key=api_key)

GROQ_MODEL = "openai/gpt-oss-120b"


def generate_productivity_insight(
    risk_level: str,
    procrastination_score: int,
    total_tasks: int,
    total_postponements: int,
    overdue_tasks_count: int,
    detected_patterns: list[dict],
    postponed_tasks: list[dict],
) -> str:
    """
    Provide a complementary behavioral cause & action insight using Groq (GROQ_API_KEY).
    """
    if total_tasks == 0:
        return "Add your first tasks with due dates so the analyzer can identify your work patterns."

    if total_postponements == 0 and overdue_tasks_count == 0:
        return "You have zero delayed or postponed tasks right now. Keep maintaining realistic deadlines and steady momentum."

    pattern_summary = "; ".join(
        [f"{p['title']}: {p['description']}" for p in detected_patterns]
    ) or "General task delays"

    top_tasks = ", ".join(
        [
            f"\"{t['title']}\" (postponed {t['postponement_count']}x, priority {t['priority']})"
            for t in postponed_tasks[:5]
        ]
    )

    prompt = f"""
You are a behavioral productivity coach inside an AI Procrastination Analyzer app.
Analyze ONLY the user's real task data below. Do not invent any tasks or details.

Risk level: {risk_level} (score: {procrastination_score}/100)
Total tasks: {total_tasks}
Total postponements: {total_postponements}
Overdue pending tasks: {overdue_tasks_count}
Detected patterns: {pattern_summary}
Most affected tasks: {top_tasks if top_tasks else "None"}

In 2-3 concise, supportive sentences, explain the most likely behavioral cause behind these delays and give one concrete habit or strategy to break the cycle. Do not mention that you are an AI.
"""

    try:
        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
        )

        return response.choices[0].message.content.strip()

    except Exception as e:
        print(f"Groq request failed: {e}")
        return (
            "Repeatedly pushing deadlines often signals that a task feels too large or ambiguous to start. "
            "Try time-boxing just 10 minutes on the smallest piece of one delayed task today."
        )
