export type DatePreset = 'this_week' | 'last_week' | 'this_month' | 'last_month' | 'custom';

export interface DateRangeFilter {
  preset: DatePreset;
  startDate: string;
  endDate: string;
}

export interface AnalyticsComparison {
  total_delta: number;
  completed_delta: number;
  pending_delta: number;
  overdue_delta: number;
  completion_rate_delta: number;
}

export interface AnalyticsSummary {
  total_tasks: number;
  completed_tasks: number;
  pending_tasks: number;
  overdue_tasks: number;
  completion_rate: number;
  comparison: AnalyticsComparison;
}

export interface TrendPoint {
  label: string;
  date: string;
  created: number;
  completed: number;
}

export interface AnalyticsTrends {
  daily: TrendPoint[];
  weekly: TrendPoint[];
}

export interface MLInsightsResponse {
  insights: string[];
  insufficient_data?: boolean;
  message?: string;
}

export interface CompletionEstimateRequest {
  title: string;
  description?: string;
  priority: 'low' | 'medium' | 'high';
}

export interface CompletionEstimateResponse {
  estimated_days: number;
  confidence?: string;
  insufficient_data?: boolean;
  message?: string;
}

export interface WorkloadPatternsResponse {
  pattern_name: string;
  description: string;
  metrics?: Record<string, number>;
  insufficient_data?: boolean;
  message?: string;
}
