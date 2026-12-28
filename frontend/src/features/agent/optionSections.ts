import type { TFunction } from 'i18next';

import type { Turn } from '../../shared/api/types';

type Option = Turn['options'][number];

/** The same emojis as in the answers of the agent: see ``instructions`` in
 * backend/app/graph/investigation.json. */
const emojis = { supporting: '✅', against: '❌', questions: '🩺' } as const;
export const UNCERTAIN = '❓';

/** What is said about an option, by category. Empty categories are left out. */
export const sectionsOf = (option: Option, t: TFunction) =>
  [
    { emoji: emojis.supporting, name: t('agent.supporting'), items: option.supporting },
    { emoji: emojis.against, name: t('agent.against'), items: option.against },
    { emoji: emojis.questions, name: t('agent.questions'), items: option.questions },
  ].filter(({ items }) => items.length > 0);

/** An option as Markdown, details included, to be copied. */
export const optionText = (option: Option, t: TFunction): string =>
  [
    `## ${option.name}`,
    option.explanation,
    ...sectionsOf(option, t).map(
      ({ emoji, name, items }) =>
        `**${emoji} ${name}**\n${items.map((item) => `- ${item}`).join('\n')}`,
    ),
    option.uncertainty && `${UNCERTAIN} ${t('agent.uncertainty', { text: option.uncertainty })}`,
    t('agent.disclaimer'),
  ]
    .filter(Boolean)
    .join('\n\n');
