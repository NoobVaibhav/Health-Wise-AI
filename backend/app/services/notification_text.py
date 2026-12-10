"""What the notifications say, in English, Hindi and Marathi.

Two texts exist for every notification:
- the IN-APP text (title and body) may name the medicine, the doctor or the test; it is shown only after the user has logged in;
- the OUTSIDE text (push, e-mail, SMS, WhatsApp) is generic and never carries a medicine, a diagnosis, a value or a name of another person. It is the only text a lock screen can show.
Nothing here gives medical advice. The Hindi and Marathi wording was written for this build and must be checked by a native speaker before real use.
"""
import re
import string

LANGUAGES = ("en", "hi", "mr")

CATEGORIES = ("medicine", "appointment", "reports", "billing", "health", "work", "security", "system")
ESSENTIAL_CATEGORIES = ("security", "system")           # cannot be switched off


class _Blank(dict):
    def __missing__(self, key):
        return ""


def _fill(template: str, params: dict) -> str:
    clean = {k: ("" if v is None else v) for k, v in params.items()}
    if isinstance(clean.get("doctor"), str) and re.search(r"(Dr\.|डॉ\.)\s*\{doctor\}", template):
        clean["doctor"] = re.sub(r"^\s*dr\.?\s+", "", clean["doctor"], flags=re.IGNORECASE)         # the templates say "Dr. {doctor}"; a stored name may already start with it
    return " ".join(string.Formatter().vformat(template, (), _Blank(clean)).split())


# type -> (category, default priority, {lang: (title, body)})
TYPES: dict[str, tuple[str, str, dict[str, tuple[str, str]]]] = {
    "MEDICINE_DUE": ("medicine", "NORMAL", {
        "en": ("Time for your medicine", "{medicine} {dose}"),
        "hi": ("दवा लेने का समय", "{medicine} {dose}"),
        "mr": ("औषध घेण्याची वेळ", "{medicine} {dose}")}),
    "REFILL_DUE": ("medicine", "NORMAL", {
        "en": ("Your medicine may run out soon", "{medicine}: about {days} day(s) left. Ask your doctor or the pharmacy about a refill."),
        "hi": ("आपकी दवा जल्द खत्म हो सकती है", "{medicine}: लगभग {days} दिन बाकी। रिफिल के लिए डॉक्टर या फार्मेसी से पूछें।"),
        "mr": ("तुमचे औषध लवकरच संपू शकते", "{medicine}: सुमारे {days} दिवस उरले. पुन्हा मिळवण्यासाठी डॉक्टर किंवा फार्मसीला विचारा.")}),
    "COURSE_ENDING": ("medicine", "LOW", {
        "en": ("Your medicine course ends soon", "{medicine} ends on {date}. Please follow your doctor's advice."),
        "hi": ("आपकी दवा का कोर्स जल्द समाप्त होगा", "{medicine} {date} को समाप्त होगा। कृपया डॉक्टर की सलाह मानें।"),
        "mr": ("तुमचा औषधाचा कोर्स लवकरच संपेल", "{medicine} {date} रोजी संपेल. कृपया डॉक्टरांचा सल्ला पाळा.")}),
    "PRESCRIPTION_NEW": ("medicine", "NORMAL", {
        "en": ("New prescription", "Dr. {doctor} has written a prescription for you. Set your medicine times."),
        "hi": ("नया प्रिस्क्रिप्शन", "डॉ. {doctor} ने आपके लिए प्रिस्क्रिप्शन लिखा है। दवा के समय तय करें।"),
        "mr": ("नवीन प्रिस्क्रिप्शन", "डॉ. {doctor} यांनी तुमच्यासाठी प्रिस्क्रिप्शन लिहिले आहे. औषधाच्या वेळा ठरवा.")}),
    "PRESCRIPTION_CHANGED": ("medicine", "NORMAL", {
        "en": ("Your prescription was changed", "Your doctor changed or stopped a prescription. Please check your medicines."),
        "hi": ("आपका प्रिस्क्रिप्शन बदला गया", "आपके डॉक्टर ने प्रिस्क्रिप्शन बदला या रोका है। कृपया अपनी दवाएं देखें।"),
        "mr": ("तुमचे प्रिस्क्रिप्शन बदलले", "तुमच्या डॉक्टरांनी प्रिस्क्रिप्शन बदलले किंवा थांबवले आहे. कृपया तुमची औषधे तपासा.")}),
    "PRESCRIPTION_READY": ("medicine", "NORMAL", {
        "en": ("Your medicines are ready", "Your medicines are ready at the pharmacy."),
        "hi": ("आपकी दवाएं तैयार हैं", "आपकी दवाएं फार्मेसी में तैयार हैं।"),
        "mr": ("तुमची औषधे तयार आहेत", "तुमची औषधे फार्मसीमध्ये तयार आहेत.")}),
    "PRESCRIPTION_PARTIAL": ("medicine", "NORMAL", {
        "en": ("Some medicines were given", "The pharmacy gave part of your prescription. Ask the pharmacy about the rest."),
        "hi": ("कुछ दवाएं दी गईं", "फार्मेसी ने आपके प्रिस्क्रिप्शन का कुछ हिस्सा दिया है। बाकी के बारे में फार्मेसी से पूछें।"),
        "mr": ("काही औषधे दिली गेली", "फार्मसीने तुमच्या प्रिस्क्रिप्शनचा काही भाग दिला आहे. उर्वरित भागाबद्दल फार्मसीला विचारा.")}),

    "APPT_BOOKED": ("appointment", "NORMAL", {
        "en": ("Appointment booked", "With Dr. {doctor} on {when}."),
        "hi": ("अपॉइंटमेंट बुक हुआ", "डॉ. {doctor} के साथ {when} को।"),
        "mr": ("अपॉइंटमेंट बुक झाली", "डॉ. {doctor} यांच्यासोबत {when} रोजी.")}),
    "APPT_CONFIRMED": ("appointment", "NORMAL", {
        "en": ("Appointment confirmed", "With Dr. {doctor} on {when}."),
        "hi": ("अपॉइंटमेंट की पुष्टि हुई", "डॉ. {doctor} के साथ {when} को।"),
        "mr": ("अपॉइंटमेंट निश्चित झाली", "डॉ. {doctor} यांच्यासोबत {when} रोजी.")}),
    "APPT_RESCHEDULED": ("appointment", "NORMAL", {
        "en": ("Appointment moved", "Your appointment with Dr. {doctor} is now on {when}."),
        "hi": ("अपॉइंटमेंट बदली गई", "डॉ. {doctor} के साथ आपकी अपॉइंटमेंट अब {when} को है।"),
        "mr": ("अपॉइंटमेंट बदलली", "डॉ. {doctor} यांच्यासोबतची तुमची अपॉइंटमेंट आता {when} रोजी आहे.")}),
    "APPT_CANCELLED": ("appointment", "NORMAL", {
        "en": ("Appointment cancelled", "Your appointment with Dr. {doctor} on {when} was cancelled."),
        "hi": ("अपॉइंटमेंट रद्द हुई", "डॉ. {doctor} के साथ {when} की आपकी अपॉइंटमेंट रद्द हो गई।"),
        "mr": ("अपॉइंटमेंट रद्द झाली", "डॉ. {doctor} यांच्यासोबतची {when} ची तुमची अपॉइंटमेंट रद्द झाली.")}),
    "APPT_REMINDER": ("appointment", "NORMAL", {
        "en": ("Appointment reminder", "With Dr. {doctor} on {when}. Please arrive 10 minutes early."),
        "hi": ("अपॉइंटमेंट की याद", "डॉ. {doctor} के साथ {when} को। कृपया 10 मिनट पहले पहुंचें।"),
        "mr": ("अपॉइंटमेंटची आठवण", "डॉ. {doctor} यांच्यासोबत {when} रोजी. कृपया १० मिनिटे आधी पोहोचा.")}),
    "APPT_FOLLOWUP": ("appointment", "LOW", {
        "en": ("Follow-up visit due", "Your doctor asked you to come for a follow-up around {date}."),
        "hi": ("फॉलो-अप विज़िट का समय", "आपके डॉक्टर ने {date} के आसपास फॉलो-अप के लिए आने को कहा है।"),
        "mr": ("पाठपुरावा भेटीची वेळ", "तुमच्या डॉक्टरांनी {date} च्या सुमारास पाठपुराव्यासाठी येण्यास सांगितले आहे.")}),

    "REPORT_UPLOADED": ("reports", "LOW", {
        "en": ("Report received", "Your report was added to your record."),
        "hi": ("रिपोर्ट मिली", "आपकी रिपोर्ट आपके रिकॉर्ड में जोड़ी गई।"),
        "mr": ("रिपोर्ट मिळाला", "तुमचा रिपोर्ट तुमच्या नोंदीत जोडला गेला.")}),
    "REPORT_READY": ("reports", "NORMAL", {
        "en": ("Your report is ready", "The analysis of your report is ready to view."),
        "hi": ("आपकी रिपोर्ट तैयार है", "आपकी रिपोर्ट का विश्लेषण देखने के लिए तैयार है।"),
        "mr": ("तुमचा रिपोर्ट तयार आहे", "तुमच्या रिपोर्टचे विश्लेषण पाहण्यासाठी तयार आहे.")}),
    "REPORT_REVIEWED": ("reports", "NORMAL", {
        "en": ("Your doctor reviewed your report", "Dr. {doctor} has reviewed your report."),
        "hi": ("डॉक्टर ने आपकी रिपोर्ट देखी", "डॉ. {doctor} ने आपकी रिपोर्ट देख ली है।"),
        "mr": ("डॉक्टरांनी तुमचा रिपोर्ट पाहिला", "डॉ. {doctor} यांनी तुमचा रिपोर्ट पाहिला आहे.")}),
    "LAB_RESULT_APPROVED": ("reports", "NORMAL", {
        "en": ("A test result is ready", "A result for {test} was approved."),
        "hi": ("जांच का परिणाम तैयार है", "{test} का परिणाम स्वीकृत हो गया है।"),
        "mr": ("चाचणीचा निकाल तयार आहे", "{test} चा निकाल मंजूर झाला आहे.")}),

    "BILL_GENERATED": ("billing", "LOW", {
        "en": ("A bill was generated", "Bill {number} is ready to view."),
        "hi": ("बिल बन गया है", "बिल {number} देखने के लिए तैयार है।"),
        "mr": ("बिल तयार झाले", "बिल {number} पाहण्यासाठी तयार आहे.")}),
    "PAYMENT_RECEIVED": ("billing", "LOW", {
        "en": ("Payment received", "Thank you. Your payment for bill {number} was received."),
        "hi": ("भुगतान मिला", "धन्यवाद। बिल {number} का आपका भुगतान प्राप्त हुआ।"),
        "mr": ("पेमेंट मिळाले", "धन्यवाद. बिल {number} चे तुमचे पेमेंट मिळाले.")}),
    "BALANCE_DUE": ("billing", "LOW", {
        "en": ("A balance is pending", "Bill {number} still has a balance to pay."),
        "hi": ("शेष राशि बाकी है", "बिल {number} पर भुगतान शेष है।"),
        "mr": ("शिल्लक रक्कम बाकी आहे", "बिल {number} वर भरण्यासाठी रक्कम शिल्लक आहे.")}),

    "HEALTH_NUDGE": ("health", "LOW", {
        "en": ("A gentle reminder", "{text}"),
        "hi": ("एक हल्की याद", "{text}"),
        "mr": ("एक सौम्य आठवण", "{text}")}),

    "REFERRAL_NEW": ("work", "NORMAL", {
        "en": ("New referral", "A patient was referred to you: {patient}."),
        "hi": ("नया रेफ़रल", "एक मरीज़ आपको रेफ़र किया गया: {patient}।"),
        "mr": ("नवीन रेफरल", "एका रुग्णाला तुमच्याकडे पाठवले आहे: {patient}.")}),
    "PATIENT_REPORT_READY": ("work", "NORMAL", {
        "en": ("A patient's report is ready", "{patient}: a report is ready for your review."),
        "hi": ("मरीज़ की रिपोर्ट तैयार है", "{patient}: एक रिपोर्ट आपकी समीक्षा के लिए तैयार है।"),
        "mr": ("रुग्णाचा रिपोर्ट तयार आहे", "{patient}: एक रिपोर्ट तुमच्या तपासणीसाठी तयार आहे.")}),
    "LAB_CRITICAL": ("work", "URGENT", {
        "en": ("Critical lab result", "{patient}: a critical value for {test} needs attention now."),
        "hi": ("गंभीर जांच परिणाम", "{patient}: {test} का गंभीर मान तुरंत ध्यान चाहता है।"),
        "mr": ("गंभीर चाचणी निकाल", "{patient}: {test} चे गंभीर मूल्य तातडीने लक्ष देण्यास पात्र आहे.")}),
    "COUNTERSIGN_WAITING": ("work", "NORMAL", {
        "en": ("Prescription awaiting countersign", "{doctor} has a prescription waiting for your countersign."),
        "hi": ("प्रिस्क्रिप्शन पर प्रतिहस्ताक्षर बाकी", "{doctor} का एक प्रिस्क्रिप्शन आपके प्रतिहस्ताक्षर की प्रतीक्षा में है।"),
        "mr": ("प्रिस्क्रिप्शनला प्रतिस्वाक्षरी हवी", "{doctor} यांचे एक प्रिस्क्रिप्शन तुमच्या प्रतिस्वाक्षरीची वाट पाहत आहे.")}),
    "DAY_SCHEDULE": ("work", "LOW", {
        "en": ("Today's schedule", "You have {count} appointment(s) today."),
        "hi": ("आज का कार्यक्रम", "आज आपकी {count} अपॉइंटमेंट हैं।"),
        "mr": ("आजचे वेळापत्रक", "आज तुमच्या {count} अपॉइंटमेंट आहेत.")}),
    "APPT_REQUEST": ("work", "NORMAL", {
        "en": ("Appointment change", "{what}"),
        "hi": ("अपॉइंटमेंट में बदलाव", "{what}"),
        "mr": ("अपॉइंटमेंटमध्ये बदल", "{what}")}),
    "RX_TO_DISPENSE": ("work", "NORMAL", {
        "en": ("New prescription to dispense", "A new prescription is waiting at the pharmacy."),
        "hi": ("नया प्रिस्क्रिप्शन देना है", "फार्मेसी में एक नया प्रिस्क्रिप्शन प्रतीक्षा में है।"),
        "mr": ("नवीन प्रिस्क्रिप्शन द्यायचे आहे", "फार्मसीमध्ये एक नवीन प्रिस्क्रिप्शन वाट पाहत आहे.")}),
    "STOCK_DIGEST": ("work", "LOW", {
        "en": ("Stock summary", "{low} medicine(s) low and {expiring} batch(es) expiring soon."),
        "hi": ("स्टॉक सारांश", "{low} दवा(एं) कम और {expiring} बैच जल्द समाप्त होने वाले हैं।"),
        "mr": ("साठ्याचा सारांश", "{low} औषधे कमी आणि {expiring} बॅच लवकरच संपणार आहेत.")}),
    "LAB_ORDER_NEW": ("work", "NORMAL", {
        "en": ("New test order", "A new test was ordered: {test}."),
        "hi": ("नई जांच का ऑर्डर", "एक नई जांच का ऑर्डर आया: {test}।"),
        "mr": ("नवीन चाचणीची ऑर्डर", "एक नवीन चाचणी सांगितली आहे: {test}.")}),
    "LAB_APPROVAL_WAITING": ("work", "NORMAL", {
        "en": ("Result awaiting approval", "A result for {test} is waiting for approval."),
        "hi": ("परिणाम स्वीकृति की प्रतीक्षा में", "{test} का परिणाम स्वीकृति की प्रतीक्षा में है।"),
        "mr": ("निकाल मंजुरीच्या प्रतीक्षेत", "{test} चा निकाल मंजुरीची वाट पाहत आहे.")}),
    "SECURITY_ALERT": ("security", "URGENT", {
        "en": ("Security alert", "{what}"),
        "hi": ("सुरक्षा चेतावनी", "{what}"),
        "mr": ("सुरक्षा सूचना", "{what}")}),
    "TEST": ("system", "LOW", {
        "en": ("Test notification", "This is a test. Notifications work on this device."),
        "hi": ("परीक्षण सूचना", "यह एक परीक्षण है। इस डिवाइस पर सूचनाएं काम कर रही हैं।"),
        "mr": ("चाचणी सूचना", "ही एक चाचणी आहे. या डिव्हाइसवर सूचना काम करत आहेत.")}),
}

# The generic text for push, e-mail, SMS and WhatsApp. A few types name only a time; nothing here ever holds a medicine, a value, a diagnosis or another person's name.
_GENERIC = {
    "en": ("HealthWise AI", "You have a new update in HealthWise AI."),
    "hi": ("HealthWise AI", "HealthWise AI में आपके लिए एक नया अपडेट है।"),
    "mr": ("HealthWise AI", "HealthWise AI मध्ये तुमच्यासाठी नवीन अपडेट आहे."),
}
_OUTSIDE: dict[str, dict[str, tuple[str, str]]] = {
    "MEDICINE_DUE": {"en": ("HealthWise AI", "Time for your medicine."), "hi": ("HealthWise AI", "दवा लेने का समय।"), "mr": ("HealthWise AI", "औषध घेण्याची वेळ.")},
    "APPT_REMINDER": {"en": ("HealthWise AI", "Appointment {when}."), "hi": ("HealthWise AI", "अपॉइंटमेंट {when}।"), "mr": ("HealthWise AI", "अपॉइंटमेंट {when}.")},
    "APPT_BOOKED": {"en": ("HealthWise AI", "Appointment {when}."), "hi": ("HealthWise AI", "अपॉइंटमेंट {when}।"), "mr": ("HealthWise AI", "अपॉइंटमेंट {when}.")},
    "APPT_CONFIRMED": {"en": ("HealthWise AI", "Appointment {when}."), "hi": ("HealthWise AI", "अपॉइंटमेंट {when}।"), "mr": ("HealthWise AI", "अपॉइंटमेंट {when}.")},
    "APPT_RESCHEDULED": {"en": ("HealthWise AI", "Your appointment time changed."), "hi": ("HealthWise AI", "आपकी अपॉइंटमेंट का समय बदल गया।"), "mr": ("HealthWise AI", "तुमच्या अपॉइंटमेंटची वेळ बदलली.")},
    "APPT_CANCELLED": {"en": ("HealthWise AI", "An appointment was cancelled."), "hi": ("HealthWise AI", "एक अपॉइंटमेंट रद्द हुई।"), "mr": ("HealthWise AI", "एक अपॉइंटमेंट रद्द झाली.")},
    "TEST": {"en": ("HealthWise AI", "Test notification."), "hi": ("HealthWise AI", "परीक्षण सूचना।"), "mr": ("HealthWise AI", "चाचणी सूचना.")},
}


def known(type_: str) -> bool:
    return type_ in TYPES


def category_of(type_: str) -> str:
    return TYPES[type_][0]


def default_priority(type_: str) -> str:
    return TYPES[type_][1]


def render(type_: str, lang: str, params: dict | None = None) -> tuple[str, str]:
    """The in-app title and body (details allowed), cut to what the table can hold."""
    lang = lang if lang in LANGUAGES else "en"
    title, body = TYPES[type_][2][lang]
    params = params or {}
    return _fill(title, params)[:200], _fill(body, params)[:500]


def outside(type_: str, lang: str, params: dict | None = None) -> tuple[str, str]:
    """The text for push, e-mail, SMS and WhatsApp: generic, with at most a time in it."""
    lang = lang if lang in LANGUAGES else "en"
    title, body = _OUTSIDE.get(type_, {}).get(lang) or _GENERIC[lang]
    safe = {"when": (params or {}).get("when_short", "")}
    return title, _fill(body, safe)[:160]
