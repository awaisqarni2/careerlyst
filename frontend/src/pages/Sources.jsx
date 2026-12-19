import React, {useEffect, useState} from 'react';
import {
  AlertTriangle,
  BarChart3,
  BriefcaseBusiness,
  Building2,
  Compass,
  Database,
  Eye,
  EyeOff,
  Globe2,
  MapPin,
  RefreshCw,
  Settings2,
  TrendingUp,
} from 'lucide-react';
import {api} from '../api';
import {Button, Empty, PageHeader, Pill} from '../components/ui';

const STATS_CACHE_KEY = 'carrerlyst_career_stats_v1';
const STATS_CACHE_TTL_MS = 7 * 24 * 60 * 60 * 1000; // 1 week

function readCachedStats() {
  try {
    const raw = localStorage.getItem(STATS_CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (
      !parsed ||
      typeof parsed !== 'object' ||
      !parsed.data ||
      typeof parsed.fetchedAt !== 'number'
    ) {
      return null;
    }
    return {
      data: parsed.data,
      fetchedAt: parsed.fetchedAt,
      isFresh: Date.now() - parsed.fetchedAt < STATS_CACHE_TTL_MS,
    };
  } catch {
    return null;
  }
}

function writeCachedStats(data) {
  try {
    localStorage.setItem(
      STATS_CACHE_KEY,
      JSON.stringify({data, fetchedAt: Date.now()}),
    );
  } catch {
    // Ignore storage quota / privacy mode errors
  }
}

function Sources({data, admin, hideSources, onToggleHideSources, refresh, notify, onSearch}) {
  const [initialCache] = useState(() => readCachedStats());
  const [stats, setStats] = useState(initialCache?.data || null);
  const [loading, setLoading] = useState(!initialCache?.isFresh);
  const [togglingSources, setTogglingSources] = useState(false);

  async function loadStats(force = false) {
    setLoading(true);
    try {
      const res = await api(force ? 'stats/?refresh=1' : 'stats/');
      setStats(res);
      writeCachedStats(res);
    } catch (e) {
      notify?.(e.message, 'error');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const cached = readCachedStats();
    if (cached?.isFresh) {
      setStats(cached.data);
      setLoading(false);
      return;
    }
    loadStats(false);
  }, []);

  async function handleRefresh() {
    await Promise.all([refresh?.(), loadStats(true)]);
  }

  const sourcesHidden = Boolean(hideSources ?? data?.hide_source_data);
  const visibleSources = (data?.sources || []).filter(s => {
    if (s.configured === false) return false;
    const status = data?.last_run?.find(x => x.source === s.name);
    if (status?.status === 'unavailable') return false;
    return true;
  });
  const totalJobs = stats?.total_active_jobs || 0;
  const topCategory = stats?.categories?.[0];
  const remoteMode = stats?.modes?.find(
    m => m.name.toLowerCase() === 'remote',
  );
  const activeSourceCount = visibleSources.length;

  async function handleToggleSources(nextHidden) {
    if (!onToggleHideSources) return;
    setTogglingSources(true);
    try {
      await onToggleHideSources(nextHidden);
    } finally {
      setTogglingSources(false);
    }
  }

  return (
    <div className="stats-page">
      <PageHeader
        title="Career stats & hiring insights"
        subtitle="See where hiring is strongest right now and explore future career opportunities."
        action={
          <Button secondary disabled={loading} onClick={handleRefresh}>
            <RefreshCw size={16} className={loading ? 'spin' : ''} />
            Refresh stats
          </Button>
        }
      />

      <div className="ai-disclaimer" role="note">
        <AlertTriangle size={16} strokeWidth={2} />
        <div>
          <strong>Heads up:</strong>{' '}
          <span>
            {stats?.ai_disclaimer ||
              'These stats and forecasts are estimates from current job listings, so double-check details before making career decisions.'}
          </span>
        </div>
      </div>

      <section className="stats-kpi-grid">
        <div className="stats-kpi-card">
          <div className="stat-icon teal">
            <BriefcaseBusiness size={19} />
          </div>
          <div>
            <strong>{totalJobs}</strong>
            <small>Active listings analyzed</small>
          </div>
        </div>
        <div className="stats-kpi-card">
          <div className="stat-icon violet">
            <TrendingUp size={19} />
          </div>
          <div>
            <strong>{topCategory ? topCategory.name : 'Updating…'}</strong>
            <small>
              {topCategory
                ? `${topCategory.share}% of active openings`
                : 'Top hiring field right now'}
            </small>
          </div>
        </div>
        <div className="stats-kpi-card">
          <div className="stat-icon orange">
            <Globe2 size={19} />
          </div>
          <div>
            <strong>{remoteMode ? `${remoteMode.share}%` : '—'}</strong>
            <small>Remote-friendly roles</small>
          </div>
        </div>
        {!sourcesHidden && (
          <div className="stats-kpi-card">
            <div className="stat-icon teal">
              <Database size={19} />
            </div>
            <div>
              <strong>{activeSourceCount}</strong>
              <small>Connected job feeds</small>
            </div>
          </div>
        )}
      </section>

      {loading && !stats ? (
        <div className="loading">
          <RefreshCw size={18} className="spin" />
          Analyzing live hiring trends…
        </div>
      ) : (
        <>
          <div className="stats-grid">
            <section className="panel">
              <div className="stats-panel-head">
                <div>
                  <h2>Where hiring is high right now</h2>
                  <p>Most active job categories in the current live listings.</p>
                </div>
                <BarChart3 size={18} className="stats-head-icon" />
              </div>
              {stats?.categories?.length ? (
                <div className="bar-list">
                  {stats.categories.map(cat => (
                    <div className="bar-row" key={cat.name}>
                      <div className="bar-meta">
                        <span>{cat.name}</span>
                        <strong>
                          {cat.count} {cat.count === 1 ? 'role' : 'roles'} ·{' '}
                          {cat.share}%
                        </strong>
                      </div>
                      <div className="bar-track">
                        <div
                          className="bar-fill"
                          style={{width: `${Math.max(cat.share, 6)}%`}}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <Empty
                  icon={BarChart3}
                  title="No hiring data yet"
                  text="Refresh live sources on the Job search page to populate hiring trends."
                />
              )}
            </section>

            <section className="panel">
              <div className="stats-panel-head">
                <div>
                  <h2>Top hiring locations & work modes</h2>
                  <p>Where employers are actively recruiting right now.</p>
                </div>
                <MapPin size={18} className="stats-head-icon" />
              </div>

              {stats?.modes?.length > 0 && (
                <div className="job-pills" style={{marginBottom: 16}}>
                  {stats.modes.map(m => {
                    const searchable = ['Remote', 'Hybrid', 'On-site'].includes(m.name);
                    return searchable && onSearch ? (
                      <button
                        type="button"
                        key={m.name}
                        className={'pill clickable-pill ' + (m.name.toLowerCase() === 'remote' ? 'green' : 'neutral')}
                        onClick={() => onSearch({mode: m.name})}
                        title={`Browse ${m.name} jobs`}
                      >
                        {m.name}: {m.count} ({m.share}%)
                      </button>
                    ) : (
                      <Pill
                        key={m.name}
                        color={
                          m.name.toLowerCase() === 'remote' ? 'green' : 'neutral'
                        }
                      >
                        {m.name}: {m.count} ({m.share}%)
                      </Pill>
                    );
                  })}
                </div>
              )}

              {stats?.locations?.length ? (
                <div className="bar-list">
                  {stats.locations.map(loc => (
                    <div className="bar-row" key={loc.name}>
                      <div className="bar-meta">
                        <span>{loc.name}</span>
                        <strong>
                          {loc.count} · {loc.share}%
                        </strong>
                      </div>
                      <div className="bar-track">
                        <div
                          className="bar-fill alt"
                          style={{width: `${Math.max(loc.share, 6)}%`}}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="small-muted">
                  Location distribution will appear once live jobs are synced.
                </p>
              )}
            </section>
          </div>

          <div className="stats-grid">
            <section className="panel">
              <div className="stats-panel-head">
                <div>
                  <h2>Most in-demand skills</h2>
                  <p>Skills mentioned most frequently across active vacancies.</p>
                </div>
                <Compass size={18} className="stats-head-icon" />
              </div>
              {stats?.top_skills?.length ? (
                <div className="job-pills">
                  {stats.top_skills.map(sk =>
                    onSearch ? (
                      <button
                        type="button"
                        key={sk.name}
                        className="pill indigo clickable-pill"
                        onClick={() => onSearch({q: sk.name})}
                        title={`Search ${sk.name} jobs`}
                      >
                        {sk.name} · {sk.count}
                      </button>
                    ) : (
                      <Pill key={sk.name} color="indigo">
                        {sk.name} · {sk.count}
                      </Pill>
                    ),
                  )}
                </div>
              ) : (
                <p className="small-muted">
                  Skill demand updates automatically as new vacancies are indexed.
                </p>
              )}
            </section>

            <section className="panel">
              <div className="stats-panel-head">
                <div>
                  <h2>Top hiring employers</h2>
                  <p>Companies with the highest number of open roles right now.</p>
                </div>
                <Building2 size={18} className="stats-head-icon" />
              </div>
              {stats?.top_companies?.length ? (
                <div className="company-rank-list">
                  {stats.top_companies.map(c => (
                    <button
                      type="button"
                      className="company-rank-row clickable"
                      key={c.name}
                      onClick={() => onSearch?.({q: c.name})}
                      title={`View jobs at ${c.name}`}
                    >
                      <span>{c.name}</span>
                      <Pill color="green">
                        {c.count} {c.count === 1 ? 'opening' : 'openings'}
                      </Pill>
                    </button>
                  ))}
                </div>
              ) : (
                <p className="small-muted">
                  Employer activity will appear once live jobs are loaded.
                </p>
              )}
            </section>
          </div>

          <section className="panel">
            <div className="stats-panel-head">
              <div>
                <h2>Future career predictions & opportunities</h2>
                <p>
                  AI-assisted outlook on fields expected to offer strong hiring
                  momentum and career growth.
                </p>
              </div>
              <Pill color="amber">AI insights · may be inaccurate</Pill>
            </div>

            <div className="prediction-grid">
              {(stats?.predictions || []).map(item => (
                <article className="prediction-card" key={item.field}>
                  <div className="prediction-top">
                    <h3>{item.field}</h3>
                    <Pill
                      color={
                        item.momentum === 'High growth' ? 'green' : 'teal'
                      }
                    >
                      {item.momentum}
                    </Pill>
                  </div>
                  <p className="prediction-outlook">{item.outlook}</p>
                  <div className="prediction-where">
                    <MapPin size={14} />
                    <span>{item.where}</span>
                  </div>
                  <div className="job-pills">
                    {item.skills.map(sk =>
                      onSearch ? (
                        <button
                          type="button"
                          key={sk}
                          className="pill neutral clickable-pill"
                          onClick={() => onSearch({q: sk})}
                          title={`Search ${sk} jobs`}
                        >
                          {sk}
                        </button>
                      ) : (
                        <Pill key={sk} color="neutral">
                          {sk}
                        </Pill>
                      ),
                    )}
                  </div>
                </article>
              ))}
            </div>
            <p className="small-muted mt-4">
              Note: Future predictions are AI-generated career insights based on
              broad market signals and current job feeds. AI can make mistakes
              and cannot guarantee future hiring outcomes.
            </p>
          </section>

          {!sourcesHidden ? (
            <section className="panel">
              <div className="stats-panel-head">
                <div>
                  <h2>Connected live job feeds</h2>
                  <p>
                    Data sources powering these hiring statistics and search
                    results.
                  </p>
                </div>
                {admin && (
                  <div className="flex flex-wrap gap-2">
                    <Button
                      secondary
                      className="compact"
                      disabled={togglingSources}
                      onClick={() => handleToggleSources(true)}
                    >
                      <EyeOff size={15} />
                      Hide all sources
                    </Button>
                    <a
                      className="btn secondary compact"
                      href="/admin/careers/integration/"
                      target="_blank"
                      rel="noreferrer"
                    >
                      <Settings2 size={15} />
                      Manage in Admin
                    </a>
                  </div>
                )}
              </div>
              {visibleSources.length > 0 ? (
                <div className="source-grid">
                  {visibleSources.map(s => {
                    const status = data?.last_run?.find(x => x.source === s.name);
                    return (
                      <div className="source-card" key={s.name}>
                        <div className="flex justify-between items-center">
                          <div className="stat-icon teal">
                            <Globe2 size={18} />
                          </div>
                          <Pill color="green">
                            {status?.status || 'Configured'}
                          </Pill>
                        </div>
                        <h3>{s.name}</h3>
                        <p>
                          {status
                            ? `${status.count || s.active_jobs || 0} listings · ${
                                status.time
                                  ? new Date(status.time).toLocaleString()
                                  : status.reason || 'Ready to sync'
                              }`
                            : s.active_jobs
                              ? `${s.active_jobs} active listings · Ready to sync`
                              : 'Ready to sync'}
                        </p>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="small-muted">
                  No active job feeds are currently available.
                </p>
              )}
            </section>
          ) : admin ? (
            <section className="panel">
              <div className="stats-panel-head">
                <div>
                  <h2>Connected live job feeds</h2>
                  <p>
                    Source website data is currently hidden across the
                    application.
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    secondary
                    className="compact"
                    disabled={togglingSources}
                    onClick={() => handleToggleSources(false)}
                  >
                    <Eye size={15} />
                    Show source data
                  </Button>
                  <a
                    className="btn secondary compact"
                    href="/admin/careers/sitesettings/"
                    target="_blank"
                    rel="noreferrer"
                  >
                    <Settings2 size={15} />
                    Manage in Admin
                  </a>
                </div>
              </div>
            </section>
          ) : null}
        </>
      )}
    </div>
  );
}

export default Sources;
