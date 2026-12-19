import React from 'react';
import {
  BarChart3,
  BriefcaseBusiness,
  FileText,
  Heart,
  Search,
} from 'lucide-react';

export const NAV = [
  ['jobs', 'Job search', Search],
  ['saved', 'Favorites', Heart],
  ['studio', 'Resume studio', FileText],
  ['sources', 'Career stats', BarChart3],
];

export const styles = {
  executive: {
    name: 'Executive Teal',
    subtitle: 'Deep navy · teal accents',
    side: '#10253A',
    accent: '#0F766E',
    ink: '#eaf1f5',
  },
  editorial: {
    name: 'Editorial Rose',
    subtitle: 'Soft stone · burgundy',
    side: '#ede5df',
    accent: '#8c4451',
    ink: '#403638',
  },
  classic: {
    name: 'Classic ATS',
    subtitle: 'Clean, text-first layout',
    side: '#fff',
    accent: '#202c39',
    ink: '#202c39',
  },
  modern: {
    name: 'Modern Slate',
    subtitle: 'Charcoal · emerald accents',
    side: '#1e293b',
    accent: '#2f7554',
    ink: '#f1f5f9',
  },
};

export const sections = {
  summary: 'Professional summary',
  skills: 'Core skills',
  experience: 'Professional experience',
  education: 'Education',
  projects: 'Selected projects',
  certifications: 'Certifications',
  languages: 'Languages',
};

export const profileGroups = [
  [
    'Personal details',
    [
      ['name', 'Full name'],
      ['email', 'Email'],
      ['phone', 'Phone'],
      ['location', 'User location (City, Country)', 'text', 'e.g. Lahore, Pakistan or Karachi, Pakistan — used for Jobs For Me'],
      ['links', 'Portfolio / LinkedIn'],
    ],
  ],
  [
    'Career direction',
    [
      ['role', 'Target role'],
      ['interests', 'Career interests'],
      ['preferred_location', 'Preferred job location', 'text', 'e.g. Lahore, Islamabad, Karachi, Pakistan, or Remote'],
      ['work_mode', 'Work mode', ['', 'Remote', 'Hybrid', 'On-site']],
      ['employment', 'Employment type', ['', 'Full-time', 'Part-time', 'Contract', 'Internship']],
      ['seniority', 'Experience level', ['', 'Entry', 'Junior', 'Mid', 'Senior']],
      ['years', 'Years of experience'],
    ],
  ],
  [
    'Resume content',
    [
      ['summary', 'Professional summary', 'textarea'],
      ['skills', 'Skills (comma-separated)', 'textarea'],
      ['experience', 'Work experience', 'textarea'],
      ['education', 'Education', 'textarea'],
      ['projects', 'Projects', 'textarea'],
      ['certifications', 'Certifications', 'textarea'],
      ['languages', 'Languages', 'textarea'],
    ],
  ],
];

export function Button({
  children,
  onClick,
  secondary = false,
  disabled = false,
  type = 'button',
  className = '',
}) {
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={'btn ' + (secondary ? 'secondary ' : '') + className}
    >
      {children}
    </button>
  );
}

export function Pill({children, color = 'neutral', icon: Icon}) {
  return (
    <span className={'pill ' + color}>
      {Icon && <Icon size={13} strokeWidth={2.1} />}
      {children}
    </span>
  );
}

export function Empty({icon: Icon = BriefcaseBusiness, title, text, action}) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Icon size={26} strokeWidth={1.75} />
      </div>
      <h3>{title}</h3>
      <p>{text}</p>
      {action}
    </div>
  );
}

export function PageHeader({title, subtitle, action}) {
  return (
    <div className="page-heading">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}
