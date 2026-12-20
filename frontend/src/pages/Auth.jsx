import React, {useState} from 'react';
import {ArrowUpRight, Compass, Layers3} from 'lucide-react';
import {api} from '../api';
import {Button} from '../components/ui';
import {ThemeToggleButton} from '../theme';

function Auth({onDone, onBrowse}) {
  const [reg, setReg] = useState(false);
  const [data, setData] = useState({email: '', password: '', name: ''});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api(reg ? 'register/' : 'login/', {method: 'POST', data});
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-visual">
        <div className="brand">
          <div className="brand-icon">
            <Layers3 size={16} strokeWidth={1.5} />
          </div>
          careerlyst<span>.</span>
        </div>

        <div className="auth-copy">
          <span className="eyebrow">Job search &amp; resume studio</span>
          <h1>Live roles matched to your experience</h1>
          <p>
            Search verified openings across connected job boards, see how your
            skills line up, and tailor an ATS-ready resume for each role.
          </p>
        </div>

        <div className="auth-preview" aria-hidden="true">
          <div className="auth-preview-card">
            <div className="auth-preview-head">
              <span className="auth-preview-tag">92% match</span>
              <span className="auth-preview-meta">Remote · 4h ago</span>
            </div>
            <strong>Backend Software Engineer</strong>
            <small>Northstar Systems · Lahore / Remote</small>
            <div className="auth-preview-skills">
              <span>Python</span>
              <span>PostgreSQL</span>
              <span>REST API</span>
            </div>
          </div>

          <div className="auth-preview-card">
            <div className="auth-preview-head">
              <span className="auth-preview-tag">94% ATS ready</span>
              <span className="auth-preview-meta">Classic ATS</span>
            </div>
            <strong>Tailored CV draft</strong>
            <small>8 relevant skills kept, impact bullets aligned to posting</small>
            <div className="auth-preview-bar">
              <span style={{width: '94%'}} />
            </div>
          </div>
        </div>
      </section>

      <section className="auth-form">
        <ThemeToggleButton className="auth-theme-toggle" />
        <div>
          <span className="eyebrow">{reg ? 'New account' : 'Account'}</span>
          <h2>{reg ? 'Create your account' : 'Sign in to careerlyst'}</h2>
          <p>
            {reg
              ? 'Save your profile, track favorites, and tailor resumes'
              : 'Continue to your matched vacancies and resume studio'}
          </p>

          <form onSubmit={submit}>
            {reg && (
              <label>
                Full name
                <input
                  required
                  value={data.name}
                  onChange={e => setData({...data, name: e.target.value})}
                />
              </label>
            )}
            <label>
              Email
              <input
                required
                type="email"
                value={data.email}
                onChange={e => setData({...data, email: e.target.value})}
              />
            </label>
            <label>
              Password
              <input
                required
                minLength={reg ? 8 : undefined}
                type="password"
                value={data.password}
                onChange={e => setData({...data, password: e.target.value})}
              />
            </label>
            {error && <div className="notice error">{error}</div>}
            <Button type="submit" disabled={busy} className="w-full">
              {busy ? 'Please wait…' : reg ? 'Create account' : 'Sign in'}
              <ArrowUpRight size={16} strokeWidth={1.5} />
            </Button>
          </form>

          <Button secondary className="w-full" onClick={onBrowse}>
            <Compass size={16} strokeWidth={1.5} />
            Browse jobs without an account
          </Button>

          <p className="text-center">
            {reg ? 'Already registered?' : 'New to careerlyst?'}{' '}
            <button
              type="button"
              className="link"
              onClick={() => setReg(!reg)}
            >
              {reg ? 'Sign in' : 'Create account'}
            </button>
          </p>
        </div>
      </section>
    </main>
  );
}

export default Auth;
