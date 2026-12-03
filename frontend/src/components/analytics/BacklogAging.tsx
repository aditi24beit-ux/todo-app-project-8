import { useId } from 'react';
import { daysBetween, localToday } from './analyticsUtils';
import type { AnalyticsTask } from './types';
import './analytics.css';

interface BacklogAgingProps {
  tasks: AnalyticsTask[];
  today?: string;
}

const ageGroups = [
  { key: '0-2', label: '0–2 days', tone: 'fresh' },
  { key: '3-7', label: '3–7 days', tone: 'recent' },
  { key: '8-14', label: '8–14 days', tone: 'aging' },
  { key: '15+', label: 'More than 14 days', tone: 'old' },
] as const;

export function BacklogAging({ tasks, today = localToday() }: BacklogAgingProps) {
  const titleId = useId();
  const groups = new Map(ageGroups.map((group) => [group.key, 0]));
  let missingCreationDate = 0;

  tasks.filter((task) => task.status !== 'completed').forEach((task) => {
    if (!task.created_at) {
      missingCreationDate += 1;
      return;
    }
    const ageInDays = daysBetween(task.created_at, today);
    if (ageInDays === null) {
      missingCreationDate += 1;
      return;
    }
    const age = Math.max(0, ageInDays);
    if (age <= 2) groups.set('0-2', (groups.get('0-2') ?? 0) + 1);
    else if (age <= 7) groups.set('3-7', (groups.get('3-7') ?? 0) + 1);
    else if (age <= 14) groups.set('8-14', (groups.get('8-14') ?? 0) + 1);
    else groups.set('15+', (groups.get('15+') ?? 0) + 1);
  });

  const total = [...groups.values()].reduce((sum, count) => sum + count, 0);
  const maxCount = Math.max(1, ...groups.values());

  return (
    <section className="analytics-widget" aria-labelledby={titleId}>
      <div className="analytics-widget-heading">
        <div>
          <h2 id={titleId}>Backlog aging</h2>
          <p>Unfinished tasks grouped by time in your backlog</p>
        </div>
        <span className="analytics-total-badge">{total} unfinished</span>
      </div>

      <div className="analytics-bar-list" role="list" aria-label="Unfinished tasks by age">
        {ageGroups.map((group) => {
          const count = groups.get(group.key) ?? 0;
          const percentage = total === 0 ? 0 : Math.round((count / total) * 100);
          return (
            <div className="analytics-bar-row" role="listitem" key={group.key}>
              <div className="analytics-bar-label">
                <span>{group.label}</span>
                <strong>{count}</strong>
              </div>
              <div className="analytics-bar-track" aria-label={`${count} tasks, ${percentage}%`}>
                <span className={`analytics-bar-fill tone-${group.tone}`} style={{ width: `${(count / maxCount) * 100}%` }} />
              </div>
            </div>
          );
        })}
      </div>

      {missingCreationDate > 0 && (
        <p className="analytics-hint">{missingCreationDate} unfinished {missingCreationDate === 1 ? 'task has' : 'tasks have'} no valid creation date and are excluded from age groups.</p>
      )}
    </section>
  );
}
