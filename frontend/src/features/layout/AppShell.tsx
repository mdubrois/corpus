import {
  Activity,
  CalendarDays,
  ChevronRight,
  Clock3,
  FileText,
  LayoutGrid,
  Menu,
  PersonStanding,
  Pill,
  Plus,
  Settings,
  Sparkles,
  X,
} from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { NavLink, Outlet, useLocation, useSearchParams } from 'react-router';

import Logo from '../../shared/ui/Logo';
import { primary, subtle } from '../../shared/ui/styles';
import { useSession } from '../auth/useSession';
import { useCalendarSync } from '../calendar/useCalendar';
import ConsentGate from '../consent/ConsentGate';
import EntryDialog from '../entries/EntryDialog';
import Avatar from '../preferences/Avatar';
import SettingsDialog from '../settings/SettingsDialog';
import SyncFailure from '../trackers/SyncFailure';
import { useGarminSync } from '../trackers/useGarmin';
import { useWithingsSync } from '../trackers/useWithings';
import { ShellContext, type EntryOptions } from './shellContext';

const pages = {
  overview: { path: '/', icon: LayoutGrid },
  body: { path: '/body', icon: PersonStanding },
  metrics: { path: '/metrics', icon: Activity },
  timeline: { path: '/timeline', icon: Clock3 },
  appointments: { path: '/appointments', icon: CalendarDays },
  documents: { path: '/documents', icon: FileText },
  medications: { path: '/medications', icon: Pill },
  agent: { path: '/agent', icon: Sparkles },
} as const;
type Page = keyof typeof pages;

/** Frame of every signed-in page: navigation, title, confirmations and entry form. */
export default function AppShell() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const { data: session } = useSession();
  const main = useRef<HTMLElement>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  // In the URL, so that a section can be linked to: ?settings=export
  const [params, setParams] = useSearchParams();
  const settings = params.get('settings');
  const showSettings = (section: string | null, replace = false) =>
    setParams(
      (current) => {
        if (section) current.set('settings', section);
        else current.delete('settings');
        return current;
      },
      { replace },
    );
  const [notice, setNotice] = useState<{ text: string; path: string } | null>(null);
  const [form, setForm] = useState<EntryOptions | null>(null);

  // A page under another one, such as a document, belongs to it.
  const page = (Object.keys(pages) as Page[]).find(
    (key) => pages[key].path === `/${pathname.split('/')[1]}`,
  );
  const overview = page === 'overview';
  const consented = session?.consents.health_storage ?? false;

  const { mutate: syncGarmin, error: syncError, reset: dismissSync } = useGarminSync(consented);
  const withings = useWithingsSync(consented);
  const { mutate: syncWithings } = withings;
  const calendar = useCalendarSync(
    consented && Boolean(session?.consents.ai_analysis) && session?.agent !== 'disabled',
  );
  const { mutate: syncCalendar } = calendar;

  // Like a page load: back to the top, with the focus on the new content.
  const previousPath = useRef(pathname);
  useEffect(() => {
    if (previousPath.current === pathname) return;
    previousPath.current = pathname;
    main.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [pathname]);

  const actions = useMemo(
    () => ({
      openEntry: (options = {}) => setForm(options),
      notify: (text: string) => setNotice({ text, path: pathname }),
      syncGarmin: () => syncGarmin(),
      syncWithings: () => syncWithings(),
      syncCalendar: () => syncCalendar(),
    }),
    [pathname, syncGarmin, syncWithings, syncCalendar],
  );

  return (
    <ShellContext.Provider value={actions}>
      <div className="mx-auto min-h-screen max-w-[1760px] p-3 sm:p-4 md:grid md:grid-cols-[216px_minmax(0,1fr)] md:gap-4 xl:grid-cols-[234px_minmax(0,1fr)] xl:gap-5">
        <aside className="glass-surface glass-chrome rounded-[26px] md:sticky md:top-4 md:flex md:h-[calc(100dvh-2rem)] md:flex-col md:overflow-hidden">
          <div className="flex items-center justify-between px-5 py-4 md:px-6 md:pt-7 md:pb-8">
            <Logo />
            <button
              type="button"
              className={`${subtle} size-11 px-0 md:hidden`}
              aria-expanded={menuOpen}
              aria-controls="navigation"
              aria-label={t('nav.menu')}
              onClick={() => setMenuOpen(!menuOpen)}
            >
              {menuOpen ? <X size={19} /> : <Menu size={19} />}
            </button>
          </div>
          {/* Only this part scrolls: the settings stay at the bottom on short screens. */}
          <div className="md:min-h-0 md:flex-1 md:overflow-y-auto">
            <nav
              id="navigation"
              aria-label={t('nav.workspace')}
              className={`${menuOpen ? 'glass-enter block' : 'hidden'} px-3 pb-4 md:block md:px-4`}
            >
              {(Object.keys(pages) as Page[]).map((item) => {
                const { path, icon: Icon } = pages[item];
                return (
                  <NavLink
                    key={item}
                    to={path}
                    end={path === '/'}
                    onClick={() => setMenuOpen(false)}
                    className={({ isActive }) =>
                      `glass-button mb-0.5 flex min-h-11 w-full items-center gap-3 rounded-full px-3 text-start text-sm ${isActive ? 'glass-layer font-bold text-violet' : 'border border-transparent font-semibold text-muted hover:bg-canvas hover:text-ink'}`
                    }
                  >
                    <Icon size={18} className="shrink-0" aria-hidden="true" />
                    <span className="min-w-0 flex-1">{t(`nav.${item}`)}</span>
                    {item === page && <ChevronRight size={15} aria-hidden="true" />}
                  </NavLink>
                );
              })}
            </nav>
          </div>
          {session && (
            <div
              className={`${menuOpen ? 'flex' : 'hidden'} items-center gap-2.5 px-4 pb-4 md:flex md:shrink-0 md:border-t md:border-line md:pt-3`}
            >
              <button
                type="button"
                className={`${subtle} size-11 shrink-0 px-0`}
                aria-label={t('preferences.title')}
                aria-haspopup="dialog"
                onClick={() => showSettings('user')}
              >
                <Settings size={19} />
              </button>
              <Avatar session={session} className="size-9 text-sm" />
              <span className="min-w-0 truncate text-sm font-bold">{session.name}</span>
            </div>
          )}
        </aside>

        <div className="min-w-0">
          <main
            ref={main}
            tabIndex={-1}
            className="mx-auto max-w-[1500px] scroll-mt-4 px-1 pt-6 pb-10 outline-none sm:px-3 lg:px-4"
          >
            <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
              <div>
                <h1 className="font-display text-[28px] leading-tight font-extrabold tracking-[-.045em] sm:text-[37px]">
                  {overview
                    ? t('overview.hello', { name: session?.name })
                    : page && t(`nav.${page}`)}
                </h1>
              </div>
              {consented && !overview && (
                <button type="button" className={primary} onClick={() => setForm({})}>
                  <Plus size={18} aria-hidden="true" />
                  {t('entry.add')}
                </button>
              )}
            </div>
            <div role="status">
              {notice?.path === pathname && (
                <p className="mb-4 rounded-xl bg-lavender px-4 py-3 text-sm font-bold text-violet">
                  {notice.text}
                </p>
              )}
            </div>
            <div key={pathname} className="glass-enter">
              {consented ? <Outlet /> : <ConsentGate />}
            </div>
          </main>
        </div>
      </div>
      {session && settings !== null && (
        <SettingsDialog
          session={session}
          section={settings}
          onSelect={(section) => showSettings(section, true)}
          onClose={() => showSettings(null, true)}
        />
      )}
      {form && (
        <EntryDialog
          zone={form.zone}
          pin={form.pin}
          entry={form.entry}
          onClose={() => setForm(null)}
          onSaved={actions.notify}
        />
      )}
      {syncError && (
        <SyncFailure
          source="garmin"
          error={syncError}
          onRetry={() => syncGarmin()}
          onSettings={() => {
            dismissSync();
            showSettings('connectors');
          }}
          onClose={dismissSync}
        />
      )}
      {withings.error && !syncError && (
        <SyncFailure
          source="withings"
          error={withings.error}
          onRetry={() => syncWithings()}
          onSettings={() => {
            withings.reset();
            showSettings('connectors');
          }}
          onClose={withings.reset}
        />
      )}
      {calendar.error && !syncError && !withings.error && (
        <SyncFailure
          source="calendar"
          error={calendar.error}
          onRetry={() => syncCalendar()}
          onSettings={() => {
            calendar.reset();
            showSettings('connectors');
          }}
          onClose={calendar.reset}
        />
      )}
    </ShellContext.Provider>
  );
}
