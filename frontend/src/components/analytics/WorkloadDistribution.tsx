import { useId, useState } from 'react';
import { addDays, daysBetween, formatLongDate, formatShortDate, localToday, toDateKey } from './analyticsUtils';
import type { AnalyticsTask } from './types';
import './analytics.css';

interface WorkloadDistributionProps {
  tasks: AnalyticsTask[];
  today?: string;
  daysToShow?: number;
  highWorkloadThreshold?: number;
}

function deriveHighWorkloadThreshold(counts: number[]): number {
  if (counts.length === 0) return 3;
  const average = counts.reduce((sum, count) => sum + count, 0) / counts.length;
  const variance = counts.reduce((sum, count) => sum + (count - average) ** 2, 0) / counts.length;
  return Math.max(3, Math.ceil(average + Math.sqrt(variance) * 1.5));
}

export function WorkloadDistribution({
  tasks,
  today = localToday(),
  daysToShow = 14,
  highWorkloadThreshold,
}: WorkloadDistributionProps) {
  const titleId = useId();
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const startDate = toDateKey(today) ?? localToday();
  const dayCount = Math.max(1, Math.floor(daysToShow));
  const dates = Array.from({ length: dayCount }, (_, index) => addDays(startDate, index));
  const pendingTasks = tasks.filter((task) => task.status !== 'completed');
  const datedTasks = pendingTasks
    .map((task) => ({ task, dueDate: task.due_date ? toDateKey(task.due_date) : null }))
    .filter((item): item is { task: AnalyticsTask; dueDate: string } => item.dueDate !== null);
  const overdueTasks = datedTasks.filter(({ dueDate }) => dueDate < startDate);
  const tasksByDate = new Map<string, AnalyticsTask[]>();

  datedTasks.forEach(({ task, dueDate }) => {
    if (dates.includes(dueDate)) {
      tasksByDate.set(dueDate, [...(tasksByDate.get(dueDate) ?? []), task]);
    }
  });

  const counts = dates.map((date) => tasksByDate.get(date)?.length ?? 0);
  const workloadWarningThreshold = highWorkloadThreshold ?? deriveHighWorkloadThreshold(counts);
  const maxCount = Math.max(1, ...counts);
  const selectedTasks = selectedDate ? tasksByDate.get(selectedDate) ?? [] : [];
  const noDeadlineCount = pendingTasks.filter((task) => !task.due_date).length;
  const upcomingCount = counts.reduce((sum, count) => sum + count, 0);

  return (
    <section className="analytics-widget" aria-labelledby={titleId}>
      <div className="analytics-widget-heading">
        <div>
          <h2 id={titleId}>Workload distribution</h2>
          <p>Pending tasks due over the next {dayCount} days</p>
        </div>
        <span className="analytics-total-badge">{upcomingCount} scheduled</span>
      </div>

      <div className="workload-chart" role="group" aria-label="Pending tasks due each day">
        {dates.map((date) => {
          const dayTasks = tasksByDate.get(date) ?? [];
          const count = dayTasks.length;
          const isHigh = count >= workloadWarningThreshold && count > 0;
          const isToday = date === startDate;
          const dateLabel = formatLongDate(date);
          const relativeLabel = isToday ? 'Today' : formatShortDate(date);
          const barHeight = count === 0 ? '3%' : `${Math.max(8, (count / maxCount) * 100)}%`;

          return (
            <button
              key={date}
              type="button"
              className={`workload-day${isHigh ? ' is-high-workload' : ''}${selectedDate === date ? ' is-selected' : ''}`}
              aria-label={`${dateLabel}: ${count} pending ${count === 1 ? 'task' : 'tasks'}${isHigh ? ', high workload' : ''}`}
              aria-pressed={selectedDate === date}
              onClick={() => setSelectedDate(date)}
            >
              <span className="workload-count">{count}</span>
              <span className="workload-track">
                <span className="workload-bar" style={{ height: barHeight }} />
              </span>
              <span className="workload-date">{relativeLabel}</span>
              {isHigh && <span className="workload-warning">High</span>}
            </button>
          );
        })}
      </div>

      {selectedDate && (
        <div className="analytics-selection" role="region" aria-live="polite" aria-label={`Tasks due ${formatLongDate(selectedDate)}`}>
          <h3>Due {formatLongDate(selectedDate)}</h3>
          {selectedTasks.length > 0 ? (
            <ul>{selectedTasks.map((task) => <li key={task.id}>{task.title}</li>)}</ul>
          ) : (
            <p>No pending tasks are due on this date.</p>
          )}
        </div>
      )}

      <div className="workload-footer">
        <div className="overdue-list" aria-label="Overdue tasks">
          <h3>Overdue <span>{overdueTasks.length}</span></h3>
          {overdueTasks.length > 0 ? (
            <ul>
              {overdueTasks.map(({ task, dueDate }) => (
                <li key={task.id}>
                  <span>{task.title}</span>
                  <small>{daysBetween(dueDate, startDate) ?? 0} days late</small>
                </li>
              ))}
            </ul>
          ) : (
            <p>No overdue tasks.</p>
          )}
        </div>
        {noDeadlineCount > 0 && (
          <p className="analytics-hint">{noDeadlineCount} pending {noDeadlineCount === 1 ? 'task has' : 'tasks have'} no due date.</p>
        )}
      </div>
    </section>
  );
}
