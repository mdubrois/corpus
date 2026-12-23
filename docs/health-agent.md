# Health Agent

- The agent is meant to analyze structured data (metrics, lab values, tracker data) and unstructured data (reports, imaging). For now it does not receive appointments, medical tests or [documents](documents.md).
- It can cross-reference tracker trends (e.g. resting heart rate, HRV, sleep) with medical documents and manual entries.
- The agent is an assistive tool, **not** a medical device and **not** a substitute for a professional diagnosis. Every analysis must display a clear disclaimer.
- For the body view, the agent maps a selected point or area to a standard anatomical name (using a consistent anatomical vocabulary), and may suggest possible related structures. Pain history per zone is tracked over time and shown on the body view (e.g. heatmap).
- Findings must be explained in plain language, cite the data they rely on, and state uncertainty.
- The agent must flag urgent-looking findings and recommend consulting a professional, never prescribe or change treatment.
- Data sent to an AI model must be minimized and pseudonymized (pseudonymous ID only, no name or email) and follow the security guidelines.
