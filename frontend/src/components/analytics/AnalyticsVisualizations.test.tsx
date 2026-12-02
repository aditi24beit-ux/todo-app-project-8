import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import sampleData from './sampleAnalyticsData.json';
import {
  BacklogAging,
  DeadlinePerformance,
  PriorityDistribution,
  ProductivityHeatmap,
  WorkloadDistribution,
} from './index';
import type { AnalyticsTask, DailyActivity } from './types';

const sampleTasks = sampleData.tasks as AnalyticsTask[];
const sampleActivity = sampleData.activity as DailyActivity[];

describe('analytics visualization components', () => {
  it('renders heatmap intensity and shows the selected date activity', () => {
    render(
      <ProductivityHeatmap
        activity={sampleActivity}
        startDate="2026-12-01"
        endDate="2026-12-03"
      />,
    );

    const twoTasks = screen.getByRole('button', { name: 'December 1, 2026: 2 tasks completed' });
    const fourTasks = screen.getByRole('button', { name: 'December 2, 2026: 4 tasks completed' });
    expect(twoTasks.className).toContain('activity-level-2');
    expect(fourTasks.className).toContain('activity-level-3');

    fireEvent.click(twoTasks);
    expect(screen.getByRole('region', { name: 'Activity on December 1, 2026' }).textContent)
      .toContain('Review pull request');
  });

  it('highlights heavy days and lets users inspect due tasks separately from overdue tasks', () => {
    render(<WorkloadDistribution tasks={sampleTasks} today="2026-12-02" daysToShow={5} />);

    const busyDay = screen.getByRole('button', {
      name: 'December 2, 2026: 3 pending tasks, high workload',
    });
    expect(busyDay.className).toContain('is-high-workload');
    expect(screen.getByText('Update roadmap')).toBeTruthy();
    fireEvent.click(busyDay);
    expect(screen.getByRole('region', { name: 'Tasks due December 2, 2026' }).textContent)
      .toContain('Confirm launch plan');
    expect(screen.getByText('1 days late')).toBeTruthy();
  });

  it('groups unfinished tasks into the requested backlog age ranges', () => {
    render(<BacklogAging tasks={sampleTasks} today="2026-12-02" />);
    const region = screen.getByRole('region', { name: 'Backlog aging' });

    expect(region.textContent).toContain('0–2 days1');
    expect(region.textContent).toContain('3–7 days1');
    expect(region.textContent).toContain('8–14 days2');
    expect(region.textContent).toContain('More than 14 days2');
  });

  it('separates on-time, late, and currently overdue tasks', () => {
    render(<DeadlinePerformance tasks={sampleTasks} today="2026-12-02" />);
    const region = screen.getByRole('region', { name: 'Deadline performance' });

    expect(region.textContent).toContain('Completed on time1');
    expect(region.textContent).toContain('Completed late1');
    expect(region.textContent).toContain('Currently overdue1');
    expect(region.textContent).toContain('last updated timestamp');
  });

  it('shows task counts and proportions for each priority', () => {
    render(<PriorityDistribution tasks={sampleTasks} />);
    const region = screen.getByRole('region', { name: 'Priority distribution' });

    expect(region.textContent).toContain('Low2');
    expect(region.textContent).toContain('Medium3');
    expect(region.textContent).toContain('High3');
    expect(region.textContent).toContain('38%');
  });
});
