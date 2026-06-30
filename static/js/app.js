// State variables
let currentTasksFilter = 'all';

// Helper: Get local YYYY-MM-DD date string
function getLocalDateString() {
    const d = new Date();
    const tzOffset = d.getTimezoneOffset() * 60000; // offset in ms
    const localDate = new Date(d.getTime() - tzOffset);
    return localDate.toISOString().split('T')[0];
}

// Helper: Get ISO DateTime string in local timezone format (without Z)
function getLocalISOString() {
    const d = new Date();
    const tzOffset = d.getTimezoneOffset() * 60000;
    const localDate = new Date(d.getTime() - tzOffset);
    return localDate.toISOString().slice(0, 19); // YYYY-MM-DDTHH:MM:SS
}

// Helper: Format DateTime for display
function formatDateTime(isoString) {
    if (!isoString) return '';
    try {
        const d = new Date(isoString);
        return d.toLocaleDateString(undefined, {
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        });
    } catch (e) {
        return isoString;
    }
}

// Initial Setup on DOM Load
document.addEventListener('DOMContentLoaded', () => {
    // Clock Initialization
    initClock();
    
    // Load dashboard data
    loadAllData();

    // Setup Event Listeners
    setupEventListeners();
});

// Real-time Clock Widget
function initClock() {
    const clockEl = document.getElementById('live-clock');
    const dateEl = document.getElementById('live-date');
    
    function tick() {
        const now = new Date();
        clockEl.textContent = now.toLocaleTimeString(undefined, { hour12: false });
        dateEl.textContent = now.toLocaleDateString(undefined, {
            weekday: 'long',
            year: 'numeric',
            month: 'long',
            day: 'numeric'
        });
    }
    
    tick();
    setInterval(tick, 1000);
}

// Reload everything
function loadAllData() {
    loadTasks();
    loadHabits();
    loadGoals();
    loadRecommendations(false);
}

// EVENT LISTENERS SETUP
function setupEventListeners() {
    // Task modal opens/closes
    const taskModal = document.getElementById('task-modal');
    document.getElementById('btn-open-task-modal').addEventListener('click', () => {
        taskModal.classList.remove('hidden');
        // Set default deadline to today + 4 hours
        const defaultDeadline = new Date();
        defaultDeadline.setHours(defaultDeadline.getHours() + 4);
        const tzOffset = defaultDeadline.getTimezoneOffset() * 60000;
        const localISO = new Date(defaultDeadline.getTime() - tzOffset).toISOString().slice(0, 16);
        document.getElementById('task-deadline').value = localISO;
    });
    document.getElementById('btn-close-task-modal').addEventListener('click', () => {
        taskModal.classList.add('hidden');
    });
    document.getElementById('btn-cancel-task').addEventListener('click', () => {
        taskModal.classList.add('hidden');
    });

    // Task submission
    document.getElementById('add-task-form').addEventListener('submit', handleAddTask);

    // AI actions
    document.getElementById('btn-ai-prioritize').addEventListener('click', prioritizeTasksWithAI);
    document.getElementById('btn-refresh-recommendations').addEventListener('click', () => loadRecommendations(true));

    // Filter toggles
    document.querySelectorAll('.filter-tab').forEach(tab => {
        tab.addEventListener('click', (e) => {
            document.querySelectorAll('.filter-tab').forEach(t => t.classList.remove('active'));
            e.target.classList.add('active');
            currentTasksFilter = e.target.dataset.filter;
            loadTasks();
        });
    });

    // Habit Submission
    document.getElementById('habit-form').addEventListener('submit', handleAddHabit);

    // Goal Submission
    document.getElementById('goal-form').addEventListener('submit', handleAddGoal);

    // Goal update modal close
    const goalModal = document.getElementById('goal-modal');
    document.getElementById('btn-close-goal-modal').addEventListener('click', () => goalModal.classList.add('hidden'));
    document.getElementById('btn-cancel-goal-modal').addEventListener('click', () => goalModal.classList.add('hidden'));
    document.getElementById('update-goal-form').addEventListener('submit', handleUpdateGoal);

    // Slider display synchronizer
    const slider = document.getElementById('update-goal-progress');
    const sliderVal = document.getElementById('slider-val');
    slider.addEventListener('input', (e) => {
        sliderVal.textContent = e.target.value + '%';
    });
}

// ==========================================
// TASKS OPERATIONS
// ==========================================

function loadTasks() {
    fetch('/api/tasks')
        .then(res => res.json())
        .then(tasks => {
            const listEl = document.getElementById('tasks-list');
            const countBadge = document.getElementById('task-count');
            
            // Apply filtering logic
            let filteredTasks = tasks;
            if (currentTasksFilter === 'pending') {
                filteredTasks = tasks.filter(t => t.status === 'pending');
            } else if (currentTasksFilter === 'completed') {
                filteredTasks = tasks.filter(t => t.status === 'completed');
            }

            // Update badge count
            const pendingCount = tasks.filter(t => t.status === 'pending').length;
            countBadge.textContent = pendingCount;
            
            if (filteredTasks.length === 0) {
                listEl.innerHTML = `
                    <div class="empty-state">
                        <i class="fa-solid fa-list-check empty-icon"></i>
                        <p>No ${currentTasksFilter !== 'all' ? currentTasksFilter : ''} tasks found.</p>
                    </div>`;
                return;
            }

            listEl.innerHTML = '';
            filteredTasks.forEach(task => {
                const card = createTaskCard(task);
                listEl.appendChild(card);
            });
        })
        .catch(err => console.error('Error fetching tasks:', err));
}

function createTaskCard(task) {
    const card = document.createElement('div');
    card.className = `task-card urgency-${task.urgency_rank || 'none'}`;
    if (task.status === 'completed') {
        card.classList.add('task-completed');
    }

    const deadlineFormatted = task.deadline ? formatDateTime(task.deadline) : 'No deadline';
    const isCompleted = task.status === 'completed';
    
    // Urgency indicators
    let scoreBadge = '';
    if (task.status === 'pending' && task.priority_score > 0) {
        scoreBadge = `<span class="priority-badge-score">Score: ${task.priority_score}</span>`;
    }

    let aiReasonBlock = '';
    if (task.status === 'pending' && task.ai_reason) {
        aiReasonBlock = `
            <div class="task-ai-reason">
                <i class="fa-solid fa-wand-magic-sparkles mr-2" style="font-size: 10px;"></i>
                ${task.ai_reason}
            </div>
        `;
    }

    card.innerHTML = `
        <div class="task-check-wrapper">
            <input type="checkbox" class="checkbox-custom task-toggle" data-id="${task.id}" data-status="${task.status}" ${isCompleted ? 'checked' : ''}>
        </div>
        <div class="task-details">
            <div class="task-title-row">
                <span class="task-title">${task.title}</span>
                <span class="task-category-tag">${task.category || 'General'}</span>
            </div>
            ${task.description ? `<p class="task-description">${task.description}</p>` : ''}
            <div class="task-meta-row">
                <span class="task-badge"><i class="fa-regular fa-calendar-check text-cyan"></i> Due: ${deadlineFormatted}</span>
                <span class="task-badge"><i class="fa-regular fa-clock text-purple"></i> ${task.estimated_duration || 30}m</span>
                ${scoreBadge}
            </div>
            ${aiReasonBlock}
        </div>
        <div class="task-actions">
            <button class="btn-delete-task" data-id="${task.id}">
                <i class="fa-regular fa-trash-can"></i>
            </button>
        </div>
    `;

    // Completion Toggle Listener
    card.querySelector('.task-toggle').addEventListener('change', (e) => {
        const id = e.target.dataset.id;
        const currentStatus = e.target.dataset.status;
        const nextStatus = currentStatus === 'pending' ? 'completed' : 'pending';
        
        fetch(`/api/tasks/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: nextStatus })
        })
        .then(res => res.json())
        .then(() => {
            loadTasks();
            loadRecommendations(false);
            loadGoals(); // completion of task could update goals if goals represent milestones
        })
        .catch(err => console.error('Error toggling task:', err));
    });

    // Delete Button Listener
    card.querySelector('.btn-delete-task').addEventListener('click', (e) => {
        if (!confirm('Are you sure you want to delete this task?')) return;
        const id = task.id;
        fetch(`/api/tasks/${id}`, {
            method: 'DELETE'
        })
        .then(res => res.json())
        .then(() => {
            loadTasks();
            loadRecommendations(false);
        })
        .catch(err => console.error('Error deleting task:', err));
    });

    return card;
}

function handleAddTask(e) {
    e.preventDefault();
    const title = document.getElementById('task-title').value;
    const description = document.getElementById('task-desc').value;
    const deadline = document.getElementById('task-deadline').value || null;
    const estimated_duration = parseInt(document.getElementById('task-duration').value) || 30;
    const category = document.getElementById('task-category').value;

    fetch('/api/tasks', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, description, deadline, estimated_duration, category })
    })
    .then(res => res.json())
    .then(() => {
        document.getElementById('task-modal').classList.add('hidden');
        document.getElementById('add-task-form').reset();
        loadTasks();
        loadRecommendations(false);
    })
    .catch(err => console.error('Error adding task:', err));
}

function prioritizeTasksWithAI() {
    const btn = document.getElementById('btn-ai-prioritize');
    btn.disabled = true;
    const originalText = btn.innerHTML;
    btn.innerHTML = `<i class="fa-solid fa-spinner fa-spin mr-2"></i> Analyzing task deadlines...`;

    // Show recommendations loading state too
    document.getElementById('ai-loading').classList.remove('hidden');

    fetch('/api/tasks/prioritize', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ current_time: getLocalISOString() })
    })
    .then(res => res.json())
    .then(data => {
        btn.disabled = false;
        btn.innerHTML = originalText;
        loadTasks();
        // Load recommendations automatically after prioritization, force it
        loadRecommendations(true);
    })
    .catch(err => {
        console.error('Error prioritizing tasks:', err);
        btn.disabled = false;
        btn.innerHTML = originalText;
        document.getElementById('ai-loading').classList.add('hidden');
    });
}

// ==========================================
// HABITS OPERATIONS
// ==========================================

function loadHabits() {
    const date = getLocalDateString();
    fetch(`/api/habits?date=${date}`)
        .then(res => res.json())
        .then(habits => {
            const listEl = document.getElementById('habits-list');
            if (habits.length === 0) {
                listEl.innerHTML = `
                    <div class="empty-state">
                        <p>No habits yet. Start typing above to track habits.</p>
                    </div>`;
                return;
            }

            listEl.innerHTML = '';
            habits.forEach(habit => {
                const habitEl = document.createElement('div');
                habitEl.className = 'habit-item';
                
                habitEl.innerHTML = `
                    <label class="habit-checkbox-label">
                        <input type="checkbox" class="habit-toggle" data-id="${habit.id}" ${habit.completed_today ? 'checked' : ''}>
                        <div class="habit-indicator"></div>
                        <span class="habit-name">${habit.name}</span>
                    </label>
                    <div class="habit-right">
                        <span class="streak-badge" title="Current streak">
                            <i class="fa-solid fa-fire text-orange"></i> ${habit.streak}
                        </span>
                        <button class="btn-delete-habit" data-id="${habit.id}" title="Delete Habit">
                            <i class="fa-regular fa-trash-can"></i>
                        </button>
                    </div>
                `;

                // Habit Toggle Listener
                habitEl.querySelector('.habit-toggle').addEventListener('change', (e) => {
                    const id = e.target.dataset.id;
                    const dateStr = getLocalDateString();
                    
                    fetch(`/api/habits/${id}/toggle`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ date: dateStr })
                    })
                    .then(res => res.json())
                    .then(() => {
                        loadHabits();
                        loadRecommendations(false);
                    })
                    .catch(err => console.error('Error toggling habit:', err));
                });

                // Habit Delete Listener
                habitEl.querySelector('.btn-delete-habit').addEventListener('click', (e) => {
                    if (!confirm('Delete this habit record?')) return;
                    const id = habit.id;
                    fetch(`/api/habits/${id}`, {
                        method: 'DELETE'
                    })
                    .then(res => res.json())
                    .then(() => {
                        loadHabits();
                        loadRecommendations(false);
                    })
                    .catch(err => console.error('Error deleting habit:', err));
                });

                listEl.appendChild(habitEl);
            });
        })
        .catch(err => console.error('Error fetching habits:', err));
}

function handleAddHabit(e) {
    e.preventDefault();
    const input = document.getElementById('habit-name-input');
    const name = input.value.trim();
    if (!name) return;

    fetch('/api/habits', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, frequency: 'daily' })
    })
    .then(res => res.json())
    .then(() => {
        input.value = '';
        loadHabits();
        loadRecommendations(false);
    })
    .catch(err => console.error('Error adding habit:', err));
}

// ==========================================
// GOALS OPERATIONS
// ==========================================

function loadGoals() {
    fetch('/api/goals')
        .then(res => res.json())
        .then(goals => {
            const listEl = document.getElementById('goals-list');
            if (goals.length === 0) {
                listEl.innerHTML = `
                    <div class="empty-state">
                        <p>No goals set yet. Set a goal above to visual your targets.</p>
                    </div>`;
                return;
            }

            listEl.innerHTML = '';
            goals.forEach(goal => {
                const goalEl = document.createElement('div');
                goalEl.className = `goal-item ${goal.status === 'completed' ? 'goal-completed' : ''}`;
                
                goalEl.innerHTML = `
                    <div class="goal-item-header">
                        <span class="goal-title">${goal.title}</span>
                        <button class="btn-delete-goal" data-id="${goal.id}" title="Delete Goal">
                            <i class="fa-regular fa-trash-can"></i>
                        </button>
                    </div>
                    <div class="goal-progress-bar-container">
                        <div class="goal-progress-fill" style="width: ${goal.progress}%"></div>
                    </div>
                    <div class="goal-meta">
                        <span>Progress: ${goal.progress}%</span>
                        <span>${goal.status === 'completed' ? '🏆 Done' : '🎯 Active'}</span>
                    </div>
                `;

                // Edit Goal Progress (click on Goal Card opens modal)
                goalEl.addEventListener('click', (e) => {
                    // Prevent trigger if clicking delete button
                    if (e.target.closest('.btn-delete-goal')) return;
                    
                    const modal = document.getElementById('goal-modal');
                    document.getElementById('update-goal-id').value = goal.id;
                    document.getElementById('update-goal-label').textContent = `Set progress for: "${goal.title}"`;
                    document.getElementById('update-goal-progress').value = goal.progress;
                    document.getElementById('slider-val').textContent = goal.progress + '%';
                    
                    modal.classList.remove('hidden');
                });

                // Goal Delete Listener
                goalEl.querySelector('.btn-delete-goal').addEventListener('click', (e) => {
                    e.stopPropagation(); // Prevent opening modal
                    if (!confirm('Delete this goal?')) return;
                    const id = goal.id;
                    fetch(`/api/goals/${id}`, {
                        method: 'DELETE'
                    })
                    .then(res => res.json())
                    .then(() => {
                        loadGoals();
                        loadRecommendations(false);
                    })
                    .catch(err => console.error('Error deleting goal:', err));
                });

                listEl.appendChild(goalEl);
            });
        })
        .catch(err => console.error('Error fetching goals:', err));
}

function handleAddGoal(e) {
    e.preventDefault();
    const input = document.getElementById('goal-title-input');
    const title = input.value.trim();
    if (!title) return;

    fetch('/api/goals', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title })
    })
    .then(res => res.json())
    .then(() => {
        input.value = '';
        loadGoals();
        loadRecommendations(false);
    })
    .catch(err => console.error('Error adding goal:', err));
}

function handleUpdateGoal(e) {
    e.preventDefault();
    const id = document.getElementById('update-goal-id').value;
    const progress = parseInt(document.getElementById('update-goal-progress').value);
    
    fetch(`/api/goals/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ progress })
    })
    .then(res => res.json())
    .then(() => {
        document.getElementById('goal-modal').classList.add('hidden');
        loadGoals();
        loadRecommendations(false);
    })
    .catch(err => console.error('Error updating goal:', err));
}

// ==========================================
// AI RECOMMENDATIONS
// ==========================================

function loadRecommendations(force = false) {
    const box = document.getElementById('recommendations-content');
    const loader = document.getElementById('ai-loading');
    
    // If not forced and already loaded, skip to avoid double loaders on startup
    if (!force && box.querySelector('.empty-recommendation') === null) {
        return; 
    }

    loader.classList.remove('hidden');

    fetch('/api/recommendations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ current_time: getLocalISOString() })
    })
    .then(res => res.json())
    .then(data => {
        loader.classList.add('hidden');
        if (data.recommendation) {
            // Render markdown using Marked library
            box.innerHTML = marked.parse(data.recommendation);
        } else {
            box.innerHTML = `<p class="empty-recommendation">Could not retrieve recommendations.</p>`;
        }
    })
    .catch(err => {
        console.error('Error loading recommendations:', err);
        loader.classList.add('hidden');
        box.innerHTML = `<p class="empty-recommendation">Failed to load AI Recommendations. Check console logs.</p>`;
    });
}
