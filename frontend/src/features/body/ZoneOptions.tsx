import { useTranslation } from 'react-i18next';

import type { Zone } from '../../shared/api/types';
import { currentZone, zoneGroups } from './zones';

/** The options of a zone list, grouped by part of the body. A zone saved under an older
 * name is listed first, so that it still shows. */
export default function ZoneOptions({ selected }: { selected?: Zone }) {
  const { t } = useTranslation();
  return (
    <>
      {selected && currentZone(selected) !== selected && (
        <option value={selected}>{t(`zones.${selected}`)}</option>
      )}
      {Object.entries(zoneGroups).map(([group, ids]) => (
        <optgroup key={group} label={t(`zoneGroups.${group as keyof typeof zoneGroups}`)}>
          {ids.map((id) => (
            <option key={id} value={id}>
              {t(`zones.${id}`)}
            </option>
          ))}
        </optgroup>
      ))}
    </>
  );
}
