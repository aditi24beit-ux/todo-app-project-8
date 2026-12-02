import { useId } from 'react';
import type { AnalyticsTask, PriorityLevel } from './types';
import './analytics.css';

interface PriorityDistributionProps {
  tasks: AnalyticsTask[];
}

const priorityLevels: PriorityLevel[] = ['low', 'medium', 'high'];

export function PriorityDistribution({ tasks }: PriorityDistributionProps) {
  const titleId = useId();
  const counts: Record<PriorityLevel, number> = { low: 0, medium: 0, high: 0 };
  tasks.forEach((task) => {
    if (task.priority) counts[task.priority] += 1;
  });

  const total = priorityLevels.reduce((sum, priority) => sum + counts[priority], 0);

  return (
    <section className="analytics-widget" aria-labelledby={titleId}>
      <div className="analytics-widget-heading">
        <div>
          <h2 id={titleId}>Priority distribution</h2>
          <p>Tasks by assigned priority</p>
        </div>
        <span className="analytics-total-badge">{total} prioritized</span>
      </div>

      <div className="priority-list" role="list" aria-label="Tasks by priority">
        {priorityLevels.map((priority) => {
          const count = counts[priority];
          const percentage = total === 0 ? 0 : Math.round((count / total) * 100);
          return (
            <div className="priority-row" role="listitem" key={priority}>
              <div className="priority-row-heading">
                <span className={`priority-dot priority-${priority}`} aria-hidden="true" />
                <span className="priority-name">{priority[0].toUpperCase() + priority.slice(1)}</span>
                <strong>{count}</strong>
                <span className="priority-percent">{percentage}%</span>
              </div>
              <div className="analytics-bar-track" aria-label={`${percentage}% of prioritized tasks`}>
                <span className={`analytics-bar-fill priority-fill-${priority}`} style={{ width: `${percentage}%` }} />
              </div>
            </div>
          );
        })}
      </div>
      {total === 0 && <p className="analytics-hint">No tasks have a priority assigned.</p>}
    </section>
  );
}
