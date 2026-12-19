import React, {useEffect, useRef, useState} from 'react';
import {
  ArrowUpRight,
  BriefcaseBusiness,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Compass,
  Database,
  FileText,
  Globe2,
  Heart,
  Layers3,
  MapPin,
  RefreshCw,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  X,
} from 'lucide-react';
import {jobDescription} from '../jobFacts';
import JobDetail from './JobDetail';
import {api} from '../api';
import {Button, Empty, Pill} from '../components/ui';

function parseProfileLocation(profile) {
  const raw = String(profile?.location || profile?.preferred_location || '').trim();
  if (!raw) return null;
  const parts = raw
    .split(',')
    .map(x => x.trim())
    .filter(Boolean);
  if (!parts.length) return null;
  if (parts.length === 1) {
    return {city: '', region: '', country: parts[0], label: parts[0]};
  }
  if (parts.length === 2) {
    return {city: parts[0], region: '', country: parts[1], label: raw};
  }
  return {
    city: parts[0],
    region: parts[1],
    country: parts[parts.length - 1],
    label: raw,
  };
}

function relativeTime(iso) {
  if (!iso) return '';
  const diff = Date.now() - Date.parse(iso);
  if (Number.isNaN(diff) || diff < 0) return new Date(iso).toLocaleDateString();
  const hours = Math.floor(diff / 3600000);
  if (hours < 1) return 'Just now';
  if (hours < 24) return hours === 1 ? '1 hour ago' : `${hours} hours ago`;
  const days = Math.floor(hours / 24);
  if (days === 1) return 'Yesterday';
  if (days < 30) return `${days} days ago`;
  const months = Math.floor(days / 30);
  return months === 1 ? '1 month ago' : `${months} months ago`;
}

function JobCard({job, onSave, onOpen, onBuild, guest, hideSources}) {
  const isNew = job.posted && Date.now() - Date.parse(job.posted) < 48 * 3600000;
  const sourceLabel = hideSources
    ? ''
    : job.sources?.filter(s => s !== 'JSearch').join(' · ') || job.source || '';
  const postedLabel = relativeTime(job.posted);

  return (
    <article
      className="job-card"
      onClick={e => {
        if (!e.target.closest('a,button')) onOpen(job);
      }}
    >
      <div className="job-card-top">
        <button
          type="button"
          className="job-title"
          onClick={() => onOpen(job)}
        >
          {job.title}
        </button>
        {!guest && (
          <button
            type="button"
            aria-label={job.saved ? 'Remove from favorites' : 'Save to favorites'}
            className={'heart-btn ' + (job.saved ? 'active' : '')}
            onClick={() => onSave(job)}
          >
            <Heart
              size={20}
              strokeWidth={1.9}
              fill={job.saved ? 'currentColor' : 'none'}
            />
          </button>
        )}
      </div>

      <p className="job-summary">
        {jobDescription(job.description) ||
          'Open the original listing for full role details and requirements.'}
      </p>

      <div className="job-pills">
        {job.discovery ? (
          <Pill color="amber" icon={Globe2}>
            Web discovery
          </Pill>
        ) : job.score != null ? (
          <Pill
            color={job.score >= 70 ? 'green' : 'neutral'}
            icon={CheckCircle2}
          >
            {job.score >= 70 ? `${job.score}% match` : `${job.score}% match`}
          </Pill>
        ) : (
          <Pill color="green" icon={CheckCircle2}>
            Live listing
          </Pill>
        )}
        {job.mode && (
          <Pill color="indigo" icon={BriefcaseBusiness}>
            {job.mode}
          </Pill>
        )}
        {isNew && <Pill color="teal">New</Pill>}
        {job.matched?.slice(0, 3).map(skill => (
          <Pill key={skill} color="neutral">
            {skill}
          </Pill>
        ))}
      </div>

      <div className="job-org">
        <strong className="company-name">{job.company || 'Employer'}</strong>
        <div className="job-meta">
          <span>
            <MapPin size={14} strokeWidth={1.9} />
            {job.location || 'Location unconfirmed'}
          </span>
          {postedLabel && (
            <span>
              <Clock size={14} strokeWidth={1.9} />
              {postedLabel}
            </span>
          )}
        </div>
      </div>

      <div className="job-footer">
        <span className="small-muted">{sourceLabel}</span>
        <div className="job-actions">
          {!job.discovery && (
            <button
              type="button"
              className="tailor-link"
              onClick={() => onBuild(job)}
            >
              <FileText size={15} />
              Tailor CV
            </button>
          )}
          <a
            className="btn secondary compact"
            href={job.applyUrl || job.url}
            target="_blank"
            rel="noopener noreferrer"
          >
            Apply now
            <ArrowUpRight size={15} />
          </a>
        </div>
      </div>
    </article>
  );
}

function Jobs({
  saved,
  profile,
  notify,
  onBuild,
  change,
  sourceData,
  sourceRefresh,
  hideSources = false,
  guest = false,
  preset = null,
}) {
  const [q, Q] = useState(() => preset?.q || '');
  const [country, setCountry] = useState(() => preset?.country || '');
  const [mode, M] = useState(() => preset?.mode || '');
  const [seniority, SR] = useState('');
  const [employment, EM] = useState('');
  const [dateRange, DR] = useState('');
  const [sortBy, setSortBy] = useState('');
  const [page, P] = useState(1);
  const [results, R] = useState({items: [], total: 0, pages: 1});
  const [loading, L] = useState(true);
  const [syncing, S] = useState(false);
  const [detail, J] = useState(null);
  const [loadError, E] = useState('');
  const ready = !guest && !!profile.name && !!profile.role && !!profile.skills;
  const [forMe, setForMe] = useState(() => !saved && !preset && ready);
  const userToggledForMe = useRef(false);
  const [detectedLoc, setDetectedLoc] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem('cl_user_loc') || 'null');
    } catch {
      return null;
    }
  });
  const [locating, setLocating] = useState(false);
  const [source, F] = useState('');
  const [detailId, ID] = useState(
    () => location.hash.match(/^#job\/(\d+)$/)?.[1] || '',
  );
  const [detailBusy, DB] = useState(false);
  const [detailError, DE] = useState('');
  const [filterOpen, setFilterOpen] = useState(false);
  const [draftFilters, setDraftFilters] = useState({
    sort: '',
    source: '',
    mode: '',
    seniority: '',
    employment: '',
    dateRange: '',
  });

  const browsing = !forMe || !ready;
  const defaultSort = !saved && !browsing ? 'best_match' : 'latest';
  const effectiveSort = sortBy || defaultSort;
  const profileLoc = parseProfileLocation(profile);
  const effectiveUserLoc = profileLoc || detectedLoc;

  useEffect(() => {
    if (!saved && !preset && ready && !userToggledForMe.current) {
      setForMe(true);
    }
  }, [ready, saved, preset]);

  useEffect(() => {
    if ((!browsing || effectiveSort === 'nearby') && !profileLoc && !detectedLoc) {
      detectUserLocation();
    }
  }, [browsing, effectiveSort, profileLoc?.label, detectedLoc?.label]);

  const activeFilterCount = [
    sortBy && sortBy !== defaultSort ? sortBy : '',
    source,
    mode,
    seniority,
    employment,
    dateRange,
  ].filter(Boolean).length;

  function toggleJobsForMe() {
    if (saved) return;
    userToggledForMe.current = true;
    if (forMe && ready) {
      setForMe(false);
      P(1);
      return;
    }
    if (!ready) {
      notify(
        guest
          ? 'Sign in and complete your profile to see Jobs For Me.'
          : 'Add your name, target role, and skills in Profile to use Jobs For Me.',
      );
      change('profile');
      return;
    }
    setForMe(true);
    P(1);
    if (!profileLoc && !detectedLoc) {
      detectUserLocation();
    }
  }

  function openFilterDrawer() {
    setDraftFilters({
      sort: effectiveSort,
      source,
      mode,
      seniority,
      employment,
      dateRange,
    });
    setFilterOpen(true);
  }

  function applyDraftFilters() {
    const chosenSort = draftFilters.sort || defaultSort;
    setSortBy(chosenSort === defaultSort ? '' : chosenSort);
    F(draftFilters.source);
    M(draftFilters.mode);
    SR(draftFilters.seniority);
    EM(draftFilters.employment);
    DR(draftFilters.dateRange);
    P(1);
    setFilterOpen(false);
    if (chosenSort === 'nearby' && !profileLoc && !detectedLoc) {
      detectUserLocation();
    }
  }

  function discardFilters() {
    setDraftFilters({
      sort: '',
      source: '',
      mode: '',
      seniority: '',
      employment: '',
      dateRange: '',
    });
    setSortBy('');
    F('');
    M('');
    SR('');
    EM('');
    DR('');
    P(1);
    setFilterOpen(false);
  }

  useEffect(() => {
    if (!filterOpen) return;
    const onKey = e => {
      if (e.key === 'Escape') setFilterOpen(false);
    };
    document.addEventListener('keydown', onKey);
    const priorOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = priorOverflow;
    };
  }, [filterOpen]);

  useEffect(() => {
    if (!preset) return;
    Q(preset.q || '');
    setCountry(preset.country || '');
    M(preset.mode || '');
    SR('');
    EM('');
    DR('');
    F('');
    setSortBy('');
    setForMe(false);
    P(1);
  }, [preset?._ts]);

  const seq = useRef(0);
  const abortRef = useRef(null);
  const prevQ = useRef(q);
  const prevCountry = useRef(country);
  const locatingRef = useRef(false);
  const running = useRef(false);
  const didAutoSync = useRef(false);
  const latestLoad = useRef(null);

  async function detectUserLocation() {
    if (detectedLoc || locatingRef.current) return detectedLoc;
    locatingRef.current = true;
    setLocating(true);
    try {
      let coords = null;
      if (typeof navigator !== 'undefined' && navigator.geolocation) {
        coords = await new Promise(resolve => {
          navigator.geolocation.getCurrentPosition(
            pos =>
              resolve({
                lat: pos.coords.latitude,
                lon: pos.coords.longitude,
              }),
            () => resolve(null),
            {timeout: 4500, maximumAge: 600000, enableHighAccuracy: false},
          );
        });
      }
      const query = coords
        ? `location/?lat=${encodeURIComponent(coords.lat)}&lon=${encodeURIComponent(coords.lon)}`
        : 'location/';
      const loc = await api(query);
      if (loc && (loc.country || loc.city)) {
        setDetectedLoc(loc);
        try {
          sessionStorage.setItem('cl_user_loc', JSON.stringify(loc));
        } catch {
          // ignore storage errors
        }
        return loc;
      }
      return null;
    } catch {
      return null;
    } finally {
      locatingRef.current = false;
      setLocating(false);
    }
  }

  useEffect(() => {
    const handler = () =>
      ID(location.hash.match(/^#job\/(\d+)$/)?.[1] || '');
    window.addEventListener('hashchange', handler);
    return () => window.removeEventListener('hashchange', handler);
  }, []);

  useEffect(() => {
    if (!detailId) {
      J(null);
      return;
    }
    let alive = true;
    DB(true);
    DE('');
    J(null);
    api('jobs/' + detailId + '/')
      .then(j => {
        if (alive) J(j);
      })
      .catch(e => {
        if (alive) DE(e.message);
      })
      .finally(() => {
        if (alive) DB(false);
      });
    return () => {
      alive = false;
    };
  }, [detailId]);

  function open(j) {
    location.hash = 'job/' + j.id;
    ID(String(j.id));
    window.scrollTo(0, 0);
  }

  function back() {
    history.replaceState(null, '', location.pathname + location.search);
    ID('');
    J(null);
    window.scrollTo(0, 0);
  }

  async function load() {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const id = ++seq.current;
    L(true);
    E('');
    try {
      const params = new URLSearchParams({
        q,
        country: country.trim(),
        mode,
        seniority,
        employment,
        date: dateRange,
        source,
        sort: sortBy,
        all: browsing ? '1' : '0',
        saved: saved ? '1' : '0',
        page: String(page),
      });
      if (
        ((!browsing && !country.trim()) || effectiveSort === 'nearby') &&
        effectiveUserLoc
      ) {
        if (effectiveUserLoc.city) params.set('user_city', effectiveUserLoc.city);
        if (effectiveUserLoc.region) params.set('user_region', effectiveUserLoc.region);
        if (effectiveUserLoc.country) params.set('user_country', effectiveUserLoc.country);
      }
      const data = await api('jobs/?' + params, {signal: controller.signal});
      if (id === seq.current) {
        R(data);
        if (
          !saved &&
          !detailId &&
          !didAutoSync.current &&
          data.has_stored_jobs === false
        ) {
          didAutoSync.current = true;
          refresh(true);
        }
      }
    } catch (e) {
      if (e.name === 'AbortError') return;
      if (id === seq.current) {
        E(e.message);
        notify(e.message, 'error');
      }
    } finally {
      if (id === seq.current) L(false);
    }
  }

  latestLoad.current = load;

  useEffect(() => {
    const queryChanged = prevQ.current !== q || prevCountry.current !== country;
    prevQ.current = q;
    prevCountry.current = country;
    if (queryChanged) {
      const id = setTimeout(load, 120);
      return () => clearTimeout(id);
    }
    load();
    return () => abortRef.current?.abort();
  }, [
    q,
    country,
    mode,
    seniority,
    employment,
    dateRange,
    sortBy,
    saved,
    page,
    source,
    browsing,
    detectedLoc?.city,
    detectedLoc?.region,
    detectedLoc?.country,
    profile?.location,
    profile?.preferred_location,
  ]);

  async function refresh(auto = false) {
    if (running.current) return;
    running.current = true;
    S(true);
    try {
      const endpoint = guest ? 'jobs/public-refresh/' : 'jobs/refresh/';
      const r = await api(auto ? `${endpoint}?auto=1` : endpoint, {
        method: 'POST',
      });
      notify(
        r.message ||
          (r.statuses.some(s => s.status === 'live' || s.status === 'cached')
            ? 'Job sources checked.'
            : 'Sources unavailable. Check connections in Job sources.'),
      );
    } catch (e) {
      notify(e.message, 'error');
    } finally {
      await latestLoad.current();
      sourceRefresh?.();
      running.current = false;
      S(false);
    }
  }

  async function save(j) {
    try {
      const r = await api('jobs/' + j.id + '/save/', {method: 'POST'});
      if (detail?.id === j.id) J({...j, saved: r.saved});
      await load();
    } catch (e) {
      notify(e.message, 'error');
    }
  }

  if (detailId) {
    return (
      <JobDetail
        job={detail}
        loading={detailBusy}
        error={detailError}
        onBack={back}
        onBuild={onBuild}
        onSave={save}
        guest={guest}
        hideSources={hideSources}
      />
    );
  }

  const activeCountry = country.trim();
  const nearLabel =
    effectiveUserLoc?.label ||
    (effectiveUserLoc?.city && effectiveUserLoc?.country
      ? `${effectiveUserLoc.city}, ${effectiveUserLoc.country}`
      : effectiveUserLoc?.country || effectiveUserLoc?.city || '');
  const headingTitle = saved
    ? 'Favorites'
    : q.trim()
      ? `${q.trim()} jobs${activeCountry ? ` in ${activeCountry}` : ''}`
      : profile.role && !browsing
        ? `${profile.role} jobs${activeCountry ? ` in ${activeCountry}` : ''}`
        : activeCountry
          ? `Jobs in ${activeCountry}`
          : 'Discover jobs';

  return (
    <div className="jobs-page">
      <div className="jobs-heading">
        <h1>{headingTitle}</h1>
        <p className="jobs-count">
          {results.total} {results.total === 1 ? 'vacancy' : 'vacancies'}
          {!saved && (
            <span>
              {' '}
              ·{' '}
              {sortBy === 'nearby'
                ? locating
                  ? 'sorted by nearby · detecting your location…'
                  : nearLabel
                    ? `sorted by nearby · ${nearLabel}`
                    : 'sorted by nearby · Pakistan & remote'
                : sortBy === 'latest'
                  ? activeCountry
                    ? `sorted by latest · ${activeCountry}`
                    : 'sorted by latest'
                  : sortBy === 'best_match'
                    ? activeCountry
                      ? `sorted by best match · ${activeCountry}`
                      : 'sorted by best match'
                    : browsing
                      ? activeCountry
                        ? `filtered to ${activeCountry}`
                        : 'newest first · Pakistan & global'
                      : activeCountry
                        ? `matched to your profile · ${activeCountry}`
                        : locating
                          ? 'matched to your profile · detecting your location…'
                          : nearLabel
                            ? `matched to your profile · near ${nearLabel} & remote`
                            : 'matched to your profile · Pakistan & remote'}
            </span>
          )}
        </p>
      </div>

      <form
        className="search-bar"
        onSubmit={e => {
          e.preventDefault();
          P(1);
          load();
        }}
      >
        <div className="search-field">
          <Search size={19} strokeWidth={1.9} />
          <input
            aria-label="Target role, job, skill, or company"
            value={q}
            onChange={e => {
              Q(e.target.value);
              P(1);
            }}
            placeholder="Target role, job, skill, or company..."
          />
        </div>
        <span className="search-divider" aria-hidden="true" />
        <div className="search-location">
          <MapPin size={19} strokeWidth={1.9} />
          <input
            aria-label="Country"
            value={country}
            onChange={e => {
              setCountry(e.target.value);
              P(1);
            }}
            placeholder={
              !browsing && nearLabel
                ? `Near ${nearLabel} & Remote`
                : !browsing
                  ? 'Near Pakistan & Remote'
                  : 'City or country (e.g. Lahore, Karachi, Pakistan)'
            }
          />
          {country && (
            <button
              type="button"
              className="search-clear"
              aria-label="Clear country filter"
              onClick={() => {
                setCountry('');
                P(1);
              }}
            >
              <X size={15} />
            </button>
          )}
        </div>
        <Button type="submit" className="search-submit">
          Find
        </Button>
      </form>

      <div className="filter-chips">
        <button
          type="button"
          className={'filter-chip apply-filters-btn ' + (activeFilterCount > 0 ? 'active' : '')}
          aria-expanded={filterOpen}
          aria-controls="jobs-filter-drawer"
          onClick={openFilterDrawer}
        >
          <SlidersHorizontal size={15} />
          <span>Apply Filters</span>
          {activeFilterCount > 0 && (
            <span className="filter-count-badge">{activeFilterCount}</span>
          )}
        </button>

        {!saved && (
          <button
            type="button"
            className={'filter-chip jobs-for-me-btn ' + (!browsing ? 'active' : '')}
            aria-pressed={!browsing}
            onClick={toggleJobsForMe}
          >
            <Sparkles size={15} />
            <span>Jobs For Me</span>
          </button>
        )}

        {!saved && (
          <>
            <button
              type="button"
              className={
                'filter-chip ' +
                (activeCountry.toLowerCase() === 'pakistan' ? 'active' : '')
              }
              aria-pressed={activeCountry.toLowerCase() === 'pakistan'}
              onClick={() => {
                setCountry(prev =>
                  prev.trim().toLowerCase() === 'pakistan' ? '' : 'Pakistan',
                );
                P(1);
              }}
            >
              <MapPin size={14} />
              <span>Pakistan</span>
            </button>
            <button
              type="button"
              className={'filter-chip ' + (mode === 'Remote' ? 'active' : '')}
              aria-pressed={mode === 'Remote'}
              onClick={() => {
                M(prev => (prev === 'Remote' ? '' : 'Remote'));
                P(1);
              }}
            >
              <Globe2 size={14} />
              <span>Remote</span>
            </button>
            <button
              type="button"
              className={
                'filter-chip ' + (employment === 'Internship' ? 'active' : '')
              }
              aria-pressed={employment === 'Internship'}
              onClick={() => {
                EM(prev => (prev === 'Internship' ? '' : 'Internship'));
                P(1);
              }}
            >
              <BriefcaseBusiness size={14} />
              <span>Internships</span>
            </button>
          </>
        )}

        <button
          type="button"
          className="filter-chip refresh-chip"
          disabled={syncing}
          onClick={() => refresh(false)}
        >
          <RefreshCw size={14} className={syncing ? 'spin' : ''} />
          {syncing ? 'Checking sources…' : 'Refresh live sources'}
        </button>
      </div>

      {filterOpen && (
        <button
          type="button"
          className="filter-drawer-backdrop"
          aria-label="Close filters"
          onClick={() => setFilterOpen(false)}
        />
      )}

      <aside
        id="jobs-filter-drawer"
        className={'filter-drawer ' + (filterOpen ? 'open' : '')}
        aria-label="Job filters"
        aria-hidden={!filterOpen}
      >
        <div className="filter-drawer-header">
          <h2>Filters</h2>
          <button
            type="button"
            className="filter-drawer-close"
            aria-label="Close filters"
            onClick={() => setFilterOpen(false)}
          >
            <X size={19} />
          </button>
        </div>

        <div className="filter-drawer-body">
          <section className="filter-section">
            <h3>Sort by</h3>
            <div
              className="filter-segmented cols-3"
              role="group"
              aria-label="Sort jobs by"
            >
              {[
                ['latest', 'Latest'],
                ['best_match', 'Best match'],
                ['nearby', 'Nearby'],
              ].map(([val, label]) => (
                <button
                  key={val}
                  type="button"
                  className={
                    'filter-seg-btn ' +
                    ((draftFilters.sort || defaultSort) === val ? 'active' : '')
                  }
                  aria-pressed={(draftFilters.sort || defaultSort) === val}
                  onClick={() =>
                    setDraftFilters(prev => ({...prev, sort: val}))
                  }
                >
                  {label}
                </button>
              ))}
            </div>
            {(draftFilters.sort || defaultSort) === 'best_match' && !ready && (
              <p className="filter-hint">
                Complete your profile for personalized match ranking.
              </p>
            )}
          </section>

          <section className="filter-section">
            <h3>Work mode</h3>
            <div className="filter-segmented" role="group" aria-label="Work mode">
              {[
                ['', 'Any'],
                ['Remote', 'Remote'],
                ['On-site', 'On-site'],
                ['Hybrid', 'Hybrid'],
              ].map(([val, label]) => (
                <button
                  key={label}
                  type="button"
                  className={
                    'filter-seg-btn ' + (draftFilters.mode === val ? 'active' : '')
                  }
                  aria-pressed={draftFilters.mode === val}
                  onClick={() =>
                    setDraftFilters(prev => ({...prev, mode: val}))
                  }
                >
                  {label}
                </button>
              ))}
            </div>
          </section>

          <section className="filter-section">
            <h3>Date of posting</h3>
            <div className="filter-radio-list">
              {[
                ['', 'All time'],
                ['1', 'Last 24 hours'],
                ['7', 'Last 7 days'],
                ['30', 'Last 30 days'],
              ].map(([val, label]) => (
                <label key={label} className="filter-radio-item">
                  <input
                    type="radio"
                    name="filter-date"
                    checked={draftFilters.dateRange === val}
                    onChange={() =>
                      setDraftFilters(prev => ({...prev, dateRange: val}))
                    }
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </section>

          <section className="filter-section">
            <h3>Type of employment</h3>
            <div className="filter-radio-list">
              {[
                ['', 'Any type'],
                ['Full-time', 'Full-time'],
                ['Part-time', 'Part-time'],
                ['Contract', 'Contract'],
                ['Internship', 'Internship'],
              ].map(([val, label]) => (
                <label key={label} className="filter-radio-item">
                  <input
                    type="radio"
                    name="filter-employment"
                    checked={draftFilters.employment === val}
                    onChange={() =>
                      setDraftFilters(prev => ({...prev, employment: val}))
                    }
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </section>

          <section className="filter-section">
            <h3>Work experience</h3>
            <div className="filter-radio-list">
              {[
                ['', 'Any experience'],
                ['Junior', 'Junior'],
                ['Mid', 'Mid'],
                ['Senior', 'Senior'],
                ['Lead', 'Lead'],
              ].map(([val, label]) => (
                <label key={label} className="filter-radio-item">
                  <input
                    type="radio"
                    name="filter-seniority"
                    checked={draftFilters.seniority === val}
                    onChange={() =>
                      setDraftFilters(prev => ({...prev, seniority: val}))
                    }
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </section>

          {!hideSources && (
            <section className="filter-section">
              <h3>Job source</h3>
              <div className="filter-radio-list filter-radio-grid">
                {[
                  ['', 'All sources'],
                  ...(sourceData?.sources?.length
                    ? sourceData.sources.map(s => [s.name, s.name])
                    : [
                        ['LinkedIn', 'LinkedIn'],
                        ['LinkedIn Posts (Internships)', 'LinkedIn Posts (Internships)'],
                        ['Mustakbil (Pakistan)', 'Mustakbil (Pakistan)'],
                        ['BrightSpyre (Pakistan)', 'BrightSpyre (Pakistan)'],
                        ['Jobz.pk (Pakistan)', 'Jobz.pk (Pakistan)'],
                        ['Remotive', 'Remotive'],
                        ['We Work Remotely', 'We Work Remotely'],
                        ['Working Nomads', 'Working Nomads'],
                        ['Himalayas', 'Himalayas'],
                        ['Jobicy', 'Jobicy'],
                        ['Remote OK', 'Remote OK'],
                        ['Arbeitnow', 'Arbeitnow'],
                        ['Indeed', 'Indeed'],
                        ['JSearch', 'JSearch'],
                      ]),
                ].map(([val, label]) => (
                  <label key={label} className="filter-radio-item">
                    <input
                      type="radio"
                      name="filter-source"
                      checked={draftFilters.source === val}
                      onChange={() =>
                        setDraftFilters(prev => ({...prev, source: val}))
                      }
                    />
                    <span>{label}</span>
                  </label>
                ))}
              </div>
            </section>
          )}
        </div>

        <div className="filter-drawer-footer">
          <Button
            type="button"
            secondary
            className="filter-drawer-btn"
            onClick={discardFilters}
          >
            Discard
          </Button>
          <Button
            type="button"
            className="filter-drawer-btn"
            onClick={applyDraftFilters}
          >
            Apply filter
          </Button>
        </div>
      </aside>

      <div className={'jobs-layout ' + (saved ? 'single' : '')}>
        <div className="jobs-feed">
          {!saved && !ready && (
            <div className="inline-banner">
              <div className="inline-banner-copy">
                <strong>
                  {guest
                    ? 'Sign in for personalized match scores'
                    : 'Unlock personalized match scores'}
                </strong>
                <span>
                  Add your target role and skills so Carrerlyst ranks the best
                  vacancies first.
                </span>
              </div>
              <Button
                secondary
                className="compact"
                onClick={() => change('profile')}
              >
                {guest ? 'Sign in' : 'Complete profile'}
                <ArrowUpRight size={15} />
              </Button>
            </div>
          )}

          <div className="feed-label">
            <span>{saved ? 'Saved vacancies' : 'Search Results'}</span>
          </div>

          {results.match_scope === 'related' && (
            <div className="notice">
              Showing related opportunities. Review requirements and location
              eligibility before applying.
            </div>
          )}

          {loadError && (
            <div className="notice error">
              Could not load jobs: {loadError}{' '}
              <button type="button" className="link" onClick={load}>
                Retry
              </button>
            </div>
          )}

          {(loading || syncing) && !results.items.length ? (
            <div className="loading">
              <RefreshCw size={18} className="spin" />
              Finding opportunities…
            </div>
          ) : results.items.length ? (
            <div className="job-list">
              {results.items.map(j => (
                <JobCard
                  key={j.id}
                  job={j}
                  onSave={save}
                  onOpen={open}
                  onBuild={onBuild}
                  guest={guest}
                  hideSources={hideSources}
                />
              ))}
            </div>
          ) : (
            <Empty
              title={saved ? 'No favorites yet' : 'No matching live vacancies'}
              text={
                saved
                  ? 'Tap the heart on any job card to bookmark it here.'
                  : browsing
                    ? 'No current listings match these filters. Try a different search or refresh live sources.'
                    : 'No relevant live listings meet your current preferences. Try broader matches, update your role or skills, or refresh sources.'
              }
              action={
                <Button onClick={saved ? () => change('jobs') : () => refresh(false)}>
                  {saved ? 'Explore jobs' : 'Refresh live sources'}
                </Button>
              }
            />
          )}

          {results.pages > 1 && (
            <div className="pagination">
              <Button
                secondary
                disabled={page === 1}
                onClick={() => P(page - 1)}
              >
                <ChevronLeft size={16} />
                Previous
              </Button>
              <span>
                Page {page} of {results.pages}
              </span>
              <Button
                secondary
                disabled={page >= results.pages}
                onClick={() => P(page + 1)}
              >
                Next
                <ChevronRight size={16} />
              </Button>
            </div>
          )}
        </div>

        {!saved && (
          <aside className="jobs-rail">
            <section className="promo-card">
              <div className="promo-art">
                <div className="promo-badge">
                  <Layers3 size={14} />
                  Carrerlyst Studio
                </div>
                <div className="promo-sheet">
                  <FileText size={22} />
                  <div>
                    <strong>ATS-Ready CV</strong>
                    <span>Tailored to each role</span>
                  </div>
                </div>
              </div>
              <div className="promo-body">
                <h3>Tailor your resume in seconds</h3>
                <p>
                  Match your real experience to any vacancy’s exact skills, then
                  export a clean designer PDF.
                </p>
                <Button
                  className="w-full"
                  onClick={() => change(ready ? 'studio' : 'profile')}
                >
                  {guest
                    ? 'Sign in to start'
                    : ready
                      ? 'Open Resume Studio'
                      : 'Complete my profile'}
                  <ArrowUpRight size={16} />
                </Button>
              </div>
            </section>

            <section className="rail-stats">
              <div className="rail-stat">
                <div className="stat-icon teal">
                  <Compass size={19} />
                </div>
                <div>
                  <strong>{results.total}</strong>
                  <small>
                    {browsing ? 'Active vacancies' : 'Matched to you'}
                  </small>
                </div>
              </div>
              {!hideSources && (
                <button
                  type="button"
                  className="rail-stat clickable"
                  onClick={() => change('sources')}
                >
                  <div className="stat-icon violet">
                    <Database size={19} />
                  </div>
                  <div>
                    <strong>{sourceData?.sources?.length || 0}</strong>
                    <small>Live job sources</small>
                  </div>
                </button>
              )}
              <button
                type="button"
                className="rail-stat clickable"
                onClick={() => change('profile')}
              >
                <div className="stat-icon orange">
                  <ShieldCheck size={19} />
                </div>
                <div>
                  <strong>{ready ? 'Ready' : 'Incomplete'}</strong>
                  <small>Matching profile</small>
                </div>
              </button>
            </section>
          </aside>
        )}
      </div>
    </div>
  );
}

export default Jobs;
