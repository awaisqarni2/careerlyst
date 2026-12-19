import React, {useEffect, useMemo, useState} from 'react';
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Copy,
  Download,
  FileText,
  Layers3,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import {api, photoFile} from '../api';
import {Button, Empty, PageHeader, Pill, sections, styles} from '../components/ui';

const QUICK_PROMPTS = [
  ['Tighten summary', 'Make the professional summary sharper, 2-3 concise sentences highlighting core strengths.'],
  ['Impact bullets', 'Rewrite experience lines into concise action-oriented bullet points starting with strong verbs. Keep all facts truthful.'],
  ['Concise 1-page', 'Make the entire resume tighter and more concise so it fits cleanly on a single A4 page without losing key roles.'],
  ['Tailor to role', 'Prioritize the most relevant skills and experience for the target role while staying 100% faithful to my facts.'],
];

const ENTRY_SNIPPETS = {
  experience: 'Role Title | Company Name | 2024 - Present\n• Built and shipped key product features using core stack.\n• Collaborated across teams to improve reliability and user experience.',
  education: 'Degree / Program | University Name | 2020 - 2024\n• Relevant coursework or honors.',
  projects: 'Project Name | Tech Stack\n• Built a solution addressing a real user problem and measured the outcome.',
};

const SKILL_VOCAB = [
  'python', 'javascript', 'typescript', 'react', 'next.js', 'node.js', 'vue', 'angular',
  'django', 'fastapi', 'flask', 'sql', 'postgresql', 'mysql', 'mongodb', 'redis',
  'aws', 'azure', 'gcp', 'docker', 'kubernetes', 'terraform', 'linux', 'git',
  'graphql', 'rest api', 'html', 'css', 'tailwind', 'figma', 'ux design',
  'java', 'spring', 'c#', '.net', 'go', 'rust', 'c++', 'swift', 'kotlin',
  'machine learning', 'deep learning', 'nlp', 'llm', 'data analysis', 'power bi',
  'tableau', 'excel', 'pandas', 'pytorch', 'tensorflow', 'ci/cd', 'testing',
  'agile', 'scrum', 'project management', 'seo', 'salesforce', 'communication',
];

function parseSkills(text) {
  return String(text || '')
    .split(/[·,;\n]+/)
    .map(s => s.trim())
    .filter(Boolean);
}

function formatPlainText(r) {
  const parts = [];
  if (r.name) parts.push(r.name.toUpperCase());
  if (r.headline) parts.push(r.headline);
  if (r.contact?.length) parts.push(r.contact.join(' | '));
  parts.push('');
  for (const [key, label] of Object.entries(sections)) {
    const val = r.sections?.[key]?.trim();
    if (!val) continue;
    parts.push(label.toUpperCase());
    parts.push('-'.repeat(label.length));
    parts.push(val);
    parts.push('');
  }
  return parts.join('\n').trim();
}

function analyzeResume(r, jobDesc = '') {
  if (!r) return null;
  const skillList = parseSkills(r.sections?.skills);
  const summary = (r.sections?.summary || '').trim();
  const experience = (r.sections?.experience || '').trim();
  const education = (r.sections?.education || '').trim();
  const hasBullets = /(^|\n)\s*[•\-*]\s+/m.test(experience);

  const checks = [
    {label: 'Name & headline', ok: !!(r.name?.trim() && r.headline?.trim()), pts: 15},
    {label: 'Contact details', ok: (r.contact?.filter(Boolean).length || 0) >= 1, pts: 15},
    {label: 'Professional summary', ok: summary.length >= 40, pts: 15},
    {label: 'Core skills (4+)', ok: skillList.length >= 4, pts: 20},
    {label: 'Work experience', ok: experience.length >= 40, pts: 20},
    {label: 'Bullet formatting', ok: hasBullets, pts: 10},
    {label: 'Education', ok: education.length >= 10, pts: 5},
  ];
  const score = checks.reduce((sum, c) => sum + (c.ok ? c.pts : 0), 0);

  let matchedKeywords = [];
  let missingKeywords = [];
  if (jobDesc && jobDesc.trim()) {
    const jdLower = jobDesc.toLowerCase();
    const resumeText = [
      r.headline,
      ...Object.values(r.sections || {}),
    ]
      .join(' ')
      .toLowerCase();
    const jdSkills = SKILL_VOCAB.filter(sk => {
      const escaped = sk.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      return new RegExp(`(?<!\\w)${escaped}(?!\\w)`, 'i').test(jdLower);
    });
    for (const sk of jdSkills) {
      const escaped = sk.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      const present = new RegExp(`(?<!\\w)${escaped}(?!\\w)`, 'i').test(resumeText);
      const display = sk.length <= 3 ? sk.toUpperCase() : sk.replace(/\b\w/g, c => c.toUpperCase());
      if (present) matchedKeywords.push(display);
      else missingKeywords.push(display);
    }
  }

  return {score, checks, matchedKeywords, missingKeywords};
}

function FormattedSectionBody({sectionKey, text}) {
  if (sectionKey === 'skills') {
    const items = parseSkills(text);
    return (
      <div>
        {items.map((x, i) => (
          <div key={i} className="skill-line">
            • {x}
          </div>
        ))}
      </div>
    );
  }
  const lines = String(text || '').split('\n');
  const structuredSection = ['experience', 'education', 'projects'].includes(sectionKey);
  return (
    <div className="resume-lines">
      {lines.map((line, i) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={i} className="resume-spacer" />;
        const isBullet = /^[•\-*]\s+/.test(trimmed);
        if (isBullet) {
          return (
            <div key={i} className="resume-bullet">
              <span>•</span>
              <span>{trimmed.replace(/^[•\-*]\s+/, '')}</span>
            </div>
          );
        }
        const isHeader = structuredSection && trimmed.includes(' | ');
        return (
          <div key={i} className={isHeader ? 'resume-entry-head' : 'resume-line'}>
            {trimmed}
          </div>
        );
      })}
    </div>
  );
}

function ResumePreview({r}) {
  const t = styles[r.template] || styles.executive;
  const main = ['summary', 'experience', 'education', 'projects'];
  const side = ['skills', 'languages', 'certifications'];
  const isClassic = r.template === 'classic';

  const renderSec = k =>
    r.sections?.[k]?.trim() ? (
      <section key={k}>
        <h4>{sections[k]}</h4>
        <FormattedSectionBody sectionKey={k} text={r.sections[k]} />
      </section>
    ) : null;

  const initials =
    r.name
      ?.trim()
      .split(/\s+/)
      .slice(0, 2)
      .map(x => x[0]?.toUpperCase())
      .join('') || 'CV';

  return (
    <article
      className={'resume-paper ' + (isClassic ? 'classic' : '')}
      style={{
        '--paper-side': t.side,
        '--paper-accent': r.accent || t.accent,
        '--paper-side-ink': t.ink,
      }}
    >
      {!isClassic && (
        <aside className="resume-side">
          <div className="resume-avatar">
            {r.photo ? <img src={r.photo} alt="Candidate" /> : initials}
          </div>
          {r.contact?.filter(Boolean).length > 0 && (
            <section>
              <h4>Contact</h4>
              <div className="resume-contact-list">
                {r.contact.filter(Boolean).map((line, i) => (
                  <div key={i}>{line}</div>
                ))}
              </div>
            </section>
          )}
          {side.map(renderSec)}
        </aside>
      )}
      <div className="resume-main">
        <header>
          <h2>{r.name || 'Your name'}</h2>
          {r.headline && <p>{r.headline}</p>}
          {isClassic && r.contact?.filter(Boolean).length > 0 && (
            <small className="resume-classic-contact">
              {r.contact.filter(Boolean).join(' · ')}
            </small>
          )}
          <div className="resume-rule" />
        </header>
        {main.map(renderSec)}
        {isClassic && side.map(renderSec)}
      </div>
    </article>
  );
}

function TemplatePicker({selected, onSelect}) {
  return (
    <div className="template-grid">
      {Object.entries(styles).map(([key, t]) => (
        <button
          type="button"
          key={key}
          onClick={() => onSelect(key)}
          className={'template-card ' + (selected === key ? 'selected' : '')}
        >
          <div
            className={'mini-resume ' + (key === 'classic' ? 'single' : '')}
            style={{'--mini-side': t.side, '--mini-accent': t.accent}}
          >
            <div className="mini-sidebar">
              <i />
              <span />
              <span />
              <span />
            </div>
            <div className="mini-main">
              <b />
              <i />
              <span />
              <span />
              <span />
              <i />
              <span />
              <span />
            </div>
          </div>
          <div className="flex items-center justify-between">
            <strong>{t.name}</strong>
            {selected === key && <Check size={17} />}
          </div>
          <small>{t.subtitle}</small>
        </button>
      ))}
    </div>
  );
}

function SkillsEditor({value, onChange}) {
  const [input, setInput] = useState('');
  const skillsList = useMemo(() => parseSkills(value), [value]);

  function addSkill(raw) {
    const incoming = parseSkills(raw);
    if (!incoming.length) return;
    const existingLower = new Set(skillsList.map(s => s.toLowerCase()));
    const merged = [...skillsList];
    for (const item of incoming) {
      if (!existingLower.has(item.toLowerCase())) {
        merged.push(item);
        existingLower.add(item.toLowerCase());
      }
    }
    onChange(merged.join(' · '));
    setInput('');
  }

  function removeSkill(idx) {
    const next = skillsList.filter((_, i) => i !== idx);
    onChange(next.join(' · '));
  }

  return (
    <div className="skills-editor">
      <div className="skills-chips">
        {skillsList.length ? (
          skillsList.map((sk, idx) => (
            <span key={`${sk}-${idx}`} className="skill-chip">
              {sk}
              <button
                type="button"
                aria-label={`Remove ${sk}`}
                onClick={() => removeSkill(idx)}
              >
                <X size={12} />
              </button>
            </span>
          ))
        ) : (
          <span className="small-muted">No skills added yet.</span>
        )}
      </div>
      <div className="skills-add-row">
        <input
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={e => {
            if (e.key === 'Enter' || e.key === ',') {
              e.preventDefault();
              addSkill(input);
            }
          }}
          placeholder="Add a skill and press Enter (e.g. TypeScript, Docker)…"
        />
        <Button
          secondary
          className="compact"
          disabled={!input.trim()}
          onClick={() => addSkill(input)}
        >
          <Plus size={14} />
          Add
        </Button>
      </div>
    </div>
  );
}

function Studio({profile, setProfile, target, onClearTarget, notify, change}) {
  const [list, setList] = useState([]);
  const [r, setR] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [template, setTemplate] = useState('executive');
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [exporting, setExporting] = useState('');
  const [prompt, setPrompt] = useState('');
  const [refFile, setRefFile] = useState(null);
  const [permission, setPermission] = useState(false);
  const [useAI, setUseAI] = useState(() => !!profile.consent);

  async function load() {
    try {
      const data = await api('resumes/');
      setList(data.items || []);
    } catch (e) {
      notify(e.message, 'error');
    }
  }

  useEffect(() => {
    load();
  }, []);

  // Keyboard shortcut Ctrl+S / Cmd+S to save open resume
  useEffect(() => {
    if (!r) return;
    const onKey = e => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        save();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [r]);

  const activeJobDescription = target?.description || r?.job_description || '';
  const analysis = useMemo(
    () => analyzeResume(r, activeJobDescription),
    [r, activeJobDescription],
  );

  function openResume(version) {
    setR(version);
    setTemplate(version.template || 'executive');
    setDirty(false);
  }

  async function create() {
    if (!profile.role || !profile.skills) {
      notify('Complete your role and skills first.');
      change('profile');
      return;
    }
    setBusy(true);
    try {
      const v = await api('resumes/', {
        method: 'POST',
        data: {job_id: target?.id || null, template, ai: useAI && !!profile.consent},
      });
      setR(v);
      setDirty(false);
      if (v.warning) notify(v.warning, 'error');
      else notify('Resume created. Review every claim before exporting.');
      await load();
    } catch (e) {
      notify(e.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  const patch = (k, v) => {
    setR(x => (x ? {...x, [k]: v, approved: false} : x));
    setDirty(true);
  };

  const section = (k, v) => {
    setR(x => (x ? {...x, sections: {...x.sections, [k]: v}, approved: false} : x));
    setDirty(true);
  };

  function handleSelectTemplate(key) {
    setTemplate(key);
    if (r) {
      setR(x => (x ? {...x, template: key, accent: '', approved: false} : x));
      setDirty(true);
    }
  }

  async function save(silent = false) {
    if (!r) return null;
    setSaving(true);
    try {
      const v = await api('resumes/' + r.id + '/', {method: 'PUT', data: r});
      setR(v);
      setDirty(false);
      const nextLoc = String(r.location || '').trim();
      if (
        nextLoc &&
        nextLoc !== String(profile.location || '').trim() &&
        profile.name &&
        profile.role &&
        profile.skills
      ) {
        try {
          const updatedProfile = await api('profile/', {
            method: 'PUT',
            data: {...profile, location: nextLoc},
          });
          setProfile?.(updatedProfile);
        } catch {
          // keep resume save successful even if profile sync fails
        }
      }
      await load();
      if (!silent) notify('Resume version saved.');
      return v;
    } catch (e) {
      if (!silent) notify(e.message, 'error');
      throw e;
    } finally {
      setSaving(false);
    }
  }

  async function duplicateVersion(versionId) {
    try {
      const copy = await api(`resumes/${versionId}/duplicate/`, {method: 'POST'});
      setR(copy);
      setDirty(false);
      await load();
      notify('Created a duplicate version.');
    } catch (e) {
      notify(e.message, 'error');
    }
  }

  async function revise() {
    if (!r) return;
    if (!profile.consent) {
      notify('Enable AI drafting consent in My Profile first.', 'error');
      return;
    }
    setBusy(true);
    try {
      await save(true);
      const form = new FormData();
      form.append('prompt', prompt);
      if (refFile) {
        form.append('reference', refFile);
        if (permission) form.append('reference_consent', 'yes');
      }
      const v = await api('resumes/' + r.id + '/revise/', {method: 'POST', form});
      setR(v);
      setDirty(false);
      setPrompt('');
      setRefFile(null);
      setPermission(false);
      await load();
      notify('New AI revision created. Your previous version is safely retained.');
    } catch (e) {
      notify(e.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  async function downloadFormat(version, format = 'pdf') {
    const isCurrent = r && version.id === r.id;
    const active = isCurrent ? r : version;
    if (!active.approved) {
      notify('Check the factual review approval box before exporting.', 'error');
      return;
    }
    setExporting(`${version.id}-${format}`);
    try {
      let targetVersion = active;
      if (isCurrent && dirty) {
        targetVersion = await save(true);
      }
      const res = await fetch(`/api/resumes/${targetVersion.id}/${format}/`, {
        credentials: 'same-origin',
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({error: 'Export failed.'}));
        throw new Error(err.error || 'Export failed.');
      }
      const blob = await res.blob();
      const disposition = res.headers.get('Content-Disposition') || '';
      const match = disposition.match(/filename="([^"]+)"/);
      const filename =
        match?.[1] ||
        `Carrerlyst-Resume.${format === 'pdf' ? 'pdf' : 'png'}`;
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      notify(format === 'pdf' ? 'PDF exported.' : 'PNG preview exported.');
    } catch (e) {
      notify(e.message, 'error');
    } finally {
      setExporting('');
    }
  }

  async function copyPlainText() {
    if (!r) return;
    try {
      await navigator.clipboard.writeText(formatPlainText(r));
      notify('Plain-text resume copied to clipboard.');
    } catch {
      notify('Could not access clipboard in this browser.', 'error');
    }
  }

  function syncFromProfile() {
    if (!r) return;
    const contact = ['email', 'phone', 'location', 'links']
      .map(k => (profile[k] || '').trim())
      .filter(Boolean);
    setR(x => ({
      ...x,
      name: profile.name || x.name,
      headline: profile.role || x.headline,
      contact: contact.length ? contact : x.contact,
      photo: profile.photo || x.photo,
      sections: {
        ...x.sections,
        summary: profile.summary || x.sections?.summary || '',
        skills: profile.skills
          ? parseSkills(profile.skills).join(' · ')
          : x.sections?.skills || '',
        experience: profile.experience || x.sections?.experience || '',
        education: profile.education || x.sections?.education || '',
        projects: profile.projects || x.sections?.projects || '',
        certifications: profile.certifications || x.sections?.certifications || '',
        languages: profile.languages || x.sections?.languages || '',
      },
      approved: false,
    }));
    setDirty(true);
    notify('Synced latest facts from your profile. Save version to keep changes.');
  }

  function appendSnippet(key) {
    const snippet = ENTRY_SNIPPETS[key];
    if (!snippet || !r) return;
    const current = (r.sections?.[key] || '').trim();
    section(key, current ? `${current}\n\n${snippet}` : snippet);
  }

  function addMissingKeyword(keyword) {
    if (!r) return;
    const current = parseSkills(r.sections?.skills);
    if (!current.some(s => s.toLowerCase() === keyword.toLowerCase())) {
      section('skills', [...current, keyword].join(' · '));
      notify(`Added "${keyword}" to Core skills.`);
    }
  }

  return (
    <div className="studio-page">
      <PageHeader
        title="Resume studio"
        subtitle="Build, tailor, verify, and export a clean ATS-ready designer resume from your real experience."
      />

      <section className="panel">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2>Choose your design</h2>
            <p>
              {target
                ? `Tailoring for ${target.title} at ${target.company || 'Employer'}`
                : 'Build a general resume from your saved profile, or select a job to tailor.'}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {target && onClearTarget && (
              <Button secondary className="compact" onClick={onClearTarget}>
                <X size={14} />
                Switch to general resume
              </Button>
            )}
            <Pill color={profile.consent ? 'green' : 'neutral'} icon={Sparkles}>
              {profile.consent ? 'AI enabled' : 'Profile mode'}
            </Pill>
          </div>
        </div>

        <TemplatePicker selected={template} onSelect={handleSelectTemplate} />

        <div className="flex flex-wrap gap-4 items-center">
          <label className="check">
            <input
              type="checkbox"
              checked={useAI && !!profile.consent}
              disabled={!profile.consent}
              onChange={e => setUseAI(e.target.checked)}
            />
            AI-assisted tailoring
          </label>
          <Button disabled={busy} onClick={create}>
            <Sparkles size={17} />
            {busy ? 'Generating…' : target ? 'Generate tailored resume' : 'Generate resume'}
          </Button>
          {!profile.consent && (
            <button
              type="button"
              className="link"
              onClick={() => change('profile')}
            >
              Enable AI consent in My Profile →
            </button>
          )}
        </div>
      </section>

      {r && (
        <div className="studio-grid">
          <section className="panel editor">
            <div className="section-head">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2>Edit resume</h2>
                  {dirty && <Pill color="amber">Unsaved changes</Pill>}
                  {r.approved && !dirty && (
                    <Pill color="green" icon={CheckCircle2}>
                      Approved
                    </Pill>
                  )}
                </div>
                <p>
                  {r.mode}
                  {r.job_title ? ` · Tailored for ${r.job_title}` : ''}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  secondary
                  className="compact"
                  onClick={syncFromProfile}
                  title="Pull latest contact info and facts from My Profile"
                >
                  <RefreshCw size={14} />
                  Sync profile
                </Button>
                <button
                  type="button"
                  className="icon-btn"
                  title="Close editor"
                  onClick={() => setR(null)}
                >
                  <X size={17} />
                </button>
              </div>
            </div>

            {analysis && (
              <div className="readiness-box">
                <div className="readiness-head">
                  <div className="flex items-center gap-2">
                    <ShieldCheck size={17} />
                    <strong>Resume readiness</strong>
                  </div>
                  <span className="readiness-score">{analysis.score}%</span>
                </div>
                <div className="match-meter">
                  <span style={{width: `${analysis.score}%`}} />
                </div>
                <div className="readiness-checks">
                  {analysis.checks.map(c => (
                    <span
                      key={c.label}
                      className={'readiness-item ' + (c.ok ? 'ok' : '')}
                    >
                      {c.ok ? <Check size={13} /> : <AlertCircle size={13} />}
                      {c.label}
                    </span>
                  ))}
                </div>
                {(analysis.matchedKeywords.length > 0 ||
                  analysis.missingKeywords.length > 0) && (
                  <div className="keyword-match">
                    <small className="keyword-label">Target job keywords</small>
                    <div className="job-pills">
                      {analysis.matchedKeywords.map(k => (
                        <Pill key={`m-${k}`} color="green">
                          {k}
                        </Pill>
                      ))}
                      {analysis.missingKeywords.slice(0, 8).map(k => (
                        <button
                          type="button"
                          key={`g-${k}`}
                          className="pill amber clickable-pill"
                          title={`Add ${k} to your skills if you have experience with it`}
                          onClick={() => addMissingKeyword(k)}
                        >
                          <Plus size={12} />
                          {k}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            <div className="prompt-box">
              <div className="flex gap-2 items-center">
                <Sparkles size={19} />
                <h3>AI design & writing assistant</h3>
              </div>
              <p>
                Ask for sharper bullets, a tailored summary, layout tweaks, or attach a
                visual reference. Your previous version is always kept.
              </p>
              <div className="quick-prompts">
                {QUICK_PROMPTS.map(([label, text]) => (
                  <button
                    type="button"
                    key={label}
                    className="quick-prompt-chip"
                    onClick={() => setPrompt(text)}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <textarea
                rows={3}
                value={prompt}
                onChange={e => setPrompt(e.target.value)}
                placeholder="e.g. Make the layout cleaner, tighten my experience bullets, and highlight backend impact…"
              />
              <div className="flex items-center gap-2 mt-2">
                <label className="upload-box flex-1">
                  <Upload size={17} />
                  <span>{refFile ? refFile.name : 'Attach image or PDF reference (up to 8 MB)'}</span>
                  <input
                    type="file"
                    hidden
                    accept=".pdf,image/png,image/jpeg,image/webp"
                    onChange={e => setRefFile(e.target.files[0] || null)}
                  />
                </label>
                {refFile && (
                  <button
                    type="button"
                    className="icon-btn"
                    title="Remove reference"
                    onClick={() => {
                      setRefFile(null);
                      setPermission(false);
                    }}
                  >
                    <X size={15} />
                  </button>
                )}
              </div>
              {refFile && (
                <label className="check mt-2">
                  <input
                    type="checkbox"
                    checked={permission}
                    onChange={e => setPermission(e.target.checked)}
                  />
                  I have permission to send this reference to the AI provider.
                </label>
              )}
              <Button
                disabled={
                  busy ||
                  !profile.consent ||
                  (!prompt.trim() && !refFile) ||
                  (refFile && !permission)
                }
                onClick={revise}
                className="w-full mt-3"
              >
                <Sparkles size={16} />
                {busy
                  ? 'Applying AI changes…'
                  : !profile.consent
                    ? 'Enable AI consent in Profile first'
                    : 'Apply AI changes'}
              </Button>
            </div>

            <label>
              Resume version name
              <input
                value={r.title || ''}
                onChange={e => patch('title', e.target.value)}
              />
            </label>

            <div className="form-grid">
              <label>
                Candidate name
                <input
                  value={r.name || ''}
                  onChange={e => patch('name', e.target.value)}
                />
              </label>
              <label>
                Headline
                <input
                  value={r.headline || ''}
                  onChange={e => patch('headline', e.target.value)}
                />
              </label>
            </div>

            <label>
              User location (City, Country)
              <input
                value={r.location ?? profile.location ?? ''}
                onChange={e => patch('location', e.target.value)}
                placeholder="e.g. Lahore, Pakistan or London, UK — also used for Jobs For Me"
              />
            </label>

            <label>
              Contact details (one per line)
              <textarea
                rows={3}
                value={(r.contact || []).join('\n')}
                onChange={e =>
                  patch(
                    'contact',
                    e.target.value.split('\n').map(x => x.trim()).filter(Boolean),
                  )
                }
                placeholder={'email@example.com\n+1 555 010 2030\nCity, Country\nlinkedin.com/in/yourname'}
              />
            </label>

            <div className="form-grid">
              <label>
                Template style
                <select
                  value={r.template || 'executive'}
                  onChange={e => handleSelectTemplate(e.target.value)}
                >
                  {Object.entries(styles).map(([k, t]) => (
                    <option key={k} value={k}>
                      {t.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Accent color
                <div className="flex items-center gap-2 mt-1.5">
                  <input
                    type="color"
                    value={r.accent || styles[r.template]?.accent || '#0f766e'}
                    onChange={e => patch('accent', e.target.value)}
                  />
                  {r.accent && (
                    <button
                      type="button"
                      className="icon-btn"
                      title="Reset accent to template default"
                      onClick={() => patch('accent', '')}
                    >
                      <RotateCcw size={15} />
                    </button>
                  )}
                </div>
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-3 my-4">
              <label className="upload-box">
                <Upload size={16} />
                <span>{r.photo ? 'Replace portrait photo' : 'Add portrait photo'}</span>
                <input
                  hidden
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={async e => {
                    try {
                      if (e.target.files[0]) {
                        patch('photo', await photoFile(e.target.files[0]));
                      }
                    } catch (err) {
                      notify(err.message, 'error');
                    }
                  }}
                />
              </label>
              {r.photo && (
                <button
                  type="button"
                  className="link"
                  onClick={() => patch('photo', '')}
                >
                  Remove photo
                </button>
              )}
            </div>

            {Object.entries(sections).map(([k, label]) => (
              <div key={k} className="editor-section-block">
                <div className="editor-section-head">
                  <label htmlFor={`sec-${k}`}>{label}</label>
                  {ENTRY_SNIPPETS[k] && (
                    <button
                      type="button"
                      className="link inline-flex items-center gap-1"
                      onClick={() => appendSnippet(k)}
                    >
                      <Plus size={14} />
                      Add {k === 'experience' ? 'role' : k === 'education' ? 'degree' : 'project'}
                    </button>
                  )}
                </div>
                {k === 'skills' ? (
                  <SkillsEditor
                    value={r.sections?.skills || ''}
                    onChange={val => section('skills', val)}
                  />
                ) : (
                  <textarea
                    id={`sec-${k}`}
                    rows={k === 'experience' ? 6 : k === 'summary' ? 3 : 4}
                    value={r.sections?.[k] || ''}
                    onChange={e => section(k, e.target.value)}
                    placeholder={
                      k === 'experience'
                        ? 'Role | Company | Dates\n• Achievement or impact...'
                        : ''
                    }
                  />
                )}
              </div>
            ))}

            <div className={'approval-box ' + (r.approved ? 'approved' : '')}>
              <label className="check">
                <input
                  type="checkbox"
                  checked={!!r.approved}
                  onChange={e => {
                    setR(x => ({...x, approved: e.target.checked}));
                    setDirty(true);
                  }}
                />
                I have reviewed all factual claims in this resume and approve it for export.
              </label>
            </div>

            <div className="flex flex-wrap gap-2">
              <Button
                secondary
                disabled={saving}
                onClick={() => save()}
              >
                <Save size={16} />
                {saving ? 'Saving…' : dirty ? 'Save changes' : 'Saved'}
              </Button>
              <Button
                disabled={!r.approved || exporting === `${r.id}-pdf`}
                onClick={() => downloadFormat(r, 'pdf')}
              >
                <Download size={16} />
                {exporting === `${r.id}-pdf` ? 'Exporting PDF…' : 'Export PDF'}
              </Button>
              <Button
                secondary
                disabled={!r.approved || exporting === `${r.id}-image`}
                onClick={() => downloadFormat(r, 'image')}
              >
                <Download size={15} />
                {exporting === `${r.id}-image` ? 'Exporting…' : 'PNG preview'}
              </Button>
              <Button secondary onClick={copyPlainText}>
                <Copy size={15} />
                Copy text
              </Button>
            </div>
          </section>

          <div className="preview-panel">
            <div className="section-head">
              <h2>Live preview</h2>
              <div className="flex items-center gap-2">
                <Pill icon={Layers3}>A4 · {styles[r.template]?.name || 'Executive'}</Pill>
              </div>
            </div>
            <div className="preview-stage">
              <ResumePreview r={r} />
            </div>
          </div>
        </div>
      )}

      <section className="panel">
        <div className="section-head">
          <div>
            <h2>Saved resume versions</h2>
            <p>All generated and edited drafts stay saved here so you can tailor per role.</p>
          </div>
          <Pill>{list.length} {list.length === 1 ? 'version' : 'versions'}</Pill>
        </div>
        {list.length ? (
          list.map(v => (
            <div
              key={v.id}
              className={'version-row ' + (r?.id === v.id ? 'active-version' : '')}
            >
              <div className="stat-icon violet">
                <FileText size={18} />
              </div>
              <div className="version-info flex-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <strong>{v.title}</strong>
                  {v.approved && (
                    <Pill color="green" icon={CheckCircle2}>
                      Approved
                    </Pill>
                  )}
                </div>
                <p>
                  {styles[v.template]?.name || v.template} ·{' '}
                  {new Date(v.updated_at).toLocaleDateString()}
                  {v.job_title ? ` · ${v.job_title}` : ''}
                </p>
              </div>
              <div className="version-actions flex flex-wrap items-center gap-2">
                <Button
                  secondary
                  className="compact"
                  onClick={() => openResume(v)}
                >
                  {r?.id === v.id ? 'Editing' : 'Edit'}
                </Button>
                <button
                  type="button"
                  className="icon-btn"
                  title="Duplicate version"
                  onClick={() => duplicateVersion(v.id)}
                >
                  <Copy size={15} />
                </button>
                {v.approved && (
                  <button
                    type="button"
                    className="icon-btn"
                    title="Download PDF"
                    disabled={exporting === `${v.id}-pdf`}
                    onClick={() => downloadFormat(v, 'pdf')}
                  >
                    <Download size={15} />
                  </button>
                )}
                <button
                  type="button"
                  className="icon-btn"
                  title="Delete resume"
                  onClick={async () => {
                    if (!confirm('Delete this resume version?')) return;
                    try {
                      await api('resumes/' + v.id + '/', {method: 'DELETE'});
                      if (r?.id === v.id) setR(null);
                      await load();
                      notify('Resume version deleted.');
                    } catch (e) {
                      notify(e.message, 'error');
                    }
                  }}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            </div>
          ))
        ) : (
          <Empty
            icon={FileText}
            title="No resume versions yet"
            text="Pick a template above and click Generate resume to build your first version from your profile."
          />
        )}
      </section>
    </div>
  );
}

export default Studio;
