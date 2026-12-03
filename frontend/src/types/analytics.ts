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
  monthly?: TrendPoint[];
}

export interface MLAnomalyItem {
  date: string;
  anomaly_score: number;
  tasks_created: number;
  tasks_completed: number | null;
  postponements: number;
  reason: string;
}

export interface MLInsightDetail {
  category: string;
  severity: string;
  message: string;
}

export interface MLInsightsResponse {
  insights: string[];
  anomalies?: MLAnomalyItem[];
  insightDetails?: MLInsightDetail[];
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
  estimated_hours?: number | null;
  warnings?: string[];
  confidence?: string;
  insufficient_data?: boolean;
  message?: string;
}

export interface WorkloadClusterSummary {
  cluster_id: number;
  label: string;
  description: string;
  week_count: number;
  weeks: string[];
}

export interface WorkloadPatternsResponse {
  pattern_name: string;
  description: string;
  metrics?: Record<string, number>;
  clusters?: WorkloadClusterSummary[];
  silhouette_score?: number | null;
  insufficient_data?: boolean;
  message?: string;
}
