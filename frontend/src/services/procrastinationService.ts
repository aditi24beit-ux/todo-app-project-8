import api from './api';

export interface TaskHistoryEntry {
  old_due_date: string | null;
  new_due_date: string | null;
  days_shifted: number | null;
  changed_at: string | null;
}

export interface ProcrastinationTask {
  task_id: number;
  title: string;
  description: string | null;
  priority: 'low' | 'medium' | 'high';
  status: 'pending' | 'completed';
  due_date: string | null;
  postponement_count: number;
  is_repeatedly_postponed: boolean;
  is_overdue: boolean;
  days_overdue: number;
  total_days_pushed: number;
  latest_old_due_date: string | null;
  latest_new_due_date: string | null;
  history: TaskHistoryEntry[];
}

export interface DetectedPattern {
  pattern_key: string;
  title: string;
  severity: 'low' | 'medium' | 'high';
  description: string;
  affected_count: number;
  affected_tasks: string[];
}

export interface PossibleCause {
  cause: string;
  explanation: string;
}

export interface ProcrastinationAnalysis {
  user_id: number;
  total_tasks: number;
  completed_tasks: number;
  pending_tasks: number;
  total_postponements: number;
  repeatedly_postponed_count: number;
  overdue_tasks_count: number;
  avg_delay_days: number;
  procrastination_score: number;
  risk_level: 'low' | 'medium' | 'high';
  message: string;
  detected_patterns: DetectedPattern[];
  possible_causes: PossibleCause[];
  recommendations: string[];
  gemini_insight: string;
  groq_insight: string;
  gemini_response_time_ms: number;
  groq_response_time_ms: number;
  tasks: ProcrastinationTask[];
}

const procrastinationService = {
  async analyze(): Promise<ProcrastinationAnalysis> {
    const response = await api.get<ProcrastinationAnalysis>(
      '/ai/procrastination'
    );

    return response.data;
  },
};

export default procrastinationService;
