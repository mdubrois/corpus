import type { ReactNode } from 'react';

import { blocks } from './answerBlocks';

/** Bold between pairs of stars; one not closed yet is already bold. */
const inline = (text: string): ReactNode =>
  text.split('**').map((part, n) => (n % 2 ? <strong key={n}>{part}</strong> : part));

export default function AnswerText({ text }: { text: string }) {
  return (
    <div className="space-y-2 break-words">
      {blocks(text).map((block, n) =>
        block.kind === 'list' ? (
          <ul key={n} className="list-disc space-y-1 pl-5 marker:text-violet">
            {block.items.map((item, i) => (
              <li key={i}>{inline(item)}</li>
            ))}
          </ul>
        ) : block.kind === 'heading' ? (
          <h4 key={n} className="pt-1 font-bold">
            {inline(block.text)}
          </h4>
        ) : (
          <p key={n}>{inline(block.text)}</p>
        ),
      )}
    </div>
  );
}
