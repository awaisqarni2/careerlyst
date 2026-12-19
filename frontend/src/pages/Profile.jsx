import React, {useEffect, useState} from 'react';
import {Check, FileText, Upload, UserRound, X} from 'lucide-react';
import {api, photoFile} from '../api';
import {Button, PageHeader, profileGroups} from '../components/ui';

function Profile({profile, setProfile, notify, change}) {
  const [draft, D] = useState({...profile});
  const [busy, B] = useState(false);
  const [importing, I] = useState(false);
  const [file, F] = useState(null);
  const [ai, A] = useState(true);

  useEffect(() => {
    D({...profile});
  }, [profile]);

  async function loadCV() {
    if (!file) return;
    I(true);
    try {
      const form = new FormData();
      form.append('cv', file);
      if (ai) form.append('ai_consent', '1');
      const r = await api('profile/import/', {method: 'POST', form});
      const extracted = Object.fromEntries(
        Object.entries(r.fields || {}).filter(
          ([, v]) => typeof v === 'string' && v.trim(),
        ),
      );
      D(prev => ({...prev, ...extracted}));
      notify(r.method + '. Review imported fields before saving.');
    } catch (e) {
      notify(e.message, 'error');
    } finally {
      I(false);
    }
  }

  const set = (k, v) => D(d => ({...d, [k]: v}));

  async function saveProfile(nextPage = 'jobs') {
    B(true);
    try {
      if (!draft.name?.trim() || !draft.role?.trim() || !draft.skills?.trim()) {
        throw Error('Full name, target role and skills are required.');
      }
      const saved = await api('profile/', {method: 'PUT', data: draft});
      setProfile(saved);
      notify(
        nextPage === 'studio'
          ? 'Profile saved. Opening Resume Studio.'
          : 'Profile saved. Checking live job sources.',
      );
      change(nextPage, true);
    } catch (e) {
      notify(e.message, 'error');
    } finally {
      B(false);
    }
  }

  async function submit(e) {
    e.preventDefault();
    await saveProfile('jobs');
  }

  return (
    <>
      <PageHeader
        title={!profile.role || !profile.skills ? 'Complete your profile' : 'My profile'}
        subtitle="Your experience, education, and preferences power job matching and resume drafting"
      />
      <form onSubmit={submit} className="profile-form">
        <section className="panel">
          <h2>Import your existing CV</h2>
          <p>
            Auto-fill your profile from a PDF, DOCX or TXT using Groq AI. Review every
            field before saving.
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <label className="btn secondary cursor-pointer">
              <Upload size={16} strokeWidth={1.5} /> Choose CV
              <input
                type="file"
                hidden
                accept=".pdf,.docx,.txt,image/png,image/jpeg,image/webp"
                onChange={e => F(e.target.files[0] || null)}
              />
            </label>
            <span className="small-muted break-all">
              {file?.name || 'No file selected'}
            </span>
            {file && (
              <button
                type="button"
                className="icon-btn"
                title="Clear selected file"
                onClick={() => F(null)}
              >
                <X size={16} strokeWidth={1.5} />
              </button>
            )}
            <Button disabled={!file || importing} onClick={loadCV}>
              <FileText size={16} strokeWidth={1.5} />
              {importing ? 'Extracting…' : 'Auto-fill profile'}
            </Button>
          </div>
          <label className="check mt-3">
            <input
              type="checkbox"
              checked={ai}
              onChange={e => A(e.target.checked)}
            />{' '}
            Use Groq AI to extract CV details and fill all profile fields accurately.
          </label>
          <p className="small-muted">
            The document is not saved; extracted fields stay editable until you save your
            profile.
          </p>
        </section>

        <div className="panel photo-panel">
          <div className="avatar large">
            {draft.photo ? (
              <img src={draft.photo} alt="Profile" />
            ) : (
              draft.name?.slice(0, 1) || <UserRound />
            )}
          </div>
          <div>
            <h3>Profile photo</h3>
            <p>Optional for designer CV templates. Not sent to the AI model.</p>
            <label className="btn secondary cursor-pointer">
              <Upload size={16} /> Upload photo
              <input
                hidden
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={async e => {
                  try {
                    set('photo', await photoFile(e.target.files[0]));
                  } catch (err) {
                    notify(err.message, 'error');
                  }
                }}
              />
            </label>
            {draft.photo && (
              <button
                type="button"
                className="link ml-3"
                onClick={() => set('photo', '')}
              >
                Remove
              </button>
            )}
          </div>
        </div>

        {profileGroups.map(([title, fields]) => (
          <section className="panel" key={title}>
            <h2>{title}</h2>
            <div className="form-grid">
              {fields.map(([k, label, type, placeholder]) => (
                <label key={k} className={type === 'textarea' ? 'full' : ''}>
                  {label}
                  {Array.isArray(type) ? (
                    <select
                      value={draft[k] || ''}
                      onChange={e => set(k, e.target.value)}
                    >
                      {type.map(x => (
                        <option key={x} value={x}>
                          {x || 'No preference'}
                        </option>
                      ))}
                    </select>
                  ) : type === 'textarea' ? (
                    <textarea
                      rows={4}
                      value={draft[k] || ''}
                      onChange={e => set(k, e.target.value)}
                      placeholder={placeholder || undefined}
                      required={k === 'skills'}
                    />
                  ) : (
                    <input
                      value={draft[k] || ''}
                      onChange={e => set(k, e.target.value)}
                      placeholder={placeholder || undefined}
                      required={k === 'role' || k === 'name'}
                    />
                  )}
                </label>
              ))}
            </div>
          </section>
        ))}

        <section className="panel">
          <h2>AI drafting permission</h2>
          <label className="check">
            <input
              type="checkbox"
              checked={!!draft.consent}
              onChange={e => set('consent', e.target.checked)}
            />
            Allow configured AI models to process my approved career facts and selected
            job description. Contact fields and my profile photo are excluded. Review all
            drafts.
          </label>
        </section>

        <div className="flex flex-wrap gap-3">
          <Button type="submit" disabled={busy}>
            {busy ? 'Saving…' : 'Save profile'}
            <Check size={16} strokeWidth={1.5} />
          </Button>
          <Button
            secondary
            disabled={busy}
            onClick={() => saveProfile('studio')}
          >
            <FileText size={16} strokeWidth={1.5} />
            Save &amp; open resume studio
          </Button>
        </div>
      </form>
    </>
  );
}

export default Profile;
