import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import AppLayout from '../../components/Layout/AppLayout';
import {
  BacklogAging,
  DeadlinePerformance,
  PriorityDistribution,
  ProductivityHeatmap,
  WorkloadDistribution,
  type AnalyticsTask,
  type DailyActivity,
} from '../../components/analytics';
import { useTasks } from '../../context/TaskContext';
import analyticsService from '../../services/analyticsService';
import { formatTaskTitle } from '../../utils/taskFormatters';
import type { Task } from '../../types';
import type {
  AnalyticsSummary,
  AnalyticsTrends,
  CompletionEstimateResponse,
  DatePreset,
  DateRangeFilter,
  MLInsightsResponse,
  WorkloadPatternsResponse,
} from '../../types/analytics';
import './Analytics.css';

function formatLocalDate(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function getPresetRange(preset: Exclude<DatePreset, 'custom'>): { startDate: string; endDate: string } {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());

  if (preset === 'this_week') {
    const dayOfWeek = today.getDay();
    const start = new Date(today);
    start.setDate(today.getDate() - dayOfWeek);
    const end = new Date(start);
    end.setDate(start.getDate() + 6);
    return { startDate: formatLocalDate(start), endDate: formatLocalDate(end) };
  }

  if (preset === 'last_week') {
    const dayOfWeek = today.getDay();
    const start = new Date(today);
    start.setDate(today.getDate() - dayOfWeek - 7);
    const end = new Date(start);
    end.setDate(start.getDate() + 6);
    return { startDate: formatLocalDate(start), endDate: formatLocalDate(end) };
  }

  if (preset === 'this_month') {
    const start = new Date(today.getFullYear(), today.getMonth(), 1);
    const end = new Date(today.getFullYear(), today.getMonth() + 1, 0);
    return { startDate: formatLocalDate(start), endDate: formatLocalDate(end) };
  }

  // last_month
  const start = new Date(today.getFullYear(), today.getMonth() - 1, 1);
  const end = new Date(today.getFullYear(), today.getMonth(), 0);
  return { startDate: formatLocalDate(start), endDate: formatLocalDate(end) };
}

function formatDelta(delta: number, suffix = '%'): string {
  const sign = delta > 0 ? '+' : '';
  return `${sign}${delta}${suffix} vs previous period`;
}

function getDeltaTone(delta: number, lowerIsBetter = false): 'positive' | 'negative' | 'neutral' {
  if (delta === 0) return 'neutral';
  if (lowerIsBetter) {
    return delta < 0 ? 'positive' : 'negative';
  }
  return delta > 0 ? 'positive' : 'negative';
}

type DeadlineGroupKey = 'on_time' | 'late' | 'overdue';

interface DeadlineBreakdownItem {
  id: string | number;
  title: string;
  dueLabel: string;
  badgeText: string;
  group: DeadlineGroupKey;
}

function toIsoDateKey(value?: string | null): string | null {
  if (!value) return null;
  const match = value.match(/^(\d{4}-\d{2}-\d{2})/);
  if (match) return match[1];
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString().slice(0, 10);
}

function diffDaysBetweenKeys(earlierKey: string, laterKey: string): number {
  const earlier = Date.parse(`${earlierKey}T00:00:00Z`);
  const later = Date.parse(`${laterKey}T00:00:00Z`);
  if (Number.isNaN(earlier) || Number.isNaN(later)) return 0;
  return Math.max(0, Math.round((later - earlier) / (24 * 60 * 60 * 1000)));
}

function formatDueDateLabel(dateKey: string): string {
  const parsed = new Date(`${dateKey}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return dateKey;
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(parsed);
}

function formatShortMonthDay(dateKey: string): string {
  const parsed = new Date(`${dateKey}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return dateKey;
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  }).format(parsed);
}

function toAnalyticsTasks(tasks: Task[]): AnalyticsTask[] {
  return tasks.map((task) => ({
    id: task.id,
    title: formatTaskTitle(task.title),
    status: task.status,
    priority: task.priority,
    due_date: task.due_date,
    created_at: task.created_at,
    updated_at: task.updated_at,
    completed_at: (task as Task & { completed_at?: string | null }).completed_at ?? null,
  }));
}

const PRESET_OPTIONS: Array<{ key: DatePreset; label: string }> = [
  { key: 'this_week', label: 'This Week' },
  { key: 'last_week', label: 'Last Week' },
  { key: 'this_month', label: 'This Month' },
  { key: 'last_month', label: 'Last Month' },
  { key: 'custom', label: 'Custom' },
];

export default function Analytics() {
  const { tasks, isLoading: tasksLoading, fetchTasks } = useTasks();

  const initialRange = getPresetRange('this_month');
  const [dateFilter, setDateFilter] = useState<DateRangeFilter>({
    preset: 'this_month',
    startDate: initialRange.startDate,
    endDate: initialRange.endDate,
  });

  const [trendMode, setTrendMode] = useState<'daily' | 'weekly' | 'monthly'>('daily');
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [trends, setTrends] = useState<AnalyticsTrends | null>(null);
  const [heatmap, setHeatmap] = useState<DailyActivity[]>([]);
  const [selectedDay, setSelectedDay] = useState<DailyActivity | null>(null);
  const [selectedDeadlineTab, setSelectedDeadlineTab] = useState<DeadlineGroupKey | null>(null);

  const [mlInsights, setMlInsights] = useState<MLInsightsResponse | null>(null);
  const [workloadPattern, setWorkloadPattern] = useState<WorkloadPatternsResponse | null>(null);

  const [estimateTitle, setEstimateTitle] = useState('');
  const [estimatePriority, setEstimatePriority] = useState<'low' | 'medium' | 'high'>('medium');
  const [estimateResult, setEstimateResult] = useState<CompletionEstimateResponse | null>(null);
  const [isEstimating, setIsEstimating] = useState(false);

  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchTasks();
  }, [fetchTasks]);

  const analyticsTasks = useMemo(() => toAnalyticsTasks(tasks), [tasks]);

  const deadlineBreakdown = useMemo(() => {
    const todayKey = formatLocalDate(new Date());
    const groups: Record<DeadlineGroupKey, DeadlineBreakdownItem[]> = {
      on_time: [],
      late: [],
      overdue: [],
    };

    analyticsTasks.forEach((task) => {
      const dueKey = toIsoDateKey(task.due_date);
      if (!dueKey) return;

      const completionTs = task.completed_at ?? task.updated_at;
      if (task.status === 'completed' && completionTs) {
        const completedKey = toIsoDateKey(completionTs);
        if (!completedKey) return;
        if (completedKey <= dueKey) {
          groups.on_time.push({
            id: task.id,
            title: task.title,
            dueLabel: `Due: ${formatDueDateLabel(dueKey)}`,
            badgeText: `Completed ${formatShortMonthDay(completedKey)}`,
            group: 'on_time',
          });
        } else {
          const daysLate = diffDaysBetweenKeys(dueKey, completedKey);
          groups.late.push({
            id: task.id,
            title: task.title,
            dueLabel: `Due: ${formatDueDateLabel(dueKey)}`,
            badgeText: `Completed ${daysLate}d late`,
            group: 'late',
          });
        }
      } else if (task.status === 'pending' && dueKey < todayKey) {
        const daysOverdue = diffDaysBetweenKeys(dueKey, todayKey);
        groups.overdue.push({
          id: task.id,
          title: task.title,
          dueLabel: `Due: ${formatDueDateLabel(dueKey)}`,
          badgeText: `${daysOverdue}d overdue`,
          group: 'overdue',
        });
      }
    });

    return groups;
  }, [analyticsTasks]);

  const activeDeadlineTab: DeadlineGroupKey = useMemo(() => {
    if (selectedDeadlineTab) return selectedDeadlineTab;
    if (deadlineBreakdown.overdue.length > 0) return 'overdue';
    if (deadlineBreakdown.late.length > 0) return 'late';
    if (deadlineBreakdown.on_time.length > 0) return 'on_time';
    return 'overdue';
  }, [selectedDeadlineTab, deadlineBreakdown]);

  const loadAnalytics = useCallback(
    async (startDate: string, endDate: string, taskSnapshot: AnalyticsTask[]) => {
      setIsLoading(true);
      setError(null);
      try {
        const [summaryRes, trendsRes, heatmapRes, insightsRes, patternRes] = await Promise.all([
          analyticsService.getSummary(startDate, endDate, taskSnapshot),
          analyticsService.getTrends(startDate, endDate, taskSnapshot),
          analyticsService.getHeatmap(startDate, endDate, taskSnapshot),
          analyticsService.getMLInsights(),
          analyticsService.getWorkloadPatterns(),
        ]);
        setSummary(summaryRes);
        setTrends(trendsRes);
        setHeatmap(heatmapRes);
        setMlInsights(insightsRes);
        setWorkloadPattern(patternRes);
      } catch (err: unknown) {
        const message = err instanceof Error ? err.message : 'Failed to load analytics data.';
        setError(message);
      } finally {
        setIsLoading(false);
      }
    },
    []
  );

  const dateRangeWarning = useMemo(() => {
    if (!dateFilter.startDate || !dateFilter.endDate) return null;
    if (dateFilter.startDate > dateFilter.endDate) {
      return 'Start date must be on or before end date.';
    }
    if (diffDaysBetweenKeys(dateFilter.startDate, dateFilter.endDate) > 366) {
      return 'Date range cannot exceed 366 days. Please select a shorter range.';
    }
    return null;
  }, [dateFilter.startDate, dateFilter.endDate]);

  useEffect(() => {
    if (tasksLoading || dateRangeWarning) return;
    loadAnalytics(dateFilter.startDate, dateFilter.endDate, analyticsTasks);
  }, [dateFilter.startDate, dateFilter.endDate, analyticsTasks, tasksLoading, dateRangeWarning, loadAnalytics]);

  const handlePresetClick = (preset: DatePreset) => {
    if (preset === 'custom') {
      setDateFilter((prev) => ({ ...prev, preset: 'custom' }));
      return;
    }
    const range = getPresetRange(preset);
    setSelectedDay(null);
    setDateFilter({
      preset,
      startDate: range.startDate,
      endDate: range.endDate,
    });
  };

  const handleDateInputChange = (field: 'startDate' | 'endDate', value: string) => {
    setSelectedDay(null);
    setDateFilter((prev) => ({
      ...prev,
      preset: 'custom',
      [field]: value,
    }));
  };

  const handleEstimateSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!estimateTitle.trim()) return;
    setIsEstimating(true);
    try {
      const result = await analyticsService.estimateCompletionTime({
        title: estimateTitle.trim(),
        priority: estimatePriority,
      });
      setEstimateResult(result);
    } finally {
      setIsEstimating(false);
    }
  };

  const activeTrendPoints = useMemo(() => {
    if (!trends) return [];
    if (trendMode === 'monthly') {
      return trends.monthly && trends.monthly.length > 0 ? trends.monthly : trends.weekly;
    }
    return trendMode === 'daily' ? trends.daily : trends.weekly;
  }, [trends, trendMode]);

  const maxTrendValue = useMemo(() => {
    if (activeTrendPoints.length === 0) return 1;
    return Math.max(
      1,
      ...activeTrendPoints.flatMap((pt) => [pt.created, pt.completed])
    );
  }, [activeTrendPoints]);

  const isEmptyUserState = !isLoading && !tasksLoading && tasks.length === 0;

  return (
    <AppLayout pageTitle="Task Analytics">
      <div className="analytics-page">
        {/* Header & Date Filter Bar */}
        <section className="analytics-header-card">
          <div className="analytics-header-top">
            <div>
              <h2>Productivity &amp; Task Analytics</h2>
              <p>
                Track completion velocity, deadline reliability, backlog health, and ML-driven patterns.
              </p>
            </div>
          </div>

          <div className="analytics-filter-bar">
            <div className="preset-buttons" role="group" aria-label="Date range presets">
              {PRESET_OPTIONS.map((option) => (
                <button
                  key={option.key}
                  type="button"
                  className={`preset-btn ${dateFilter.preset === option.key ? 'active' : ''}`}
                  onClick={() => handlePresetClick(option.key)}
                >
                  {option.label}
                </button>
              ))}
            </div>

            <div className="custom-date-inputs">
              <label className="date-field">
                <span>From</span>
                <input
                  type="date"
                  name="start_date"
                  value={dateFilter.startDate}
                  max={dateFilter.endDate}
                  onChange={(e) => handleDateInputChange('startDate', e.target.value)}
                />
              </label>
              <label className="date-field">
                <span>To</span>
                <input
                  type="date"
                  name="end_date"
                  value={dateFilter.endDate}
                  min={dateFilter.startDate}
                  onChange={(e) => handleDateInputChange('endDate', e.target.value)}
                />
              </label>
            </div>
          </div>
        </section>

        {/* Date Range Guard Warning */}
        {dateRangeWarning && (
          <div className="analytics-warning-banner" role="alert">
            <span>{dateRangeWarning}</span>
          </div>
        )}

        {/* Error Banner */}
        {error && (
          <div className="analytics-error-banner" role="alert">
            <span>{error}</span>
            <button
              type="button"
              className="btn-retry"
              onClick={() => loadAnalytics(dateFilter.startDate, dateFilter.endDate, analyticsTasks)}
            >
              Retry
            </button>
          </div>
        )}

        {/* Loading State */}
        {(isLoading || tasksLoading) && !summary ? (
          <div className="analytics-loading-state">
            <div className="analytics-spinner" />
            <p>Loading your analytics dashboard...</p>
          </div>
        ) : isEmptyUserState ? (
          <div className="analytics-empty-state">
            <h3>No tasks to analyze yet</h3>
            <p>
              Create and complete a few tasks to unlock your productivity trends, heatmaps, and ML estimates.
            </p>
            <Link to="/add-task" className="btn-create-first-task">
              + Create Your First Task
            </Link>
          </div>
        ) : summary ? (
          <>
            {/* 5 Summary KPI Cards */}
            <section className="kpi-cards-grid" aria-label="Analytics summary">
              <article className="kpi-card">
                <span className="kpi-label">Total Tasks</span>
                <strong className="kpi-value">{summary.total_tasks}</strong>
                <span
                  className={`kpi-delta ${getDeltaTone(summary.comparison.total_delta)}`}
                >
                  {formatDelta(summary.comparison.total_delta)}
                </span>
              </article>

              <article className="kpi-card">
                <span className="kpi-label">Completed</span>
                <strong className="kpi-value">{summary.completed_tasks}</strong>
                <span
                  className={`kpi-delta ${getDeltaTone(summary.comparison.completed_delta)}`}
                >
                  {formatDelta(summary.comparison.completed_delta)}
                </span>
              </article>

              <article className="kpi-card">
                <span className="kpi-label">Pending</span>
                <strong className="kpi-value">{summary.pending_tasks}</strong>
                <span
                  className={`kpi-delta ${getDeltaTone(summary.comparison.pending_delta, true)}`}
                >
                  {formatDelta(summary.comparison.pending_delta)}
                </span>
              </article>

              <article className="kpi-card">
                <span className="kpi-label">Overdue</span>
                <strong className="kpi-value">{summary.overdue_tasks}</strong>
                <span
                  className={`kpi-delta ${getDeltaTone(summary.comparison.overdue_delta, true)}`}
                >
                  {formatDelta(summary.comparison.overdue_delta)}
                </span>
              </article>

              <article className="kpi-card">
                <span className="kpi-label">Overall Completion %</span>
                <strong className="kpi-value">{summary.completion_rate}%</strong>
                <span
                  className={`kpi-delta ${getDeltaTone(summary.comparison.completion_rate_delta)}`}
                >
                  {formatDelta(summary.comparison.completion_rate_delta)}
                </span>
              </article>
            </section>

            {/* Daily & Weekly Progress Chart */}
            <section className="analytics-panel">
              <div className="panel-header-row">
                <div>
                  <h3>Task Creation vs. Completion Progress</h3>
                  <p>Compare newly created tasks against completed tasks across the selected period.</p>
                </div>
                <div className="trend-toggle-group" role="group" aria-label="Trend granularity">
                  <button
                    type="button"
                    className={`trend-toggle-btn ${trendMode === 'daily' ? 'active' : ''}`}
                    onClick={() => setTrendMode('daily')}
                  >
                    Daily
                  </button>
                  <button
                    type="button"
                    className={`trend-toggle-btn ${trendMode === 'weekly' ? 'active' : ''}`}
                    onClick={() => setTrendMode('weekly')}
                  >
                    Weekly
                  </button>
                  {trends?.monthly && trends.monthly.length > 0 && (
                    <button
                      type="button"
                      className={`trend-toggle-btn ${trendMode === 'monthly' ? 'active' : ''}`}
                      onClick={() => setTrendMode('monthly')}
                    >
                      Monthly
                    </button>
                  )}
                </div>
              </div>

              <div className="chart-legend">
                <span className="legend-item">
                  <span className="legend-swatch created" /> Created
                </span>
                <span className="legend-item">
                  <span className="legend-swatch completed" /> Completed
                </span>
              </div>

              {activeTrendPoints.length === 0 ? (
                <div className="panel-empty-note">No trend data available for this date range.</div>
              ) : (
                <div className="chart-scroll-wrapper">
                  <div className="chart-bars-track">
                    {activeTrendPoints.map((point) => {
                      const createdHeight = Math.round((point.created / maxTrendValue) * 100);
                      const completedHeight = Math.round((point.completed / maxTrendValue) * 100);
                      return (
                        <div key={`${point.date}-${point.label}`} className="trend-bucket">
                          <div className="trend-bar-pair">
                            <div
                              className="trend-bar created"
                              style={{ height: `${Math.max(createdHeight, point.created > 0 ? 6 : 0)}%` }}
                              title={`${point.label} (${point.date}) — Created: ${point.created}`}
                            >
                              <span className="bar-tooltip">Created: {point.created}</span>
                            </div>
                            <div
                              className="trend-bar completed"
                              style={{ height: `${Math.max(completedHeight, point.completed > 0 ? 6 : 0)}%` }}
                              title={`${point.label} (${point.date}) — Completed: ${point.completed}`}
                            >
                              <span className="bar-tooltip">Completed: {point.completed}</span>
                            </div>
                          </div>
                          <span className="trend-bucket-label">{point.label}</span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </section>

            {/* Member 4 Visualizations Section */}
            <section className="member4-section">
              <div className="heatmap-full-row">
                <ProductivityHeatmap
                  activity={heatmap}
                  startDate={dateFilter.startDate}
                  endDate={dateFilter.endDate}
                  onDateSelect={(day) => setSelectedDay(day)}
                />
                {selectedDay && (
                  <div className="selected-day-detail">
                    <div className="selected-day-header">
                      <div>
                        <strong>Selected Day: {selectedDay.date}</strong>
                        <span>{selectedDay.completedTasks} task(s) completed</span>
                      </div>
                      <button
                        type="button"
                        className="btn-clear-day"
                        onClick={() => setSelectedDay(null)}
                      >
                        Clear
                      </button>
                    </div>
                    {selectedDay.taskTitles && selectedDay.taskTitles.length > 0 ? (
                      <ul className="selected-day-tasks">
                        {selectedDay.taskTitles.map((title, idx) => (
                          <li key={idx}>{title}</li>
                        ))}
                      </ul>
                    ) : (
                      <p className="selected-day-empty">No completed task titles recorded for this day.</p>
                    )}
                  </div>
                )}
              </div>

              <div className="member4-grid">
                <WorkloadDistribution tasks={analyticsTasks} />
                <BacklogAging tasks={analyticsTasks} />
                <div className="deadline-slot">
                  <DeadlinePerformance tasks={analyticsTasks} />
                  <div className="deadline-breakdown-card">
                    <div
                      className="deadline-tabs"
                      role="tablist"
                      aria-label="Deadline task breakdown"
                    >
                      <button
                        type="button"
                        role="tab"
                        aria-selected={activeDeadlineTab === 'on_time'}
                        className={`deadline-tab-btn ${
                          activeDeadlineTab === 'on_time' ? 'active' : ''
                        }`}
                        onClick={() => setSelectedDeadlineTab('on_time')}
                      >
                        On Time ({deadlineBreakdown.on_time.length})
                      </button>
                      <button
                        type="button"
                        role="tab"
                        aria-selected={activeDeadlineTab === 'late'}
                        className={`deadline-tab-btn ${
                          activeDeadlineTab === 'late' ? 'active' : ''
                        }`}
                        onClick={() => setSelectedDeadlineTab('late')}
                      >
                        Completed Late ({deadlineBreakdown.late.length})
                      </button>
                      <button
                        type="button"
                        role="tab"
                        aria-selected={activeDeadlineTab === 'overdue'}
                        className={`deadline-tab-btn ${
                          activeDeadlineTab === 'overdue' ? 'active' : ''
                        }`}
                        onClick={() => setSelectedDeadlineTab('overdue')}
                      >
                        Overdue ({deadlineBreakdown.overdue.length})
                      </button>
                    </div>

                    {deadlineBreakdown[activeDeadlineTab].length === 0 ? (
                      <p className="deadline-empty-msg">No tasks in this category.</p>
                    ) : (
                      <ul className="deadline-task-list">
                        {deadlineBreakdown[activeDeadlineTab].map((item) => (
                          <li key={item.id} className="deadline-task-row">
                            <div className="deadline-task-info">
                              <span className="deadline-task-title">{item.title}</span>
                              <span className="deadline-task-due">{item.dueLabel}</span>
                            </div>
                            <span className={`deadline-status-badge tone-${item.group}`}>
                              {item.badgeText}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>
                <PriorityDistribution tasks={analyticsTasks} />
              </div>
            </section>

            {/* Member 5 ML Insights & Predictions Section */}
            <section className="ml-section">
              <div className="ml-section-header">
                <h3>ML Insights &amp; Predictions</h3>
                <p>Adaptive productivity coaching, workload clustering, and completion-time estimation.</p>
              </div>

              {(mlInsights?.insufficient_data || workloadPattern?.insufficient_data) && (
                <div className="ml-insufficient-banner" role="status">
                  {mlInsights?.message ||
                    workloadPattern?.message ||
                    'Not enough task history yet for full ML predictions. Complete more tasks to unlock deeper insights.'}
                </div>
              )}

              <div className="ml-cards-grid">
                {/* Adaptive Productivity Insights */}
                <article className="analytics-panel ml-card">
                  <h4>Adaptive Productivity Insights</h4>
                  {mlInsights?.insufficient_data ? (
                    <p className="panel-empty-note">
                      {mlInsights.message || 'ML insights not available yet.'}
                    </p>
                  ) : mlInsights && mlInsights.insights.length > 0 ? (
                    <>
                      <ul className="ml-insights-list">
                        {mlInsights.insights.map((item, idx) => (
                          <li key={idx}>{item}</li>
                        ))}
                      </ul>
                      {mlInsights.anomalies && mlInsights.anomalies.length > 0 && (
                        <div className="ml-anomalies-block">
                          <span className="ml-sub-heading">Detected Anomalies</span>
                          <div className="ml-anomalies-list">
                            {mlInsights.anomalies.map((anomaly, idx) => (
                              <div key={`${anomaly.date}-${idx}`} className="ml-anomaly-item">
                                <span className="anomaly-date-badge">{anomaly.date}</span>
                                <span className="anomaly-reason">{anomaly.reason}</span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </>
                  ) : (
                    <p className="panel-empty-note">No productivity insights generated yet.</p>
                  )}
                </article>

                {/* Workload Pattern Cluster */}
                <article className="analytics-panel ml-card">
                  <h4>Workload Pattern Cluster</h4>
                  {workloadPattern?.insufficient_data ? (
                    <p className="panel-empty-note">
                      {workloadPattern.message || 'Workload pattern data not available yet.'}
                    </p>
                  ) : workloadPattern ? (
                    <div className="workload-cluster-body">
                      <span className="cluster-badge">{workloadPattern.pattern_name}</span>
                      <p className="cluster-description">{workloadPattern.description}</p>
                      {workloadPattern.metrics && Object.keys(workloadPattern.metrics).length > 0 && (
                        <div className="cluster-metrics-row">
                          {Object.entries(workloadPattern.metrics).map(([key, val]) => (
                            <div key={key} className="cluster-metric-chip">
                              <span>{key.replace(/_/g, ' ')}</span>
                              <strong>{val}</strong>
                            </div>
                          ))}
                        </div>
                      )}
                      {workloadPattern.clusters && workloadPattern.clusters.length > 1 && (
                        <div className="cluster-pills-row">
                          {workloadPattern.clusters.map((cluster) => (
                            <span key={cluster.cluster_id} className="cluster-mini-pill">
                              {cluster.label} · {cluster.week_count}w
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="panel-empty-note">No workload cluster identified yet.</p>
                  )}
                </article>

                {/* Task Completion Time Estimator */}
                <article className="analytics-panel ml-card">
                  <h4>Task Completion Time Estimator</h4>
                  <form className="estimator-form" onSubmit={handleEstimateSubmit}>
                    <label className="estimator-field">
                      <span>Task Title</span>
                      <input
                        type="text"
                        placeholder="e.g., Prepare quarterly release notes"
                        value={estimateTitle}
                        onChange={(e) => setEstimateTitle(e.target.value)}
                        required
                      />
                    </label>

                    <label className="estimator-field">
                      <span>Priority</span>
                      <select
                        value={estimatePriority}
                        onChange={(e) =>
                          setEstimatePriority(e.target.value as 'low' | 'medium' | 'high')
                        }
                      >
                        <option value="low">Low</option>
                        <option value="medium">Medium</option>
                        <option value="high">High</option>
                      </select>
                    </label>

                    <button
                      type="submit"
                      className="btn-estimate"
                      disabled={isEstimating || !estimateTitle.trim()}
                    >
                      {isEstimating ? 'Estimating...' : 'Estimate Time'}
                    </button>
                  </form>

                  {estimateResult && (
                    <div className="estimator-result">
                      {estimateResult.insufficient_data ? (
                        <p className="panel-empty-note">
                          {estimateResult.message || 'ML estimator not available yet.'}
                        </p>
                      ) : (
                        <>
                          <div className="estimate-value-row">
                            <span>Estimated Turnaround:</span>
                            <strong>
                              ~{estimateResult.estimated_days} day(s)
                              {typeof estimateResult.estimated_hours === 'number'
                                ? ` (${estimateResult.estimated_hours.toFixed(1)} hrs)`
                                : ''}
                            </strong>
                          </div>
                          {estimateResult.warnings && estimateResult.warnings.length > 0 && (
                            <p className="estimate-friendly-note">
                              Estimate based on task data — accuracy improves as you complete more tasks.
                            </p>
                          )}
                        </>
                      )}
                    </div>
                  )}
                </article>
              </div>
            </section>
          </>
        ) : null}
      </div>
    </AppLayout>
  );
}
