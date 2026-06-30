import os
import json
import datetime
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

# Configure the Gemini API key
api_key = os.getenv("GEMINI_API_KEY")
if api_key:
    genai.configure(api_key=api_key)

def is_ai_enabled():
    """Returns True if the Gemini API key is configured."""
    return bool(api_key)

def fallback_prioritize(tasks, current_time):
    """
    Fallback prioritization algorithm based on heuristics when Gemini API is unavailable.
    Prioritizes tasks by deadline proximity and duration.
    """
    priorities = []
    for task in tasks:
        # Default fallback values
        score = 30
        rank = 'low'
        reason = "Heuristic fallback: Try tackling this task when you have a free moment."
        
        # Calculate time delta if deadline exists
        if task.get('deadline'):
            try:
                deadline_dt = datetime.datetime.fromisoformat(task['deadline'])
                time_left = deadline_dt - current_time
                hours_left = time_left.total_seconds() / 3600.0
                
                duration = task.get('estimated_duration') or 30
                
                if hours_left < 0:
                    score = 95
                    rank = 'high'
                    reason = f"Overdue! This was due {abs(hours_left):.1f} hours ago. Needs immediate attention."
                elif hours_left <= 3:
                    score = 90
                    rank = 'high'
                    reason = f"Extremely urgent! Due in {hours_left:.1f} hours. Block everything else and finish this."
                elif hours_left <= 12:
                    score = 75
                    rank = 'high'
                    reason = f"Highly urgent. Due in {hours_left:.1f} hours. Recommended to work on this next."
                elif hours_left <= 24:
                    score = 60
                    rank = 'medium'
                    reason = f"Due within 24 hours. Start budgeting time for this {duration}-minute task."
                elif hours_left <= 48:
                    score = 45
                    rank = 'medium'
                    reason = f"Due in 2 days. Keep it on your radar."
                else:
                    score = 30
                    rank = 'low'
                    reason = f"Due in {hours_left/24.0:.1f} days. Plenty of time to complete."
            except Exception as e:
                # Logging fallback parse error
                reason = "Heuristic fallback: Deadline format could not be parsed."
        else:
            # No deadline, prioritize by duration
            duration = task.get('estimated_duration') or 0
            if duration > 120:
                score = 50
                rank = 'medium'
                reason = f"Large task ({duration} mins) with no deadline. Break this down to make progress."
            else:
                score = 25
                rank = 'low'
                reason = "No deadline and quick duration. Complete this in between major tasks."
                
        priorities.append({
            'id': task['id'],
            'priority_score': score,
            'urgency_rank': rank,
            'ai_reason': reason
        })
    return priorities

def prioritize_tasks_with_ai(tasks, current_time_str):
    """
    Asks Gemini to prioritize pending tasks based on deadline, duration, and metadata.
    """
    if not tasks:
        return []
        
    if not is_ai_enabled():
        # Use local datetime parsing for fallback
        try:
            current_time = datetime.datetime.fromisoformat(current_time_str)
        except Exception:
            current_time = datetime.datetime.now()
        return fallback_prioritize(tasks, current_time)

    # Prepare inputs for prompt
    tasks_subset = []
    for t in tasks:
        tasks_subset.append({
            "id": t["id"],
            "title": t["title"],
            "description": t.get("description") or "",
            "deadline": t.get("deadline") or "None",
            "estimated_duration": t.get("estimated_duration") or 30,
            "category": t.get("category") or "General"
        })

    prompt = f"""
You are 'The Last-Minute Life Saver' AI productivity companion.
Your job is to analyze the user's pending tasks and prioritize them.

Current Date and Time: {current_time_str}
List of pending tasks to prioritize:
{json.dumps(tasks_subset, indent=2)}

Please evaluate each task and assign:
1. "priority_score": A value from 1 to 100 representing how urgently they need to start/work on this task right now. A high score means a looming deadline or a large duration relative to the time remaining. An overdue task should be close to 100.
2. "urgency_rank": "high", "medium", or "low".
3. "ai_reason": A short, supportive, and action-oriented explanation (max 2 sentences) on why this task is ranked this way and a quick tip on how to tackle it.

You MUST return your output as a valid JSON object matching this schema:
{{
  "priorities": [
    {{
      "id": <task_id>,
      "priority_score": <score_1_to_100>,
      "urgency_rank": "<high|medium|low>",
      "ai_reason": "<motivation_and_tip>"
    }},
    ...
  ]
}}

Ensure only the valid JSON is returned in the response.
"""

    try:
        model = genai.GenerativeModel('gemini-2.5-flash')
        response = model.generate_content(
            prompt,
            generation_config={"response_mime_type": "application/json"}
        )
        
        data = json.loads(response.text.strip())
        return data.get("priorities", [])
    except Exception as e:
        print(f"Error in Gemini prioritization API: {e}. Falling back to heuristics.")
        try:
            current_time = datetime.datetime.fromisoformat(current_time_str)
        except Exception:
            current_time = datetime.datetime.now()
        return fallback_prioritize(tasks, current_time)

def generate_recommendations_with_ai(tasks, habits, goals, current_time_str):
    """
    Generates a personalized productivity coach recommendation based on current user state.
    """
    if not is_ai_enabled():
        return (
            "### 🚨 Gemini API Key Not Configured\n\n"
            "To unlock personalized AI productivity coaching and smart prioritizations, "
            "please add your **Gemini API Key** to the `.env` file at the root of the project.\n\n"
            "**Quick Rescue Strategy (Fallback):**\n"
            "1. **Eat the frog**: Pick your task with the closest deadline or the largest duration and focus on it for 25 minutes using the Pomodoro technique.\n"
            "2. **Habit stacking**: Connect a small habit (like drinking a glass of water) with checking off your first task.\n"
            "3. **Define a small win**: Completing even one 10-minute task today creates positive momentum."
        )

    # Format the inputs for context
    tasks_info = []
    for t in tasks:
        tasks_info.append(
            f"- {t['title']} (Due: {t.get('deadline') or 'None'}, Priority Score: {t.get('priority_score') or 'N/A'}, Category: {t.get('category') or 'General'})"
        )
    
    habits_info = []
    for h in habits:
        habits_info.append(
            f"- {h['name']} ({h['frequency']}, Current Streak: {h['streak']} days, Last Completed: {h.get('last_completed') or 'Never'})"
        )

    goals_info = []
    for g in goals:
        goals_info.append(
            f"- {g['title']} (Progress: {g['progress']}%, Status: {g['status']}, Target Date: {g.get('target_date') or 'None'})"
        )

    prompt = f"""
You are 'The Last-Minute Life Saver' AI productivity coach.
Analyze the user's current situation:
- Current Time: {current_time_str}
- Pending Tasks:\n{chr(10).join(tasks_info) if tasks_info else "No pending tasks."}
- Habits Tracking:\n{chr(10).join(habits_info) if habits_info else "No habits configured."}
- Long-term Goals:\n{chr(10).join(goals_info) if goals_info else "No goals configured."}

Provide a highly personalized, encouraging, and action-oriented "rescue strategy" for the rest of today.
Make it concise (under 200 words). Include:
1. **Focus Recommendation**: What should they focus on first based on task deadlines?
2. **Rescue Actions**: 1-2 rapid 5-10 minute wins they can complete right now to gain momentum.
3. **Habit/Goal Check**: A brief reminder connecting their habits or goals to their tasks.
4. **Life Saver Encouragement**: A brief motivational closing line.

Format in beautiful Markdown with clean emoji usage.
"""

    try:
        model = genai.GenerativeModel('gemini-2.5-flash')
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        print(f"Error in Gemini recommendation API: {e}")
        # Inject the exact error variable (e) into the UI output
        return (
            "### ⚠️ Could Not Fetch AI Recommendations\n\n"
            f"**Exact Google API Error:** `{str(e)}`\n\n"
            "**Generic Rescue Tip:**\n"
            "- Filter your tasks to show only high priority ones.\n"
            "- Start a timer for 15 minutes and focus entirely on the first high priority task without checking your phone."
        )
