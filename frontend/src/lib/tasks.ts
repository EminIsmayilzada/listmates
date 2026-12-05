// My tasks (issue #13): your undone tasks and group tasks assigned to you, by due date.
// Backend: GET /api/v1/me/tasks (app/routes/tasks.py).
import { api } from '@/lib/api'
import { today } from '@/lib/dates'
import type { MyTask } from '@/lib/types'

export const MY_TASKS_KEY = ['me', 'tasks'] as const

export function fetchMyTasks() {
  return api.get<MyTask[]>('/me/tasks')
}

export type TaskSection = 'today' | 'upcoming' | 'none'

/**
 * Today: overdue, due today, or repeating daily. Upcoming: due later. No date: the rest.
 * The server already sorts by due date, so each section keeps that order.
 */
export function sectionOf(task: MyTask, day = today()): TaskSection {
  if (task.dueDate) return task.dueDate <= day ? 'today' : 'upcoming'
  return task.repeatDaily ? 'today' : 'none'
}
