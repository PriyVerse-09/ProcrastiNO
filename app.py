import os
import datetime
from flask import Flask, request, jsonify, render_template
from dotenv import load_dotenv

# Import database and AI modules
from database import init_db, get_db_connection
from ai_helper import prioritize_tasks_with_ai, generate_recommendations_with_ai, is_ai_enabled

load_dotenv()

app = Flask(__name__, template_folder='templates', static_folder='static')
app.config['SECRET_KEY'] = os.getenv("SECRET_KEY", "last-minute-lifesaver-key-123")

def recalculate_streak(conn, habit_id, reference_date_str):
    """
    Calculates the current streak for a habit relative to a local reference date (today).
    A streak increments if logs exist on consecutive dates ending in either today or yesterday.
    """
    cursor = conn.cursor()
    cursor.execute(
        "SELECT completed_date FROM habit_logs WHERE habit_id = ? ORDER BY completed_date DESC",
        (habit_id,)
    )
    logs = cursor.fetchall()
    completed_dates = {row['completed_date'] for row in logs}
    
    if not completed_dates:
        return 0, None
        
    try:
        ref_date = datetime.date.fromisoformat(reference_date_str)
    except ValueError:
        ref_date = datetime.date.today()
        
    streak = 0
    today_str = ref_date.isoformat()
    yesterday_str = (ref_date - datetime.timedelta(days=1)).isoformat()
    
    if today_str in completed_dates:
        check_date = ref_date
    elif yesterday_str in completed_dates:
        check_date = ref_date - datetime.timedelta(days=1)
    else:
        # Streak is broken, but we still want to keep last_completed date
        last_completed = max(completed_dates) if completed_dates else None
        return 0, last_completed

    while True:
        check_str = check_date.isoformat()
        if check_str in completed_dates:
            streak += 1
            check_date -= datetime.timedelta(days=1)
        else:
            break
            
    last_completed = max(completed_dates)
    return streak, last_completed

# Front-end main route
@app.route('/')
def index():
    return render_template('index.html')

# TASKS API
@app.route('/api/tasks', methods=['GET'])
def get_tasks():
    conn = get_db_connection()
    cursor = conn.cursor()
    # Sort pending tasks by urgency/priority score, completed tasks go to the bottom
    cursor.execute('''
        SELECT * FROM tasks 
        ORDER BY 
            CASE WHEN status = 'pending' THEN 0 ELSE 1 END,
            CASE urgency_rank 
                WHEN 'high' THEN 1 
                WHEN 'medium' THEN 2 
                WHEN 'low' THEN 3 
                ELSE 4 
            END,
            priority_score DESC,
            created_at DESC
    ''')
    rows = cursor.fetchall()
    tasks = [dict(row) for row in rows]
    conn.close()
    return jsonify(tasks)

@app.route('/api/tasks', methods=['POST'])
def add_task():
    data = request.json or {}
    title = data.get('title')
    if not title:
        return jsonify({'error': 'Title is required'}), 400
        
    description = data.get('description', '')
    deadline = data.get('deadline') # expects 'YYYY-MM-DDTHH:MM' or None
    estimated_duration = data.get('estimated_duration', 30)
    category = data.get('category', 'General')
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO tasks (title, description, deadline, estimated_duration, category)
        VALUES (?, ?, ?, ?, ?)
    ''', (title, description, deadline, estimated_duration, category))
    conn.commit()
    task_id = cursor.lastrowid
    conn.close()
    
    return jsonify({'message': 'Task created', 'id': task_id}), 201

@app.route('/api/tasks/<int:task_id>', methods=['PUT'])
def update_task(task_id):
    data = request.json or {}
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if task exists
    cursor.execute('SELECT * FROM tasks WHERE id = ?', (task_id,))
    task = cursor.fetchone()
    if not task:
        conn.close()
        return jsonify({'error': 'Task not found'}), 404
        
    # Get values from JSON, falling back to existing DB values
    title = data.get('title', task['title'])
    description = data.get('description', task['description'])
    deadline = data.get('deadline', task['deadline'])
    estimated_duration = data.get('estimated_duration', task['estimated_duration'])
    category = data.get('category', task['category'])
    status = data.get('status', task['status'])
    priority_score = data.get('priority_score', task['priority_score'])
    urgency_rank = data.get('urgency_rank', task['urgency_rank'])
    ai_reason = data.get('ai_reason', task['ai_reason'])
    
    cursor.execute('''
        UPDATE tasks 
        SET title = ?, description = ?, deadline = ?, estimated_duration = ?, 
            category = ?, status = ?, priority_score = ?, urgency_rank = ?, ai_reason = ?
        WHERE id = ?
    ''', (title, description, deadline, estimated_duration, category, status, priority_score, urgency_rank, ai_reason, task_id))
    conn.commit()
    conn.close()
    
    return jsonify({'message': 'Task updated'})

@app.route('/api/tasks/<int:task_id>', methods=['DELETE'])
def delete_task(task_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM tasks WHERE id = ?', (task_id,))
    conn.commit()
    conn.close()
    return jsonify({'message': 'Task deleted'})

@app.route('/api/tasks/prioritize', methods=['POST'])
def prioritize_tasks():
    data = request.json or {}
    current_time_str = data.get('current_time')
    if not current_time_str:
        current_time_str = datetime.datetime.now().isoformat()
        
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get all pending tasks to prioritize
    cursor.execute("SELECT * FROM tasks WHERE status = 'pending'")
    pending_rows = cursor.fetchall()
    pending_tasks = [dict(row) for row in pending_rows]
    
    if not pending_tasks:
        conn.close()
        return jsonify({'message': 'No pending tasks to prioritize', 'tasks': []})
        
    priorities = prioritize_tasks_with_ai(pending_tasks, current_time_str)
    
    # Update each prioritized task in the database
    for p in priorities:
        cursor.execute('''
            UPDATE tasks 
            SET priority_score = ?, urgency_rank = ?, ai_reason = ?
            WHERE id = ? AND status = 'pending'
        ''', (p.get('priority_score', 0), p.get('urgency_rank', 'none'), p.get('ai_reason'), p.get('id')))
        
    conn.commit()
    
    # Return all tasks sorted
    cursor.execute('''
        SELECT * FROM tasks 
        ORDER BY 
            CASE WHEN status = 'pending' THEN 0 ELSE 1 END,
            CASE urgency_rank 
                WHEN 'high' THEN 1 
                WHEN 'medium' THEN 2 
                WHEN 'low' THEN 3 
                ELSE 4 
            END,
            priority_score DESC,
            created_at DESC
    ''')
    all_rows = cursor.fetchall()
    all_tasks = [dict(row) for row in all_rows]
    conn.close()
    
    return jsonify({
        'message': 'Tasks prioritized successfully',
        'tasks': all_tasks,
        'ai_enabled': is_ai_enabled()
    })

# HABITS API
@app.route('/api/habits', methods=['GET'])
def get_habits():
    local_date = request.args.get('date') # expects YYYY-MM-DD
    if not local_date:
        local_date = datetime.date.today().isoformat()
        
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Retrieve all habits and check if they are completed for this local date
    cursor.execute('''
        SELECT h.*, 
               EXISTS(SELECT 1 FROM habit_logs hl WHERE hl.habit_id = h.id AND hl.completed_date = ?) as completed_today
        FROM habits h
        ORDER BY h.created_at DESC
    ''', (local_date,))
    
    rows = cursor.fetchall()
    habits = []
    for row in rows:
        h_dict = dict(row)
        # Convert sqlite boolean check (0/1) to true/false
        h_dict['completed_today'] = bool(h_dict['completed_today'])
        habits.append(h_dict)
        
    conn.close()
    return jsonify(habits)

@app.route('/api/habits', methods=['POST'])
def add_habit():
    data = request.json or {}
    name = data.get('name')
    if not name:
        return jsonify({'error': 'Name is required'}), 400
        
    frequency = data.get('frequency', 'daily')
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO habits (name, frequency, streak)
        VALUES (?, ?, 0)
    ''', (name, frequency))
    conn.commit()
    habit_id = cursor.lastrowid
    conn.close()
    
    return jsonify({'message': 'Habit created', 'id': habit_id}), 201

@app.route('/api/habits/<int:habit_id>/toggle', methods=['POST'])
def toggle_habit(habit_id):
    data = request.json or {}
    local_date = data.get('date') # expects YYYY-MM-DD
    if not local_date:
        local_date = datetime.date.today().isoformat()
        
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if habit exists
    cursor.execute("SELECT * FROM habits WHERE id = ?", (habit_id,))
    habit = cursor.fetchone()
    if not habit:
        conn.close()
        return jsonify({'error': 'Habit not found'}), 404
        
    # Check if completion log exists for this date
    cursor.execute("SELECT * FROM habit_logs WHERE habit_id = ? AND completed_date = ?", (habit_id, local_date))
    log = cursor.fetchone()
    
    if log:
        # Delete completion log
        cursor.execute("DELETE FROM habit_logs WHERE habit_id = ? AND completed_date = ?", (habit_id, local_date))
        action = 'uncompleted'
    else:
        # Insert completion log
        cursor.execute("INSERT OR IGNORE INTO habit_logs (habit_id, completed_date) VALUES (?, ?)", (habit_id, local_date))
        action = 'completed'
        
    conn.commit()
    
    # Recalculate streak and last completed date
    streak, last_completed = recalculate_streak(conn, habit_id, local_date)
    
    # Update habits table
    cursor.execute(
        "UPDATE habits SET streak = ?, last_completed = ? WHERE id = ?",
        (streak, last_completed, habit_id)
    )
    conn.commit()
    
    # Return updated state
    cursor.execute('''
        SELECT h.*, 
               EXISTS(SELECT 1 FROM habit_logs hl WHERE hl.habit_id = h.id AND hl.completed_date = ?) as completed_today
        FROM habits h WHERE h.id = ?
    ''', (local_date, habit_id))
    updated_row = cursor.fetchone()
    conn.close()
    
    result = dict(updated_row)
    result['completed_today'] = bool(result['completed_today'])
    
    return jsonify({
        'message': f'Habit marked as {action}',
        'habit': result
    })

@app.route('/api/habits/<int:habit_id>', methods=['DELETE'])
def delete_habit(habit_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    # Cascade delete logs automatically due to table constraint
    cursor.execute('DELETE FROM habits WHERE id = ?', (habit_id,))
    conn.commit()
    conn.close()
    return jsonify({'message': 'Habit deleted'})

# GOALS API
@app.route('/api/goals', methods=['GET'])
def get_goals():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM goals ORDER BY created_at DESC')
    rows = cursor.fetchall()
    goals = [dict(row) for row in rows]
    conn.close()
    return jsonify(goals)

@app.route('/api/goals', methods=['POST'])
def add_goal():
    data = request.json or {}
    title = data.get('title')
    if not title:
        return jsonify({'error': 'Title is required'}), 400
        
    target_date = data.get('target_date') # expects YYYY-MM-DD or None
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO goals (title, target_date, progress, status)
        VALUES (?, ?, 0, 'active')
    ''', (title, target_date))
    conn.commit()
    goal_id = cursor.lastrowid
    conn.close()
    
    return jsonify({'message': 'Goal created', 'id': goal_id}), 201

@app.route('/api/goals/<int:goal_id>', methods=['PUT'])
def update_goal(goal_id):
    data = request.json or {}
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if goal exists
    cursor.execute('SELECT * FROM goals WHERE id = ?', (goal_id,))
    goal = cursor.fetchone()
    if not goal:
        conn.close()
        return jsonify({'error': 'Goal not found'}), 404
        
    title = data.get('title', goal['title'])
    target_date = data.get('target_date', goal['target_date'])
    progress = data.get('progress', goal['progress'])
    status = data.get('status', goal['status'])
    
    # Keep status updated according to progress
    if int(progress) >= 100:
        progress = 100
        status = 'completed'
    elif progress < 100 and status == 'completed':
        status = 'active'
        
    cursor.execute('''
        UPDATE goals 
        SET title = ?, target_date = ?, progress = ?, status = ?
        WHERE id = ?
    ''', (title, target_date, progress, status, goal_id))
    conn.commit()
    conn.close()
    
    return jsonify({'message': 'Goal updated'})

@app.route('/api/goals/<int:goal_id>', methods=['DELETE'])
def delete_goal(goal_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM goals WHERE id = ?', (goal_id,))
    conn.commit()
    conn.close()
    return jsonify({'message': 'Goal deleted'})

# AI RECOMMENDATIONS API
@app.route('/api/recommendations', methods=['POST'])
def get_recommendations():
    data = request.json or {}
    current_time_str = data.get('current_time')
    if not current_time_str:
        current_time_str = datetime.datetime.now().isoformat()
        
    # Format current date for habits completion context
    try:
        local_date = current_time_str.split('T')[0]
    except Exception:
        local_date = datetime.date.today().isoformat()

    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Retrieve all pending tasks
    cursor.execute("SELECT * FROM tasks WHERE status = 'pending'")
    pending_tasks = [dict(row) for row in cursor.fetchall()]
    
    # Retrieve all habits and completion for today
    cursor.execute('''
        SELECT h.*, 
               EXISTS(SELECT 1 FROM habit_logs hl WHERE hl.habit_id = h.id AND hl.completed_date = ?) as completed_today
        FROM habits h
    ''', (local_date,))
    habits = []
    for r in cursor.fetchall():
        h = dict(r)
        h['completed_today'] = bool(h['completed_today'])
        habits.append(h)
        
    # Retrieve all active goals
    cursor.execute("SELECT * FROM goals WHERE status = 'active'")
    goals = [dict(row) for row in cursor.fetchall()]
    
    conn.close()
    
    recommendation = generate_recommendations_with_ai(pending_tasks, habits, goals, current_time_str)
    
    return jsonify({
        'recommendation': recommendation,
        'ai_enabled': is_ai_enabled()
    })

# Run the app
if __name__ == '__main__':
    # Initialize DB tables
    init_db()
    
    # Read port from env
    port = int(os.getenv("FLASK_PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "True").lower() == "true"
    
    print("--------------------------------------------------")
    print(f"Starting 'The Last-Minute Life Saver' on port {port}")
    print("--------------------------------------------------")
    
    app.run(host='0.0.0.0', port=port, debug=debug)
