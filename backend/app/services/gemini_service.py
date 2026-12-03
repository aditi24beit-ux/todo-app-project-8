import json
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types


load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise RuntimeError("GEMINI_API_KEY is not configured.")

client = genai.Client(
    api_key=api_key,
    http_options=types.HttpOptions(timeout=15000),
)

GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3-flash-preview",
)


def generate_procrastination_insight(
    risk_level: str,
    procrastination_score: int,
    total_tasks: int,
    total_postponements: int,
    overdue_tasks_count: int,
    repeatedly_postponed_count: int,
    detected_patterns: list[dict],
    postponed_tasks: list[dict],
) -> dict:
    """
    Analyze detected procrastination patterns and delayed/postponed tasks
    using Gemini (gemini-3.1-flash-lite) and return structured causes and insights.
    """
    if total_tasks == 0:
        return {
            "summary": "No tasks have been created yet. Add your first tasks with realistic due dates to start tracking completion and postponement patterns.",
            "possible_causes": [],
            "recommendations": [
                "Create 1-3 concrete tasks with clear titles and realistic due dates."
            ],
        }

    if total_postponements == 0 and overdue_tasks_count == 0:
        return {
            "summary": "No delayed or postponed tasks detected so far. Your current schedule and task follow-through look consistent.",
            "possible_causes": [],
            "recommendations": [
                "Keep breaking larger goals into manageable steps with realistic deadlines."
            ],
        }

    pattern_lines = "\n".join(
        [
            f"- {p['title']} (severity: {p['severity']}): {p['description']}"
            for p in detected_patterns
        ]
    )

    task_lines = "\n".join(
        [
            (
                f"- \"{t['title']}\" | priority: {t['priority']} | status: {t['status']} | "
                f"postponed: {t['postponement_count']}x | total days pushed: {t['total_days_pushed']} | "
                f"overdue: {'yes (' + str(t['days_overdue']) + 'd)' if t['is_overdue'] else 'no'}"
            )
            for t in postponed_tasks[:12]
        ]
    )

    prompt = f"""
You are a behavioral productivity analyst inside a To-Do & AI Procrastination Analyzer app.
Analyze ONLY the real user data below. Do not invent tasks or events not listed.

Summary metrics:
- Risk level: {risk_level} (score: {procrastination_score}/100)
- Total tasks: {total_tasks}
- Total postponements: {total_postponements}
- Repeatedly postponed tasks (2+ times): {repeatedly_postponed_count}
- Overdue pending tasks: {overdue_tasks_count}

Detected patterns:
{pattern_lines if pattern_lines else "None"}

Delayed or postponed tasks:
{task_lines if task_lines else "None"}

Return a valid JSON object with this exact structure:
{{
  "summary": "2-3 supportive, specific sentences summarizing the user's delay/postponement pattern and what stands out.",
  "possible_causes": [
    {{
      "cause": "Short cause title (e.g., Task Ambiguity or Overwhelm)",
      "explanation": "1-2 sentences explaining why this cause likely applies based on the specific tasks/patterns above."
    }}
  ],
  "recommendations": [
    "Concrete, practical action step referencing the user's actual tasks or pattern."
  ]
}}

Provide 2 to 3 possible_causes and 2 to 3 recommendations. Be supportive, practical, and non-judgmental.
"""

    try:
        response = None
        last_error = None
        for model_name in GEMINI_FALLBACK_MODELS:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                    ),
                )
                break
            except Exception as exc:
                last_error = exc
        if response is None:
            raise last_error if last_error is not None else RuntimeError("Gemini request failed.")
        raw_text = (response.text or "").strip()
        parsed = json.loads(raw_text)

        summary = str(parsed.get("summary", "")).strip()
        possible_causes = [
            {
                "cause": str(item.get("cause", "")).strip(),
                "explanation": str(item.get("explanation", "")).strip(),
            }
            for item in parsed.get("possible_causes", [])
            if isinstance(item, dict) and item.get("cause")
        ]
        recommendations = [
            str(r).strip()
            for r in parsed.get("recommendations", [])
            if str(r).strip()
        ]

        if not summary:
            summary = raw_text

        return {
            "summary": summary,
            "possible_causes": possible_causes,
            "recommendations": recommendations,
        }

    except Exception as e:
        print(f"Gemini request failed: {e}")
        return {
            "summary": (
                "Some tasks are being delayed or repeatedly rescheduled. "
                "Breaking them into smaller, concrete first steps can reduce friction."
            ),
            "possible_causes": [
                {
                    "cause": "Scope or Clarity Friction",
                    "explanation": "Tasks that feel broad or unclear often get pushed back when it is hard to see the immediate next action.",
                }
            ],
            "recommendations": [
                "Pick one delayed task and define a 10-minute starter step.",
                "Review due dates to ensure they match your actual weekly capacity.",
            ],
        }
