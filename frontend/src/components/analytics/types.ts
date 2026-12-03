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
  due_date?: string | null;
  created_at?: string | null;
  completed_at?: string | null;
  updated_at?: string | null;
}
