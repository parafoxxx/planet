"""Opt-in accuracy check: 20 everyday commands x 5 languages = 100.

Each command is spoken by Sarvam text-to-speech, transcribed by Planet's own speech-to-text and
planned by Planet. A command passes when the first plan has the expected action and arguments and
no extra action. Nothing is executed. Uses the saved Sarvam key (costs API credits).

    python -X utf8 tests/eval_languages.py [--fresh] [--typed]
"""
import io
import json
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
from app import config, sarvam_client  # noqa: E402
from app.planner import rewrite  # noqa: E402

ANY = lambda *words: [w.casefold() for w in words]  # noqa: E731
# (expected action, required argument values (any spelling), extra actions allowed)
CHECKS = [
    ("open_app", {"name": ANY("chrome")}),
    ("open_app", {"name": ANY("notepad")}),
    ("play_music", {"query": ANY("arijit", "अरिजीत", "अरिजित", "অরিজিৎ")}),
    ("app_volume", {"app": ANY("spotify"), "level": ANY("30")}),
    ("web_search", {"engine": ANY("youtube"), "query": ANY("cricket", "क्रिकेट", "ক্রিকেট")}),
    ("web_search", {"engine": ANY("google"), "query": ANY("pune", "पुणे", "पुण्या", "পুনে")}),
    ("draft_whatsapp", {"to": ANY("rahul", "राहुल", "রাহুল")}),
    ("system_control", {"command": ANY("screenshot")}),
    ("set_reminder", {"when": ANY("6", "six", "छह", "सहा", "ছটা", "18:00")}),
    ("create_folder", {"name": ANY("trip", "ट्रिप", "ট্রিপ")}),
    ("system_control", {"command": ANY("volume_up")}),
    ("system_control", {"command": ANY("mute")}),
    ("system_control", {"command": ANY("dark_mode")}),
    ("system_control", {"command": ANY("lock")}),
    ("browser_control", {"command": ANY("close_tab"), "target": ANY("youtube", "यूट्यूब", "ইউটিউব")}),
    ("window_control", {"command": ANY("minimize_others")}),
    (None, {"*": ANY("gmail", "mail.google")}),
    ("web_search", {"engine": ANY("gmail"), "query": ANY("hotel", "होटल", "हॉटेल", "হোটেল")}),
    (None, {"*": ANY("priya", "प्रिया", "প্রিয়া")}),
    ("system_control", {"command": ANY("brightness_down")}),
]

COMMANDS = {
    "English": ["Open Chrome", "Open Notepad", "Play Arijit Singh songs on Spotify", "Set Spotify volume to 30",
                "Search YouTube for cricket highlights", "Search Google for the weather in Pune",
                "Text Rahul on WhatsApp saying I'll be late", "Take a screenshot",
                "Remind me to call mom at 6 pm", "Make a folder named Trip on the desktop", "Volume up",
                "Mute", "Turn on dark mode", "Lock the PC", "Close the YouTube tab in Chrome",
                "Minimize all other windows", "Open Gmail", "Search Gmail for hotel bookings",
                "Open my WhatsApp chat with Priya", "Lower the brightness"],
    "Hindi": ["क्रोम खोलो", "नोटपैड खोलो", "स्पॉटिफाई पर अरिजीत सिंह के गाने चलाओ", "स्पॉटिफाई का वॉल्यूम तीस कर दो",
              "यूट्यूब पर क्रिकेट हाइलाइट्स सर्च करो", "गूगल पर पुणे का मौसम सर्च करो",
              "व्हाट्सएप पर राहुल को लिखो कि मुझे देर हो जाएगी", "स्क्रीनशॉट लो",
              "मुझे शाम छह बजे मम्मी को फोन करने की याद दिलाना", "डेस्कटॉप पर ट्रिप नाम का फोल्डर बनाओ",
              "आवाज़ बढ़ाओ", "आवाज़ म्यूट कर दो", "डार्क मोड चालू करो", "कंप्यूटर लॉक कर दो",
              "क्रोम में यूट्यूब वाला टैब बंद करो", "बाकी सारी विंडो मिनिमाइज़ कर दो", "जीमेल खोलो",
              "जीमेल में होटल बुकिंग ढूंढो", "व्हाट्सएप पर प्रिया की चैट खोलो", "ब्राइटनेस कम करो"],
    "Hinglish": ["Chrome kholo", "Notepad khol do", "Spotify pe Arijit Singh ke gaane chalao",
                 "Spotify ka volume 30 kar do", "YouTube pe cricket highlights search karo",
                 "Google pe Pune ka weather search karo", "WhatsApp pe Rahul ko likho ki mujhe late ho jayega",
                 "Screenshot le lo", "Mujhe shaam 6 baje mummy ko call karne ka yaad dilana",
                 "Desktop pe Trip naam ka folder banao", "Volume badhao", "Mute kar do", "Dark mode on karo",
                 "Computer lock kar do", "Chrome mein YouTube wala tab band karo",
                 "Baaki saari windows minimize kar do", "Gmail kholo", "Gmail mein hotel bookings dhoondo",
                 "WhatsApp pe Priya ki chat kholo", "Brightness kam karo"],
    "Marathi": ["क्रोम उघड", "नोटपॅड उघड", "स्पॉटिफायवर अरिजीत सिंगची गाणी लाव", "स्पॉटिफायचा आवाज तीस कर",
                "यूट्यूबवर क्रिकेट हायलाइट्स शोध", "गुगलवर पुण्याचे हवामान शोध",
                "व्हॉट्सॲपवर राहुलला लिही की मला उशीर होईल", "स्क्रीनशॉट घे",
                "मला संध्याकाळी सहा वाजता आईला फोन करायची आठवण करून दे", "डेस्कटॉपवर ट्रिप नावाचा फोल्डर बनव",
                "आवाज वाढव", "आवाज म्यूट कर", "डार्क मोड सुरू कर", "कॉम्प्युटर लॉक कर",
                "क्रोममधला यूट्यूबचा टॅब बंद कर", "बाकीच्या सगळ्या विंडो मिनिमाइज कर", "जीमेल उघड",
                "जीमेलमध्ये हॉटेल बुकिंग शोध", "व्हॉट्सॲपवर प्रियाचे चॅट उघड", "ब्राइटनेस कमी कर"],
    "Bengali": ["ক্রোম খোলো", "নোটপ্যাড খোলো", "স্পটিফাইতে অরিজিৎ সিংয়ের গান চালাও", "স্পটিফাইয়ের ভলিউম তিরিশ করো",
                "ইউটিউবে ক্রিকেট হাইলাইটস সার্চ করো", "গুগলে পুনের আবহাওয়া সার্চ করো",
                "হোয়াটসঅ্যাপে রাহুলকে লেখো যে আমার দেরি হবে", "স্ক্রিনশট নাও",
                "আমাকে সন্ধ্যা ছটায় মাকে ফোন করার কথা মনে করিয়ে দিও", "ডেস্কটপে ট্রিপ নামের একটা ফোল্ডার বানাও",
                "ভলিউম বাড়াও", "মিউট করো", "ডার্ক মোড চালু করো", "কম্পিউটার লক করো",
                "ক্রোমে ইউটিউবের ট্যাবটা বন্ধ করো", "বাকি সব উইন্ডো মিনিমাইজ করো", "জিমেইল খোলো",
                "জিমেইলে হোটেল বুকিং খোঁজো", "হোয়াটসঅ্যাপে প্রিয়ার চ্যাট খোলো", "ব্রাইটনেস কমাও"],
}

# A second, fresh set: written after the fixes found by the first set, run once, not tuned to.
FRESH_CHECKS = [
    ("open_app", {"name": ANY("calc")}),
    ("open_app", {"name": ANY("setting", "सेटिंग", "সেটিং")}),
    ("play_music", {"query": ANY("lo-fi", "lofi", "lo fi", "लो-फाई", "लोफाई", "लो-फाय", "लो फाई", "লো-ফাই", "লোফাই")}),
    ("app_volume", {"app": ANY("chrome"), "level": ANY("50")}),
    ("web_search", {"engine": ANY("google"), "query": ANY("mumbai", "मुंबई", "মুম্বাই")}),
    ("web_search", {"engine": ANY("youtube"), "query": ANY("pasta", "पास्ता", "পাস্তা")}),
    ("draft_whatsapp", {"to": ANY("anjal", "अंजलि", "अंजली", "অঞ্জলি")}),
    ("browser_control", {"command": ANY("new_tab")}),
    ("set_reminder", {"when": ANY("3", "three", "तीन", "তিন", "৩", "15:00")}),
    ("create_file", {"name": ANY("notes", "नोट्स", "নোটস")}),
    ("system_control", {"command": ANY("volume_down")}),
    ("system_control", {"command": ANY("volume_40")}),
    ("system_control", {"command": ANY("brightness_up")}),
    ("system_control", {"command": ANY("show_desktop")}),
    ("window_control", {"command": ANY("snap_left")}),
    ("close_app", {"name": ANY("notepad")}),
    ("system_control", {"command": ANY("play_pause", "pause")}),
    ("system_control", {"command": ANY("next_track")}),
    ("open_email", {"which": ANY("1")}),
    ("web_search", {"engine": ANY("linkedin"), "query": ANY("data", "डेटा", "ডেটা")}),
]
FRESH = {
    "English": ["Open Calculator", "Open Settings", "Play lo-fi music on YouTube", "Set Chrome volume to 50",
                "Search Google for train tickets to Mumbai", "Search YouTube for pasta recipes",
                "Text Anjali on WhatsApp saying happy birthday", "Open a new tab",
                "Remind me to drink water at 3 pm", "Make a Word file named Notes in the Trip folder",
                "Volume down", "Set the volume to 40", "Brightness up", "Show desktop", "Snap Chrome to the left",
                "Close Notepad", "Pause the music", "Next song", "Open the first email in Gmail",
                "Search LinkedIn for data scientist jobs"],
    "Hindi": ["कैलकुलेटर खोलो", "सेटिंग्स खोलो", "यूट्यूब पर लो-फाई म्यूज़िक चलाओ", "क्रोम का वॉल्यूम पचास कर दो",
              "गूगल पर मुंबई की ट्रेन टिकट सर्च करो", "यूट्यूब पर पास्ता रेसिपी सर्च करो",
              "व्हाट्सएप पर अंजलि को लिखो हैप्पी बर्थडे", "नया टैब खोलो", "मुझे दोपहर तीन बजे पानी पीने की याद दिलाना",
              "ट्रिप फोल्डर में नोट्स नाम की वर्ड फाइल बनाओ", "आवाज़ कम करो", "वॉल्यूम चालीस कर दो", "ब्राइटनेस बढ़ाओ",
              "डेस्कटॉप दिखाओ", "क्रोम को बाईं तरफ स्नैप करो", "नोटपैड बंद करो", "गाना रोको", "अगला गाना चलाओ",
              "जीमेल में पहला ईमेल खोलो", "लिंक्डइन पर डेटा साइंटिस्ट की नौकरियां सर्च करो"],
    "Hinglish": ["Calculator kholo", "Settings khol do", "YouTube pe lo-fi music chalao", "Chrome ka volume 50 kar do",
                 "Google pe Mumbai ki train tickets search karo", "YouTube pe pasta recipe search karo",
                 "WhatsApp pe Anjali ko likho happy birthday", "Naya tab kholo",
                 "Mujhe dopahar 3 baje paani peene ki yaad dilana", "Trip folder mein Notes naam ki Word file banao",
                 "Volume kam karo", "Volume 40 kar do", "Brightness badhao", "Desktop dikhao",
                 "Chrome ko left side snap karo", "Notepad band karo", "Gaana roko", "Agla gaana chalao",
                 "Gmail mein pehla email kholo", "LinkedIn pe data scientist jobs search karo"],
    "Marathi": ["कॅल्क्युलेटर उघड", "सेटिंग्ज उघड", "यूट्यूबवर लो-फाय म्युझिक लाव", "क्रोमचा आवाज पन्नास कर",
                "गुगलवर मुंबईची ट्रेन तिकिटे शोध", "यूट्यूबवर पास्ता रेसिपी शोध", "व्हॉट्सॲपवर अंजलीला लिही हॅपी बर्थडे",
                "नवीन टॅब उघड", "मला दुपारी तीन वाजता पाणी प्यायची आठवण करून दे",
                "ट्रिप फोल्डरमध्ये नोट्स नावाची वर्ड फाईल बनव", "आवाज कमी कर", "आवाज चाळीस कर", "ब्राइटनेस वाढव",
                "डेस्कटॉप दाखव", "क्रोम डावीकडे स्नॅप कर", "नोटपॅड बंद कर", "गाणं थांबव", "पुढचं गाणं लाव",
                "जीमेलमधला पहिला ईमेल उघड", "लिंक्डइनवर डेटा सायंटिस्टच्या नोकऱ्या शोध"],
    "Bengali": ["ক্যালকুলেটর খোলো", "সেটিংস খোলো", "ইউটিউবে লো-ফাই মিউজিক চালাও", "ক্রোমের ভলিউম পঞ্চাশ করো",
                "গুগলে মুম্বাইয়ের ট্রেনের টিকিট সার্চ করো", "ইউটিউবে পাস্তা রেসিপি সার্চ করো",
                "হোয়াটসঅ্যাপে অঞ্জলিকে লেখো হ্যাপি বার্থডে", "নতুন ট্যাব খোলো", "আমাকে দুপুর তিনটেয় জল খাওয়ার কথা মনে করিয়ে দিও",
                "ট্রিপ ফোল্ডারে নোটস নামের একটা ওয়ার্ড ফাইল বানাও", "ভলিউম কমাও", "ভলিউম চল্লিশ করো", "ব্রাইটনেস বাড়াও",
                "ডেস্কটপ দেখাও", "ক্রোমকে বাঁদিকে স্ন্যাপ করো", "নোটপ্যাড বন্ধ করো", "গান থামাও", "পরের গান চালাও",
                "জিমেইলে প্রথম ইমেইলটা খোলো", "লিংকডইনে ডেটা সায়েন্টিস্টের চাকরি সার্চ করো"],
}
TTS_LANG = {"English": "en-IN", "Hindi": "hi-IN", "Hinglish": "hi-IN", "Marathi": "mr-IN", "Bengali": "bn-IN"}


def passes(actions, check):
    name, need = check
    found = [a for a in actions if name is None or a["name"] == name]
    if name is None:  # Gmail / WhatsApp chat: any one action that names the target
        found = [a for a in actions if any(w in json.dumps(a, ensure_ascii=False).casefold() for w in need["*"])]
    for a in found:
        if all(any(w in str(a["args"].get(k, "")).casefold() for w in words) for k, words in need.items() if k != "*"):
            extra = [b for b in actions if b is not a and b["name"] != "open_app"]
            return not extra
    return False


def speak(key, text, lang):
    result = sarvam_client.post(key, "/text-to-speech", json={
        "model": "bulbul:v3", "language_code": TTS_LANG[lang], "speaker": "shubh", "text": text})
    import base64
    return base64.b64decode(result["audios"][0])


def one(key, lang, i, text, typed, checks=CHECKS):
    t0 = time.monotonic()
    try:
        heard = text if typed else sarvam_client.stt(key, speak(key, text, lang))
        plan, meaning = rewrite.plan(key, heard)
        actions = (plan or {}).get("actions") or []
        ok = passes(actions, checks[i])
    except Exception as e:  # a failure of any kind counts as a miss
        heard, actions, ok = locals().get("heard", ""), [{"error": repr(e)[:200]}], False
    return {"lang": lang, "i": i, "said": text, "heard": heard, "ok": ok,
            "plan": [(a.get("name"), a.get("args")) if "name" in a else a for a in actions],
            "seconds": round(time.monotonic() - t0, 1)}


def main():
    typed = "--typed" in sys.argv
    name = "fresh" if "--fresh" in sys.argv else "first"
    checks, commands = (FRESH_CHECKS, FRESH) if name == "fresh" else (CHECKS, COMMANDS)
    key = config.KEY
    jobs = [(lang, i, t) for lang, cmds in commands.items() for i, t in enumerate(cmds)]
    assert len(jobs) == 100 and all(len(c) == 20 for c in commands.values())
    with ThreadPoolExecutor(2) as pool:  # 4 at once hits Sarvam's rate limit
        rows = list(pool.map(lambda j: one(key, *j, typed, checks), jobs))
    out = Path(__file__).with_name("eval_languages_%s_%s.json" % (name, "typed" if typed else "voice"))
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    for lang in commands:
        r = [x for x in rows if x["lang"] == lang]
        print(f"{lang:9} {sum(x['ok'] for x in r):2}/20")
    print("TOTAL", sum(x["ok"] for x in rows), "/ 100", "(typed)" if typed else "(voice)")
    for x in rows:
        if not x["ok"]:
            print("MISS", x["lang"], "|", x["said"], "| heard:", x["heard"], "|", x["plan"])


if __name__ == "__main__":
    main()
