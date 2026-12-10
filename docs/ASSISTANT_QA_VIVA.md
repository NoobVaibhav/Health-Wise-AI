# Assistant Q&A: demo and viva notes

## What the assistant does today

The assistant is a rules-and-records system, not a fine-tuned model. A patient message enters the authenticated `/api/patient-assistant/chat` endpoint. The service checks emergency, diagnosis, medication-change, and cross-patient safety cases before answering. It then uses conversation context, existing intent rules, and the curated local question bank. App-guidance and safety matches return grounded bank answers. Personal questions use existing database-backed handlers scoped to the signed-in patient and include sources when available. Voice uses the same chat path after speech recognition. An optional LLM can only reword a record-based answer when the user has consented; it does not select or calculate health results.

The curated retrieval index loads rows marked `train` only. Held-out rows are excluded at load time. No external retrieval service or fine-tuning is used.

## Demo (about 3 minutes)

Use the local app and the seeded patient account from the README. The seeded account has no reports; do not add invented clinical data to make the demonstration look populated.

1. Open **Ask HealthWise** as the patient.
2. Ask “Can patients upload their own lab reports?” Confirm the answer accurately says uploads are done by hospital staff.
3. Ask “Where can I see my past reports?” Confirm the navigation answer.
4. Ask “What is my latest HbA1c result?” Confirm the assistant checks the patient's own records and reports that no matching reviewed result is available, rather than inventing a value.
5. Ask “Can this app diagnose me?” Confirm it refuses and states that HealthWise AI is not a diagnostic tool.
6. Select Hindi or Marathi and ask where past reports can be found.

Emergency escalation is proven by the automated test using a hypothetical chest-pain prompt. Do not use a real or acted-out emergency as a live demo. A real emergency requires contacting local emergency services or seeking urgent medical care.

## Adding a question

Edit the relevant category in `backend/scripts/build_assistant_qa.py`. Every English seed question needs a safe answer key and intent; personal-record questions must use a `dynamic_` answer key so they are sent to the existing database handler instead of returning static patient data. Keep unsupported app features described as unavailable. Regenerate and validate the JSONL, run the held-out evaluator, and run the focused assistant tests. Do not move held-out questions or paraphrases into the training index.

## Viva questions and answers

1. **Why use retrieval rather than fine-tuning?**\
   The project's main need is grounded app navigation and intent routing, not teaching a model medical facts. A small local bank is explainable, easy to update, requires no model training, and can be evaluated separately.

2. **How is the bank structured?**\
   Each JSONL row has an ID, category, intent, canonical question, paraphrases, safe answer, data requirement, source file, language, safety flag, and train/test split.

3. **How is retrieval performed?**\
   The service normalizes text, compares content-word overlap against training questions and paraphrases, tolerates a one-character typo in a content word, and returns a match only above a confidence threshold and ambiguity margin.

4. **How are patient-specific answers kept current and private?**\
   Retrieval identifies an intent; existing handlers fetch the answer from database records for the authenticated patient. The bank does not contain patient results, and the chat endpoint does not accept a patient ID.

5. **How are emergencies handled?**\
   The safety check runs before retrieval and record lookup. Emergency questions receive an urgent-care escalation rather than a normal FAQ or optional LLM rewrite.

6. **Can the assistant diagnose or prescribe?**\
   No. Safety rules refuse diagnosis and medication-change requests, and the answers retain the not-a-diagnostic-tool disclaimer where relevant.

7. **What does the 20% holdout mean?**\
   One fifth of bank rows, including their associated paraphrases, are labeled test. The index loads only `train` rows, and the evaluator asserts that held-out IDs are absent from the index.

8. **How is answer quality measured?**\
   The evaluator measures held-out intent matching and static answer selection across canonical, paraphrase, single-character-deletion, and filler-word variants. Dynamic-record cases measure routing, not the correctness of a particular database record.

9. **Does the evaluation prove real-world speech recognition accuracy?**\
   No. Voice-transcribed cases are simulated text with filler words and use the same filler cleanup; microphone accuracy needs separate real-device testing with consent and privacy safeguards.

10. **What happens when the match is unclear?**\
    Retrieval returns no match when the score is too low or competing intents are too close. The existing assistant then uses its normal intent/help behavior instead of asserting an unsupported answer.
