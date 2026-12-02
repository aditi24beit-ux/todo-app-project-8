import { useId, useState } from 'react';
import { formatLongDate, getDateRange, parseISODate } from './analyticsUtils';
import type { DailyActivity } from './types';
import './analytics.css';

interface ProductivityHeatmapProps {
  activity: DailyActivity[];
  startDate: string;
  endDate: string;
  onDateSelect?: (activity: DailyActivity) => void;
}

const weekdayLabels = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

function getActivityLevel(count: number): number {
  if (count <= 0) return 0;
  if (count === 1) return 1;
  if (count <= 3) return 2;
  if (count <= 6) return 3;
  return 4;
}

export function ProductivityHeatmap({
  activity,
  startDate,
  endDate,
  onDateSelect,
}: ProductivityHeatmapProps) {
  const titleId = useId();
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const dates = getDateRange(startDate, endDate);
  const firstDate = parseISODate(dates[0] ?? startDate);
  const leadingDays = firstDate?.getUTCDay() ?? 0;
  const weekCount = Math.max(1, Math.ceil((leadingDays + dates.length) / 7));
  const activityByDate = new Map(activity.map((item) => [item.date, item]));
  const monthLabels = new Map<number, string>();
  let previousMonth = '';

  dates.forEach((dateKey, index) => {
    const date = parseISODate(dateKey);
    if (!date) return;
    const monthKey = `${date.getUTCFullYear()}-${date.getUTCMonth()}`;
    const weekIndex = Math.floor((leadingDays + index) / 7);
    if ((index === 0 || monthKey !== previousMonth) && !monthLabels.has(weekIndex)) {
      monthLabels.set(
        weekIndex,
        new Intl.DateTimeFormat('en-US', { month: 'short', timeZone: 'UTC' }).format(date),
      );
    }
    previousMonth = monthKey;
  });

  const selectedActivity = selectedDate
    ? activityByDate.get(selectedDate) ?? { date: selectedDate, completedTasks: 0, taskTitles: [] }
    : null;

  return (
    <section className="analytics-widget" aria-labelledby={titleId}>
      <div className="analytics-widget-heading">
        <div>
          <h2 id={titleId}>Productivity heatmap</h2>
          <p>Completed tasks from {formatLongDate(startDate)} to {formatLongDate(endDate)}</p>
        </div>
        <span className="analytics-total-badge">
          {dates.reduce((sum, date) => sum + (activityByDate.get(date)?.completedTasks ?? 0), 0)} completed
        </span>
      </div>

      {dates.length === 0 ? (
        <p className="analytics-empty">Choose a valid date range to see activity.</p>
      ) : (
        <>
          <div className="heatmap-layout">
            <div className="heatmap-weekdays" aria-hidden="true">
              {weekdayLabels.map((label, index) => (
                <span key={label} style={{ gridRow: index + 1 }}>{label}</span>
              ))}
            </div>
            <div className="heatmap-scroll">
              <div
                className="heatmap-months"
                style={{ gridTemplateColumns: `repeat(${weekCount}, var(--heatmap-cell-size))` }}
                aria-hidden="true"
              >
                {Array.from(monthLabels.entries()).map(([weekIndex, label]) => (
                  <span key={`${weekIndex}-${label}`} style={{ gridColumn: weekIndex + 1 }}>{label}</span>
                ))}
              </div>
              <div
                className="heatmap-grid"
                role="group"
                aria-label={`Daily completed task activity from ${startDate} to ${endDate}`}
                style={{ gridTemplateColumns: `repeat(${weekCount}, var(--heatmap-cell-size))` }}
              >
                {dates.map((dateKey, index) => {
                  const completedTasks = activityByDate.get(dateKey)?.completedTasks ?? 0;
                  const position = leadingDays + index;
                  const fullDate = formatLongDate(dateKey);
                  const countLabel = `${completedTasks} ${completedTasks === 1 ? 'task' : 'tasks'} completed`;

                  return (
                    <button
                      key={dateKey}
                      type="button"
                      className={`heatmap-cell activity-level-${getActivityLevel(completedTasks)}${selectedDate === dateKey ? ' is-selected' : ''}`}
                      style={{ gridColumn: Math.floor(position / 7) + 1, gridRow: (position % 7) + 1 }}
                      aria-label={`${fullDate}: ${countLabel}`}
                      aria-pressed={selectedDate === dateKey}
                      title={`${fullDate}: ${countLabel}`}
                      onClick={() => {
                        setSelectedDate(dateKey);
                        onDateSelect?.(activityByDate.get(dateKey) ?? { date: dateKey, completedTasks: 0, taskTitles: [] });
                      }}
                    />
                  );
                })}
              </div>
            </div>
          </div>

          <div className="heatmap-legend" aria-label="Activity intensity legend">
            <span>Less</span>
            {[0, 1, 2, 3, 4].map((level) => (
              <span key={level} className={`heatmap-legend-cell activity-level-${level}`} aria-hidden="true" />
            ))}
            <span>More</span>
          </div>

          {selectedActivity ? (
            <div className="heatmap-selection" role="region" aria-live="polite" aria-label={`Activity on ${formatLongDate(selectedDate!)}`}>
              <h3>Activity on {formatLongDate(selectedDate!)}</h3>
              {selectedActivity.completedTasks > 0 ? (
                <>
                  <p>{selectedActivity.completedTasks} {selectedActivity.completedTasks === 1 ? 'task' : 'tasks'} completed.</p>
                  {selectedActivity.taskTitles && selectedActivity.taskTitles.length > 0 && (
                    <ul>
                      {selectedActivity.taskTitles.map((title) => <li key={title}>{title}</li>)}
                    </ul>
                  )}
                </>
              ) : (
                <p>No tasks were completed on this date.</p>
              )}
            </div>
          ) : (
            <p className="analytics-hint">Select a date to inspect its activity.</p>
          )}
        </>
      )}
    </section>
  );
}
