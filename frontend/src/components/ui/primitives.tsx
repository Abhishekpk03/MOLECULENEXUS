"use client";
import { ButtonHTMLAttributes, HTMLAttributes, ReactNode } from "react";
import { AlertCircle, ArrowLeft, ArrowRight, ChevronDown, LoaderCircle, Plus, Search } from "lucide-react";
import { humanize } from "@/lib/format";
import { PlatformDialog, FormController } from "@platform";
import type { FormControllerProps } from "@/lib/forms";
export function Button({ children, variant = "primary", className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
}) {
  return <button className={`button button-${variant} ${className}`} {...props}>

    {children}

  </button>;
}
export function Panel({ children, className = "", title, action, ...props }: {
  children: ReactNode;
  className?: string;
  title?: string;
  action?: ReactNode;
} & Omit<HTMLAttributes<HTMLElement>, "title">) {
  return <section className={`panel ${className}`} {...props}>

    {title && <div className="panel-heading">

      <h2>

        {title}

      </h2>

      {action}

    </div>}

    {children}

  </section>;
}
export function Status({ value, small = false }: {
  value: string | undefined;
  small?: boolean;
}) {
  const text = value || "unassessed";
  const normalized = text.toLowerCase();
  const tone = /connected|completed|approved|accepted|source_verified|validated|scientifically_validated|comparable/.test(normalized) && !/awaiting|unvalidated/.test(normalized) ? "mint" : /fail|reject|cancel|block/.test(normalized) ? "coral" : /running|review|pending|awaiting|unavailable|unassessed|proposed/.test(normalized) ? "amber" : "lilac";
  return <span className={`status status-${tone} ${small ? "status-small" : ""}`}>

    <span aria-hidden="true" />

    {humanize(text)}

  </span>;
}
export function PageHeading({ eyebrow, title, description, actions }: {
  eyebrow?: string;
  title: string;
  description: string;
  actions?: ReactNode;
}) {
  return <div className="page-heading">

    <div>

      {eyebrow && <p className="eyebrow">

        {eyebrow}

      </p>}

      <h1>

        {title}

      </h1>

      <p className="page-description">

        {description}

      </p>

    </div>

    {actions && <div className="page-actions">

      {actions}

    </div>}

  </div>;
}
export function EmptyState({ icon, title, description, action, compact = false }: {
  icon?: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
  compact?: boolean;
}) {
  return <div className={`empty-state ${compact ? "compact" : ""}`}>

    {icon && <div className="empty-icon">

      {icon}

    </div>}

    <h2>

      {title}

    </h2>

    <p>

      {description}

    </p>

    {action}

  </div>;
}
export function LoadingState({ label = "Loading workspace" }: {
  label?: string;
}) {
  return <div className="loading-state" role="status" aria-label={label}>

    <LoaderCircle className="spin" size={22} />

    <span>

      {label}

    </span>

    <div className="skeleton-row">

      <i />

      <i />

      <i />

    </div>

  </div>;
}
export function ErrorState({ error, retry }: {
  error: Error;
  retry?: () => void;
}) {
  return <div className="error-state" role="alert">

    <AlertCircle size={24} />

    <div>

      <h3>

        {"The workspace could not load"}

      </h3>

      <p>

        {error.message}

      </p>

    </div>

    {retry && <Button variant="secondary" onClick={retry}>

      {"Retry"}

    </Button>}

  </div>;
}
export function QueryBoundary({ loading, error, retry, children }: {
  loading: boolean;
  error: Error | null;
  retry: () => void;
  children: ReactNode;
}) {
  if (loading)
    return <LoadingState />;
  if (error)
    return <ErrorState error={error} retry={retry} />;
  return <>

    {children}

  </>;
}
export function SearchField({ value, onChange, placeholder = "Search", label = "Search records" }: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  label?: string;
}) {
  return <label className="search-field">

    <Search size={16} />

    <span className="sr-only">

      {label}

    </span>

    <input value={value} onChange={event => onChange(event.target.value)} placeholder={placeholder} />

  </label>;
}
export function SelectField({ label, value, onChange, options, className = "" }: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: {
    value: string;
    label: string;
  }[];
  className?: string;
}) {
  return <label className={`select-field ${className}`}>

    <span>

      {label}

    </span>

    <div>

      <select value={value} onChange={event => onChange(event.target.value)}>

        {options.map(option => <option key={option.value} value={option.value}>

          {option.label}

        </option>)}

      </select>

      <ChevronDown size={14} aria-hidden="true" />

    </div>

  </label>;
}
export function Tabs({ tabs, active, onChange, label = "Workspace views" }: {
  tabs: {
    id: string;
    label: string;
    count?: number;
  }[];
  active: string;
  onChange: (id: string) => void;
  label?: string;
}) {
  return <div className="tabs" role="tablist" aria-label={label}>

    {tabs.map((tab, index) => <button key={tab.id} role="tab" aria-selected={active === tab.id} tabIndex={active === tab.id ? 0 : -1} onClick={() => onChange(tab.id)} onKeyDown={event => {
      if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
        event.preventDefault();
        const next = tabs[(index + (event.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
        onChange(next.id);
        const parent = event.currentTarget.parentElement;
        (parent?.children[(index + (event.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length] as HTMLButtonElement)?.focus();
      }
    }} className={active === tab.id ? "active" : ""}>

      {tab.label}

      {tab.count !== undefined && <span>

        {tab.count}

      </span>}

    </button>)}

  </div>;
}
export function Notice({ children, tone = "amber" }: {
  children: ReactNode;
  tone?: "amber" | "lilac" | "mint" | "coral";
}) {
  return <div className={`notice notice-${tone}`}>

    <AlertCircle size={16} />

    <div>

      {children}

    </div>

  </div>;
}
export function DataPair({ label, value, mono = false }: {
  label: string;
  value: ReactNode;
  mono?: boolean;
}) {
  return <div className="data-pair">

    <dt>

      {label}

    </dt>

    <dd className={mono ? "mono" : ""}>

      {value}

    </dd>

  </div>;
}
export function Pagination({ page, total, limit, onChange }: {
  page: number;
  total: number;
  limit: number;
  onChange: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / limit));
  return <div className="pagination">

    <span>

      {total ? `${(page - 1) * limit + 1}–${Math.min(page * limit, total)} of ${total}` : "0 records"}

    </span>

    <div>

      <Button variant="ghost" aria-label="Previous page" disabled={page === 1} onClick={() => onChange(page - 1)}>

        <ArrowLeft size={15} />

      </Button>

      <span>

        {"Page "}

        {page}

        {" of "}

        {pages}

      </span>

      <Button variant="ghost" aria-label="Next page" disabled={page >= pages} onClick={() => onChange(page + 1)}>

        <ArrowRight size={15} />

      </Button>

    </div>

  </div>;
}
export function Modal(props: {
  open: boolean;
  title: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  return <PlatformDialog {...props} />;
}
export type { FormField } from "@/lib/forms";
export function RecordForm(props: FormControllerProps) {
  return <FormController {...props} />;
}
export const AddIcon = Plus;
