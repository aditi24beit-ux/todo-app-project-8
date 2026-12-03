import api from './api';
import type { AnalyticsTask, DailyActivity } from '../components/analytics';
import type {
  AnalyticsSummary,
  AnalyticsTrends,
  CompletionEstimateRequest,
  CompletionEstimateResponse,
  MLInsightsResponse,
  TrendPoint,
  WorkloadPatternsResponse,
} from '../types/analytics';

export const USE_MOCK_DATA = true;

const DAY_MS = 24 * 60 * 60 * 1000;

function toDateKey(value?: string | null): string | null {
  if (!value) return null;
  const match = value.match(/^(\d{4}-\d{2}-\d{2})/);
  if (match) return match[1];
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString().slice(0, 10);
}

function getLocalTodayKey(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function addDaysToKey(dateKey: string, days: number): string {
  const parsed = new Date(`${dateKey}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return dateKey;
  parsed.setUTCDate(parsed.getUTCDate() + days);
  return parsed.toISOString().slice(0, 10);
}

function diffDaysInclusive(startDate: string, endDate: string): number {
  const start = Date.parse(`${startDate}T00:00:00Z`);
  const end = Date.parse(`${endDate}T00:00:00Z`);
  if (Number.isNaN(start) || Number.isNaN(end) || end < start) return 0;
  return Math.round((end - start) / DAY_MS) + 1;
}

function calcPercentDelta(current: number, previous: number): number {
  if (previous === 0) {
    return current === 0 ? 0 : 100;
  }
  return Math.round(((current - previous) / previous) * 100);
}

function computePeriodCounts(
  tasks: AnalyticsTask[],
  startDate: string,
  endDate: string,
  todayKey: string
) {
  const inRange = tasks.filter((task) => {
    const createdKey = toDateKey(task.created_at);
    return createdKey !== null && createdKey >= startDate && createdKey <= endDate;
  });

  const total = inRange.length;
  const completed = inRange.filter((t) => t.status === 'completed').length;
  const pending = total - completed;
  const overdue = inRange.filter((t) => {
    if (t.status === 'completed') return false;
    const dueKey = toDateKey(t.due_date);
    return dueKey !== null && dueKey < todayKey;
  }).length;
  const completionRate = total > 0 ? Math.round((completed / total) * 1000) / 10 : 0;

  return { total, completed, pending, overdue, completionRate };
}

export function computeSummaryFromTasks(
  tasks: AnalyticsTask[],
  startDate: string,
  endDate: string,
  todayKey = getLocalTodayKey()
): AnalyticsSummary {
  const current = computePeriodCounts(tasks, startDate, endDate, todayKey);

  const periodLength = Math.max(1, diffDaysInclusive(startDate, endDate));
  const prevEnd = addDaysToKey(startDate, -1);
  const prevStart = addDaysToKey(prevEnd, -(periodLength - 1));
  const previous = computePeriodCounts(tasks, prevStart, prevEnd, todayKey);

  return {
    total_tasks: current.total,
    completed_tasks: current.completed,
    pending_tasks: current.pending,
    overdue_tasks: current.overdue,
    completion_rate: current.completionRate,
    comparison: {
      total_delta: calcPercentDelta(current.total, previous.total),
      completed_delta: calcPercentDelta(current.completed, previous.completed),
      pending_delta: calcPercentDelta(current.pending, previous.pending),
      overdue_delta: calcPercentDelta(current.overdue, previous.overdue),
      completion_rate_delta:
        Math.round((current.completionRate - previous.completionRate) * 10) / 10,
    },
  };
}

export function computeTrendsFromTasks(
  tasks: AnalyticsTask[],
  startDate: string,
  endDate: string,
  todayKey = getLocalTodayKey()
): AnalyticsTrends {
  const effectiveEnd = endDate > todayKey ? todayKey : endDate;
  if (startDate > effectiveEnd) {
    return { daily: [], weekly: [] };
  }

  const createdByDate = new Map<string, number>();
  const completedByDate = new Map<string, number>();

  tasks.forEach((task) => {
    const createdKey = toDateKey(task.created_at);
    if (createdKey && createdKey >= startDate && createdKey <= effectiveEnd) {
      createdByDate.set(createdKey, (createdByDate.get(createdKey) ?? 0) + 1);
    }

    if (task.status === 'completed') {
      const completedKey = toDateKey(task.completed_at ?? task.updated_at);
      if (completedKey && completedKey >= startDate && completedKey <= effectiveEnd) {
        completedByDate.set(completedKey, (completedByDate.get(completedKey) ?? 0) + 1);
      }
    }
  });

  const totalDays = diffDaysInclusive(startDate, effectiveEnd);
  const daily: TrendPoint[] = [];

  for (let i = 0; i < totalDays; i++) {
    const dateKey = addDaysToKey(startDate, i);
    const parsed = new Date(`${dateKey}T00:00:00Z`);
    const label = new Intl.DateTimeFormat('en-US', {
      month: 'short',
      day: 'numeric',
      timeZone: 'UTC',
    }).format(parsed);

    daily.push({
      label,
      date: dateKey,
      created: createdByDate.get(dateKey) ?? 0,
      completed: completedByDate.get(dateKey) ?? 0,
    });
  }

  const weekly: TrendPoint[] = [];
  for (let i = 0; i < daily.length; i += 7) {
    const slice = daily.slice(i, i + 7);
    const weekNumber = Math.floor(i / 7) + 1;
    weekly.push({
      label: `Week ${weekNumber}`,
      date: slice[0].date,
      created: slice.reduce((sum, pt) => sum + pt.created, 0),
      completed: slice.reduce((sum, pt) => sum + pt.completed, 0),
    });
  }

  return { daily, weekly };
}

export function computeHeatmapFromTasks(
  tasks: AnalyticsTask[],
  startDate: string,
  endDate: string,
  todayKey = getLocalTodayKey()
): DailyActivity[] {
  const effectiveEnd = endDate > todayKey ? todayKey : endDate;
  const titlesByDate = new Map<string, string[]>();

  tasks.forEach((task) => {
    if (task.status !== 'completed') return;
    const completedKey = toDateKey(task.completed_at ?? task.updated_at);
    if (!completedKey || completedKey < startDate || completedKey > effectiveEnd) return;
    const existing = titlesByDate.get(completedKey) ?? [];
    existing.push(task.title);
    titlesByDate.set(completedKey, existing);
  });

  return Array.from(titlesByDate.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, taskTitles]) => ({
      date,
      completedTasks: taskTitles.length,
      taskTitles,
    }));
}

const analyticsService = {
  async getSummary(
    startDate: string,
    endDate: string,
    fallbackTasks: AnalyticsTask[] = []
  ): Promise<AnalyticsSummary> {
    if (USE_MOCK_DATA) {
      return computeSummaryFromTasks(fallbackTasks, startDate, endDate);
    }

    try {
      const response = await api.get<AnalyticsSummary>('/analytics/summary', {
        params: { start_date: startDate, end_date: endDate },
      });
      return response.data;
    } catch {
      return computeSummaryFromTasks(fallbackTasks, startDate, endDate);
    }
  },

  async getTrends(
    startDate: string,
    endDate: string,
    fallbackTasks: AnalyticsTask[] = []
  ): Promise<AnalyticsTrends> {
    if (USE_MOCK_DATA) {
      return computeTrendsFromTasks(fallbackTasks, startDate, endDate);
    }

    try {
      const response = await api.get<AnalyticsTrends>('/analytics/trends', {
        params: { start_date: startDate, end_date: endDate },
      });
      return response.data;
    } catch {
      return computeTrendsFromTasks(fallbackTasks, startDate, endDate);
    }
  },

  async getHeatmap(
    startDate: string,
    endDate: string,
    fallbackTasks: AnalyticsTask[] = []
  ): Promise<DailyActivity[]> {
    if (USE_MOCK_DATA) {
      return computeHeatmapFromTasks(fallbackTasks, startDate, endDate);
    }

    try {
      const response = await api.get<DailyActivity[]>('/analytics/heatmap', {
        params: { start_date: startDate, end_date: endDate },
      });
      return response.data;
    } catch {
      return computeHeatmapFromTasks(fallbackTasks, startDate, endDate);
    }
  },

  async getMLInsights(): Promise<MLInsightsResponse> {
    if (USE_MOCK_DATA) {
      return {
        insights: [
          'You complete 42% more tasks on Tuesdays and Wednesdays compared to Fridays.',
          'High-priority tasks with due dates set 3–5 days ahead have an 84% on-time completion rate.',
          'Tasks postponed more than twice tend to stay in your backlog 2.6x longer.',
        ],
        insufficient_data: false,
      };
    }

    try {
      const response = await api.get<MLInsightsResponse>('/analytics/ml/insights');
      return response.data;
    } catch {
      return {
        insights: [],
        insufficient_data: true,
        message: 'ML insights not available yet.',
      };
    }
  },

  async estimateCompletionTime(
    payload: CompletionEstimateRequest
  ): Promise<CompletionEstimateResponse> {
    if (USE_MOCK_DATA) {
      const baseDays =
        payload.priority === 'high' ? 1.5 : payload.priority === 'medium' ? 3.2 : 5.0;
      const titleFactor = payload.title.trim().length > 30 ? 0.8 : 0;
      return {
        estimated_days: Number((baseDays + titleFactor).toFixed(1)),
        confidence: 'Medium (Mock)',
        insufficient_data: false,
      };
    }

    try {
      const response = await api.post<CompletionEstimateResponse>(
        '/analytics/ml/completion-estimate',
        payload
      );
      return response.data;
    } catch {
      return {
        estimated_days: 0,
        insufficient_data: true,
        message: 'ML insights not available yet.',
      };
    }
  },

  async getWorkloadPatterns(): Promise<WorkloadPatternsResponse> {
    if (USE_MOCK_DATA) {
      return {
        pattern_name: 'Steady Mid-Week Sprinters',
        description:
          'Your task throughput peaks mid-week with consistent daily completions and low weekend carryover.',
        metrics: {
          avg_daily_completed: 2.7,
          peak_day_ratio: 1.45,
          on_time_rate: 82,
        },
        insufficient_data: false,
      };
    }

    try {
      const response = await api.get<WorkloadPatternsResponse>(
        '/analytics/ml/workload-patterns'
      );
      return response.data;
    } catch {
      return {
        pattern_name: '',
        description: '',
        insufficient_data: true,
        message: 'ML insights not available yet.',
      };
    }
  },
};

export default analyticsService;
