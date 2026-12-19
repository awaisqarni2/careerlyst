import React, {useEffect, useState} from 'react';
import {
  AlertCircle,
  Check,
  Layers3,
  LogOut,
  Menu,
  MoreHorizontal,
  RefreshCw,
  Settings2,
  X,
} from 'lucide-react';
import {api} from './api';
import {NAV} from './components/ui';
import {ThemeSwitcher, ThemeToggleButton} from './theme';
import Auth from './pages/Auth';
import Jobs from './pages/Jobs';
import Profile from './pages/Profile';
import Studio from './pages/Studio';
import Sources from './pages/Sources';

function App() {
  const [session, S] = useState(null);
  const [loading, L] = useState(true);
  const [profile, P] = useState({});
  const [page, G] = useState('jobs');
  const [target, T] = useState(null);
  const [jobPreset, setJobPreset] = useState(null);
  const [sources, D] = useState(null);
  const [hideSources, setHideSources] = useState(false);
  const [toast, N] = useState(null);
  const [menu, M] = useState(false);
  const [guest, U] = useState(() => /^#job\//.test(location.hash));

  const notify = (text, type = 'success') => {
    N({text, type});
    setTimeout(() => N(null), 5500);
  };

  async function init() {
    L(true);
    try {
      const s = await api('session/');
      S(s.user);
      setHideSources(Boolean(s.hide_source_data));
      if (s.user) {
        const p = await api('profile/');
        P(p);
        G(
          /^#job\//.test(location.hash) ||
            (p.name?.trim() && p.role?.trim() && p.skills?.trim())
            ? 'jobs'
            : 'profile',
        );
        U(false);
        const src = await api('sources/');
        D(src);
        if (typeof src?.hide_source_data === 'boolean') {
          setHideSources(src.hide_source_data);
        }
      }
    } catch (e) {
      notify(e.message, 'error');
    } finally {
      L(false);
    }
  }

  useEffect(() => {
    init();
  }, []);

  useEffect(() => {
    if (!menu) return;
    const mq = window.matchMedia('(max-width:860px)');
    const close = () => M(false);
    const key = e => {
      if (e.key === 'Escape') close();
    };
    const resize = () => {
      if (!mq.matches) close();
    };
    document.addEventListener('keydown', key);
    mq.addEventListener('change', resize);
    const prior = document.body.style.overflow;
    if (mq.matches) document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', key);
      mq.removeEventListener('change', resize);
      document.body.style.overflow = prior;
    };
  }, [menu]);

  async function sourceRefresh() {
    try {
      const src = await api('sources/');
      D(src);
      if (typeof src?.hide_source_data === 'boolean') {
        setHideSources(src.hide_source_data);
      }
    } catch (e) {
      notify(e.message, 'error');
    }
  }

  async function toggleHideSources(nextHidden) {
    try {
      const res = await api('settings/', {
        method: 'POST',
        body: JSON.stringify({hide_source_data: Boolean(nextHidden)}),
      });
      setHideSources(Boolean(res.hide_source_data));
      await sourceRefresh();
      notify(
        res.hide_source_data
          ? 'All source website data is now hidden.'
          : 'Connected job feed sources are now visible.',
      );
    } catch (e) {
      notify(e.message, 'error');
    }
  }

  const change = (x, justSaved = false) => {
    if (
      x === 'studio' &&
      !justSaved &&
      (!profile.name || !profile.role || !profile.skills)
    ) {
      notify('Complete your profile to open Resume studio');
      G('profile');
      M(false);
      return;
    }
    if (location.hash)
      history.replaceState(null, '', location.pathname + location.search);
    G(x);
    M(false);
    if (x !== 'studio') T(null);
    if (x !== 'jobs') setJobPreset(null);
    if (justSaved || (x === 'sources' && !sources)) sourceRefresh();
    window.scrollTo(0, 0);
  };

  const searchJobs = preset => {
    if (location.hash)
      history.replaceState(null, '', location.pathname + location.search);
    setJobPreset({...preset, _ts: Date.now()});
    G('jobs');
    M(false);
    window.scrollTo(0, 0);
  };

  const build = j => {
    if (!session) {
      U(false);
      notify('Sign in to tailor your resume.');
      return;
    }
    if (!profile.role || !profile.skills) {
      notify('Complete your profile before tailoring a resume.');
      G('profile');
      return;
    }
    history.replaceState(null, '', location.pathname + location.search);
    M(false);
    T(j);
    G('studio');
    window.scrollTo(0, 0);
  };

  if (loading) {
    return (
      <div className="boot">
        <div className="brand-icon">
          <Layers3 size={18} strokeWidth={1.5} />
        </div>
        <h2>Carrerlyst</h2>
        <RefreshCw className="spin" size={20} />
      </div>
    );
  }

  if (!session && !guest) {
    return <Auth onDone={init} onBrowse={() => U(true)} />;
  }

  if (!session) {
    return (
      <div className="app-shell">
        <aside className="sidebar">
          <div className="brand">
            <div className="brand-icon">
              <Layers3 size={16} strokeWidth={1.5} />
            </div>
            Carrerlyst<span>.</span>
          </div>
          <button
            type="button"
            className="sidebar-profile"
            onClick={() => U(false)}
          >
            <div className="avatar">G</div>
            <div className="sidebar-profile-meta">
              <strong>Guest</strong>
              <span>Sign in or register</span>
            </div>
            <MoreHorizontal size={16} strokeWidth={1.5} className="sidebar-profile-more" />
          </button>
          <hr className="sidebar-divider" />
          <nav>
            <button type="button" className="active">
              <Layers3 size={16} strokeWidth={1.5} />
              Job search
            </button>
          </nav>
          <div className="sidebar-bottom">
            <ThemeSwitcher />
            <button className="btn w-full" onClick={() => U(false)}>
              Sign in / Create account
            </button>
            <p className="sidebar-copy">© 2026 Carrerlyst</p>
          </div>
        </aside>
        <main className="main">
          <div className="content">
            <Jobs
              profile={{}}
              guest
              saved={false}
              hideSources={hideSources}
              notify={notify}
              onBuild={build}
              change={() => U(false)}
            />
          </div>
        </main>
        {toast && (
          <div className={'toast ' + toast.type}>{toast.text}</div>
        )}
      </div>
    );
  }

  const displayName = profile.name || session.name || 'My account';
  const profileComplete = !!(profile.name && profile.role && profile.skills);
  const activeSourceCount = sources?.sources?.length || 0;

  return (
    <div className="app-shell">
      {menu && (
        <button
          className="sidebar-backdrop"
          type="button"
          aria-label="Close navigation"
          onClick={() => M(false)}
        />
      )}

      <aside id="workspace-sidebar" className={'sidebar ' + (menu ? 'open' : '')}>
        <div className="brand">
          <div className="brand-icon">
            <Layers3 size={16} strokeWidth={1.5} />
          </div>
          Carrerlyst<span>.</span>
          <button
            type="button"
            className="sidebar-close"
            aria-label="Close navigation"
            onClick={() => M(false)}
          >
            <X size={16} strokeWidth={1.5} />
          </button>
        </div>

        <button
          type="button"
          className={'sidebar-profile ' + (page === 'profile' ? 'active' : '')}
          onClick={() => change('profile')}
        >
          <div className="avatar">
            {profile.photo ? (
              <img src={profile.photo} alt="Profile" />
            ) : (
              displayName[0].toUpperCase()
            )}
          </div>
          <div className="sidebar-profile-meta">
            <strong>{displayName}</strong>
            <span>
              My profile
              {!profileComplete && <em className="profile-dot" title="Complete your profile" />}
            </span>
          </div>
          <MoreHorizontal size={16} strokeWidth={1.5} className="sidebar-profile-more" />
        </button>

        <hr className="sidebar-divider" />

        <nav aria-label="Primary navigation">
          {NAV.map(([k, label, Icon]) => (
            <button
              type="button"
              key={k}
              onClick={() => change(k)}
              className={page === k ? 'active' : ''}
            >
              <Icon size={16} strokeWidth={1.5} />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          {!hideSources && (
            <button
              type="button"
              className="sidebar-status"
              onClick={() => change('sources')}
            >
              <i />
              <span>
                {activeSourceCount > 0
                  ? `${activeSourceCount} live job sources`
                  : 'Job sources'}
              </span>
            </button>
          )}

          <ThemeSwitcher />

          {session.admin && (
            <a
              className="admin-link"
              href="/admin/"
              target="_blank"
              rel="noreferrer"
            >
              <Settings2 size={16} strokeWidth={1.5} />
              <span>Admin center</span>
            </a>
          )}

          <button
            type="button"
            className="logout"
            onClick={async () => {
              await api('logout/', {method: 'POST'});
              M(false);
              S(null);
              U(false);
            }}
          >
            <LogOut size={16} strokeWidth={1.5} />
            <span>Sign out</span>
          </button>

          <p className="sidebar-copy">© 2026 Carrerlyst</p>
        </div>
      </aside>

      <main className="main">
        <div className="mobile-bar">
          <button
            type="button"
            className="icon-btn"
            aria-label="Open navigation"
            aria-controls="workspace-sidebar"
            aria-expanded={menu}
            onClick={() => M(!menu)}
          >
            <Menu size={18} strokeWidth={1.5} />
          </button>
          <div className="brand mobile-brand">
            <div className="brand-icon">
              <Layers3 size={16} strokeWidth={1.5} />
            </div>
            Carrerlyst<span>.</span>
          </div>
          <div className="mobile-actions">
            <ThemeToggleButton />
            <button
              type="button"
              className="avatar mobile-avatar"
              aria-label="My profile"
              onClick={() => change('profile')}
            >
              {profile.photo ? (
                <img src={profile.photo} alt="Profile" />
              ) : (
                displayName[0].toUpperCase()
              )}
            </button>
          </div>
        </div>

        <div className="content">
          {page === 'jobs' || page === 'saved' ? (
            <Jobs
              key={page}
              saved={page === 'saved'}
              profile={profile}
              sourceData={sources}
              sourceRefresh={sourceRefresh}
              hideSources={hideSources}
              notify={notify}
              onBuild={build}
              change={change}
              preset={page === 'jobs' ? jobPreset : null}
            />
          ) : page === 'profile' ? (
            <Profile
              profile={profile}
              setProfile={P}
              notify={notify}
              change={change}
            />
          ) : page === 'studio' ? (
            <Studio
              profile={profile}
              setProfile={P}
              target={target}
              onClearTarget={() => T(null)}
              notify={notify}
              change={change}
            />
          ) : (
            <Sources
              data={sources}
              admin={session.admin}
              hideSources={hideSources}
              onToggleHideSources={toggleHideSources}
              refresh={sourceRefresh}
              notify={notify}
              onSearch={searchJobs}
            />
          )}
        </div>
      </main>

      {toast && (
        <div className={'toast ' + toast.type}>
          {toast.type === 'error' ? <AlertCircle size={18} /> : <Check size={18} />}
          <span>{toast.text}</span>
          <button type="button" onClick={() => N(null)}>
            <X size={16} />
          </button>
        </div>
      )}
    </div>
  );
}

export default App;
