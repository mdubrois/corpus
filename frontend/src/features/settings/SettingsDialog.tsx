import { useMutation } from '@tanstack/react-query';
import {
  Download,
  HardDrive,
  LogOut,
  Palette,
  ShieldCheck,
  Sparkles,
  Trash2,
  User,
  Watch,
} from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation } from 'react-router';

import { ApiError } from '../../shared/api/client';
import { api, googleSignInUrl } from '../../shared/api/endpoints';
import type { BodyModel, Currency, Session, UnitSystem } from '../../shared/api/types';
import { languageNames, type Language } from '../../shared/i18n';
import { themes, useTheme, type Theme } from '../../shared/theme/useTheme';
import Dialog from '../../shared/ui/Dialog';
import { FormError } from '../../shared/ui/States';
import { control, danger, primary, sectionTitle, subtle } from '../../shared/ui/styles';
import {
  useAuthConfig,
  useDeleteAccount,
  useSaveBirthDate,
  useSaveBodyModel,
  useSaveCurrency,
  useSaveLanguage,
  useSaveUnitSystem,
  useSignOut,
} from '../auth/useSession';
import AiSection from '../ai/AiSection';
import CalendarCard from '../calendar/CalendarCard';
import ConsentCard from '../consent/ConsentCard';
import Avatar from '../preferences/Avatar';
import GarminCard from '../trackers/GarminCard';
import OuraCard from '../trackers/OuraCard';
import WithingsCard from '../trackers/WithingsCard';
import StorageSection from './StorageSection';

const sections = {
  user: User,
  appearance: Palette,
  ai: Sparkles,
  connectors: Watch,
  storage: HardDrive,
  export: Download,
  consents: ShieldCheck,
  delete: Trash2,
} as const;
type SectionName = keyof typeof sections;

/** Everything the user can set, one section at a time, chosen in the left panel. */
export default function SettingsDialog({
  session,
  section: requested,
  onSelect,
  onClose,
}: {
  session: Session;
  /** Read from the URL: anything unknown shows the first section. */
  section: string;
  onSelect: (section: SectionName) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const signOut = useSignOut();
  const [leaving, setLeaving] = useState(false);
  const section = Object.hasOwn(sections, requested) ? (requested as SectionName) : 'user';

  return (
    <Dialog title={t('preferences.title')} onClose={onClose} wide>
      <div className="grid items-start gap-5 md:grid-cols-[220px_minmax(0,1fr)]">
        <nav aria-label={t('preferences.title')} className="flex flex-wrap gap-1 md:flex-col">
          {(Object.keys(sections) as SectionName[]).map((name) => {
            const Icon = sections[name];
            return (
              <button
                key={name}
                type="button"
                aria-current={name === section ? 'page' : undefined}
                onClick={() => onSelect(name)}
                className={`glass-button flex min-h-11 items-center gap-3 rounded-full px-3 text-start text-sm ${name === section ? 'glass-layer font-bold' : 'border border-transparent font-semibold hover:bg-canvas'} ${name === 'delete' ? 'text-danger' : name === section ? 'text-violet' : 'text-muted hover:text-ink'}`}
              >
                <Icon size={18} className="shrink-0" aria-hidden="true" />
                {t(`preferences.sections.${name}`)}
              </button>
            );
          })}
          <button
            type="button"
            className="glass-button flex min-h-11 items-center gap-3 rounded-full border border-transparent px-3 text-start text-sm font-semibold text-muted hover:bg-canvas hover:text-ink"
            aria-haspopup="dialog"
            onClick={() => setLeaving(true)}
          >
            <LogOut size={18} className="shrink-0" aria-hidden="true" />
            {t('shell.signOut')}
          </button>
        </nav>
        <section className="max-w-2xl min-w-0 space-y-4 border-line md:border-l md:pl-6">
          <h3 className={sectionTitle}>{t(`preferences.sections.${section}`)}</h3>
          {section === 'user' && <UserSection session={session} />}
          {section === 'appearance' && <AppearanceSection session={session} />}
          {section === 'ai' && <AiSection session={session} />}
          {section === 'connectors' && (
            <>
              <GarminCard consented={session.consents.health_storage} />
              <OuraCard consented={session.consents.health_storage} />
              <WithingsCard consented={session.consents.health_storage} />
              <CalendarCard session={session} />
            </>
          )}
          {section === 'storage' && <StorageSection />}
          {section === 'export' && <ExportSection />}
          {section === 'consents' && (
            <>
              <ConsentCard purpose="health_storage" granted={session.consents.health_storage} />
              <ConsentCard purpose="ai_analysis" granted={session.consents.ai_analysis} />
            </>
          )}
          {section === 'delete' && <DeleteSection />}
          <p className="pt-2 text-xs text-muted">{t('settings.version')}</p>
        </section>
      </div>
      {leaving && (
        <Dialog title={t('shell.signOutConfirm')} onClose={() => setLeaving(false)}>
          <FormError error={signOut.error} />
          <div className="mt-4 flex flex-wrap justify-end gap-2">
            <button type="button" className={subtle} onClick={() => setLeaving(false)}>
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className={primary}
              disabled={signOut.isPending}
              onClick={() => signOut.mutate()}
            >
              {t('shell.signOut')}
            </button>
          </div>
        </Dialog>
      )}
    </Dialog>
  );
}

function UserSection({ session }: { session: Session }) {
  const { t } = useTranslation();
  const save = useSaveLanguage();
  const saveUnits = useSaveUnitSystem();
  const saveCurrency = useSaveCurrency();
  return (
    <>
      <div className="flex items-center gap-3">
        <Avatar session={session} className="size-14 text-xl" />
        <div className="min-w-0">
          <p className="truncate font-bold">{session.name}</p>
          {session.email && <p className="truncate text-sm text-muted">{session.email}</p>}
        </div>
      </div>
      <label className="block text-sm font-bold">
        {t('preferences.language')}
        <select
          className={`mt-1 ${control}`}
          value={save.isPending ? save.variables : session.language}
          disabled={save.isPending}
          onChange={(event) => save.mutate(event.target.value as Language)}
        >
          {Object.entries(languageNames).map(([code, name]) => (
            <option key={code} value={code} lang={code}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <FormError error={save.error} />
      <label className="block text-sm font-bold">
        {t('preferences.unitSystem')}
        <select
          className={`mt-1 ${control}`}
          value={saveUnits.isPending ? saveUnits.variables : session.unit_system}
          disabled={saveUnits.isPending}
          onChange={(event) => saveUnits.mutate(event.target.value as UnitSystem)}
        >
          <option value="metric">{t('preferences.metric')}</option>
          <option value="imperial">{t('preferences.imperial')}</option>
        </select>
      </label>
      <FormError error={saveUnits.error} />
      <label className="block text-sm font-bold">
        {t('preferences.currency')}
        <select
          className={`mt-1 ${control}`}
          value={saveCurrency.isPending ? saveCurrency.variables : session.currency}
          disabled={saveCurrency.isPending}
          onChange={(event) => saveCurrency.mutate(event.target.value as Currency)}
        >
          <option value="EUR">{t('preferences.euro')}</option>
          <option value="USD">{t('preferences.dollar')}</option>
        </select>
      </label>
      <FormError error={saveCurrency.error} />
      <BirthDate saved={session.birth_date} />
    </>
  );
}

function AppearanceSection({ session }: { session: Session }) {
  const { t } = useTranslation();
  const { theme, setTheme } = useTheme();
  const save = useSaveBodyModel();
  return (
    <>
      <label className="block text-sm font-bold">
        {t('preferences.theme')}
        <select
          className={`mt-1 ${control}`}
          value={theme}
          onChange={(event) => setTheme(event.target.value as Theme)}
        >
          {themes.map((name) => (
            <option key={name} value={name}>
              {t(`preferences.${name}`)}
            </option>
          ))}
        </select>
      </label>
      <p className="text-xs text-muted">{t('preferences.lirkHint')}</p>
      <label className="block text-sm font-bold">
        {t('preferences.bodyModel')}
        <select
          className={`mt-1 ${control}`}
          value={save.isPending ? save.variables : session.body_model}
          disabled={save.isPending}
          onChange={(event) => save.mutate(event.target.value as BodyModel)}
        >
          <option value="female">{t('body.female')}</option>
          <option value="male">{t('body.male')}</option>
        </select>
      </label>
      <p className="text-xs text-muted">{t('preferences.bodyModelHint')}</p>
      <FormError error={save.error} />
    </>
  );
}

function ExportSection() {
  const { t } = useTranslation();
  const download = useMutation({
    mutationFn: api.requestExport,
    onSuccess: ({ url }) => window.location.assign(url), // an attachment: the page stays
  });
  return (
    <>
      <p className="text-sm text-muted">{t('settings.exportText')}</p>
      <button
        type="button"
        className={subtle}
        disabled={download.isPending}
        onClick={() => download.mutate()}
      >
        {t('settings.exportAction')}
      </button>
      <p role="status" className="text-sm font-bold text-violet">
        {download.isSuccess && t('settings.exportStarted')}
      </p>
      <SensitiveError error={download.error} />
    </>
  );
}

function DeleteSection() {
  const { t } = useTranslation();
  const [erasing, setErasing] = useState(false);
  const erase = useDeleteAccount();
  return (
    <>
      <p className="text-sm text-muted">{t('settings.eraseText')}</p>
      <button type="button" className={danger} onClick={() => setErasing(true)}>
        {t('common.delete')}
      </button>
      {erasing && (
        <Dialog title={t('settings.eraseConfirm')} onClose={() => setErasing(false)}>
          <p className="mb-4 text-muted">{t('settings.eraseText')}</p>
          <SensitiveError error={erase.error} />
          <div className="mt-4 flex flex-wrap justify-end gap-2">
            <button type="button" className={subtle} onClick={() => setErasing(false)}>
              {t('common.cancel')}
            </button>
            <button
              type="button"
              className={danger}
              disabled={erase.isPending}
              onClick={() => erase.mutate()}
            >
              {t('settings.eraseAction')}
            </button>
          </div>
        </Dialog>
      )}
    </>
  );
}

/** Saved on demand: a date field changes at every keystroke of the year. */
function BirthDate({ saved }: { saved: string | null }) {
  const { t } = useTranslation();
  const save = useSaveBirthDate();
  const [draft, setDraft] = useState(saved ?? '');
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(draft || null);
  };
  return (
    <form onSubmit={submit}>
      <label className="block text-sm font-bold">
        {t('preferences.birthDate')}
        <input
          type="date"
          className={`mt-1 ${control}`}
          min="1900-01-01"
          max={new Date().toISOString().slice(0, 10)}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
        />
      </label>
      {draft !== (saved ?? '') && (
        <button type="submit" className={`mt-2 ${primary}`} disabled={save.isPending}>
          {t('common.save')}
        </button>
      )}
      <FormError error={save.error} />
    </form>
  );
}

/** Export and erasure need a recent sign-in: offer it when the API asks for it. */
function SensitiveError({ error }: { error: unknown }) {
  const { t } = useTranslation();
  const config = useAuthConfig();
  const signOut = useSignOut();
  const { pathname, search } = useLocation();
  const again = error instanceof ApiError && error.code === 'recent_sign_in_required';
  return (
    <FormError error={error}>
      {again &&
        (config.data?.google_enabled ? (
          <a className={subtle} href={googleSignInUrl(pathname + search)}>
            {t('settings.signInAgain')}
          </a>
        ) : (
          <button type="button" className={subtle} onClick={() => signOut.mutate()}>
            {t('settings.signInAgain')}
          </button>
        ))}
    </FormError>
  );
}
