import { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import AppLayout from '../../components/Layout/AppLayout';
import procrastinationService, {
  type ProcrastinationAnalysis,
} from '../../services/procrastinationService';
import './ProcrastinationAnalyzer.css';

function formatResponseTime(ms: number | undefined): string {
  if (typeof ms !== 'number' || Number.isNaN(ms)) return '';
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)}s` : `${ms}ms`;
}

export default function ProcrastinationAnalyzer() {
  const [analysis, setAnalysis] = useState<ProcrastinationAnalysis | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalysis = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await procrastinationService.analyze();
      setAnalysis(data);
    } catch (err: unknown) {
      const msg =
        err instanceof Error
          ? err.message
          : 'Failed to load procrastination analysis.';
      setError(msg);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    const fetchInitial = async () => {
      try {
        const data = await procrastinationService.analyze();
        if (!cancelled) {
          setAnalysis(data);
        }
      } catch (err: unknown) {
        if (!cancelled) {
          const msg =
            err instanceof Error
              ? err.message
              : 'Failed to load procrastination analysis.';
          setError(msg);
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    };
    fetchInitial();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <AppLayout pageTitle="AI Procrastination Analyzer">
      <div className="analyzer-view">
        {/* Top Banner */}
        <div className="analyzer-header-banner">
          <div>
            <h2>Delay & Postponement Pattern Analyzer</h2>
            <p>
              Detects patterns in delayed and repeatedly postponed tasks from your
              real task history and explains possible root causes.
            </p>
          </div>
          <button
            type="button"
            className="btn-refresh-analysis"
            onClick={loadAnalysis}
            disabled={isLoading}
          >
            {isLoading ? 'Analyzing...' : '↻ Re-run Analysis'}
          </button>
        </div>

        {error && (
          <div className="analyzer-error-alert" role="alert">
            {error}
          </div>
        )}

        {isLoading && !analysis ? (
          <div className="analyzer-loading-card">
            <div className="analyzer-spinner" />
            <p>Analyzing your real task & deadline history with Gemini & Groq...</p>
          </div>
        ) : analysis ? (
          <>
            {/* Risk & Score Overview */}
            <div className="analyzer-score-card">
              <div className="score-left">
                <span className="score-eyebrow">PROCRASTINATION RISK</span>
                <div className="score-headline">
                  <span className={`risk-badge-lg risk-${analysis.risk_level}`}>
                    {analysis.risk_level.toUpperCase()} RISK
                  </span>
                  <span className="score-value">
                    Score: <strong>{analysis.procrastination_score}</strong>/100
                  </span>
                </div>
                <p className="score-summary-msg">{analysis.message}</p>
              </div>
              <div className="score-meter-wrap">
                <div className="score-meter-track">
                  <div
                    className={`score-meter-fill risk-${analysis.risk_level}`}
                    style={{ width: `${analysis.procrastination_score}%` }}
                  />
                </div>
                <span className="score-meter-caption">
                  Based on {analysis.total_tasks} task(s) &{' '}
                  {analysis.total_postponements} postponement event(s)
                </span>
              </div>
            </div>

            {/* 5 Real Metrics */}
            <div className="analyzer-metrics-grid">
              <div className="analyzer-metric-card">
                <span className="metric-label">Total Tasks</span>
                <span className="metric-num">{analysis.total_tasks}</span>
                <span className="metric-sub">
                  {analysis.completed_tasks} completed · {analysis.pending_tasks} pending
                </span>
              </div>
              <div className="analyzer-metric-card">
                <span className="metric-label">Postponements</span>
                <span className="metric-num">{analysis.total_postponements}</span>
                <span className="metric-sub">Total due date shifts</span>
              </div>
              <div className="analyzer-metric-card">
                <span className="metric-label">Repeatedly Postponed</span>
                <span className="metric-num">
                  {analysis.repeatedly_postponed_count}
                </span>
                <span className="metric-sub">Tasks moved 2+ times</span>
              </div>
              <div className="analyzer-metric-card">
                <span className="metric-label">Overdue Tasks</span>
                <span className="metric-num">{analysis.overdue_tasks_count}</span>
                <span className="metric-sub">Pending past due date</span>
              </div>
              <div className="analyzer-metric-card">
                <span className="metric-label">Avg Delay Shift</span>
                <span className="metric-num">{analysis.avg_delay_days}d</span>
                <span className="metric-sub">Days pushed per change</span>
              </div>
            </div>

            {/* Detected Patterns */}
            <div className="analyzer-section-card">
              <div className="section-title-row">
                <h3>Detected Behavioral Patterns</h3>
                <span className="section-badge">
                  {analysis.detected_patterns.length} pattern(s)
                </span>
              </div>

              {analysis.detected_patterns.length === 0 ? (
                <div className="analyzer-empty-note">
                  No procrastination patterns detected from your current task history.
                  {analysis.total_tasks === 0 && (
                    <>
                      {' '}
                      <Link to="/add-task">Create your first task</Link> to start
                      tracking.
                    </>
                  )}
                </div>
              ) : (
                <div className="patterns-grid">
                  {analysis.detected_patterns.map((pattern) => (
                    <div
                      key={pattern.pattern_key}
                      className={`pattern-card severity-${pattern.severity}`}
                    >
                      <div className="pattern-card-top">
                        <h4>{pattern.title}</h4>
                        <span className={`severity-pill ${pattern.severity}`}>
                          {pattern.severity}
                        </span>
                      </div>
                      <p className="pattern-desc">{pattern.description}</p>
                      {pattern.affected_tasks.length > 0 && (
                        <div className="pattern-tasks-chips">
                          {pattern.affected_tasks.slice(0, 4).map((title, idx) => (
                            <span key={idx} className="task-chip">
                              {title}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Possible Causes & Recommendations */}
            <div className="analyzer-two-col">
              <div className="analyzer-section-card">
                <h3>Possible Root Causes</h3>
                {analysis.possible_causes.length === 0 ? (
                  <p className="analyzer-empty-note">
                    No delay causes to diagnose yet — your tasks are on track.
                  </p>
                ) : (
                  <div className="causes-list">
                    {analysis.possible_causes.map((item, idx) => (
                      <div key={idx} className="cause-item">
                        <h4>{item.cause}</h4>
                        <p>{item.explanation}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="analyzer-section-card">
                <h3>Actionable Recommendations</h3>
                {analysis.recommendations.length === 0 ? (
                  <p className="analyzer-empty-note">
                    Keep maintaining realistic due dates and clear task steps.
                  </p>
                ) : (
                  <ul className="recommendations-list">
                    {analysis.recommendations.map((rec, idx) => (
                      <li key={idx}>{rec}</li>
                    ))}
                  </ul>
                )}
              </div>
            </div>

            {/* Dual AI Insights */}
            <div className="analyzer-two-col">
              <div className="analyzer-section-card ai-insight-card">
                <div className="ai-model-header">
                  <span className="ai-model-badge gemini">Gemini 3.1 Flash Lite</span>
                  <span className="ai-latency-label">
                    {formatResponseTime(analysis.gemini_response_time_ms)}
                  </span>
                </div>
                <p className="ai-insight-text">{analysis.gemini_insight}</p>
              </div>

              <div className="analyzer-section-card ai-insight-card">
                <div className="ai-model-header">
                  <span className="ai-model-badge groq">Groq Behavioral Coach</span>
                  <span className="ai-latency-label">
                    {formatResponseTime(analysis.groq_response_time_ms)}
                  </span>
                </div>
                <p className="ai-insight-text">{analysis.groq_insight}</p>
              </div>
            </div>

            {/* Delayed & Repeatedly Postponed Tasks Breakdown */}
            <div className="analyzer-section-card">
              <div className="section-title-row">
                <h3>Delayed & Postponed Tasks Breakdown</h3>
                <Link to="/tasks" className="link-manage-tasks">
                  Manage in My Tasks →
                </Link>
              </div>

              {analysis.tasks.length === 0 ? (
                <div className="analyzer-empty-note">
                  No delayed or postponed tasks found.
                </div>
              ) : (
                <div className="delayed-tasks-list">
                  {analysis.tasks.map((t) => (
                    <div key={t.task_id} className="delayed-task-item">
                      <div className="delayed-task-main">
                        <div className="delayed-task-title-row">
                          <strong>{t.title}</strong>
                          <span className={`priority-mini ${t.priority}`}>
                            {t.priority}
                          </span>
                          {t.is_repeatedly_postponed && (
                            <span className="flag-pill repeat">
                              Repeatedly Postponed ({t.postponement_count}x)
                            </span>
                          )}
                          {!t.is_repeatedly_postponed && t.postponement_count > 0 && (
                            <span className="flag-pill postponed">
                              Postponed {t.postponement_count}x
                            </span>
                          )}
                          {t.is_overdue && (
                            <span className="flag-pill overdue">
                              Overdue {t.days_overdue}d
                            </span>
                          )}
                        </div>
                        <div className="delayed-task-meta">
                          <span>Status: {t.status}</span>
                          <span>Due: {t.due_date || 'None'}</span>
                          {t.total_days_pushed > 0 && (
                            <span>Total pushed: +{t.total_days_pushed} day(s)</span>
                          )}
                        </div>
                      </div>

                      {t.history.length > 0 && (
                        <div className="history-timeline">
                          {t.history.map((h, i) => (
                            <span key={i} className="history-step">
                              {h.old_due_date || 'None'} → {h.new_due_date || 'None'}
                              {h.days_shifted !== null && h.days_shifted > 0
                                ? ` (+${h.days_shifted}d)`
                                : ''}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        ) : null}
      </div>
    </AppLayout>
  );
}
