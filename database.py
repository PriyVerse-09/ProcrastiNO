import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lifesaver.db')

def get_db_connection():
    """Establishes connection to the SQLite database with row factory enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes the database schema if tables do not exist."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create tasks table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            deadline TEXT,
            estimated_duration INTEGER,
            status TEXT NOT NULL DEFAULT 'pending',
            category TEXT,
            priority_score INTEGER DEFAULT 0,
            urgency_rank TEXT DEFAULT 'none',
            ai_reason TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    ''')
    
    # Create habits table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS habits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            frequency TEXT NOT NULL DEFAULT 'daily',
            streak INTEGER NOT NULL DEFAULT 0,
            last_completed TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    ''')
    
    # Create habit_logs table for completion history and streak calculation
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS habit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            habit_id INTEGER NOT NULL,
            completed_date TEXT NOT NULL,
            FOREIGN KEY (habit_id) REFERENCES habits (id) ON DELETE CASCADE,
            UNIQUE(habit_id, completed_date)
        )
    ''')
    
    # Create goals table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            target_date TEXT,
            progress INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    ''')
    
    conn.commit()
    conn.close()

if __name__ == '__main__':
    # Running this file directly will create/initialize the database file
    init_db()
    print(f"Database initialized successfully at: {DB_PATH}")
