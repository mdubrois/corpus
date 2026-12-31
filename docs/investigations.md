# Investigations

An investigation helps the user prepare an appointment. It starts from a symptom, a known condition or an appointment, and does with the user's own data what people already do alone on the internet: look for what could explain it, dig into the likely leads, and list what to ask the doctor.

It never gives a diagnosis. A **possible cause** is a lead to discuss. A symptom becomes a condition only when a doctor finds the diagnosis and the user records it.

## Status

| Part                                                                   | State                                                 |
| ---------------------------------------------------------------------- | ----------------------------------------------------- |
| From a symptom, a condition or an appointment: options, branches, merges, questions, reasoning | Done, tested with a made-up model                     |
| Page **Health agent**: list, new discussion, graph                     | Done                                                  |
| Storage in Postgres, export and erasure                                | Done                                                  |
| Summing up a branch as a note                                          | Done, tested with a made-up model                     |
| A real model                                                           | To check, see [Before opening it](#before-opening-it) |

## The idea

1. The user picks a symptom, a condition or an appointment, and asks a question about it.
2. The agent thinks: it reads the journal (entries, metrics, documents, appointments) and the web.
3. It answers, and proposes options to look into: possible causes of a symptom, leads about a condition, or topics for an appointment.
4. The user chooses options 1 and 2.
5. The agent opens one branch per option, and looks into both at the same time.
6. The user asks questions in any branch, or from any earlier answer, which opens another branch.
7. The user sets a branch aside when it is no longer interesting, and picks which other branches are told.

```mermaid
gitGraph
    commit id: "Symptom A"
    commit id: "Question, reasoning, answer, options"
    branch option-1
    commit id: "Look into option 1"
    commit id: "Question 1a"
    checkout main
    branch option-2
    commit id: "Look into option 2"
    commit id: "Question 2a"
    checkout option-1
    commit id: "Question 1b"
    merge option-2 id: "Option 2 set aside"
```

## The page

`/agent` lists the discussions. `/agent/<id>` shows one like the history of a git repository, from top to bottom: a dot for the entry, then for each turn its question (or option), its reasoning, its answer and its options. A turn with several follow-ups splits into one column and one colour per branch. The line of a branch set aside joins those it is merged into (`useMergeLines.ts`).

- **Reasoning** shows what was read, with links to the entries, documents and web pages. The thoughts open on request.
- **While the agent works,** thoughts, readings and text appear as they come. It goes on if the user opens another page of the app. Closing the tab stops it: "Get the answer" resumes.
- **Copy** icons give the answer, or one option with its details, as Markdown with the disclaimer.
- **Emojis** show the category of each part of an answer. Their list is in the `instructions` of the graph, and `optionSections.ts` uses the same ones. A change to the instructions applies to new questions, in earlier discussions too.
- **An appointment** is listed with the conditions it is linked to. Trips and hidden appointments are left out.
- The code is in `frontend/src/features/agent/`.

| Word          | Meaning                                                                    | In git      |
| ------------- | -------------------------------------------------------------------------- | ----------- |
| Investigation | The whole discussion about one symptom, condition or appointment           | Repository  |
| Turn          | One question and its answer                                                | Commit      |
| First turn    | The one that gives options. Its id is `turn_1`                             | Root commit |
| Option        | What can be looked into: a possible cause, or a lead about a condition     |             |
| Step          | A thought, a reading of the journal, or web pages, on the way to an answer |             |
| Branch        | Turns that follow the same parent separately                               | Branch      |
| Merge         | A turn that tells a branch that another one is no longer relevant          | Merge commit |

A branch is not an object: asking after a turn that already has a follow-up creates one. A turn never changes once answered. The model sees the turns from the first answer down to the question, never those of other branches.

Merging branch B into A and C sets B aside. It adds one turn at the end of A and one at the end of C, with the first turn of B as `merged_id`. The model is told the subject of B and that it is no longer relevant, not what was said in B, and answers what this changes: one billed answer per branch told. B stays readable, but nothing can follow it. This cannot be undone, but the user can ask again from an earlier answer. The branches that were not picked are not told, nor are those opened later from an earlier answer. Only a whole branch can be set aside, once all its turns are answered.

## Keeping a branch as a note

**Summarize this branch as a note**, at the end of a branch, asks for a summary of it, from the first answer down. The user gets a draft to correct: nothing is saved until they save it.

- **One note per branch.** A branch is the turns between two forks. The note shows in the discussion after the turn it sums up, with the day it was created. When the branch goes on, **Update the note** replaces its text, and keeps the links that the user added. The API refuses a second note (`note_exists`).
- **A nested graph.** `backend/app/graph/note.json` is added to the cook graph as one node, `note_turn_<n>`, that takes the `messages` of the turn. Only this node cooks. Its answer stays in the cache of the cook graph: asking again for the same turn gives the same draft, without paying.
- The note is an ordinary `note`, of up to 8000 characters, with `turn_id` and the id of the discussion. It links to the entry the discussion started from, and to the entries and documents that the answers of this branch relied on. The server picks these links, not the model.
- In the timeline, it is marked **From a discussion**, with a link to it.
- A later discussion reads the notes first. The agent sees `from_discussion` and the day the note was written, and is told to build on it instead of doing the work again. This rule is in the `instructions` of the graph, so it applies to discussions started from now on.
- Deleting the discussion keeps the note, still marked, without the link.

## How it works

[Dotty](https://github.com/mdubrois/dotty) builds and cooks graphs of AI nodes. Each investigation is one Dotty _cook graph_, which is both the program and the history.

```mermaid
flowchart LR
    Tools["journal_tools<br/>starts the MCP server"] --> T1
    Rules["instructions"] --> T1
    Question["question<br/>entry id, question, language"] --> T1["turn_1<br/>agent-loop"]
    T1 -- messages --> T2["turn_2<br/>option 1"]
    T1 -- messages --> T3["turn_3<br/>option 2"]
    T2 -- messages --> T4["turn_4<br/>question"]
```

- `backend/app/graph/investigation.json` is the design: everything up to `turn_1`. It can be edited in the web page of Dotty. Its first answer is JSON that follows the `response_schema` of the node.
- Adding a turn and answering it are two requests. The turn is saved first, so a question is never lost. Then `POST /investigations/{id}/answers` answers every turn that has no answer, and streams the progress, one JSON object per line.
- `adapters/outbound/agent/investigation.py` adds one `agent-loop` per turn that the cook graph does not have yet. Its `messages` input comes from the turn it follows: this edge is the parent link.
- `adapters/outbound/agent/inference.py` asks the model, instead of the provider of Dotty, which neither asks for the thinking nor keeps the pages cited. It sends its progress through the text stream of the node. The thinking is a summary written by the provider, and the searches themselves are not given: only the pages.
- A discussion keeps the graph it started with. When the tools or the instructions of the design changed since, today's are added next to the old ones, for new turns only (`_up_to_date`).
- Only new turns cook. Earlier answers come from the cache of the cook graph, so they are neither paid again nor changed.
- `messages` holds the whole conversation: questions, reasoning the provider returns, tool calls, tool results and answers.
- If a turn fails, or is not finished after 240 seconds, the others are kept. The next request for answers tries it again.
- One cook at a time per investigation: a second request gets `agent_busy`. After a crash, this can last a minute.
- Ids given as evidence are kept only if a tool really returned them.

| File                                         | Role                                                                       |
| -------------------------------------------- | -------------------------------------------------------------------------- |
| `domain/investigation.py`                    | `Turn`, `Step`, `Option`, and the progress events                          |
| `application/investigations.py`              | The use case: `create`, `explore` (one branch per option), `ask`, `merge`, `answer` |
| `application/ports/investigation.py`         | `Investigator`, the port that Dotty implements                             |
| `adapters/inbound/routers/investigations.py` | The routes                                                                 |
| `application/journal.py`                     | What the agent may read, field by field                                    |
| `adapters/inbound/mcp_server.py`             | The MCP server                                                             |
| `adapters/outbound/agent/images.py`          | Attaches the images of documents to the requests                           |

## Storage

An investigation is kept in two places, under the same id, in the same database:

| Where                                  | What                                                                                            | Used to            |
| -------------------------------------- | ----------------------------------------------------------------------------------------------- | ------------------ |
| `health.records`, kind `investigation` | The discussion as the user sees it: questions, reasoning, answers, options, parent of each turn | Show it, export it |
| Schema `dotty`                         | The cook graph: the whole conversation with the model, tool calls and results included          | Go on with it      |

- The record is saved before the model is asked, without an answer: a start that is cut short can be resumed.
- Deleting the record, or the twin, deletes the cook graph in the same transaction.
- The export has the record, not the cook graph.
- Deleting the symptom, condition or appointment keeps the investigation, without its link.

The tables come from migration `0005_dotty`, a copy of what `dotty.postgres.schema_sql("dotty")` gives. When you upgrade Dotty, a test fails if its schema changed: add a new migration then.

## MCP server

The model reads the data through a FastMCP server over stdio, that Dotty starts for each cook that needs it.

| Tool               | Gives                                       |
| ------------------ | ------------------------------------------- |
| `read_entry`       | One entry                                   |
| `list_entries`     | Entries by kind, name and dates             |
| `read_metrics`     | Daily metrics of the last days, sleep and weight included |
| `search_documents` | Documents that contain one of several terms |
| `read_document`    | The text of a document, in parts            |
| `view_document`    | Which images of a document to look at, up to 8 at once |

To add a tool, write it there and list it in `side_effects` of the graph. Keep tools read-only.

### Looking at images

The agent can look at scans, X-rays, photos and the pages of a PDF, those of an imaging CD included.

1. `view_document` answers with numbers only: those asked for, or 8 spread over the whole sequence. The agent then asks for the ones in between.
2. Right before each request to the model, `adapters/outbound/agent/images.py` reads these images from the file storage, decrypts them, and attaches them to the answer of the tool.

- **Never written.** The cook graph holds the numbers, not the images. They stay in memory for the time of one answer. The MCP server has no access to the file storage.
- **Deleted means gone.** The images of a deleted document cannot be seen any more, even in an earlier discussion.
- **Limits.** Images are reduced to 1568 pixels on their longest side. A request holds the last 24 images at most: for older ones, the agent is told to view them again. Every step of the agent sends them again, which is billed.
- **What it is worth.** Claude is not made to interpret scans such as an MRI or a CT, and the images have 8 bits and a fixed contrast. The instructions say so: the report of the radiologist prevails, and the agent never concludes that an exam is normal.
- **Earlier discussions** can see images from their next question on. Answers already given do not change.

## Security

- **One twin.** The twin id comes from the environment of the server, never from the model. The server gets the data key of that twin, not `MASTER_KEYS`.
- **Few variables.** The graph and the server see a short list of variables, not those of the backend.
- **Minimised.** `application/journal.py` lists the fields that go out. Authors, places, calendar ids, 3D pins, times of day, hidden appointments and earlier analyses do not. Free text goes as it was typed. Images go as they were anonymized in the browser: what was left visible on them is sent.
- **Encrypted.** All content that Dotty writes is encrypted with a key derived from that of the twin. It cannot be read once the twin is erased. Its tables show only random ids, the twin id, internal names and hashes, counters, and until when a cook is locked.
- **Providers** that collect data are refused (`data_collection: deny`). The model has no provider with zero retention.
- **Web search is on.** The model writes the queries, and they go to a search engine, where the rules above do not apply. The instructions ask for general medical terms only, without details about the person: a rule given to a model, not a technical barrier. The consent text says so. The input `web_search` of the graph turns it off. Searches are billed.
- **Links to web pages** are kept only if they are `http` or `https`, and open without saying where they come from.
- **The user's own name, email and birth date** are removed from the questions before they are saved or sent.
- **Questions of the user** enter through graph inputs. Written in a node, a `${ENV_VAR...}` in them would be replaced by its value.

## Before opening it

1. **A real model.** The tests use a made-up one. Check the tools, web search, thinking and the JSON answer together. OpenRouter does not document how the pages cited arrive in a stream: check that they appear. Check also that images attached to the answer of a tool are seen: OpenRouter accepts them in its API schema, but this was only tested with a made-up model.
2. **Vercel.** Check the size of the function with Dotty and its dependencies, and that it can start the MCP server.

## Try it

In the app, on the page **Health agent**: it needs `DATABASE_URL`, and an OpenRouter key saved in the settings. Or from the terminal, with `OPENROUTER_API_KEY`:

With a local Postgres and an OpenRouter key in `backend/.env`. It uses made-up entries, that it deletes at the end. Requests to the model are billed.

```bash
cd backend && uv run --env-file .env python -m scripts.try_investigation
```
