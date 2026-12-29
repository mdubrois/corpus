import {
  Activity,
  CalendarClock,
  ClipboardPlus,
  Dumbbell,
  Gauge,
  ExternalLink,
  Eye,
  EyeOff,
  FileText,
  Map,
  MapPin,
  Pencil,
  PersonStanding,
  Pill,
  Salad,
  Sparkles,
  Stethoscope,
  Trash2,
  Watch,
} from 'lucide-react';
import { useState, type MouseEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { Entry } from '../../shared/api/types';
import { formatList } from '../../shared/i18n/format';
import Dialog from '../../shared/ui/Dialog';
import { FormError } from '../../shared/ui/States';
import { primary, subtle } from '../../shared/ui/styles';
import EditDocumentDialog from '../documents/EditDocumentDialog';
import DiscussionBadge from '../entries/DiscussionBadge';
import { entryDate, formatEntryDate } from '../entries/entryDate';
import { conditionIds } from '../entries/entryForm';
import ImportedAppointmentDialog from '../entries/ImportedAppointmentDialog';
import { useConditionNames, useDeleteEntry, useHideAppointment } from '../entries/useEntries';
import { useEntryText } from '../entries/useEntryText';
import { sportIcons } from '../entries/sportIcons';
import { useShell } from '../layout/shellContext';
import EntryDetails from './EntryDetails';

const icons = {
  condition: Stethoscope,
  symptom: PersonStanding,
  note: ClipboardPlus,
  measurement: Activity,
  medication: Pill,
  food_supplement: Salad,
  activity: Dumbbell,
  appointment: CalendarClock,
  document: FileText,
  analysis: Sparkles,
  daily_summary: Watch,
  reading: Gauge,
};

/** Opened only when the user clicks: Google then gets the place, which comes from its own
 * calendar, and nothing else about the appointment. */
const mapUrl = (location: string) =>
  `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(location)}`;

export default function EntryRow({
  entry,
  editable = false,
  passage,
}: {
  entry: Entry;
  editable?: boolean;
  /** Part of a document that a search found. */
  passage?: string | null;
}) {
  const { t } = useTranslation();
  const { openEntry, notify } = useShell();
  const { title, detail } = useEntryText()(entry);
  const conditions = useConditionNames(conditionIds(entry));
  const remove = useDeleteEntry();
  const hide = useHideAppointment();
  const [detailed, setDetailed] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [correcting, setCorrecting] = useState(false);
  const Icon = entry.kind === 'activity' ? sportIcons[entry.sport] : icons[entry.kind];
  const activityUrl = entry.kind === 'activity' ? entry.source_url : null;
  const appointment = entry.kind === 'appointment' ? entry : null;
  const imported =
    entry.kind === 'daily_summary' ||
    entry.kind === 'reading' ||
    ((entry.kind === 'activity' || entry.kind === 'appointment') && Boolean(entry.source));
  const VisibilityIcon = appointment?.hidden ? EyeOff : Eye; // what it is now
  const action = `${subtle} relative z-10 size-11 px-0`; // above the area that opens the details

  const titleStyle =
    'max-w-full cursor-pointer text-start text-sm font-bold break-words group-hover:text-violet after:absolute after:inset-0';
  const page = entry.kind === 'document' ? `/documents/${entry.id}` : null;
  // A click previews. With Ctrl, Cmd or Shift, the browser follows the link itself.
  const preview = (event: MouseEvent) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    setDetailed(true);
  };
  // On a Mac, Ctrl+click asks for the context menu instead of clicking.
  const openTab = (event: MouseEvent) => {
    if (!page || !event.ctrlKey) return;
    event.preventDefault();
    window.open(page, '_blank', 'noopener');
  };

  return (
    <li className="group relative flex flex-wrap items-center justify-between gap-2 py-3">
      <div className="flex min-w-0 flex-1 basis-36 items-start gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-lavender text-violet">
          <Icon size={17} aria-hidden="true" />
        </span>
        <div className="min-w-0">
          {/* The whole row can be clicked; the title is what the keyboard reaches. */}
          {page ? (
            <Link
              to={page}
              aria-haspopup="dialog"
              className={titleStyle}
              onClick={preview}
              onContextMenu={openTab}
            >
              {title}
            </Link>
          ) : (
            <button
              type="button"
              aria-haspopup="dialog"
              className={titleStyle}
              onClick={() => setDetailed(true)}
            >
              {title}
            </button>
          )}
          <p
            className={`text-sm break-words text-muted ${editable ? 'whitespace-pre-line' : 'line-clamp-2'}`}
          >
            {detail}
          </p>
          <DiscussionBadge entry={entry} />
          {passage && (
            <blockquote className="mt-1 line-clamp-3 border-s-2 border-line ps-2 text-sm break-words text-muted">
              {passage}
            </blockquote>
          )}
          {editable && appointment?.location && (
            <p className="flex items-start gap-1.5 text-sm break-words text-muted">
              <MapPin size={14} aria-hidden="true" className="mt-0.5 shrink-0 text-violet" />
              <span className="min-w-0">{appointment.location}</span>
            </p>
          )}
          {conditions.length > 0 && (
            <p className="text-sm break-words text-violet">
              {t('entry.linkedConditions', {
                count: conditions.length,
                names: formatList(conditions),
              })}
            </p>
          )}
        </div>
      </div>
      <div className="flex items-center gap-2">
        <time dateTime={entryDate(entry)} className="text-sm text-muted">
          {formatEntryDate(entry)}
        </time>
        {editable && appointment?.location && (
          <a
            href={mapUrl(appointment.location)}
            target="_blank"
            rel="noreferrer"
            className={action}
            aria-label={t('calendar.openMap', { title })}
          >
            <Map size={16} aria-hidden="true" />
          </a>
        )}
        {appointment?.calendar_url && (
          <a
            href={appointment.calendar_url}
            target="_blank"
            rel="noreferrer"
            className={action}
            aria-label={t('calendar.openEvent', { title })}
          >
            <ExternalLink size={16} aria-hidden="true" />
          </a>
        )}
        {activityUrl && (
          <a
            href={activityUrl}
            target="_blank"
            rel="noreferrer"
            className={action}
            aria-label={t('entry.openActivity', { title })}
          >
            <ExternalLink size={16} aria-hidden="true" />
          </a>
        )}
        {editable && appointment && (
          <button
            type="button"
            className={action}
            aria-label={t(appointment.hidden ? 'calendar.show' : 'calendar.hide', { title })}
            disabled={hide.isPending}
            onClick={() => hide.mutate({ id: entry.id, hidden: !appointment.hidden })}
          >
            <VisibilityIcon size={16} aria-hidden="true" />
          </button>
        )}
        {editable &&
          entry.kind !== 'daily_summary' &&
          entry.kind !== 'reading' &&
          entry.kind !== 'analysis' && (
            <button
              type="button"
              className={action}
              aria-label={t('timeline.editEntry', { title })}
              onClick={() =>
                (imported && appointment) || entry.kind === 'document'
                  ? setCorrecting(true)
                  : openEntry({ entry })
              }
            >
              <Pencil size={16} />
            </button>
          )}
        {editable && !imported && (
          <button
            type="button"
            className={action}
            aria-label={t('timeline.deleteEntry', { title })}
            onClick={() => setConfirming(true)}
          >
            <Trash2 size={16} />
          </button>
        )}
      </div>
      <FormError error={hide.error} />
      {detailed && <EntryDetails entry={entry} onClose={() => setDetailed(false)} />}
      {correcting && appointment && (
        <ImportedAppointmentDialog
          entry={appointment}
          onClose={() => setCorrecting(false)}
          onSaved={() => notify(t('entry.updated'))}
        />
      )}
      {correcting && entry.kind === 'document' && (
        <EditDocumentDialog
          document={entry}
          onClose={() => setCorrecting(false)}
          onSaved={() => notify(t('entry.updated'))}
        />
      )}
      {confirming && (
        <Dialog title={t('timeline.confirmDelete')} onClose={() => setConfirming(false)}>
          <p className="mb-4 text-muted">{t('timeline.confirmDeleteText', { title })}</p>
          <FormError error={remove.error} />
          <div className="mt-4 flex flex-wrap justify-end gap-2">
            <button type="button" className={subtle} onClick={() => setConfirming(false)}>
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className={primary}
              disabled={remove.isPending}
              onClick={() => remove.mutate(entry, { onSuccess: () => notify(t('entry.deleted')) })}
            >
              {t('common.delete')}
            </button>
          </div>
        </Dialog>
      )}
    </li>
  );
}
