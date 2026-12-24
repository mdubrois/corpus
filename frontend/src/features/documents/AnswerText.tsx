import type { ReactNode } from 'react';

type Block = { kind: 'heading' | 'text'; text: string } | { kind: 'list'; items: string[] };

/** The little Markdown the AI is asked for: headings, bullets and bold. Everything else
 * stays text: nothing of it is read as HTML. */
function blocks(text: string): Block[] {
  const found: Block[] = [];
  for (const line of text.split('\n').map((l) => l.trim())) {
    const bullet = /^[-*•]\s+(.*)/.exec(line);
    const heading = /^#{1,6}\s+(.*)/.exec(line);
    const last = found.at(-1);
    if (bullet) {
      if (last?.kind === 'list') last.items.push(bullet[1]!);
      else found.push({ kind: 'list', items: [bullet[1]!] });
    } else if (heading) found.push({ kind: 'heading', text: heading[1]! });
    // A marker whose text is still to come is not shown.
    else if (line && !/^([-*•]|#{1,6})$/.test(line)) found.push({ kind: 'text', text: line });
  }
  return found;
}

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
