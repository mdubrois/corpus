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

Every AI request of the app goes through [OpenRouter](https://openrouter.ai) with `OPENROUTER_API_KEY`. Each request asks for providers that do not collect the data (`data_collection: deny`), and for zero data retention (`zdr`) when the model has such a provider.

| Use | Model (variable) | Zero retention |
| --- | --- | --- |
| Health agent | `anthropic/claude-opus-5.6` (`AI_MODEL`) | No: no such provider for this model |
| Reading documents | `anthropic/claude-sonnet-5.6` (`AI_DOCUMENT_MODEL`) | Yes |
| Calendar titles | `anthropic/claude-haiku-5.5` (`AI_CALENDAR_MODEL`) | Yes |
| Related words of a search | `anthropic/claude-haiku-5.5` (`AI_SEARCH_MODEL`) | Yes |
| Answer to a search of documents | `anthropic/claude-haiku-5.5` (`AI_ANSWER_MODEL`) | Yes |
| Search of documents | `mongodb/voyage-4-lite` (`EMBEDDING_MODEL`) | No: no such provider for this model |

OpenRouter chooses which company serves the model, such as Anthropic, Amazon or Google for Claude. Claude's automatic fallback to another model after a refusal is not used.
