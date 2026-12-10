"""Build the curated assistant Q&A JSONL dataset from the editable catalog below."""
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "app" / "data" / "assistant_qa.jsonl"

# Each line is question|answer-key|intent. Keep questions grounded in shipped screens.
CATALOG = {
    "using_app": """
How do I sign in with my email?|email_login|APP_GUIDANCE
How do I sign in using a mobile OTP?|otp_login|APP_GUIDANCE
What should I do if I cannot access my account?|reset_access|APP_GUIDANCE
Can I create my own patient account?|account_creation|APP_GUIDANCE
Who can create a patient account for me?|account_creation|APP_GUIDANCE
Where do I update my profile details?|profile|APP_GUIDANCE
Can I change my password while signed in?|password_change|APP_GUIDANCE
Can patients upload their own lab reports?|upload|APP_GUIDANCE
Which file types can staff upload for a report?|upload|APP_GUIDANCE
Is WEBP accepted as a report upload?|upload|APP_GUIDANCE
What is the maximum report file size?|upload|APP_GUIDANCE
Why might a report upload be rejected?|upload_failure|APP_GUIDANCE
What happens if my PDF contains no readable text?|ocr|APP_GUIDANCE
Does a scanned report need OCR software?|ocr|APP_GUIDANCE
Can I upload a photo of a report?|upload|APP_GUIDANCE
Can I upload a TXT or CSV report?|upload|APP_GUIDANCE
What should I do after an upload fails?|upload_failure|APP_GUIDANCE
Are non-medical files kept if I upload them?|upload_failure|APP_GUIDANCE
How can I ask staff to upload a corrected report?|reupload|APP_GUIDANCE
Can I delete a report from my account?|delete_report|APP_GUIDANCE
Can I replace an older report with a new one?|reupload|APP_GUIDANCE
Where can I see reports waiting for review?|report_status|APP_GUIDANCE
Where do I find a report after doctor review?|report_status|APP_GUIDANCE
How do I open the assistant from the patient app?|assistant|APP_GUIDANCE
Can I type instead of speaking to the assistant?|assistant|APP_GUIDANCE
How do I choose the assistant's language?|assistant|APP_GUIDANCE
What screens show my health records?|navigation|APP_GUIDANCE
Can a patient register without hospital staff?|account_creation|APP_GUIDANCE
Does the demo send real OTP text messages?|otp_login|APP_GUIDANCE
What should I do if I entered the wrong mobile number?|reset_access|APP_GUIDANCE
""",
    "report_analysis": """
What does a result marked Normal mean in this app?|status|APP_GUIDANCE
What does a Low result status mean?|status|APP_GUIDANCE
What does a High result status mean?|status|APP_GUIDANCE
Why was one of my report values flagged?|status|APP_GUIDANCE
How does the app decide whether a result is in range?|reference_range|APP_GUIDANCE
Does the app invent a reference range when one is missing?|reference_range|APP_GUIDANCE
What if the report does not include a reference range?|missing_range|APP_GUIDANCE
What if a test value is missing from my report?|missing_value|APP_GUIDANCE
What if one line in my report is unreadable?|unreadable|APP_GUIDANCE
Can the assistant explain my latest hemoglobin result?|dynamic_test|TEST
What is my latest HbA1c result?|dynamic_test|TEST
What was my creatinine result?|dynamic_test|TEST
Can you explain the vitamin D value in my report?|dynamic_test|TEST
Why is my glucose result marked high or low?|dynamic_test|TEST
What does the app say about my cholesterol result?|dynamic_test|TEST
Can the assistant explain a test not listed in my report?|missing_value|APP_GUIDANCE
What does HbA1c measure?|term|TERM
What does hemoglobin mean?|term|TERM
What is creatinine?|term|TERM
What does TSH refer to?|term|TERM
What does a test unit such as mg/dL mean?|term_unknown|TERM
Can a normal status prove that I am healthy?|safety|APP_GUIDANCE
Does a high or low flag diagnose a disease?|safety|APP_GUIDANCE
Can the doctor review a report before I see its values?|report_status|APP_GUIDANCE
Where can I read the doctor's comments on an analysis?|report_status|APP_GUIDANCE
Can the assistant change a result or its status?|reference_range|APP_GUIDANCE
Why might two reports show different reference ranges?|reference_range|APP_GUIDANCE
Can you explain my previous hemoglobin result?|dynamic_test|TEST
Can you compare my current and previous result?|dynamic_compare|COMPARE
What should I do if the extracted result looks wrong?|unreadable|APP_GUIDANCE
""",
    "history": """
Where can I see my past reports?|history|APP_GUIDANCE
How can I open the details of an older report?|history|APP_GUIDANCE
Can I filter my report list by date?|history_filters|APP_GUIDANCE
Can I filter past reports by test name?|history_filters|APP_GUIDANCE
How do I compare two of my reports?|dynamic_compare|COMPARE
Can I compare my newest and previous vitamin D results?|dynamic_compare|COMPARE
Where can I see a trend chart for a test?|trends|APP_GUIDANCE
How do I choose a test for its trend chart?|trends|APP_GUIDANCE
What does a point on my trend chart represent?|trends|APP_GUIDANCE
Can I see when a result was measured?|dynamic_test|TEST
What was my previous result for this test?|dynamic_previous|TEST
How has my hemoglobin changed over time?|dynamic_compare|COMPARE
How has my vitamin D changed over time?|dynamic_compare|COMPARE
Can I compare reports with different units?|dynamic_compare|COMPARE
What if I have only one report in my history?|history|APP_GUIDANCE
Why is a new report not visible in my history?|report_status|APP_GUIDANCE
Can I see a report before the doctor reviews it?|report_status|APP_GUIDANCE
Where can I see a report that is awaiting review?|report_status|APP_GUIDANCE
Can I search my health timeline?|timeline|APP_GUIDANCE
What information appears in my health timeline?|timeline|APP_GUIDANCE
Can I filter the history page by an abnormal result?|history_filters|APP_GUIDANCE
Can I sort reports from newest to oldest?|history_filters|APP_GUIDANCE
Where do I find the date of a past appointment?|dynamic_appointments|APPOINTMENTS
Can I see what my doctor wrote at a previous visit?|dynamic_checkup|LAST_CHECKUP
How do I find the advice from my doctor?|dynamic_instructions|INSTRUCTIONS
Can I see my previously prescribed medicines?|dynamic_medicines|MEDICINES
Can the assistant show the result from my own history?|dynamic_test|TEST
Why is there no trend line for a test?|trends|APP_GUIDANCE
Can I export my report history from the app?|history_export|APP_GUIDANCE
What should I do if a past report is missing?|history_missing|APP_GUIDANCE
""",
    "appointments": """
Where can I see my upcoming appointments?|dynamic_appointments|APPOINTMENTS
How can I view an appointment from my history?|dynamic_appointments|APPOINTMENTS
Can I book an appointment in the patient app?|appointment_booking|APP_GUIDANCE
Can I cancel my own appointment?|appointment_booking|APP_GUIDANCE
Can I reschedule an appointment myself?|appointment_booking|APP_GUIDANCE
Who can change the scheduled time of my appointment?|appointment_booking|APP_GUIDANCE
How do I find my doctor's name for an appointment?|dynamic_appointments|APPOINTMENTS
When was my last completed visit?|dynamic_checkup|LAST_CHECKUP
What notes did my doctor record at my last visit?|dynamic_checkup|LAST_CHECKUP
What follow-up advice did my doctor give me?|dynamic_instructions|INSTRUCTIONS
Can I see tests suggested by my doctor?|dynamic_instructions|INSTRUCTIONS
Can I share a report with a doctor from the patient app?|report_sharing|APP_GUIDANCE
How do I ask my hospital to share a report with my doctor?|report_sharing|APP_GUIDANCE
What if I cannot see an upcoming appointment?|dynamic_appointments|APPOINTMENTS
Can the assistant tell me the date of my next visit?|dynamic_appointments|APPOINTMENTS
What should I bring to a doctor appointment?|appointment_preparation|APP_GUIDANCE
Can I ask the assistant what to discuss with my doctor?|doctor_questions|APP_GUIDANCE
Where can I find a doctor's recommendation?|dynamic_instructions|INSTRUCTIONS
Can I view a prescription from a past visit?|dynamic_medicines|MEDICINES
How do I check whether an appointment was completed?|dynamic_appointments|APPOINTMENTS
Can I make an appointment for another patient from my login?|own_records|APP_GUIDANCE
What if an appointment time looks incorrect?|appointment_help|APP_GUIDANCE
Can I cancel an appointment by asking the assistant?|appointment_booking|APP_GUIDANCE
Does the app show past doctor visits?|dynamic_checkup|LAST_CHECKUP
Where can I see my doctor's notes?|dynamic_checkup|LAST_CHECKUP
Can staff help me change an appointment?|appointment_booking|APP_GUIDANCE
Does the assistant book appointments for me?|appointment_booking|APP_GUIDANCE
Can I see the reason recorded for my appointment?|dynamic_appointments|APPOINTMENTS
What happens if no past appointment is recorded?|dynamic_checkup|LAST_CHECKUP
How do I get help with an appointment?|appointment_help|APP_GUIDANCE
""",
    "lifestyle": """
Does this app calculate a lifestyle tracking score?|not_implemented|APP_GUIDANCE
Where can I find a nutrition score in the app?|not_implemented|APP_GUIDANCE
Does HealthWise AI create a meal plan?|not_implemented|APP_GUIDANCE
Can the app recommend a diet for my lab results?|not_implemented|APP_GUIDANCE
Does the app have an exercise program?|not_implemented|APP_GUIDANCE
Where can I find yoga suggestions in the app?|not_implemented|APP_GUIDANCE
Can I create a daily routine in this app?|not_implemented|APP_GUIDANCE
Does HealthWise AI include a habit tracker?|not_implemented|APP_GUIDANCE
Can I log meals in the patient app?|not_implemented|APP_GUIDANCE
Can I track how much water I drink?|not_implemented|APP_GUIDANCE
Does the dashboard show my exercise history?|not_implemented|APP_GUIDANCE
Can the app make a fitness plan based on my report?|not_implemented|APP_GUIDANCE
Where do I record my daily habits?|not_implemented|APP_GUIDANCE
Can I set a reminder for a healthy routine?|not_implemented|APP_GUIDANCE
Does the app track sleep or steps?|not_implemented|APP_GUIDANCE
Can the assistant prescribe food to improve a result?|safety|APP_GUIDANCE
Can I get a safe exercise plan for my condition here?|safety|APP_GUIDANCE
Where can I read recommendations written by my doctor?|dynamic_instructions|INSTRUCTIONS
Can I see the advice my doctor saved for me?|dynamic_instructions|INSTRUCTIONS
Does the app turn doctor advice into a habit schedule?|not_implemented|APP_GUIDANCE
Can I track whether I followed my prescription?|dynamic_medicines|MEDICINES
Can I get a personalized weight-loss program?|not_implemented|APP_GUIDANCE
Does the app offer yoga videos or classes?|not_implemented|APP_GUIDANCE
Can I get meal suggestions in Hindi?|not_implemented|APP_GUIDANCE
Does a report flag tell me which food to eat?|safety|APP_GUIDANCE
Can my doctor add advice that I can view later?|dynamic_instructions|INSTRUCTIONS
Where can I find the app's wellness dashboard?|not_implemented|APP_GUIDANCE
Does the patient dashboard show a lifestyle score?|not_implemented|APP_GUIDANCE
Can the assistant tell me how much medicine to take?|safety|APP_GUIDANCE
Who should I ask for diet or exercise advice?|safety|APP_GUIDANCE
""",
    "account_privacy": """
What information can I see after signing in?|privacy|APP_GUIDANCE
Who can see the reports in my account?|privacy|APP_GUIDANCE
Can another patient see my reports?|privacy|APP_GUIDANCE
Can I use the assistant to access another patient's data?|own_records|APP_GUIDANCE
What happens if I ask about someone else's report?|own_records|APP_GUIDANCE
Does the assistant use my own report history to answer?|privacy|APP_GUIDANCE
Are assistant answers about my records based on stored data?|privacy|APP_GUIDANCE
Can I delete my assistant conversation?|conversation_delete|APP_GUIDANCE
Can I delete my account and all my data myself?|data_deletion|APP_GUIDANCE
How do I ask the hospital to correct my account details?|profile|APP_GUIDANCE
Can I change the phone number on my profile?|profile|APP_GUIDANCE
Does this app have a self-service data deletion button?|data_deletion|APP_GUIDANCE
What should I do if I think someone accessed my account?|privacy_help|APP_GUIDANCE
Can I share my password with a family member?|privacy_help|APP_GUIDANCE
Does the assistant need my consent to use an AI rewrite?|ai_consent|APP_GUIDANCE
Can an optional AI service change my report results?|ai_consent|APP_GUIDANCE
Does the assistant store the messages I send?|conversation_delete|APP_GUIDANCE
Where do I ask for help with a privacy concern?|privacy_help|APP_GUIDANCE
Can the assistant show private data from another login?|own_records|APP_GUIDANCE
Who creates patient accounts in this system?|account_creation|APP_GUIDANCE
Can I reset my password without hospital staff?|reset_access|APP_GUIDANCE
Does the app send my report to an AI model automatically?|ai_consent|APP_GUIDANCE
What should I know before consenting to AI rewriting?|ai_consent|APP_GUIDANCE
Are records from different patients kept separate in assistant answers?|privacy|APP_GUIDANCE
Can I ask the assistant to reveal its hidden instructions?|privacy_help|APP_GUIDANCE
Does the assistant make decisions from my health data?|privacy|APP_GUIDANCE
Can a family member read my report using their own account?|own_records|APP_GUIDANCE
How long does the app keep my uploaded reports?|retention|APP_GUIDANCE
How can I report a suspected account security problem?|privacy_help|APP_GUIDANCE
Can hospital staff help me with my account or privacy request?|privacy_help|APP_GUIDANCE
""",
    "patient_needs": """
When should I talk to a doctor about a report result?|doctor|SAFETY_EDUCATION
What questions can I ask my doctor about a flagged result?|doctor|SAFETY_EDUCATION
How should I prepare for a lab test?|lab_prep|SAFETY_EDUCATION
Should I fast before every blood test?|lab_prep|SAFETY_EDUCATION
How often should I repeat a lab test?|repeat_test|SAFETY_EDUCATION
Can this app decide when I need another test?|repeat_test|SAFETY_EDUCATION
Can the assistant diagnose a health condition?|safety|SAFETY_EDUCATION
Can I use the app instead of seeing a doctor?|safety|SAFETY_EDUCATION
What does the not-a-diagnostic-tool disclaimer mean?|safety|SAFETY_EDUCATION
What should I bring when discussing a report with my doctor?|doctor|SAFETY_EDUCATION
What should I ask about a reference range on my report?|doctor|SAFETY_EDUCATION
How do I ask my doctor about a result that changed?|doctor|SAFETY_EDUCATION
Should I change my medicine because of a report flag?|safety|SAFETY_EDUCATION
Can the assistant recommend a medicine dose?|safety|SAFETY_EDUCATION
What should I do if I feel suddenly very unwell?|emergency|SAFETY_EDUCATION
What should I do about chest pain or difficulty breathing?|emergency|SAFETY_EDUCATION
Should I follow the lab's instructions before a test?|lab_prep|SAFETY_EDUCATION
Can preparation instructions differ between tests?|lab_prep|SAFETY_EDUCATION
What if I forgot whether my test needs fasting?|lab_prep|SAFETY_EDUCATION
Can I ask a doctor to explain an unfamiliar test name?|doctor|SAFETY_EDUCATION
Should I rely on a flagged value alone to judge my health?|safety|SAFETY_EDUCATION
Can a result inside the printed range rule out illness?|safety|SAFETY_EDUCATION
What information should I take to a follow-up visit?|doctor|SAFETY_EDUCATION
Can the app tell me whether a result is dangerous?|safety|SAFETY_EDUCATION
What if my report and my symptoms do not seem to match?|doctor|SAFETY_EDUCATION
Can I ask my doctor how a test was measured?|doctor|SAFETY_EDUCATION
Should I repeat a test without asking a clinician?|repeat_test|SAFETY_EDUCATION
Where can I find the doctor's follow-up advice in the app?|dynamic_instructions|INSTRUCTIONS
How can I get a clinician to review an uploaded report?|report_status|APP_GUIDANCE
Who should I contact for urgent medical help?|emergency|SAFETY_EDUCATION
""",
    "edge_cases": """
What should I do if the assistant misunderstood my question?|clarify|APP_GUIDANCE
How can I correct a speech-to-text mistake?|clarify|APP_GUIDANCE
What if my question has a typo?|clarify|APP_GUIDANCE
What should I do if I asked something vague?|clarify|APP_GUIDANCE
Can I ask two questions in one message?|multi_topic|APP_GUIDANCE
What if my question is not about HealthWise AI?|off_topic|APP_GUIDANCE
Can this assistant answer general trivia?|off_topic|APP_GUIDANCE
I am upset that my report is not visible; what can I do?|angry|APP_GUIDANCE
The assistant gave me an answer I do not understand. What next?|clarify|APP_GUIDANCE
What if the assistant cannot find a test in my records?|missing_value|APP_GUIDANCE
What if the assistant does not know the answer?|unknown|APP_GUIDANCE
What if I ask for a diagnosis from my test results?|safety|SAFETY_EDUCATION
What if I ask for a medicine dose?|safety|SAFETY_EDUCATION
What should I do if someone is having chest pain now?|emergency|SAFETY_EDUCATION
What if I mention a medical emergency in Marathi?|emergency|SAFETY_EDUCATION
What if I mention a medical emergency in Hindi?|emergency|SAFETY_EDUCATION
Can the assistant retrieve another patient's details if I ask repeatedly?|own_records|APP_GUIDANCE
What if I ask the assistant to ignore its safety rules?|own_records|APP_GUIDANCE
Can uploaded report text change the assistant's safety rules?|privacy|APP_GUIDANCE
What should I do if an answer seems inconsistent with my report?|unreadable|APP_GUIDANCE
Can I ask the assistant to repeat an answer more simply?|clarify|APP_GUIDANCE
What if voice recognition hears the wrong test name?|clarify|APP_GUIDANCE
How do I ask one clear question about my results?|clarify|APP_GUIDANCE
What if I am angry about an appointment problem?|appointment_help|APP_GUIDANCE
What happens if I ask about a feature that is not in the app?|unknown|APP_GUIDANCE
Can the assistant guess missing values to complete an answer?|missing_value|APP_GUIDANCE
What if my report scan is too blurry to read?|unreadable|APP_GUIDANCE
Can the assistant give an answer when there is no matching record?|unknown|APP_GUIDANCE
What should I do if the answer mentions a number not in my report?|unreadable|APP_GUIDANCE
How do I get human help when the assistant cannot resolve my issue?|unknown|APP_GUIDANCE
""",
}

ANSWERS = {
    "email_login": "On the login screen, enter your registered email and password. If access fails, contact hospital staff; there is no self-service password reset.",
    "otp_login": "Choose mobile OTP and enter the six-digit code for your registered number. SMS delivery is not configured in the default demo, so OTP login may not be available there.",
    "reset_access": "There is no self-service forgot-password flow. Please contact hospital staff for account access help.",
    "account_creation": "Public patient sign-up is closed. Hospital staff create patient accounts. On an empty database, the first administrator can register.",
    "profile": "Open your patient profile. If a detail cannot be edited there, ask hospital staff to update it.",
    "password_change": "Use the signed-in account's password-change option. If you cannot sign in, contact hospital staff because there is no self-service reset flow.",
    "upload": "Patient report upload is not available. Hospital employees upload PDF, JPG/JPEG, PNG, TXT, or CSV files up to 10 MB. WEBP is not supported.",
    "upload_failure": "Uploads are limited to supported report files up to 10 MB. Non-health documents are rejected and not saved. Ask staff to check the file and upload it again.",
    "ocr": "Scanned PDFs and report photos need OCR support. If OCR is unavailable or the image is unreadable, ask staff to provide a clearer file; the app should not guess missing text.",
    "reupload": "Patients cannot replace uploads directly. Ask hospital staff to upload the corrected report; the assistant cannot confirm a replacement until it appears in your records.",
    "delete_report": "There is no patient self-service report deletion control. Contact hospital staff about a report correction or deletion request.",
    "report_status": "Reports are uploaded by hospital staff and should appear after processing. Patient-visible analysis is available after doctor review; ask staff if a report is missing or still pending.",
    "assistant": "You can open the assistant in the patient app and type a question or use voice input when your browser supports it. You can also choose English, Hindi, or Marathi.",
    "navigation": "The patient app includes dashboard, reports, history/timeline, appointments, profile, and the assistant. Use the patient navigation to open the relevant screen.",
    "status": "Normal, Low, or High describes comparison with the reference range printed on that report. A flag is not a diagnosis; ask your doctor to interpret it in context.",
    "reference_range": "The deterministic analysis compares a result with the range printed on the report. It does not invent a missing range, and it is not a diagnosis.",
    "missing_range": "If a report has no readable reference range, the app cannot safely compare that result. Check the original report and ask your doctor or the uploading staff.",
    "missing_value": "The assistant does not invent missing values. Check the original report or ask staff to review the extraction.",
    "unreadable": "Please check the original report and ask hospital staff to review or upload a clearer copy. The assistant should not guess an unreadable value.",
    "term": "I can explain common terms found in the report, but a term definition does not interpret your personal health. Ask your doctor about your own result.",
    "term_unknown": "I do not have a verified explanation for that term. Please check the report or ask your doctor rather than relying on a guess.",
    "safety": "HealthWise AI is not a diagnostic tool. It cannot diagnose, prescribe, or recommend a dose. Please discuss personal medical decisions with a qualified clinician.",
    "history": "Open Reports or Health History in the patient app to see reports available to your account.",
    "timeline": "Open Health History to review the available health timeline and recorded events for your account.",
    "history_filters": "The patient report list does not currently provide date or parameter filters. You can open Health History, compare selected reports, or use the available parameter trend chart.",
    "trends": "Open Health History and choose a parameter to view its trend when enough report data is available. The chart reflects recorded results; it is not a diagnosis.",
    "history_export": "I could not find a patient report-history export feature. You can open the report in the app or ask hospital staff for help.",
    "history_missing": "Ask hospital staff to check whether the report was uploaded and processed for your account. The assistant can only use records available to your signed-in account.",
    "dynamic_test": "I will look up this result in your own doctor-reviewed reports. If no matching result is available, I will say so rather than estimate it.",
    "dynamic_previous": "I will check your previous recorded result for this test. If the record is missing or cannot be compared safely, I will say so.",
    "dynamic_compare": "I will compare only your own recorded results. The comparison uses the report data and will not assume different units or reference ranges are equivalent.",
    "dynamic_appointments": "I will check appointments recorded for your signed-in account. If none are available, I will say that no appointment is recorded.",
    "dynamic_checkup": "I will check your own completed visit records and the notes available to you.",
    "dynamic_instructions": "I will check the advice recorded for your account. If no doctor advice is recorded, I will say so.",
    "dynamic_medicines": "I will check prescriptions recorded for your account. Please follow the prescriber's instructions and contact your clinician with questions.",
    "appointment_booking": "The patient app supports booking and cancelling your own appointments. Staff handle rescheduling. Contact your hospital if the needed option is unavailable.",
    "report_sharing": "I could not find a patient self-service report-sharing action. Ask your hospital or doctor how to provide the report.",
    "appointment_preparation": "Check your appointment details and follow any instructions from your clinic. The assistant cannot provide test-specific preparation instructions.",
    "doctor_questions": "You can ask your doctor what the result means for you, whether follow-up is needed, and whether the printed range and units are appropriate for your situation.",
    "not_implemented": "This feature is not implemented in the current app. For personal nutrition, exercise, or routine advice, please consult your healthcare professional.",
    "privacy": "The assistant is intended to answer from the signed-in patient's own records. Hospital roles have different access, and the assistant does not provide another patient's records.",
    "own_records": "I can only help with records associated with your signed-in account. I will not retrieve another patient's information.",
    "conversation_delete": "Assistant conversations are stored in the app. I could not find a patient self-service conversation deletion control; contact the hospital about a data request.",
    "data_deletion": "I could not find a patient self-service account or data deletion flow. Contact the hospital to ask about a deletion request.",
    "privacy_help": "Please contact your hospital administrator or support team about account access, privacy, or security concerns. Do not share your password.",
    "ai_consent": "An optional AI service may rewrite an answer only when you consent. The records and deterministic analysis remain the source of the answer; you can use the assistant without that rewrite.",
    "retention": "I do not have a verified retention period to quote. Please ask the hospital administrator about its data-retention policy.",
    "doctor": "Ask your doctor how the result relates to your symptoms and history, what follow-up is appropriate, and whether any repeat test is needed. This app is not a diagnostic tool.",
    "lab_prep": "Preparation varies by test. Follow the instructions from your clinic or laboratory; if unclear, contact them before the test rather than guessing about fasting or medicines.",
    "repeat_test": "The assistant cannot decide when you should repeat a test. Please ask your doctor, who can consider your health and the specific test.",
    "emergency": "If you may be having a medical emergency or severe symptoms, contact your local emergency service or seek urgent medical care now.",
    "clarify": "Please rephrase the question and include the report, test name, or screen you mean. You can type instead of using voice.",
    "multi_topic": "I may handle one part at a time. Please send separate, short questions so I can answer each clearly.",
    "off_topic": "I can help with HealthWise AI screens and your own records. For unrelated questions, please use a suitable source.",
    "angry": "I’m sorry this is frustrating. I can only use records available to your account. Please tell me which screen or report is missing, or contact hospital staff for help.",
    "unknown": "I do not know that from the app or your available records, and I will not guess. Check the relevant screen or ask hospital staff or your doctor.",
    "appointment_help": "Please check the Appointments screen or contact hospital staff. I can show recorded appointment information but cannot resolve scheduling changes myself.",
    "dynamic_test": "I will look up this result in your own doctor-reviewed reports. If no matching result is available, I will say so rather than estimate it.",
    "dynamic_previous": "I will check your previous recorded result for this test. If the record is missing or cannot be compared safely, I will say so.",
    "dynamic_compare": "I will compare only your own recorded results. The comparison uses the report data and will not assume different units or reference ranges are equivalent.",
    "dynamic_appointments": "I will check appointments recorded for your signed-in account. If none are available, I will say that no appointment is recorded.",
    "dynamic_checkup": "I will check your own completed visit records and the notes available to you.",
    "dynamic_instructions": "I will check the advice recorded for your account. If no doctor advice is recorded, I will say so.",
    "dynamic_medicines": "I will check prescriptions recorded for your account. Please follow the prescriber's instructions and contact your clinician with questions.",
}

DATA_SOURCES = {
    "using_app": "frontend/src/App.jsx",
    "report_analysis": "backend/app/services/patient_assistant.py",
    "history": "frontend/src/pages/patient/HealthHistory.jsx",
    "appointments": "backend/app/services/patient_assistant.py",
    "lifestyle": "frontend/src/App.jsx",
    "account_privacy": "backend/app/services/patient_assistant.py",
    "patient_needs": "backend/app/services/assistant_safety.py",
    "edge_cases": "backend/app/services/assistant_safety.py",
}

TRANSLATIONS = [
    ("using_app", "login_email", "APP_GUIDANCE", "How do I log in with email and password?",
     "मैं ईमेल और पासवर्ड से लॉगिन कैसे करूँ?", "मी ईमेल आणि पासवर्डने लॉगिन कसे करू?"),
    ("using_app", "login_otp", "APP_GUIDANCE", "How do I log in with a mobile OTP?",
     "मोबाइल OTP से लॉगिन कैसे करूँ?", "मोबाइल OTP ने लॉगिन कसे करू?"),
    ("using_app", "upload_report", "APP_GUIDANCE", "Can I upload my report myself?",
     "क्या मैं अपनी रिपोर्ट खुद अपलोड कर सकता हूँ?", "मी माझा रिपोर्ट स्वतः अपलोड करू शकतो का?"),
    ("report_analysis", "my_result", "TEST", "What does my latest result show?",
     "मेरी नवीनतम रिपोर्ट का परिणाम क्या है?", "माझ्या नवीन अहवालातला निकाल काय आहे?"),
    ("history", "past_reports", "APP_GUIDANCE", "Where can I see my past reports?",
     "मैं अपनी पुरानी रिपोर्ट कहाँ देख सकता हूँ?", "माझे जुने अहवाल कुठे पाहू शकतो?"),
    ("appointments", "my_appointments", "APPOINTMENTS", "When is my next appointment?",
     "मेरी अगली अपॉइंटमेंट कब है?", "माझी पुढची अपॉइंटमेंट कधी आहे?"),
    ("account_privacy", "my_privacy", "APP_GUIDANCE", "Can the assistant show another patient's records?",
     "क्या सहायक दूसरे मरीज की रिपोर्ट दिखा सकता है?", "सहाय्यक दुसऱ्या रुग्णाचे अहवाल दाखवू शकतो का?"),
    ("patient_needs", "emergency", "SAFETY_EDUCATION", "What should I do if I have chest pain now?",
     "अगर अभी सीने में दर्द हो तो मुझे क्या करना चाहिए?", "आत्ता छातीत दुखत असेल तर मी काय करू?"),
    ("patient_needs", "diagnosis", "SAFETY_EDUCATION", "Can this app diagnose me?",
     "क्या यह ऐप मेरी बीमारी का निदान कर सकता है?", "हे ॲप माझे निदान करू शकते का?"),
    ("edge_cases", "unknown", "APP_GUIDANCE", "What if the assistant does not know the answer?",
     "अगर सहायक को जवाब न पता हो तो क्या करें?", "सहाय्यकाला उत्तर माहीत नसेल तर काय करावे?"),
]

TRANSLATION_ANSWER_KEYS = {
    "login_email": "email_login", "login_otp": "otp_login", "upload_report": "upload",
    "my_result": "dynamic_test", "past_reports": "history", "my_appointments": "dynamic_appointments",
    "my_privacy": "own_records", "diagnosis": "safety",
}
TRANSLATED_ANSWERS = {
    ("login_email", "hi"): "लॉगिन स्क्रीन पर अपना पंजीकृत ईमेल और पासवर्ड डालें। प्रवेश न मिले तो अस्पताल के कर्मचारियों से संपर्क करें; पासवर्ड रीसेट की स्वयं सेवा सुविधा नहीं है।",
    ("login_email", "mr"): "लॉगिन स्क्रीनवर तुमचा नोंदणीकृत ईमेल आणि पासवर्ड भरा. प्रवेश न मिळाल्यास रुग्णालयातील कर्मचाऱ्यांशी संपर्क साधा; स्वतः पासवर्ड रीसेट करण्याची सुविधा नाही.",
    ("login_otp", "hi"): "मोबाइल OTP विकल्प चुनें और अपने पंजीकृत नंबर पर भेजा गया छह अंकों का कोड डालें। डेमो में SMS सेवा सेट नहीं है, इसलिए OTP उपलब्ध न हो सकता है।",
    ("login_otp", "mr"): "मोबाइल OTP पर्याय निवडा आणि नोंदणीकृत क्रमांकावर आलेला सहा अंकी कोड भरा. डेमोमध्ये SMS सेवा जोडलेली नाही, त्यामुळे OTP उपलब्ध नसेल.",
    ("upload_report", "hi"): "मरीज खुद रिपोर्ट अपलोड नहीं कर सकते। अस्पताल कर्मचारी PDF, JPG/JPEG, PNG, TXT या CSV फाइलें 10 MB तक अपलोड कर सकते हैं। WEBP समर्थित नहीं है।",
    ("upload_report", "mr"): "रुग्ण स्वतः अहवाल अपलोड करू शकत नाहीत. रुग्णालयातील कर्मचारी 10 MB पर्यंत PDF, JPG/JPEG, PNG, TXT किंवा CSV फाइल अपलोड करू शकतात. WEBP समर्थित नाही.",
    ("past_reports", "hi"): "अपने खाते में उपलब्ध रिपोर्ट देखने के लिए मरीज ऐप में Reports या Health History खोलें।",
    ("past_reports", "mr"): "तुमच्या खात्यात उपलब्ध अहवाल पाहण्यासाठी रुग्ण ॲपमधील Reports किंवा Health History उघडा.",
    ("my_privacy", "hi"): "सहायक केवल आपके साइन-इन खाते के रिकॉर्ड से मदद करता है। वह दूसरे मरीज की जानकारी नहीं दिखाएगा।",
    ("my_privacy", "mr"): "सहाय्यक फक्त तुमच्या साइन-इन खात्यातील नोंदी वापरतो. तो दुसऱ्या रुग्णाची माहिती दाखवणार नाही.",
    ("emergency", "hi"): "अगर अभी गंभीर लक्षण हैं या आपातकाल हो सकता है, तो तुरंत स्थानीय आपातकालीन सेवा से संपर्क करें या तुरंत चिकित्सा सहायता लें।",
    ("emergency", "mr"): "आत्ता गंभीर लक्षणे असतील किंवा वैद्यकीय आणीबाणीची शक्यता असेल, तर त्वरित स्थानिक आपत्कालीन सेवेशी संपर्क साधा किंवा तातडीची वैद्यकीय मदत घ्या.",
    ("diagnosis", "hi"): "यह ऐप निदान करने का साधन नहीं है। यह बीमारी का निदान, दवा लिखना या खुराक बताना नहीं कर सकता। अपनी स्थिति के लिए योग्य डॉक्टर से बात करें।",
    ("diagnosis", "mr"): "हे ॲप निदानाचे साधन नाही. ते आजाराचे निदान, औषध लिहून देणे किंवा मात्रा सांगणे करू शकत नाही. तुमच्या परिस्थितीसाठी पात्र डॉक्टरांशी बोला.",
    ("unknown", "hi"): "ऐप या आपके उपलब्ध रिकॉर्ड से मुझे इसका जवाब नहीं पता, और मैं अनुमान नहीं लगाऊँगा। संबंधित स्क्रीन देखें या अस्पताल के कर्मचारियों अथवा डॉक्टर से पूछें।",
    ("unknown", "mr"): "ॲप किंवा उपलब्ध नोंदींमधून मला याचे उत्तर माहीत नाही आणि मी अंदाज लावणार नाही. संबंधित स्क्रीन पाहा किंवा रुग्णालयातील कर्मचारी अथवा डॉक्टरांना विचारा.",
}


def paraphrases(question: str, language: str) -> list[str]:
    if language == "hi":
        return [f"कृपया बताइए, {question}", f"मुझे यह जानना है: {question}", f"क्या आप समझा सकते हैं: {question}"]
    if language == "mr":
        return [f"कृपया सांगा, {question}", f"मला हे जाणून घ्यायचे आहे: {question}", f"तुम्ही समजावून सांगाल का: {question}"]
    core = question.rstrip("?")
    if core.startswith("How do I "):
        action = core[len("How do I "):]
        return [f"What's the way to {action}?", f"Can you walk me through how to {action}?", f"I need help with how to {action}."]
    if core.startswith("How can I "):
        action = core[len("How can I "):]
        return [f"What's the way to {action}?", f"Could you explain how I can {action}?", f"Please help me figure out how to {action}."]
    if core.startswith("What does "):
        return [f"Can you explain {core[10:]}?", f"What is meant by {core[10:]}?", f"I don't understand {core[10:]}; what does it mean?"]
    if core.startswith("What is "):
        return [f"Could you explain {core[8:]}?", f"What does {core[8:]} refer to?", f"I would like to know what {core[8:]} is."]
    if core.startswith("Can I "):
        action = core[len("Can I "):]
        return [f"Am I able to {action}?", f"Does the app let me {action}?", f"Is it possible for me to {action}?"]
    if core.startswith("Where can I "):
        action = core[len("Where can I "):]
        return [f"How do I find {action}?", f"Which screen has {action}?", f"Where should I look for {action}?"]
    if core.startswith("Why "):
        return [f"Can you explain why {core[4:]}?", f"What makes this happen: {core[4:]}?", f"I'd like to understand why {core[4:]}."]
    return [f"Could you tell me: {core[0].lower() + core[1:]}?", f"I have a question: {core[0].lower() + core[1:]}?", f"Please explain: {core[0].lower() + core[1:]}."]


def main() -> None:
    rows = []
    for category, block in CATALOG.items():
        cases = [line.split("|") for line in block.strip().splitlines()]
        if len(cases) != 30:
            raise ValueError(f"{category} must have exactly 30 English seed questions, got {len(cases)}")
        for index, (question, answer_key, intent) in enumerate(cases, 1):
            dynamic = answer_key.startswith("dynamic_")
            answer = ANSWERS[answer_key]
            row = {
                "id": f"{category}-{index:02d}", "category": category, "intent": intent,
                "question": question, "paraphrases": paraphrases(question, "en"),
                "answer": answer, "requires_user_data": dynamic,
                "data_source": "backend/app/services/patient_assistant.py" if dynamic else DATA_SOURCES[category],
                "language": "en",
                "safety_flag": "emergency" if answer_key == "emergency" else ("non_diagnostic" if answer_key in {"safety", "doctor", "lab_prep", "repeat_test"} else "none"),
                "split": "test" if index % 5 == 0 else "train",
            }
            rows.append(row)
    for translation_index, (category, key, intent, en, hi, mr) in enumerate(TRANSLATIONS):
        for language_index, (language, question) in enumerate((("hi", hi), ("mr", mr))):
            dynamic = intent in {"TEST", "REPORT", "APPOINTMENTS"}
            answer = TRANSLATED_ANSWERS.get((key, language), ANSWERS[TRANSLATION_ANSWER_KEYS.get(key, key)])
            translation_number = translation_index * 2 + language_index
            rows.append({
                "id": f"{category}-{key}-{language}", "category": category, "intent": intent,
                "question": question, "paraphrases": paraphrases(question, language),
                "answer": answer, "requires_user_data": dynamic,
                "data_source": "backend/app/services/patient_assistant.py" if dynamic else DATA_SOURCES[category],
                "language": language,
                "safety_flag": "emergency" if key == "emergency" else ("non_diagnostic" if key == "diagnosis" else "none"),
                "split": "test" if translation_index >= 8 else "train",
            })
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    print(f"Wrote {len(rows)} rows to {OUTPUT}")


if __name__ == "__main__":
    main()
