type Block = { kind: 'heading' | 'text'; text: string } | { kind: 'list'; items: string[] };

/** The little Markdown the AI is asked for: headings, bullets and bold. Everything else
 * stays text: nothing of it is read as HTML. */
export function blocks(text: string): Block[] {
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
