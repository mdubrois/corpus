# Health Agent

- The agent is meant to analyze structured data (metrics, lab values, tracker data) and unstructured data (reports, imaging). The analysis of the last 90 days does not receive appointments, medical tests or [documents](documents.md). [Investigations](investigations.md) do, [images](investigations.md#looking-at-images) included.
- It can cross-reference tracker trends (e.g. resting heart rate, HRV, sleep) with medical documents and manual entries.
- The agent is an assistive tool, **not** a medical device and **not** a substitute for a professional diagnosis. Every analysis must display a clear disclaimer.
- For the body view, the agent maps a selected point or area to a standard anatomical name (using a consistent anatomical vocabulary), and may suggest possible related structures. Pain history per zone is tracked over time and shown on the body view (e.g. heatmap).
- Findings must be explained in plain language, cite the data they rely on, and state uncertainty.
- The agent must flag urgent-looking findings and recommend consulting a professional, never prescribe or change treatment.
- Data sent to an AI model must be minimized and pseudonymized (pseudonymous ID only, no name or email) and follow the security guidelines.

[Investigations](investigations.md) are its second form: a discussion with branches about one symptom, condition or appointment, in which the agent reads the data by itself. They are what the page **Health agent** shows. The analysis of the last 90 days has no button any more: its route stays, and past analyses are in the timeline.

## OpenRouter

Every AI request of the app goes through [OpenRouter](https://openrouter.ai), with the key of the user. Each request asks for providers that do not collect the data (`data_collection: deny`), and for zero data retention (`zdr`) when the model has such a provider.

| Use | Model (variable) | Zero retention |
| --- | --- | --- |
| Health agent | `anthropic/claude-opus-5.6` (`AI_MODEL`) | No: no such provider for this model |
| Reading documents, and labels of [food supplements](food-supplements.md) | `anthropic/claude-sonnet-5.6` (`AI_DOCUMENT_MODEL`) | Yes |
| Calendar titles | `anthropic/claude-haiku-5.5` (`AI_CALENDAR_MODEL`) | Yes |
| Related words of a search | `anthropic/claude-haiku-5.5` (`AI_SEARCH_MODEL`) | Yes |
| Answer to a search of documents | `anthropic/claude-haiku-5.5` (`AI_ANSWER_MODEL`) | Yes |
| Search of documents | `mongodb/voyage-4-lite` (`EMBEDDING_MODEL`) | No: no such provider for this model |

OpenRouter chooses which company serves the model, such as Anthropic, Amazon or Google for Claude. Claude's automatic fallback to another model after a refusal is not used.

### The key of each user

Users save their own OpenRouter API key in **Settings → AI**, and pay OpenRouter directly. The server has no key of its own. A key is checked with OpenRouter, then stored encrypted with the account; only its last 3 characters are shown. A management key is refused.

- **During a request:** routes that ask an AI depend on `allow_ai`, which checks the consent and the limit, then gives the key to the adapters for this request only (`current_access` in `dependencies.py`). A new route that asks an AI must use it: without it, the adapters answer `ai_key_missing`.
- **Without a key:** no AI. In local development, the calendar and the analysis of the last 90 days give made-up answers.

### Cost and limit

| Figure | Where it comes from |
| --- | --- |
| Price of the month | OpenRouter (`GET /api/v1/key`): `usage_monthly`, plus `byok_usage_monthly`. It counts everything that used the key, in Corpus or not |
| Tokens of the month | Counted here, from the answers (`identity.ai_usage`). OpenRouter tells them only to a management key, which can create and delete keys: too much power to store. Requests that fail or are cut may be missing |
| Euros | The daily rate of the European Central Bank (`adapters/outbound/exchange.py`). OpenRouter counts in dollars |

Months are in UTC, like those of OpenRouter.

The **monthly limit** is kept in the currency it was typed in. The price is read before a task, and what each answer costs is taken off before the next request: a long investigation stops on the way. A request already sent is not stopped, and tasks started at the same time do not know of each other, so the limit can be passed by a little. After a change of key, the price starts again from what the new key has spent. If OpenRouter does not tell the price, nothing is sent; if there is no exchange rate, a euro counts as a dollar. For a strict cap, set a limit on the key at OpenRouter too.
