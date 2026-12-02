import { useId } from 'react';
import { localToday, toDateKey } from './analyticsUtils';
import type { AnalyticsTask } from './types';
import './analytics.css';

interface DeadlinePerformanceProps {
  tasks: AnalyticsTask[];
  today?: string;
}

export function DeadlinePerformance({ tasks, today = localToday() }: DeadlinePerformanceProps) {
  const titleId = useId();
  const todayKey = toDateKey(today) ?? localToday();
  const performance = { onTime: 0, late: 0, overdue: 0 };
  let estimatedCompletionDates = 0;

  tasks.forEach((task) => {
    const dueDate = task.due_date ? toDateKey(task.due_date) : null;
    if (!dueDate) return;

    const completionTimestamp = task.completed_at ?? task.updated_at;
    if (task.status === 'completed' && completionTimestamp) {
      const completedDate = toDateKey(completionTimestamp);
      if (!completedDate) return;
      if (!task.completed_at) estimatedCompletionDates += 1;
      if (completedDate <= dueDate) performance.onTime += 1;
      else performance.late += 1;
    } else if (task.status === 'pending' && dueDate < todayKey) {
      performance.overdue += 1;
    }
  });

  const total = performance.onTime + performance.late + performance.overdue;
  const metrics = [
    { key: 'onTime', label: 'Completed on time', count: performance.onTime, tone: 'success' },
    { key: 'late', label: 'Completed late', count: performance.late, tone: 'warning' },
    { key: 'overdue', label: 'Currently overdue', count: performance.overdue, tone: 'danger' },
  ] as const;

  return (
    <section className="analytics-widget" aria-labelledby={titleId}>
      <div className="analytics-widget-heading">
        <div>
          <h2 id={titleId}>Deadline performance</h2>
          <p>Completion against tasks with a due date</p>
        </div>
        <span className="analytics-total-badge">{total} tracked</span>
      </div>

      <div className="deadline-metrics">
        {metrics.map((metric) => {
          const percentage = total === 0 ? 0 : Math.round((metric.count / total) * 100);
          return (
            <div className={`deadline-metric tone-${metric.tone}`} key={metric.key}>
              <div className="deadline-metric-label">
                <span>{metric.label}</span>
                <strong>{metric.count}</strong>
              </div>
              <div className="analytics-bar-track" aria-label={`${percentage}% of tracked tasks`}>
                <span className="analytics-bar-fill" style={{ width: `${percentage}%` }} />
              </div>
              <small>{percentage}% of tracked tasks</small>
            </div>
          );
        })}
      </div>
      {total === 0 && <p className="analytics-hint">No dated tasks are available for deadline analysis.</p>}
      {estimatedCompletionDates > 0 && (
        <p className="analytics-hint">
          Completion timing uses the last updated timestamp for {estimatedCompletionDates} completed {estimatedCompletionDates === 1 ? 'task' : 'tasks'} without a completion timestamp.
        </p>
      )}
    </section>
  );
}
