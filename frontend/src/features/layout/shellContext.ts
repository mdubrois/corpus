import { createContext, useContext } from 'react';

import type { BodyPin, Entry, Zone } from '../../shared/api/types';

export interface EntryOptions {
  zone?: Zone;
  pin?: BodyPin;
  entry?: Entry;
}

export interface ShellActions {
  /** Open the entry form, optionally on a body zone (and the exact spot pinned on the
   * 3D body) or on an entry to edit. */
  openEntry: (options?: EntryOptions) => void;
  /** Show a short confirmation above the page. */
  notify: (message: string) => void;
  /** Import the new Garmin days. A failure is explained in a pop-up. */
  syncGarmin: () => void;
  /** Import the new Oura days. Same for a failure. */
  syncOura: () => void;
  /** Import the new Withings measurements. Same for a failure. */
  syncWithings: () => void;
  /** Import the appointments of Google Calendar. Same for a failure. */
  syncCalendar: () => void;
}

export const ShellContext = createContext<ShellActions>({
  openEntry: () => {},
  notify: () => {},
  syncGarmin: () => {},
  syncOura: () => {},
  syncWithings: () => {},
  syncCalendar: () => {},
});

export const useShell = () => useContext(ShellContext);
