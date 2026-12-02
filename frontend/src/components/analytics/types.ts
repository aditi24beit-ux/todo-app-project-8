export type AnalyticsTaskStatus = 'pending' | 'completed';
export type PriorityLevel = 'low' | 'medium' | 'high';

export interface DailyActivity {
  date: string;
  completedTasks: number;
  taskTitles?: string[];
}

export interface AnalyticsTask {
  id: string | number;
  title: string;
  status?: AnalyticsTaskStatus;
  priority?: PriorityLevel;
  dueDate?: string | null;
  createdAt?: string | null;
  completedAt?: string | null;
}
