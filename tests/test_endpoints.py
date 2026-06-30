import os
import unittest
import json
import sqlite3
import datetime
from unittest.mock import patch, MagicMock

# Set up test database before importing app
import database
TEST_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'test_lifesaver.db')
database.DB_PATH = TEST_DB_PATH

# Now import the flask app
from app import app

class LastMinuteLifeSaverTestCase(unittest.TestCase):
    def setUp(self):
        # Set up test client
        self.app = app.test_client()
        self.app.testing = True
        
        # Initialize clean database for each test
        if os.path.exists(TEST_DB_PATH):
            os.remove(TEST_DB_PATH)
        database.init_db()

    def tearDown(self):
        # Clean up database file after test
        if os.path.exists(TEST_DB_PATH):
            os.remove(TEST_DB_PATH)

    def test_index_route(self):
        """Verify the main index HTML is served."""
        response = self.app.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'The Last-Minute Life Saver', response.data)

    def test_tasks_crud(self):
        """Test tasks API endpoints (Create, Read, Update, Delete)."""
        # 1. Create a task
        task_data = {
            'title': 'Submit Report',
            'description': 'Final quarterly write-up.',
            'deadline': '2026-06-30T23:59',
            'estimated_duration': 45,
            'category': 'Work'
        }
        res = self.app.post('/api/tasks', json=task_data)
        self.assertEqual(res.status_code, 201)
        data = json.loads(res.data)
        self.assertIn('id', data)
        task_id = data['id']

        # 2. Get tasks and check if it's there
        res = self.app.get('/api/tasks')
        self.assertEqual(res.status_code, 200)
        tasks = json.loads(res.data)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]['title'], 'Submit Report')
        self.assertEqual(tasks[0]['status'], 'pending')

        # 3. Update task status to completed
        res = self.app.put(f'/api/tasks/{task_id}', json={'status': 'completed'})
        self.assertEqual(res.status_code, 200)

        # 4. Verify update
        res = self.app.get('/api/tasks')
        tasks = json.loads(res.data)
        self.assertEqual(tasks[0]['status'], 'completed')

        # 5. Delete task
        res = self.app.delete(f'/api/tasks/{task_id}')
        self.assertEqual(res.status_code, 200)

        # 6. Verify empty list
        res = self.app.get('/api/tasks')
        tasks = json.loads(res.data)
        self.assertEqual(len(tasks), 0)

    def test_habits_crud_and_streaks(self):
        """Test habits creation, toggle completion, and streak incrementing."""
        # 1. Create a habit
        res = self.app.post('/api/habits', json={'name': 'Drink Water', 'frequency': 'daily'})
        self.assertEqual(res.status_code, 201)
        habit_id = json.loads(res.data)['id']

        # 2. Verify habit exists with 0 streak
        res = self.app.get('/api/habits?date=2026-06-30')
        habits = json.loads(res.data)
        self.assertEqual(len(habits), 1)
        self.assertEqual(habits[0]['name'], 'Drink Water')
        self.assertEqual(habits[0]['streak'], 0)
        self.assertFalse(habits[0]['completed_today'])

        # 3. Toggle completed for today (2026-06-30)
        res = self.app.post(f'/api/habits/{habit_id}/toggle', json={'date': '2026-06-30'})
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data)
        self.assertTrue(data['habit']['completed_today'])
        self.assertEqual(data['habit']['streak'], 1)

        # 4. Toggle completed for yesterday (2026-06-29) to verify streak building
        # (directly update SQLite logs to simulate yesterday since toggle endpoint runs one reference date at a time)
        conn = database.get_db_connection()
        conn.execute("INSERT INTO habit_logs (habit_id, completed_date) VALUES (?, ?)", (habit_id, '2026-06-29'))
        conn.commit()
        conn.close()

        # Recalculate streak by running toggle (unchecking and rechecking today)
        self.app.post(f'/api/habits/{habit_id}/toggle', json={'date': '2026-06-30'}) # unchecks today
        res = self.app.post(f'/api/habits/{habit_id}/toggle', json={'date': '2026-06-30'}) # rechecks today
        data = json.loads(res.data)
        
        # Streak should now be 2 days
        self.assertEqual(data['habit']['streak'], 2)

        # 5. Delete habit
        res = self.app.delete(f'/api/habits/{habit_id}')
        self.assertEqual(res.status_code, 200)
        res = self.app.get('/api/habits?date=2026-06-30')
        self.assertEqual(len(json.loads(res.data)), 0)

    def test_goals_crud(self):
        """Test goals API (Create, Get, Update progress, Delete)."""
        # 1. Create goal
        res = self.app.post('/api/goals', json={'title': 'Learn Flask'})
        self.assertEqual(res.status_code, 201)
        goal_id = json.loads(res.data)['id']

        # 2. Get goals
        res = self.app.get('/api/goals')
        goals = json.loads(res.data)
        self.assertEqual(len(goals), 1)
        self.assertEqual(goals[0]['title'], 'Learn Flask')
        self.assertEqual(goals[0]['progress'], 0)
        self.assertEqual(goals[0]['status'], 'active')

        # 3. Update goal progress
        res = self.app.put(f'/api/goals/{goal_id}', json={'progress': 65})
        self.assertEqual(res.status_code, 200)

        # 4. Verify progress change
        res = self.app.get('/api/goals')
        goals = json.loads(res.data)
        self.assertEqual(goals[0]['progress'], 65)
        self.assertEqual(goals[0]['status'], 'active')

        # 5. Check completion threshold
        res = self.app.put(f'/api/goals/{goal_id}', json={'progress': 100})
        res = self.app.get('/api/goals')
        goals = json.loads(res.data)
        self.assertEqual(goals[0]['progress'], 100)
        self.assertEqual(goals[0]['status'], 'completed')

    @patch('ai_helper.is_ai_enabled')
    def test_fallback_prioritization(self, mock_ai_enabled):
        """Test the heuristic prioritization algorithm when Gemini API is disabled."""
        mock_ai_enabled.return_value = False
        
        # Create an urgent task (due in 2 hours) and a non-urgent task (due in 5 days)
        conn = database.get_db_connection()
        now = datetime.datetime.now()
        urgent_time = (now + datetime.timedelta(hours=2)).isoformat()
        distant_time = (now + datetime.timedelta(days=5)).isoformat()
        
        conn.execute("INSERT INTO tasks (title, deadline, status) VALUES ('Urgent Task', ?, 'pending')", (urgent_time,))
        conn.execute("INSERT INTO tasks (title, deadline, status) VALUES ('Distant Task', ?, 'pending')", (distant_time,))
        conn.commit()
        conn.close()

        # Prioritize
        res = self.app.post('/api/tasks/prioritize', json={'current_time': now.isoformat()})
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data)
        tasks = data['tasks']

        # Urgent task should be first and have high urgency rank
        self.assertEqual(tasks[0]['title'], 'Urgent Task')
        self.assertEqual(tasks[0]['urgency_rank'], 'high')
        self.assertGreaterEqual(tasks[0]['priority_score'], 75)

        self.assertEqual(tasks[1]['title'], 'Distant Task')
        self.assertEqual(tasks[1]['urgency_rank'], 'low')

    @patch('google.generativeai.GenerativeModel')
    @patch('ai_helper.is_ai_enabled')
    def test_gemini_prioritization(self, mock_ai_enabled, mock_model_class):
        """Test the AI prioritization using mocked Gemini API responses."""
        mock_ai_enabled.return_value = True
        
        # Setup mock return values from Gemini GenerativeModel
        mock_model = MagicMock()
        mock_model_class.return_value = mock_model
        
        mock_response = MagicMock()
        mock_response.text = json.dumps({
            "priorities": [
                {
                    "id": 1,
                    "priority_score": 99,
                    "urgency_rank": "high",
                    "ai_reason": "Gemini prioritizes this task."
                }
            ]
        })
        mock_model.generate_content.return_value = mock_response

        # Add a task to prioritize
        conn = database.get_db_connection()
        conn.execute("INSERT INTO tasks (id, title, deadline, status) VALUES (1, 'Gemini Task', '2026-06-30T23:59', 'pending')")
        conn.commit()
        conn.close()

        # Trigger prioritization
        res = self.app.post('/api/tasks/prioritize', json={'current_time': '2026-06-30T18:42:00'})
        self.assertEqual(res.status_code, 200)
        tasks = json.loads(res.data)['tasks']

        self.assertEqual(tasks[0]['id'], 1)
        self.assertEqual(tasks[0]['priority_score'], 99)
        self.assertEqual(tasks[0]['urgency_rank'], 'high')
        self.assertEqual(tasks[0]['ai_reason'], 'Gemini prioritizes this task.')

if __name__ == '__main__':
    unittest.main()
