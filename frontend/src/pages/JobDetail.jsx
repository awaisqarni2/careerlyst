import React from 'react';
import {
  ArrowLeft,
  ArrowUpRight,
  ExternalLink,
  FileText,
  Heart,
  MapPin,
  ShieldCheck,
} from 'lucide-react';
import {Button, Empty, Pill} from '../components/ui';
import {jobDescription, jobFacts} from '../jobFacts';

export default function JobDetail({
  job,
  loading,
  error,
  onBack,
  onBuild,
  onSave,
  guest,
  hideSources,
}) {
  if (loading) return <div className="panel loading">Loading job details…</div>;
  if (!job) {
    return (
      <Empty
        title="Listing unavailable"
        text={error || 'This job may have closed'}
        action={<Button onClick={onBack}>Back to jobs</Button>}
      />
    );
  }

  return (
    <div className="job-detail-page">
      <button
        type="button"
        className="link flex items-center gap-2 mb-4"
        onClick={onBack}
      >
        <ArrowLeft size={16} strokeWidth={1.5} />
        Back to jobs
      </button>

      <section className="panel job-detail-header">
        <div className="flex items-start gap-4">
          <div className="company-logo">{(job.company || '?')[0]}</div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap gap-2 mb-2">
              {!hideSources &&
                job.sources?.map(s => <Pill key={s}>{s}</Pill>)}
              {job.discovery ? (
                <Pill color="amber">Unverified discovery</Pill>
              ) : job.score != null ? (
                <Pill color="green">{job.score}% match</Pill>
              ) : (
                <Pill>No profile score</Pill>
              )}
            </div>
            <h1>{job.title}</h1>
            <p>{job.company}</p>
            {job.location && (
              <p className="flex gap-1.5 items-center">
                <MapPin size={15} strokeWidth={1.5} />
                {job.location}
              </p>
            )}
          </div>
        </div>

        <div className="detail-actions">
          <a
            className="btn"
            href={job.applyUrl || job.url}
            target="_blank"
            rel="noopener noreferrer"
          >
            Apply now
            <ArrowUpRight size={16} strokeWidth={1.5} />
          </a>
          {!job.discovery && (
            <Button secondary onClick={() => onBuild(job)}>
              <FileText size={16} strokeWidth={1.5} />
              Tailor resume
            </Button>
          )}
          {!guest && (
            <Button secondary onClick={() => onSave(job)}>
              <Heart
                size={16}
                strokeWidth={1.5}
                fill={job.saved ? 'currentColor' : 'none'}
              />
              {job.saved ? 'Saved' : 'Save job'}
            </Button>
          )}
        </div>

        <p className="small-muted">
          Application opens the original employer or job board. Verify that the
          vacancy is still open.
        </p>
      </section>

      <div className="detail-columns">
        <section className="panel">
          <h2>Job description</h2>
          <div className="job-detail-text">
            {jobDescription(job.description) ||
              'Read the original listing for requirements.'}
          </div>
          {job.descriptionTruncated && (
            <p>
              <a
                className="link"
                href={job.url}
                target="_blank"
                rel="noreferrer"
              >
                Read full listing
              </a>
            </p>
          )}
        </section>

        <aside className="detail-aside">
          <section className="panel">
            <h2>Job information</h2>
            <dl className="job-facts">
              {jobFacts(job).map(f => (
                <div key={f.label}>
                  <dt>{f.label}</dt>
                  <dd>{f.value}</dd>
                  {f.fromDescription && <small>From listing description</small>}
                </div>
              ))}
            </dl>
            {!job.expires && (
              <p className="small-muted">
                No published deadline. Shown for up to 15 days from posting
                unless closed.
              </p>
            )}
            <p className="small-muted mt-3">
              Last seen:{' '}
              {job.last_seen
                ? new Date(job.last_seen).toLocaleString()
                : 'Not reported'}
            </p>
          </section>

          {job.score != null && (
            <section className="panel">
              <h2 className="flex items-center gap-2">
                <ShieldCheck size={16} strokeWidth={1.5} />
                Profile match
              </h2>
              <div className="match-meter">
                <span
                  style={{
                    width: Math.max(0, Math.min(100, job.score)) + '%',
                  }}
                />
              </div>
              <strong className="mono">{job.score}% relevance</strong>
              <p className="small-muted">
                Estimate based on your profile skills
              </p>
              {job.reasons?.length > 0 && <p>{job.reasons.join(' · ')}</p>}
              <h3>Matching skills</h3>
              <div className="flex flex-wrap gap-1.5">
                {job.matched?.map(x => (
                  <Pill key={x} color="green">
                    {x}
                  </Pill>
                ))}
              </div>
              <h3>Skills to review</h3>
              <div className="flex flex-wrap gap-1.5">
                {job.gaps?.map(x => (
                  <Pill key={x}>{x}</Pill>
                ))}
              </div>
            </section>
          )}

          <section className="panel">
            <h2>Application links</h2>
            <a
              className="link flex items-center gap-1.5"
              href={job.url}
              target="_blank"
              rel="noopener noreferrer"
            >
              Original listing
              <ExternalLink size={14} strokeWidth={1.5} />
            </a>
            {!hideSources &&
              job.applyOptions?.map(a => (
                <a
                  key={a.url}
                  className="link flex items-center gap-1.5 mt-3"
                  href={a.url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {a.publisher}
                  {a.direct ? ' · Employer site' : ''}
                  <ExternalLink size={14} strokeWidth={1.5} />
                </a>
              ))}
          </section>
        </aside>
      </div>
    </div>
  );
}
