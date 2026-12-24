"""Handle common desktop commands directly after transcription."""
import json
import re
from .parser import parse
from ..actions.apps import canonical, domain
from ..actions.targets import APPS, SITES, SEARCH, WEB_APPS, BROWSER_NAMES, PLACE_ALIASES, place
from ..actions.desktop import installed


def make(*steps):
    return parse(json.dumps({"actions": [{"name": n, "args": args} for n, args in steps],
                             "clarification": None, "spoken_summary": "Desktop request"}))


WHATSAPP = r"(?:web\s+)?(?:whats?\s*app|व्?ह?ाट्स[ऐए]प|वॉट्सऐप)(?:\s+web)?"
CONNECT = r"(?:and then|and|then|after that|aur phir|aur|phir|फिर|और फिर|और|उसके बाद)"

# Words people add around a command: “Hey Planet, can you please open Chrome for me yaar”.
ASSISTANT = r"(?:planet|प्लैनेट|प्लेनेट|प्लॅनेट|lion)"
LEAD = (rf"(?:(?:hi|hello|hey|हे|हाय|हेलो)\s+{ASSISTANT}|hey|ok|okay|so|now|acha|achha|accha|अच्छा|{ASSISTANT}|please|pls|plz|kindly|yaar|यार|"
        r"zara|ज़रा|जरा|jara|bhai|भाई|bro|jaldi\s+se|जल्दी\s+से|ek\s+(?:baar|bar)|एक\s+बार|just|quickly|"
        r"(?:can|could|would|will)\s+(?:you|u)(?:\s+please)?|(?:i|we)\s+(?:want|need|would\s+like|wanna)(?:\s+(?:you\s+)?to)?|"
        r"i'd\s+like(?:\s+(?:you\s+)?to)?|help\s+me(?:\s+to)?|let'?s|to(?!\s+do\b))")
TRAIL_ALWAYS = r"(?:please|pls|plz|for\s+me)"
TRAIL = (r"(?:please|pls|plz|for\s+me|lion|yaar|यार|na|ना|jaldi|jaldi\s+se|जल्दी|"
         r"quickly|now|right\s+now|abhi|अभी|bhai|भाई|bro|zara|ज़रा|sir|asap)")
# In a message the last words may be part of what to send: “text Mukund aa jao na”.
MESSAGEY = re.compile(r"\b(?:text|message|msg|saying|send|bhejo|bhej|likh\w*|email|mail|tell|bol\w*|kaho|keh\w*|type)\b"
                      r"|मैसेज|मेसेज|टेक्स्ट|भेज|लिख|बोल|कह|टाइप", re.I)
ENDS_COMMAND = (r"(?:whats?\s*app|bhejo|bhej\s+do|bhej\s+de|karo|kar\s+do|kar\s+de|करो|कर\s+दो|कर\s+दे|भेजो|भेज\s+दो|"
                r"chat|चैट|kholo|खोलो|do|दो)")


def clean(text):
    """Strip wake words, politeness and filler so the rules see only the command."""
    text = " ".join(text.strip().strip("\"'“”").split())
    # Speech-to-text hears “बंद” as “बंध” and “karo” as “करीश” or “करें”.
    text = re.sub(r"(?<!\S)(?:बंध|बन्ध)(?!\S)", "बंद", text)
    text = re.sub(r"(?<!\S)(?:करीश|करिश)(?=$|[\s.!।])", "कर", text)
    original = text
    while True:
        shorter = re.sub(r"^" + LEAD + r"[\s,!.:]+(?=\S)", "", text, flags=re.I)
        if shorter == text:
            break
        text = shorter
    message = bool(MESSAGEY.search(text))
    end = r"[\s.।,]+$" if message else r"[\s.!?।,]+$"  # “… कैसे हो?” keeps its question mark
    text = re.sub(end, "", text)
    if message:
        text = re.sub(r"\b(" + ENDS_COMMAND + r")[\s.!?।,]+$", r"\1", text, flags=re.I)  # “… bhejo!”
    while True:
        if message:
            shorter = re.sub(r"[\s,]+" + TRAIL_ALWAYS + r"[\s.!?।,]*$", "", text, flags=re.I)
            shorter = re.sub(r"(" + ENDS_COMMAND + r")[\s,]+" + TRAIL + r"[\s.!?।,]*$", r"\1", shorter, flags=re.I)
        else:
            shorter = re.sub(r"[\s,]+" + TRAIL + r"$", "", text, flags=re.I)
        shorter = re.sub(end, "", shorter)
        if message and re.search(r"\b(?:type|text|message|msg|send|say|tell)$", shorter, re.I):
            break  # “type please”: the last word is what to write
        if shorter == text:
            break
        text = shorter
    return text or original
ACTION = r"(?:open|launch|start|go to|visit|search|play|remind|email|draft|send|set|show|schedule|create|close|quit|exit|mute|unmute|pause|resume|lock|volume|take|next|previous|skip|turn|increase|decrease|scroll|minimi[sz]e|maximi[sz]e|switch|press|type|copy|paste|save|refresh|reload|go back|reopen|zoom|find|select|undo|redo|snap|restore|खोलो|चलाओ|भेजो|कल|आज|kal|aaj)"
NAMES = {"मम्मी": "Mummy", "पापा": "Papa", "मुझे": "Me", "मेरे": "Me", "खुद": "Me",
         "mere": "Me", "mujhe": "Me", "myself": "Me", "me": "Me", "मेरा": "Me", "मेरी": "Me",
         "mera": "Me", "meri": "Me", "my": "Me", "mine": "Me", "my own": "Me", "apna": "Me", "अपना": "Me"}


WA_OPEN = (r"(?:kholo|khol\s+ke|kholkar|khol\s+do|kholna|खोलो|खोल\s+के|खोलकर|खोल\s+दो|खोलना|"
           r"open\s+(?:karo|kar\s+ke|kar\s+do|करो|करके|कर\s+के|कर\s+दो)|chalu\s+karo|चालू\s+करो|"
           r"pe\s+jao|par\s+jao|पे\s+जाओ|पर\s+जाओ)")
MSGV = r"(?:text|message|msg|ping|मैसेज|मेसेज|टेक्स्ट)"
SENDV = (r"(?:bhejo|bhej\s+do|bhej\s+de|भेजो|भेज\s+दो|भेज\s+दे|send\s+(?:karo|kar\s+do|kar\s+de|करो|कर\s+दो)|"
         r"likh\s+(?:do|ke\s+bhejo)|लिख\s+(?:दो|के\s+भेजो)|bol\s+do|बोल\s+दो|keh\s+do|कह\s+दो)")
IN = r"(?:pe|par|mein|me|पर|पे|में|on)"


def wa_strip(text):
    """Drop the “on WhatsApp” words. “::” marks where they split a name from a message."""
    lead = re.match(r"(?P<o>(?:open|launch|start|go\s+to)\s+)?" + WHATSAPP + r"(?:\s+app)?(?P<v>\s+" + WA_OPEN + r")?"
                    r"(?P<p>\s+" + IN + r")?(?P<s>\s*[,:]\s*|\s+)(?P<c>" + CONNECT + r"\s+)?(?:" + HERE + r"\s+)?", text, re.I)
    if lead and (lead["o"] or lead["v"] or lead["p"] or lead["c"] or lead["s"].strip()):
        text = text[lead.end():]
    elif re.match(r"(?:on|in|via|using)\s+" + WHATSAPP + r"[\s,:]+", text, re.I):
        text = re.sub(r"^(?:on|in|via|using)\s+" + WHATSAPP + r"[\s,:]+", "", text, flags=re.I)
    elif re.match(WHATSAPP + r"\s+(?:chat|चैट)", text, re.I):
        text = re.sub(r"^" + WHATSAPP + r"\s+", "", text, flags=re.I)
    elif re.match(WHATSAPP + r"\s+", text, re.I):
        text = re.sub(r"^" + WHATSAPP + r"\s+", "message ", text, flags=re.I)  # “WhatsApp Mukund hi”
    text = re.sub(r"\s+(?:on|in|via|through|using|over|par|pe|पर|पे|में|mein)\s+" + WHATSAPP +
                  r"(?:\s+(?:pe|par|पर|पे))?(?=[\s,:]|$)[\s,:]*", " :: ", text, flags=re.I)
    text = re.sub(r"\s+" + WHATSAPP + r"\s+" + IN + r"\s+", " :: ", text, flags=re.I)
    text = re.sub(r"\s+" + WHATSAPP + r"\s+(?=chat|चैट|message|msg|text|मैसेज)", " ", text, flags=re.I)
    return re.sub(r"\s*::\s*$", "", text).strip()


CHAT = r"(?:chat|चैट|conversation)(?:\s*(?:box|बॉक्स|window|विंडो))?"
CHAT_END = (r"(?:\s+(?:" + WA_OPEN + r"|open|dikhao|दिखाओ))?")
CHATS = [
    r"(?:(?:open|go\s+to|show)\s+)?(?:the\s+|a\s+|my\s+)?" + CHAT + r"\s+(?:with|of|for|se)\s+(?P<n>.{1,40}?)" + CHAT_END,
    r"(?:(?:open|go\s+to|show)\s+)?(?:the\s+)?(?P<n>.{1,40}?)(?:'s|’s|\s+(?:ka|ki|ke|का|की|के|se|से|with))?\s+" + CHAT + CHAT_END,
    r"(?:find|search(?:\s+for)?|look\s+(?:for|up)|locate|open|go\s+to)\s+(?:the\s+|for\s+)?(?P<n>.{1,40}?)(?:'s)?"
    r"(?:\s+(?:group|contact))?",
    r"(?P<n>.{1,40}?)(?:\s+(?:ko|को|ka|का|ki|की))?(?:\s+(?:group|ग्रुप))?\s+(?:dhundo|dhoondo|dhundho|ढूंढो|ढूँढो|खोजो|"
    r"search\s+(?:karo|करो|kar\s+do|कर\s+दो)|kholo|खोलो|khol\s+do|खोल\s+दो)",
]
NAME = r"(?P<n>[^:]{1,40}?)"
MESSAGES = [
    r"(?:send|write|drop)\s+(?:a\s+|an\s+)?(?:message|text|msg|note)\s+to\s+" + NAME +
    r"(?:\s*::\s*|\s*[:,]\s*|\s+(?:saying|that|which\s+says)\s+)(?P<b>.+)",
    r"(?:send|bhejo)\s+(?P<b>.+?)\s+to\s+" + NAME,
    MSGV + r"\s+" + NAME + r"\s*::\s*(?P<b>.+)",
    r"(?:" + MSGV + r"|tell|send)\s+" + NAME + r"\s+(?:saying|that|to\s+say|and\s+say|and\s+tell\s+(?:him|her|them))\s+(?P<b>.+)",
    r"(?:" + MSGV + r"|send)\s+" + NAME + r"\s*[:,]\s*(?P<b>.+)",
    NAME + r"\s+(?:ko|को)\s*(?:::\s*)?" + MSGV + r"(?:\s+(?:karo|kar\s+do|kar\s+de|kar|करो|कर\s+दो|कर\s+दे|कर|bhejo|भेजो|bhej\s+do|"
    r"भेज\s+दो))?"
    r"(?:\s*::\s*|\s*[:,]\s*|\s+)(?P<b>.+)",
    NAME + r"\s+(?:ko|को)\s*(?:::\s*)?(?P<b>.+?)\s+(?:" + MSGV + r"\s+)?" + SENDV,
    r"(?:" + MSGV + r"|send)\s+(?P<n>\S+)\s+(?P<b>.+)",
]


def wa_direct(text):
    """Open a WhatsApp chat or type a message, however the request is worded."""
    rest = wa_strip(text)
    if not rest or re.search(WHATSAPP, rest, re.I):
        return None
    for pattern in CHATS:
        match = re.fullmatch(pattern, rest, re.I)
        if match and person(match["n"]):
            return make(("whatsapp_chat", {"to": person(match["n"])}))
    for pattern in MESSAGES:
        match = re.fullmatch(pattern, rest, re.I)
        if not match:
            continue
        name, body = person(match["n"]), match["b"].strip(" :,\"'“”")
        body = re.sub(r"^(?:ki|कि|that|saying)\s+", "", body, flags=re.I)
        if not name or not body or "::" in body:
            return None
        if pattern == MESSAGES[-1] and re.match(r"[A-Z](?!\s)", body):
            return None  # “Text Rahul Sharma hi”: the name may go on. Let the planner decide.
        if re.search(r"\s+(?:and then|then|फिर|phir|और फिर|उसके बाद)\s+|\s+" + CONNECT +
                     r"\s+(?:" + ACTION + r"\s|.{0,40}(?:reminder|खोलो|भेजो|चला दो))", body, re.I):
            return None  # another command follows
        return make(("draft_whatsapp", {"to": name, "body": body}))
    return None


def person(name):
    """A chat name from the words around it, or None when it is not a name."""
    name = re.sub(r"^(?:to|the|with)\s+|(?:'s|’s)$", "", name.strip(" ,:?!."), flags=re.I).strip()
    name = re.sub(r"[\s,]+" + TRAIL + r"$", "", name, flags=re.I)
    if (not name or "::" in name or len(name) > 40 or re.search(r"\s+" + CONNECT + r"\s+", name, re.I)
            or re.search(r"\b(?:message|text|msg|send|whatsapp|chat|it|there|them)\b", name, re.I)
            or name.casefold() in ("me", "it", "this", "that", "him", "her")):
        return NAMES.get(name.casefold()) if name.casefold() in NAMES else None
    return NAMES.get(name.casefold(), name)


READ = (r"\b(?:read|padho|padh|padhke|padh\s+ke|sunao|suna\s+do|sunaao|batao|bata\s+do|check|tell\s+me|show\s+me|"
        r"any|koi|kitne|what(?:'s|\s+is|\s+are)?)\b|पढ़|सुना|बता|रीड|कोई|कितने")
INBOX = r"\b(?:messages?|msgs?|texts?|chats?|whats?\s*app)\b|मैसेज|मेसेज|व्हाट्सएप|वॉट्सऐप"
ASKED = (r"\b(?:ne|kya)\s+(?:kya\s+)?(?:bheja|likha|bola|kaha)\b|ने\s+क्या\s+(?:भेजा|लिखा|बोला|कहा)"
         r"|\bwhat\s+(?:did|has)\s+.{1,40}?\s+(?:send|sent|say|said|write|written|message|messaged)\b")
SENDING = (r"\b(?:send|bhejo|bhej\s+do|reply|jawab|type|likho|likh\s+do|draft|email|e-mail|mail|gmail|inbox|saying)\b"
           r"|^(?:text|message|msg|ping|tell)\s|भेजो|भेज\s+दो|लिखो|ईमेल|मेल")
GENERIC = re.compile(r"(?:my|me|mere|mera|meri|मेरे|मेरा|मेरी|the|jo|जो|any|all|sab|सब|koi|कोई|kisi|किसी|latest|recent|"
                     r"last|new|naya|naye|नया|नए|unread|aakhri|आखिरी|whatsapp|this|that|its?|usko|उसको|is|ye|यह|ये)"
                     r"(?:\s+(?:recent|latest|last|new|unread))?", re.I)
WHO = [
    r"(?P<who>[^,]{1,40}?)\s+(?:ka|ki|ke|का|की|के)\s+(?:(?:last|latest|recent|new|naya|aakhri|आखिरी)\s+)?(?:messages?|msgs?|मैसेज|मेसेज)",
    r"(?P<who>[^,]{1,40}?)(?:'s|’s)\s+(?:(?:last|latest|recent|new)\s+)?(?:messages?|msgs?|texts?|chat)",
    r"(?:messages?|msgs?|texts?)\s+(?:from|by)\s+(?P<who>[^,]{1,40}?)(?=$|\s+(?:on|in)\s|\s+(?:padho|sunao|batao|read))",
    r"(?P<who>[^,]{1,40}?)\s+(?:ne|ने)\s+(?:kya|क्या)\s+(?:bheja|likha|bola|kaha|भेजा|लिखा|बोला|कहा)",
    r"what\s+(?:did|has)\s+(?P<who>.{1,40}?)\s+(?:send|sent|say|said|write|written|message|messaged)",
]


def read_request(text):
    """“Read my latest WhatsApp message”, “unread messages sunao”, “Mukund ne kya bheja”."""
    if re.search(SENDING, re.sub(ASKED, " ", text, flags=re.I), re.I) or not (re.search(ASKED, text, re.I)
                                             or re.search(READ, text, re.I) and re.search(INBOX, text, re.I)):
        return None
    if not re.search(INBOX + "|" + ASKED, text, re.I):
        return None
    plain = re.sub(r"(?:\s+(?:on|in|par|pe|पर|पे|में|mein)\s+" + WHATSAPP + r"|^(?:open\s+)?" + WHATSAPP +
                   r"(?:\s+(?:pe|par|mein|पर|पे|में|kholo|खोलो|on))?[\s,]+(?:(?:and|aur|और|then)\s+)?|\s+" + WHATSAPP + r"(?=\s))",
                   " ", text, flags=re.I).strip()
    plain = re.sub(r"^(?:read|check|show|tell\s+me|padho|sunao|batao)\s+(?:me\s+)?", "", plain, flags=re.I)
    who = ""
    for pattern in WHO:
        match = re.search(pattern, plain, re.I)
        if match:
            who = re.sub(r"^(?:read|check|show|what|the|me)\s+", "", match["who"].strip(" ,"), flags=re.I).strip()
            break
    if GENERIC.fullmatch(who or "my"):
        who = ""
    if who and (len(who.split()) > 4 or re.search(INBOX, who, re.I)):
        return None  # unclear: let the planner decide
    unread = bool(re.search(r"\b(?:unread|new|naye?|any|koi|kitne)\b|नए|नया|कोई|कितने|अनपढ़", text, re.I))
    if not re.search(r"whats?\s*app|व्हाट्सएप|वॉट्सऐप|\bmessages?\b|\bmsgs?\b|\btexts?\b|मैसेज|मेसेज|" + ASKED, text, re.I):
        return None
    return make(("read_whatsapp", {"which": "unread" if unread and not who else "latest", "who": who}))


def wa_spelled(text):
    """“… chat मुकुंद search कर, जो मुकुंद सिंगल के नाम से chat है, उसको open करके text कर hi”:
    the name as saved is spelled out; the message is what follows the last “text/message kar”."""
    saved = re.search(r"(?:जो|jo|which\s+is|saved\s+as)\s+(.{1,40}?)\s+(?:के|ke|की|ki)?\s*(?:नाम|naam|name)\s+(?:से|se)"
                      r"|saved\s+as\s+(.{1,40}?)(?=[,.]|\s+(?:then|and)\s)", text, re.I)
    said = re.search(r"(?:text|message|msg|मैसेज|मेसेज|टेक्स्ट)\s+(?:कर\s+दो|कर\s+दे|करो|कर|kar\s+do|kar\s+de|karo|kar|bhejo|भेजो|"
                     r"send\s+karo|send)?\s*[,:]?\s*(?:(?:him|her|them|usko|use|उसको|उसे)\s+)?(?:(?:saying|that)\s+)?[\"“]?(?P<b>[^,.।]{1,120}?)[\"”]?\s*$", text.rstrip(" .।!"), re.I)
    if not (saved and said and re.search(WHATSAPP, text, re.I)):
        return None
    name, body = (saved[1] or saved[2]).strip(), said["b"].strip()
    if not body or COMMANDISH.search(name) or len(name.split()) > 4:
        return None
    return make(("draft_whatsapp", {"to": NAMES.get(name.casefold(), name), "body": body}))


def whatsapp(text):
    direct = read_request(text)
    if direct:
        return direct
    direct = wa_spelled(text)
    if direct:
        return direct
    if direct:
        return direct
    direct = wa_direct(text)
    if direct:
        return direct
    # “A, then B, and then C” → “A then B then C”
    text = re.sub(r"\s*[,;]\s*(?:(?:and then|and|then|after that|aur phir|aur|phir|फिर|और फिर|और|उसके बाद)\s+)?",
                  " then ", text, flags=re.I)
    text = re.sub(r"\s+(?:and then|after that|aur phir|और फिर|उसके बाद)\s+", " then ", text, flags=re.I)
    # “Chrome खोलो, उसपे WhatsApp खोलो, उसमें X का chat box खोलो”
    text = re.sub(r"(?:(?<=[\s,])|^)" + HERE + r"\s+", "", text, flags=re.I)
    # “On Chrome, search web WhatsApp and then …” → “Chrome, WhatsApp …”
    text = re.sub(r"^(?:on|in|using|open)\s+(chrome|edge|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव)\b", r"\1", text, flags=re.I)
    text = re.sub(r"(?:search(?:\s+for)?|find|go\s+to)\s+(" + WHATSAPP + r")", r"\1", text, flags=re.I)
    text = re.sub(r"\s+(?:single|personal|private|सिंगल|पर्सनल)\s+(chat|चैट)", r" \1", text, flags=re.I)
    match = re.fullmatch(
        r"(?:(?:please )?(?:open |launch )?(?:google )?(chrome|edge|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव)"
        r"(?:\s+(?:खोल के|खोलकर|खोलो|खोल|पर|में|khol ke|kholo|pe|par|mein|open\s+(?:करो|karo|kar ke|करके)))?"
        r"(?:\s+(?:and then|and|then|और|aur))?[\s,]+)?"
        r"(?:open |launch |start )?" + WHATSAPP +
        r"(?:\s+(?:in|on)\s+(chrome|edge|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव))?"
        r"(?:\s+(?:चालू करो|खोल के|खोलो|खोलकर|खोल दो|खोल|पर|में|kholo|khol ke|chalu karo|pe|par|"
        r"open\s+(?:करो|कर दो|karo|kar do|kar ke|करके|कर के)))?"
        r"(?:[\s,]+(?:" + CONNECT + r"\s+)?(.+))?", text, re.I)
    if not match:
        return
    browser, other, tail = match.groups()
    steps = []
    if browser or other:
        app = canonical(browser or other)
        steps.append(("open_app", {"name": "edge" if app == "एज" else app}))
    if not tail:
        return make(*steps, ("open_website", {"name_or_url": "WhatsApp"}))
    chat = (re.fullmatch(r"(?:open\s+)?(.{1,40}?)(?:'s|\s+(?:का|की|के|से|ka|ki|ke|se|with))?\s+(?:chat|चैट)"
                         r"(?:\s*(?:box|बॉक्स|window|विंडो))?(?:\s+(?:खोलो|खोल दो|खोल|kholo|khol do|open\s+(?:करो|कर दो|karo|kar do)|open|"
                         r"dikhao|दिखाओ|par jao|पर जाओ|pe jao|पे जाओ))?", tail, re.I)
            or re.fullmatch(r"(?:open\s+)?(?:the\s+|a\s+)?chat\s+(?:with|of|for)\s+(.{1,40})", tail, re.I))
    # “… then find Web of Santa” / “X ko dhundo”: search WhatsApp for that person or group.
    find = (re.fullmatch(r"(?:find|search(?:\s+for)?|look\s+(?:for|up)|locate|dhundo|dhoondo|dhundho|ढूंढो|ढूँढो|खोजो)"
                         r"\s+(?:the\s+|for\s+)?(.{1,50}?)(?:'s)?(?:\s+(?:chat|group|contact))?"
                         r"(?:\s+(?:in|on)\s+(?:it|there|whatsapp))?", tail, re.I)
            or re.fullmatch(r"(.{1,50}?)(?:\s+(?:ko|को|ka|का|ki|की))?(?:\s+(?:chat|group|चैट|ग्रुप))?\s+"
                            r"(?:dhundo|dhoondo|dhundho|ढूंढो|ढूँढो|खोजो|search\s+(?:karo|करो|kar do|कर दो))", tail, re.I))
    chat = chat or find
    if chat and not re.search(r"\s+" + CONNECT + r"\s+", chat[1], re.I):
        name = chat[1].strip()
        return make(*steps, ("whatsapp_chat", {"to": NAMES.get(name.casefold(), name)}))
    verb = r"(?:text|message|msg|मैसेज|मेसेज|टेक्स्ट|संदेश)"
    named = re.fullmatch(r"(.{1,60}?)\s+(?:को\s+|ko\s+)?" + verb +
                         r"(?:\s+(?:कर दो|करो|कर|भेज दो|भेजो|karo|kar do|kar|bhejo))?[\s,:]+(.+)", tail, re.I)
    english = re.fullmatch(verb + r"\s+(.{1,60}?)\s+(?:saying|that|to say)\s+(.+)", tail, re.I)
    short = re.fullmatch(verb + r"\s+(\S+)[\s,:]+(.+)", tail, re.I)
    parts = english or named or short
    if not parts:
        return
    name, body = parts.groups()
    if re.search(r"\s+" + CONNECT + r"\s+", name, re.I):
        return
    if re.search(r"\s+(?:and then|then|फिर|phir|और फिर|उसके बाद)\s+|\s+" + CONNECT +
                 r"\s+(?:" + ACTION + r"\s|.{0,40}(?:reminder|खोलो|भेजो|चला दो))", body, re.I):
        return
    if re.fullmatch(r"band|bandh|close|बंद|बन्द|kar|karo|कर|करो|open|kholo|खोलो", name.strip(), re.I):
        return  # “WhatsApp बंद कर” closes it; it isn't a message to “बंद”
    to = NAMES.get(name.casefold(), name)
    return make(*steps, ("draft_whatsapp", {"to": to, "body": body}))


HINDI_REPLY = re.compile(
    r"(?:^|[\s,.।])(?:हिंदी|हिन्दी|hindi)\s+(?:में|mein|me)\s+"
    r"(?:बोलो|बताओ|जवाब दो|बात करो|bolo|batao|reply karo)[.!।\s]*$"
    r"|(?:^|[\s,.])(?:speak|reply|respond) in hindi[.!।\s]*$", re.I)


def launches(text):
    """Resolve launch-only utterances locally, keeping the latest repeated destination."""
    text = re.sub(r"^(?:then|फिर|phir|please)\s+", "", text, flags=re.I)
    text = re.sub(r"^(?:open )?(.+?) in (chrome|edge|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव)$", r"open \2 then open \1", text, flags=re.I)
    text = re.sub(r"^(chrome|edge|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव)\s+(?:पर|में|pe|mein|में जाकर|खोल के)\s+(.+?)\s+(?:खोलो|खोल दो|kholo|khol do)$",
                  r"open \1 then open \2", text, flags=re.I)
    parts = re.split(r"\s+" + CONNECT + r"\s+|[.,;।]\s+", text, flags=re.I)
    ordered, unknown = {}, False
    for part in parts:
        match = re.fullmatch(r"(?:open(?:\s+up)?|ipen|launch|start|go to|goto|visit|खोलो)\s+(.+)|(.+?)\s+(?:खोलो|खोल दो|खोल दे|खोलना|खोलिए|"
                             r"kholo|khol do|khol de|kholna|kholiye|pe jao|par jao|पर जाओ|पे जाओ|"
                             r"open\s+(?:करो|कर दो|karo|kar do|kar de|kariye|karna)|चालू\s+(?:करो|कर\s+दो)|chalu\s+(?:karo|kar\s+do)|"
                             r"start\s+(?:करो|karo|kar\s+do)|launch\s+(?:karo|करो))", part, re.I)
        if not match:
            return None
        name = canonical(match[1] or match[2])
        bare = canonical(re.sub(r"^(?:the|my|a|an)\s+", "", name))
        if bare != name:
            name = bare  # “open the Chrome”
        if name not in APPS and name not in SITES and not domain(name):
            if known(name):
                name = PLACE_ALIASES.get(name, name)  # “recycle bill” → recycle bin
                ordered.pop(name, None)
                ordered[name] = ("open_app", {"name": name})
                continue
            unknown = True
            if (len(name) <= 75 and re.fullmatch(r"[\w -]+", name)
                    and not re.search(r"\b(?:send|type|play|search|remind|message|email|format|delete|with|to|chat|tabs?|window|"
                                  r"incognito|private|file|folder|pdf|document|history)\b", name)):
                ordered.pop(name, None)
                ordered[name] = ("open_app", {"name": name})
                continue
            return None
        ordered.pop(name, None)
        if name in APPS:
            ordered[name] = ("open_app", {"name": name})
        else:
            ordered[name] = ("open_website", {"name_or_url": name})
    if unknown and "whatsapp" in ordered:
        return None  # “open WhatsApp and open Mukund” means Mukund's chat
    return make(*ordered.values())


def known(name):
    return name in APPS or name in SITES or name in WEB_APPS or bool(place(name)) or bool(domain(name))


# Fixed Windows controls understood without the planner. Order matters: the
# first matching pattern wins.
DO = r"(?:\s+(?:karo|kar do|kar de|kardo|करो|कर दो|कर दे|do|दो|de|दे|please|plz))?"
SYSTEM_SOUND = {"set", "the", "system", "pc", "laptop", "computer", "total", "master", "overall", "my", "mera", "meri",
                "मेरा", "मेरी", "full", "puri", "poori", "speaker", "speakers", "windows", "device", "main"}
APP_NAME = r"(?P<a>[a-z\u0900-\u097F][\w\u0900-\u097F.]*(?:\s+[a-z\u0900-\u097F][\w\u0900-\u097F.]*){0,2}?)"
LEVEL = r"(?P<n>\d{1,3})\s*(?:%|percent|प्रतिशत)?"
_SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_PERCENT = {w: i for i, w in enumerate(_SMALL)}
_PERCENT["one hundred"] = 100
for _n, _word in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2):
    _PERCENT[_word] = _n * 10
    _PERCENT.update({_word + " " + _SMALL[i]: _n * 10 + i for i in range(1, 10)})


def app_volume(m):
    app = " ".join(m["a"].split())
    app = re.sub(r"^(?:बस|सिर्फ़?|sirf|just|only)\s+(?=\S)", "", app, flags=re.I)
    app = re.sub(r"(?:'s|’s)$", "", app)
    level = min(100, int(m["n"]))
    if app.casefold() in SYSTEM_SOUND or app.casefold().split()[0] in SYSTEM_SOUND:
        return ("system_control", {"command": f"volume_{level}"})
    from ..actions.apps import canonical
    return ("app_volume", {"app": canonical(app) or app, "level": str(level)})


CONTROLS = [
    # One app's own level (Volume Mixer): “spotify volume 20”, “Spotify ka volume 30 kar do”.
    (r"(?:set\s+)?(?:the\s+)?" + APP_NAME + r"(?:'s|’s)?(?:\s+(?:ka|ki|ke|का|की|के|app|ऐप))?\s+(?:volume|आवाज़?|awaaz|sound)\s+"
     r"(?:to\s+|ko\s+|को\s+)?" + LEVEL + r"(?:\s+(?:par|pe|पर|पे))?" + DO + r"(?:\s+(?:kar|कर|karo|करो|kar do|कर दो|kardo|kar de|कर दे))?",
     app_volume),
    (r"(?:set\s+)?(?:the\s+)?(?:volume|sound)\s+(?:of|for|on|in)\s+(?:the\s+)?" + APP_NAME + r"(?:\s+app)?\s+(?:to\s+|at\s+)?" + LEVEL,
     app_volume),
    (APP_NAME + r"(?:\s+(?:ka|ki|का|की))?\s+(?:ko|को)\s+" + LEVEL + r"\s+(?:volume|आवाज़?|awaaz)\s*(?:(?:par|pe|पर|पे)\s*)?" + DO
     + r"(?:\s+(?:kar|कर|karo|करो|kar do|कर दो|kardo))?",
     app_volume),
    (r"(?:set\s+)?(?:the\s+)?(?:volume|आवाज़?|awaaz|sound)\s+(?:to\s+|ko\s+|को\s+)?(\d{1,3})\s*(?:%|percent|प्रतिशत)?(?:\s+(?:par|pe|पर|पे))?" + DO,
     lambda m: ("system_control", {"command": f"volume_{m[1]}"})),
    (r"(?:set\s+)?(?:the\s+)?brightness\s+(?:to\s+|ko\s+|को\s+)?(\d{1,3})\s*(?:%|percent)?(?:\s+(?:par|pe|पर|पे))?" + DO,
     lambda m: ("system_control", {"command": f"brightness_{m[1]}"})),
    (r"(?:turn\s+(?:the\s+)?volume\s+up|turn\s+it\s+up|(?:increase|raise)\s+(?:the\s+)?(?:volume|sound)|(?:the\s+)?volume\s+(?:up|increase|badhao|badha|बढ़ाओ|बढ़ा)|louder|(?:volume|awaaz|आवाज़?|sound)\s+(?:badhao|badha|tez|zyada|बढ़ाओ|बढ़ा|तेज़?|ज़्यादा)|(?:awaaz|आवाज़?)\s+(?:thodi\s+|थोड़ी\s+)?(?:badhao|tez|बढ़ाओ|तेज़?))" + DO,
     lambda m: ("system_control", {"command": "volume_up"})),
    (r"(?:turn\s+(?:the\s+)?volume\s+down|turn\s+it\s+down|(?:decrease|lower|reduce)\s+(?:the\s+)?(?:volume|sound)|(?:the\s+)?volume\s+(?:down|decrease|kam|कम|ghatao|घटाओ)|quieter|(?:awaaz|आवाज़?|sound)\s+(?:thodi\s+|थोड़ी\s+)?(?:kam|धीमी|धीरे|कम|ghatao|घटाओ|dheere|dheemi))" + DO,
     lambda m: ("system_control", {"command": "volume_down"})),
    (r"(?:mute|unmute|mute\s+(?:the\s+)?(?:sound|volume|audio|pc|laptop)|(?:sound|volume|awaaz|आवाज़?)\s+(?:off|on|band|बंद|chalu|चालू|mute|unmute))" + DO,
     lambda m: ("system_control", {"command": "mute"})),
    (r"(?:play\s+)?(?:the\s+)?next(?:\s+(?:song|track|gaana|गाना))?|skip(?:\s+(?:this|the)?\s*(?:song|track|gaana))?|(?:agla|अगला)\s+(?:gaana|गाना|song)(?:\s+(?:chalao|lagao|चलाओ|लगाओ))?",
     lambda m: ("system_control", {"command": "next_track"})),
    (r"(?:play\s+)?(?:the\s+)?(?:previous|prev|last)(?:\s+(?:song|track|gaana|गाना))|go\s+back\s+a\s+(?:song|track)|(?:pichla|पिछला)\s+(?:gaana|गाना|song)(?:\s+(?:chalao|lagao|चलाओ|लगाओ))?",
     lambda m: ("system_control", {"command": "previous_track"})),
    (r"(?:pause|resume|stop|play)(?:\s+(?:the\s+)?(?:music|song|songs|video|track|playback|media|gaana|गाना|it))?"
     r"|(?:play|पौज़?|pause|resume)\s+(?:kar\s+(?:de|do)|कर\s+(?:दे|दो)|karo|करो)(?:\s+(?:song|gaana|गाना|music)\s*(?:ko|को)?)?"
     r"|(?:song|gaana|गाना|music)\s+(?:ko\s+|को\s+)?(?:roko|रोको|ruko|रुको|pause|play|resume|chalao|चलाओ|chalu|चालू)" + DO
     + r"|(?:play|pause)\s+(?:kar\s+de|kar\s+do|कर\s+दे|कर\s+दो)\s+(?:song|gaana|गाना)\s+(?:ko|को)",
     lambda m: ("system_control", {"command": "play_pause"})),
    (r"(?:lock|लॉक)(?:\s+(?:my|the|mera|मेरा))?(?:\s+(?:pc|computer|laptop|screen|system|पीसी|लैपटॉप|स्क्रीन))?" + DO
     + r"|(?:pc|computer|laptop|screen|पीसी|लैपटॉप)\s+(?:lock|लॉक)" + DO,
     lambda m: ("system_control", {"command": "lock"})),
    (r"(?:take\s+(?:a\s+)?)?(?:screenshot|screen\s?shot|स्क्रीनशॉट)(?:\s+(?:lo|le\s+lo|le|लो|ले\s+लो|लो|lelo|लेलो|please))?" + DO,
     lambda m: ("system_control", {"command": "screenshot"})),
    (r"(?:snip|snip\s+(?:the\s+)?screen|screen\s+snip|(?:take\s+a\s+)?(?:partial|area)\s+screenshot)",
     lambda m: ("system_control", {"command": "snip"})),
    (r"(?:show|go\s+to)\s+(?:the\s+)?desktop|minimi[sz]e\s+(?:all|everything)(?:\s+windows)?|desktop\s+(?:dikhao|दिखाओ)",
     lambda m: ("system_control", {"command": "show_desktop"})),
    (r"(?:brightness\s+(?:up|badhao|बढ़ाओ|increase)|(?:increase|raise)\s+(?:the\s+)?brightness)" + DO,
     lambda m: ("system_control", {"command": "brightness_up"})),
    (r"(?:brightness\s+(?:down|kam|कम|decrease)|(?:decrease|lower|reduce)\s+(?:the\s+)?brightness)" + DO,
     lambda m: ("system_control", {"command": "brightness_down"})),
    (r"(?:shut\s?down|power\s+off|turn\s+off)(?:\s+(?:my|the))?(?:\s+(?:pc|computer|laptop|system))?" + DO
     + r"|(?:pc|computer|laptop|system|पीसी|लैपटॉप|कंप्यूटर)\s+(?:band|बंद|shutdown|shut\s+down)" + DO,
     lambda m: ("power", {"command": "shutdown"})),
    (r"(?:restart|reboot)(?:\s+(?:my|the))?(?:\s+(?:pc|computer|laptop|system))?" + DO
     + r"|(?:pc|computer|laptop|पीसी|लैपटॉप)\s+(?:restart|रीस्टार्ट)" + DO,
     lambda m: ("power", {"command": "restart"})),
    (r"(?:put\s+(?:the\s+)?(?:pc|computer|laptop)\s+to\s+sleep|sleep\s+(?:mode|the\s+(?:pc|computer|laptop))|(?:pc|computer|laptop)\s+(?:ko\s+)?sleep(?:\s+mode)?(?:\s+(?:me|mein|में))?)" + DO,
     lambda m: ("power", {"command": "sleep"})),
    (r"(?:check|show|tell\s+me)\s+(?:the\s+|my\s+)?battery(?:\s+(?:status|level|percentage))?"
     r"|(?:what(?:'s|\s+is)\s+(?:the\s+|my\s+)?)?battery(?:\s+(?:status|level|percentage|life))?(?:\s+(?:left|now))?"
     r"|how\s+much\s+battery(?:\s+(?:is\s+)?(?:left|remaining|do\s+i\s+have))?"
     r"|(?:battery|बैटरी)\s+(?:kitni|kitna|कितनी|कितना)(?:\s+(?:bachi|बची|hai|है))*"
     r"|(?:(?:laptop[- ]?இல்|லேப்டாப்பில்)\s+)?எவ்வளவு\s+(?:battery|பேட்டரி)\s+(?:இருக்கு|இருக்கிறது)",
     lambda m: ("system_control", {"command": "battery"})),
    (r"(?:turn\s+on|enable|switch\s+to|set|use|activate|put\s+on)\s+(?:the\s+)?dark\s+(?:mode|theme)"
     r"|turn\s+off\s+(?:the\s+)?light\s+(?:mode|theme)"
     r"|(?:dark|डार्क)\s+(?:mode|theme|मोड)(?:\s+(?:on|ऑन))?" + DO + r"|(?:dark|डार्क)\s+(?:mode|मोड)\s+(?:laga\s+do|lagao|लगाओ|लगा\s+दो|chalu\s+karo)",
     lambda m: ("system_control", {"command": "dark_mode"})),
    (r"(?:turn\s+on|enable|switch\s+to|set|use|activate|put\s+on)\s+(?:the\s+)?light\s+(?:mode|theme)"
     r"|turn\s+off\s+(?:the\s+)?dark\s+(?:mode|theme)|(?:dark|डार्क)\s+(?:mode|मोड)\s+(?:off|band|बंद|hatao|हटाओ)" + DO
     + r"|(?:light|लाइट)\s+(?:mode|theme|मोड)(?:\s+(?:on|ऑन))?" + DO,
     lambda m: ("system_control", {"command": "light_mode"})),
    (r"(?:sign|log)\s?(?:out|off)" + DO,
     lambda m: ("power", {"command": "sign_out"})),
    (r"(?:close|quit|exit|band\s+karo)\s+(?:the\s+)?(.+?)(?:\s+app)?" 
     r"|(.+?)\s+(?:band\s+karo|band\s+kar\s+do|band\s+kar\s+de|बंद\s+करो|बंद\s+कर\s+दो|बंद\s+कर\s+दे|close\s+karo|close\s+kar\s+do)",
     lambda m: ("close_app", {"name": canonical(m[1] or m[2])})),
]


# Browser, window, keyboard and file commands understood without the planner.
BRS = r"(?:chrome|edge|firefox|brave|opera)"
DO2 = r"(?:\s+(?:karo|kar do|kar de|kar|kare|karein|करो|कर दो|कर दे|करें|कर|please))?"
THIS = {"", "this", "it", "that", "window", "this window", "the window", "current window", "the current window",
        "screen", "this screen", "current screen", "page", "this page", "app", "this app",
        "yeh", "ye", "isko", "ise", "इसको", "इसे", "ये", "यह"}


def site_name(words):
    """“यूट्यूब म्यूजिक” → “youtube music”: tab titles are in English."""
    if not re.search(r"[ऀ-ॿ]", words):
        return words
    from .script import to_roman
    common = {"म्यूजिक": "music", "म्यूज़िक": "music", "मेल": "mail", "वेब": "web", "मैप्स": "maps", "ड्राइव": "drive",
              "न्यूज़": "news", "न्यूज": "news", "शॉर्ट्स": "shorts", "स्टूडियो": "studio"}
    named = [common.get(w) or canonical(w) for w in words.split()]
    return " ".join(to_roman(w) if re.search(r"[ऀ-ॿ]", w) else w for w in named)


def tab(command, target=None, browser=None):
    return ("browser_control", {"command": command, "target": site_name((target or "").strip()),
                                "browser": (browser or "").casefold()})


def win(command, m):
    target = (m.groupdict().get("t") or "").strip()
    target = re.sub(r"^(?:the|my|this)\s+|\s+(?:window|app)$", "", target, flags=re.I)
    if target.casefold() in ("all", "everything", "all windows", "sab", "सब"):
        return ("system_control", {"command": "show_desktop"}) if command == "minimize" else None
    others = re.fullmatch(r"(?:all\s+)?(?:the\s+)?other\s+windows|everything\s+else|(?:baaki|baki|बाकी)(?:\s+(?:sab|sabhi|saari|sari|saare|sare|सब|सभी|सारी|सारे))?"
                          r"(?:\s+(?:windows?|विंडो|विंडोज़?|विंडोस))?(?:\s+except\s+(?P<keep>.+))?", target, re.I)
    if others and command == "minimize":
        return ("window_control", {"command": "minimize_others", "target": canonical(others["keep"] or "")})
    return ("window_control", {"command": command, "target": "" if target.casefold() in THIS else canonical(target)})


EXTS = {"pdf": "pdf", "docx": "docx", "doc": "doc", "ppt": "ppt", "pptx": "pptx", "presentation": "ppt",
        "powerpoint": "ppt", "excel": "xls", "spreadsheet": "xls", "sheet": "xls", "xlsx": "xlsx", "csv": "csv",
        "word": "doc", "text": "txt", "txt": "txt"}


def file_step(m):
    name, kind = m["t"].strip(), m["k"].casefold()
    if name.casefold() in ("the", "my", "up", "a", "an", "up the", "new", "a new"):
        return None
    folder = kind in ("folder", "फ़ोल्डर", "फोल्डर", "directory")
    if folder and (place(name + " folder") or place(name)):
        return ("open_app", {"name": name + " folder" if place(name + " folder") else name})
    kind_word = kind.split()[0]
    if kind_word in EXTS:
        name = f"{name} {EXTS[kind_word]}"
    return ("open_file", {"name": name, "kind": "folder" if folder else "file"})


def chained(text):
    """True when a later command follows: “type hi and press enter”."""
    return bool(re.search(r"[\s,]+" + CONNECT + r"\s+" + ACTION + r"\b", text, re.I))


def keys_step(m):
    return None if chained(m["t"]) else ("press_keys", {"keys": m["t"]})


def type_step(m):
    if chained(m["t"]):
        return None
    text = m["t"].strip().strip("\"'“”")
    if re.search(r"\b(?:letter|essay|email|mail|application|paragraph|poem|story|summary|article|about|in word|in notepad)\b",
                 text, re.I):
        return None  # Writing something new: the planner composes it.
    return ("type_text", {"text": text})


JARVIS = [
    # “side by side”, “split screen”, “is tab ko chhota karke side mein ek aur tab kholo”
    (r"(?:open\s+)?(?:a\s+)?(?:new\s+)?(?:tab|window|टैब)?\s*(?:side\s+by\s+side|split\s*screen|split\s+view)"
     r"(?:\s+(?:in|on)\s+(?P<b>" + BRS + r"))?(?:\s+(?:kar\s+do|karo|करो|कर\s+दो|mode))?"
     r"|(?:(?:is|iss|this|इस|ये)\s+(?:tab|window|टैब|विंडो)\s+(?:ko|को)\s+(?:minimi[sz]e|chhota|छोटा|half|आधा)\s+"
     r"(?:kar\s*(?:ke|do|de|dein|dena)?|करके|कर\s*(?:के|दो|दे|दें)?)\s*(?:,\s*)?(?:and|aur|और)?\s*)?"
     r"(?:side|साइड|bagal|बगल)\s+(?:me|mein|में|pe|पे|par|पर)\s+(?:ek\s+aur|एक\s+और|another|one\s+more|ek|एक|naya|नया)\s+"
     r"(?:tab|window|टैब|विंडो)(?:\s+(?:ko\s+|को\s+)?(?:minimi[sz]e|chhota|छोटा)\s+(?:kar\s*ke|karke|करके|कर\s*के))?"
     r"\s+(?:kholo|khol\s+do|kholen|kholein|khole|खोलो|खोलें|खोल\s+दो|खोल\s+दें|open\s+(?:karo|kar\s+do|करो|कर\s+दो))",
     lambda m: tab("split", browser=m.groupdict().get("b"))),
    # “song बंद कर”, “gaana band karo”: stop what's playing, never close an app named “gaana”
    (r"(?:(?:ye|yeh|this|the|current|ये|यह)\s+)?(?:song|songs|gaana|gana|gaane|गाना|गाने|music|म्यूजिक|म्यूज़िक|sangeet)\s+"
     r"(?:band|बंद)" + DO2, lambda m: ("system_control", {"command": "stop_media"})),
    # tabs
    (r"(?:open\s+)?(?:a\s+)?new\s+tab(?:\s+(?:in|on)\s+(?P<b>" + BRS + r"))?", lambda m: tab("new_tab", browser=m["b"])),
    (r"(?:naya|नया)\s+(?:tab|टैब)(?:\s+(?:kholo|खोलो|khol do|खोल दो|open\s+(?:karo|करो)))?", lambda m: tab("new_tab")),
    (r"(?:open\s+)?(?:an?\s+)?(?:incognito|private|inprivate)(?:\s+(?:window|tab|mode))?(?:\s+(?:in|on)\s+(?P<b>" + BRS + r"))?",
     lambda m: tab("incognito", browser=m["b"])),
    (r"(?:open\s+)?(?:an?\s+)?(?P<b>" + BRS + r")(?:\s+(?:in|mein|में|me))?\s+(?:an?\s+)?(?:incognito|private|inprivate)"
     r"(?:\s+(?:window|tab|mode))?(?:\s+(?:kholo|खोलो|open\s+(?:karo|करो)))?", lambda m: tab("incognito", browser=m["b"])),
    (r"(?:incognito|इनकॉग्निटो)(?:\s+(?:mode|window|मोड))?\s+(?:kholo|खोलो|open\s+(?:karo|करो))", lambda m: tab("incognito")),
    (r"(?:open\s+)?(?:a\s+)?new\s+(?:browser\s+)?window(?:\s+(?:in|on)\s+(?P<b>" + BRS + r"))?",
     lambda m: tab("new_window", browser=m["b"])),
    # “Chrome पर YouTube Music बंद कर”, “close YouTube Music in Chrome”: a tab, never the whole browser.
    (r"(?P<b>" + BRS + r"|क्रोम|एज|ब्रेव|फायरफॉक्स)\s+(?:pe|par|pr|mein|me|ka|ki|ke|wala|पर|पे|में|का|की|के)\s+(?:se\s+|से\s+)?"
     r"(?P<t>.+?)(?:\s+(?:wala|wali|wale|ka|ki|ke|वाला|वाली|वाले|का|की|के))?(?:\s+(?:tabs?|टैब))?\s+(?:band|बंद|close|hatao|हटाओ)"
     r"(?:\s+(?:karo|kar\s+do|kar\s+de|kare|karein|kar|करो|कर\s+दो|कर\s+दे|करें|कर|please))?",
     lambda m: tab("close_tab", site_name(m["t"]), {"क्रोम": "chrome", "एज": "edge", "ब्रेव": "brave", "फायरफॉक्स": "firefox"}.get(m["b"], m["b"]))),
    (r"close\s+(?:the\s+)?(?P<t>.+?)(?:\s+tab)?\s+(?:in|on|from)\s+(?P<b>" + BRS + r")",
     lambda m: tab("close_tab", m["t"], m["b"])),
    (r"close\s+(?:all\s+|every\s+)?(?:the\s+)?(?:other\s+)?tabs?\s+(?:except|but|other\s+than|apart\s+from)\s+(?:the\s+|my\s+)?(?P<t>.+?)(?:\s+tabs?)?"
     r"|(?P<k>.+?)\s+(?:ko|को|wala|वाला|tab|टैब)?\s*(?:chhod\s*(?:ke|kar)|छोड़\s*(?:के|कर)|ke\s+alawa|के\s+अलावा|ke\s+siva|के\s+सिवा)\s+"
     r"(?:baaki\s+|बाकी\s+)?(?:saare|sare|sab|सारे|सब|all)(?:\s+(?:ke\s+|के\s+)?(?:tabs?|टैब))?\s+(?:band|बंद|close)" + DO2,
     lambda m: tab("close_other_tabs", m["t"] or m["k"])),
    (r"close\s+(?:all\s+)?(?:the\s+)?other\s+tabs|(?:baaki|बाकी)\s+(?:sab\s+|सब\s+)?(?:tabs?|टैब)\s+(?:band|बंद)" + DO2,
     lambda m: tab("close_other_tabs")),
    (r"close\s+(?:this|the\s+current|current|the|my)?\s*tab|(?:yeh|ye|is|this|ये|यह|इस)?\s*(?:tab|टैब)\s+(?:band|बंद|close)" + DO2,
     lambda m: tab("close_tab")),
    (r"close\s+(?:the\s+|all\s+(?:the\s+)?|my\s+)?(?P<t>.+?)\s+tabs?", lambda m: tab("close_tab", m["t"])),
    (r"(?P<t>.+?)(?:\s+(?:wala|wali|wale|ka|ki|ke|वाला|वाली|वाले|का|की|के))?\s+(?:tabs?|टैब)\s+(?:band|बंद|close)" + DO2,
     lambda m: tab("close_tab", m["t"])),
    (r"(?:switch|go|move|jump)\s+(?:back\s+)?to\s+(?:the\s+|my\s+)?(?P<t>.+?)\s+tab", lambda m: tab("switch_tab", m["t"])),
    (r"(?:open|show)\s+(?:the\s+|my\s+)?(?P<t>.+?)\s+tab", lambda m: tab("switch_tab", m["t"])),
    (r"(?P<t>.+?)(?:\s+(?:wala|wali|वाला|वाली))?\s+(?:tab|टैब)\s+(?:pe|par|पर|पे)\s+(?:jao|जाओ|chalo|चलो|switch\s+karo)",
     lambda m: tab("switch_tab", m["t"])),
    (r"(?:go\s+to\s+(?:the\s+)?)?next\s+tab|(?:agla|अगला)\s+(?:tab|टैब)", lambda m: tab("next_tab")),
    (r"(?:go\s+to\s+(?:the\s+)?)?(?:previous|prev|last)\s+tab|(?:pichla|पिछला)\s+(?:tab|टैब)", lambda m: tab("previous_tab")),
    (r"(?:reopen|restore|undo\s+close|bring\s+back)\s+(?:the\s+|my\s+)?(?:last\s+)?(?:closed\s+)?tab"
     r"|(?:open\s+)?(?:the\s+)?last\s+closed\s+tab", lambda m: tab("reopen_tab")),
    (r"(?:show|list|what\s+are)\s+(?:me\s+)?(?:my\s+|the\s+|all\s+)?(?:open\s+)?tabs(?:\s+(?:are\s+)?open)?"
     r"|(?:kaun|kon|कौन)\s+(?:se|से)\s+(?:tabs?|टैब)\s+(?:khule|open|खुले)\s+(?:hain|hai|हैं|है)",
     lambda m: tab("list_tabs")),
    # page
    (r"(?:go\s+)?back(?:\s+(?:a|one)\s+page)?|previous\s+page|(?:peeche|piche|पीछे|back)\s+(?:jao|जाओ|chalo)", lambda m: tab("back")),
    (r"(?:go\s+)?forward(?:\s+(?:a|one)\s+page)?|(?:aage|आगे)\s+(?:jao|जाओ)", lambda m: tab("forward")),
    (r"(?:refresh|reload)(?:\s+(?:the|this))?(?:\s+(?:page|tab|site|website))?|(?:page\s+|पेज\s+)?(?:refresh|reload|रिफ्रेश)\s+(?:karo|kar do|करो|कर दो)",
     lambda m: tab("refresh")),
    (r"scroll(?:\s+(?:it|the\s+page))?\s+down(?:\s+a\s+bit)?|(?:neeche|niche|नीचे)\s+(?:scroll\s+|स्क्रॉल\s+)?(?:karo|jao|करो|जाओ)|page\s+down",
     lambda m: tab("scroll_down")),
    (r"scroll(?:\s+(?:it|the\s+page))?\s+up(?:\s+a\s+bit)?|(?:upar|ऊपर)\s+(?:scroll\s+|स्क्रॉल\s+)?(?:karo|jao|करो|जाओ)|page\s+up",
     lambda m: tab("scroll_up")),
    (r"(?:scroll|go)\s+to\s+(?:the\s+)?top(?:\s+of\s+(?:the\s+)?page)?", lambda m: tab("top")),
    (r"(?:scroll|go)\s+to\s+(?:the\s+)?(?:bottom|end)(?:\s+of\s+(?:the\s+)?page)?", lambda m: tab("bottom")),
    (r"zoom\s+in", lambda m: tab("zoom_in")),
    (r"zoom\s+out", lambda m: tab("zoom_out")),
    (r"reset\s+(?:the\s+)?zoom|zoom\s+reset|normal\s+zoom", lambda m: tab("zoom_reset")),
    (r"(?:find|search\s+for)\s+(?P<t>.+?)\s+(?:on|in)\s+(?:this|the)\s+page", lambda m: tab("find", m["t"])),
    (r"bookmark\s+(?:this|the)?\s*(?:page|tab|site)?", lambda m: tab("bookmark")),
    (r"(?:open|show)\s+(?:my\s+|the\s+)?(?:browser\s+|chrome\s+)?history", lambda m: tab("history")),
    (r"(?:open|show)\s+(?:my\s+|the\s+)?(?:browser|chrome)\s+downloads", lambda m: tab("downloads")),
    (r"(?:go\s+|make\s+(?:it\s+)?)?full\s?screen(?:\s+mode)?", lambda m: tab("fullscreen")),
    # windows
    (r"minimi[sz]e(?:\s+(?P<t>.+))?", lambda m: win("minimize", m)),
    (r"(?P<t>.+?)\s+(?:minimi[sz]e|chhota|छोटा|मिनिमाइज़?)" + DO2, lambda m: win("minimize", m)),
    (r"maximi[sz]e(?:\s+(?P<t>.+))?", lambda m: win("maximize", m)),
    (r"(?P<t>.+?)\s+(?:maximi[sz]e|bada|बड़ा|मैक्सिमाइज़?)" + DO2, lambda m: win("maximize", m)),
    (r"restore(?:\s+(?P<t>.+))?", lambda m: win("restore", m)),
    (r"switch\s+(?:back\s+)?to\s+(?!(?:the\s+)?(?:dark|light)\s+(?:mode|theme))(?:the\s+|my\s+)?(?P<t>.+)", lambda m: win("focus", m)),
    (r"(?:go|jump|move)\s+(?:back\s+)?to\s+(?:the\s+|my\s+)?(?P<t>.+?)\s+(?:window|app)", lambda m: win("focus", m)),
    (r"(?P<t>.+?)\s+(?:pe|par|पर|पे)\s+switch\s+(?:karo|kar do|करो)", lambda m: win("focus", m)),
    (r"snap\s+(?P<t>.+?)\s+(?:to\s+(?:the\s+)?)?left", lambda m: win("snap_left", m)),
    (r"snap\s+(?P<t>.+?)\s+(?:to\s+(?:the\s+)?)?right", lambda m: win("snap_right", m)),
    (r"close\s+(?:this|the|current|the\s+current)\s+window|(?:yeh|ye|ये|यह)\s+window\s+(?:band|बंद)" + DO2,
     lambda m: ("window_control", {"command": "close", "target": ""})),
    # keyboard
    (r"press\s+(?P<t>.+)", keys_step),
    (r"(?P<t>.+?)\s+(?:dabao|दबाओ|press\s+(?:karo|करो|kar do))", keys_step),
    (r"(?:select\s+all|sab\s+select\s+karo|सब\s+सेलेक्ट\s+करो)", lambda m: ("press_keys", {"keys": "ctrl+a"})),
    (r"copy(?:\s+(?:this|that|it|karo|करो))?|कॉपी\s+करो", lambda m: ("press_keys", {"keys": "ctrl+c"})),
    (r"paste(?:\s+(?:it|here|this|karo|करो))?|पेस्ट\s+करो", lambda m: ("press_keys", {"keys": "ctrl+v"})),
    (r"cut(?:\s+(?:this|that|it))?", lambda m: ("press_keys", {"keys": "ctrl+x"})),
    (r"undo(?:\s+(?:that|it|this|karo|करो))?", lambda m: ("press_keys", {"keys": "ctrl+z"})),
    (r"redo(?:\s+(?:that|it))?", lambda m: ("press_keys", {"keys": "ctrl+y"})),
    (r"save\s+as", lambda m: ("press_keys", {"keys": "ctrl+shift+s"})),
    (r"save(?:\s+(?:this|it|the\s+file|the\s+document|my\s+work|karo|करो))?|(?:सेव|save)\s+(?:करो|कर\s+दो|karo|kar\s+do)",
     lambda m: ("press_keys", {"keys": "ctrl+s"})),
    (r"type\s+(?:out\s+)?(?P<t>.+)", type_step),
    (r"(?P<t>.+?)\s+(?:type|टाइप)\s+(?:karo|kar do|करो|कर दो)", type_step),
    # files
    (r"open\s+(?:the\s+)?(?:file|folder)\s+(?:named|called)\s+(?P<t>.+)", lambda m: (
        "open_file", {"name": m["t"], "kind": "folder" if "folder" in m[0].casefold() else "file"})),
    (r"open\s+(?:my\s+|the\s+)?(?P<t>.+?)\s+(?P<k>file|pdf|docx?|pptx?|presentation|powerpoint|spreadsheet|excel(?:\s+(?:file|sheet))?|sheet|xlsx|csv|word\s+(?:file|document)|text\s+file|document|folder|directory)",
     file_step),
    (r"(?:(?:मेरी|मेरा|meri|mera)\s+)?(?P<t>.+?)(?:\s+(?:wali|wala|वाली|वाला))?\s+(?P<k>file|फ़ाइल|फाइल|folder|फ़ोल्डर|फोल्डर|pdf)\s+"
     r"(?:kholo|खोलो|khol do|खोल दो|open\s+(?:karo|करो))", file_step),
]


def control(text):
    text = re.sub(rf"^(?:(?:hey|ok|okay|हे|हाय|हेलो)\s+)?(?:{ASSISTANT}[,\s]+)?(?:please\s+|yaar\s+|यार\s+|zara\s+|ज़रा\s+|jara\s+|can\s+you\s+|could\s+you\s+)*", "", text.strip(), flags=re.I)
    text = re.sub(r"[\s,]*(?:please|plz|yaar|यार|na|ना)$", "", text.rstrip("।.!? "), flags=re.I)
    text = re.sub(r"\s+(?:thoda|thodi|thora|थोड़ा|थोड़ी|a bit|a little|zara|ज़रा)(?=\s)", "", text, flags=re.I)
    for pattern, build in ([] if chained(text) else JARVIS):
        match = re.fullmatch(pattern, text, re.I)
        if match:
            step = build(match)
            if step:
                return make(step)
    for pattern, build in CONTROLS:
        match = re.fullmatch(pattern, text, re.I)
        if match:
            step = build(match)
            if step[0] == "close_app" and (not step[1]["name"] or len(step[1]["name"]) > 60
                                           or step[1]["name"].casefold() in THIS
                                           or re.search(r"\b(?:all|every|everything|and|then|except|tabs?)\b", step[1]["name"], re.I)):
                return None
            return make(step)
    return None


FIND = (r"(?:खोजो|ढूंढो|ढूँढो|ढूंढ दो|ढूंढ के दो|निकालो|निकाल दो|निकाल के दिखाओ|dhundo|dhoondo|dhundho|nikalo|nikal do|"
        r"search\s+(?:करो|कर दो|karo|kar do|kar de)|सर्च\s+(?:करो|कर दो)|dikhao|दिखाओ|दिखा दो|find|search|lagao|लगाओ)")
HERE = r"(?:उस\s*में|उसमे|उस\s*पर|उस\s*पे|usme|usmein|us\s+me|us\s+pe|इस\s*में|isme|in\s+it|there|on\s+it|wahan|वहाँ|वहां)"
OPEN = r"(?:open\s+(?:करो|कर दो|karo|kar do|kar ke|करके|कर के)|खोलो|खोल दो|खोल के|खोलकर|kholo|khol do|khol ke|kholkar|पे जाओ|पर जाओ|pe jao|par jao)"


def site_find(text):
    """“Chrome open करो, उस में Instagram open करो, उस में X reel निकालो” searches X on Instagram."""
    browser, site, query = None, None, None
    parts = [p for p in re.split(r"\s*[,.।;]\s*|\s+(?:और|aur|and then|and|then|फिर|phir)\s+", text) if p.strip()]
    for part in parts:
        part = re.sub(r"^" + HERE + r"\s+", "", part.strip(), flags=re.I)
        # “Instagram open करो Chrome के through”, “Chrome में Instagram खोलो”, “open Instagram in Chrome”
        via = (re.fullmatch(r"(?:open\s+)?(?P<s>.+?)(?:\s+" + OPEN + r")?\s+(?P<b>chrome|edge|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव)\s+"
                            r"(?:के\s+through|के\s+ज़?रिए|के\s+द्वारा|से|में|पे|पर|se|mein|me|pe|par|through|via|ke\s+through)"
                            r"(?:\s+" + OPEN + r")?", part, re.I)
               or re.fullmatch(r"(?:open\s+)?(?P<s>.+?)\s+(?:in|on|through|via|using)\s+(?P<b>chrome|edge|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव)", part, re.I)
               or re.fullmatch(r"(?P<b>chrome|edge|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव)\s+(?:में|पे|पर|mein|pe|par|ke\s+through|के\s+through)\s+(?P<s>.+?)\s+" + OPEN, part, re.I))
        if via and canonical(via["s"]) in SEARCH:
            browser, site = canonical(via["b"]), canonical(via["s"])
            continue
        opened = (re.fullmatch(r"(?:open|go to|visit|खोलो)\s+(.+)", part, re.I)
                  or re.fullmatch(r"(.+?)\s+" + OPEN, part, re.I))
        found = (re.fullmatch(r"(?P<q>.+?)\s+(?:(?:वाली|वाला|वाले|wali|wala|wale)\s+)?"
                              r"(?:(?:reels?|रील्?स?|videos?|वीडियो|posts?|पोस्ट|photos?|फोटो|account|profile|page|पेज)\s+)?" + FIND, part, re.I)
                 or re.fullmatch(r"(?:search|find|look\s+for|look\s+up)\s+(?:for\s+)?(?P<q>.+?)(?:\s+(?:reels?|videos?|posts?))?", part, re.I))
        if opened and not found:
            name = canonical(opened[1])
            if name in BROWSER_NAMES:
                browser = name
            elif name in SEARCH:
                site = name
            else:
                return None
        elif found and site and query is None:
            query = found["q"].strip()
        elif re.fullmatch(r"(?:\S+\s+)?(?:है|hai|h)(?:\s+" + HERE + r")?", part, re.I):
            continue  # filler such as “Instagram है इसमें”
        else:
            return None
    if not (site and query):
        return None
    return make(*([("open_app", {"name": browser})] if browser else []),
                ("web_search", {"engine": site, "query": query}))


PRONOUN = (r"(?:it|that|this|this\s+one|that\s+one|isko|isse|ise|use|usko|isey|usey|इसे|इसको|उसे|उसको|ये|यह|वो|wo|woh)")
VERBS = {"close": "close", "band": "close", "बंद": "close", "quit": "close", "exit": "close",
         "minimize": "minimize", "minimise": "minimize", "chhota": "minimize", "छोटा": "minimize",
         "maximize": "maximize", "maximise": "maximize", "bada": "maximize", "बड़ा": "maximize",
         "switch to": "switch to", "restore": "restore", "open": "switch to"}


def last_target(context):
    """What “it” refers to: the latest app, tab or window Planet opened."""
    for item in reversed(context or []):
        for name, args, result in reversed(item.get("did", [])):
            if result in ("skipped", "failed", "cancelled", "pending"):
                continue
            if name == "open_app":
                return "tab" if canonical(args["name"]) in SITES else canonical(args["name"])
            if name in ("open_website", "web_search", "play_music", "whatsapp_chat", "draft_whatsapp"):
                return "tab"
            if name == "browser_control" and args.get("command") in ("new_tab", "switch_tab", "incognito", "new_window"):
                return "tab"
            if name in ("open_file", "create_file"):
                return "window"
            if name == "window_control" and args.get("target"):
                return canonical(args["target"])
    return None


def refer(text, context):
    """Rewrite “close it” / “isko band karo” using what Planet just did."""
    cleaned = clean(text)
    match = (re.fullmatch(r"(?P<v>close|quit|exit|minimi[sz]e|maximi[sz]e|switch\s+to|restore)\s+" + PRONOUN, cleaned, re.I)
             or re.fullmatch(PRONOUN + r"\s+(?P<v>band|बंद|close|minimi[sz]e|chhota|छोटा|maximi[sz]e|bada|बड़ा)"
                             r"(?:\s+(?:karo|kar\s+do|kar\s+de|करो|कर\s+दो|कर\s+दे))?", cleaned, re.I))
    if not match:
        return text
    verb = VERBS.get(re.sub(r"\s+", " ", match["v"].casefold()), "close")
    target = last_target(context)
    if not target:
        return text
    if target == "tab":
        return {"close": "close this tab", "minimize": "minimize this window", "maximize": "maximize this window",
                "switch to": "switch to this window", "restore": "restore this window"}[verb]
    if target == "window":
        return verb + " this window"
    return f"{verb} {target}"


BROWSER = (r"(?:google\s+|microsoft\s+|mozilla\s+)?(?P<b>chrome|edge|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव)"
           r"(?:\s+browser)?")
WEB_STEPS = ("open_app", "open_website", "web_search", "play_music", "whatsapp_chat", "draft_whatsapp", "browser_control")


def browser_first(text):
    """“On Chrome, …”, “Chrome pe …”, “open Edge and …”: the rest happens in that browser."""
    joint = r"(?:\s*[,:]\s*(?:" + CONNECT + r"\s+)?|\s+" + CONNECT + r"\s+)"
    match = (re.fullmatch(r"(?:on|in|using|with|via|through|inside)\s+" + BROWSER + r"\s*[,:]?\s+(?P<rest>.+)", text, re.I)
             or re.fullmatch(r"(?:open|launch|start|go\s+to)\s+" + BROWSER + joint + r"(?P<rest>.+)", text, re.I)
             or re.fullmatch(BROWSER + r"(?:\s+" + SERVICE_OPEN + r"|\s+kholna|\s+खोलना)?(?:" + joint + r"|\s+(?:pe|par|mein|me|में|पर|पे)\s+)"
                             r"(?P<rest>.+)", text, re.I)
             or re.fullmatch(BROWSER + r"\s+(?:khol\s*ke|kholkar|khol\s*kar|खोल\s*के|खोलकर|खोल\s*कर|open\s+(?:kar\s*ke|karke|करके|कर\s*के))"
                             r"\s+(?P<rest>.+)", text, re.I))
    if not match:
        return None
    browser = canonical(match["b"])
    rest = re.sub(r"^" + HERE + r"(?:\s+(?:pe|par|pr|पर|पे))?\s+", "", match["rest"], flags=re.I)
    plan = local_plan(rest)
    if not plan:
        return None
    steps = [(s["name"], dict(s["args"])) for s in plan["actions"]]
    if not all(name in WEB_STEPS for name, _ in steps):
        return None
    opened = re.match(r"(?:open|launch|start|go\s+to)\s|\S+(?:\s+browser)?\s+(?:kholo|khol|खोल|open\s)", text, re.I)
    if all(name == "browser_control" for name, _ in steps) and not opened:
        for _, args in steps:
            args["browser"] = args.get("browser") or browser
        return make(*steps)
    if steps[0][0] == "open_app" and canonical(steps[0][1]["name"]) == browser:
        return plan
    return make(("open_app", {"name": browser}), *steps)


COPIED = (r"(?:what\s+i(?:'ve|\s+have)?\s+(?:just\s+)?copied|(?:the\s+|this\s+)?copied\s+text|(?:my\s+|the\s+)?clipboard"
          r"(?:\s+text)?|this\s+text|selected\s+text)")


def copied(text):
    """“Search what I copied” searches the clipboard text."""
    match = (re.fullmatch(r"(?:search|google|look\s+up)\s+(?:for\s+)?" + COPIED + r"(?:\s+on\s+(?P<e>\S+(?:\s\S+)?))?", text, re.I)
             or re.fullmatch(r"(?:copied\s+text|clipboard(?:\s+(?:wala|ka|वाला|का))?(?:\s+text)?|jo\s+copy\s+kiya\s+(?:hai|h)"
                             r"(?:\s+(?:use|usko|wo|वो|उसे))?)\s+(?:(?P<f>google|youtube)\s+(?:pe|par|पर|पे)\s+)?"
                             r"(?:search|google|सर्च)\s+(?:karo|kar\s+do|करो|कर\s+दो)", text, re.I))
    if not match:
        return None
    try:
        import win32clipboard
        win32clipboard.OpenClipboard()
        try:
            value = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()
    except Exception:  # noqa: BLE001 - empty clipboard, an image, or the clipboard is busy
        value = ""
    query = " ".join(str(value).split())[:300]
    if not query:
        return make(("answer", {"text": "Your clipboard has no text. Copy some text first, then ask again.",
                                "language": "en"}))
    engine = canonical(match.groupdict().get("e") or match.groupdict().get("f") or "google")
    return make(("web_search", {"engine": engine if engine in SEARCH and engine != "google" else "Google", "query": query}))


# ---------------------------------------------------------------- new folders and files

MAKE = (r"(?:(?:create|make|क्रिएट|मेक)\s+(?:karo|kar\s+do|kar\s+de|kardo|करो|कर\s+दो|कर\s+दे)|make|create|generate|add|"
        r"bana\s+(?:do|de|dijiye|dena|lo)|banado|banao|banaiye|banaye|banaen|banana|bnao|bna\s+do|bana|"
        r"बना\s*(?:दो|दे|दीजिए|लो|देना)|बनाओ|बनाइए|बनाइये|बनाएं|बनाएँ|बनाना|बना)")
FOLDER_WORD = r"(?:folder|directory|फोल्डर|फ़ोल्डर)"
FILE_KIND = (r"(?:(?:ms\s+|microsoft\s+)?word|excel|power\s*point|ppt|pptx|docx|xlsx|txt|text|notepad|python|py|html|"
             r"markdown|md|csv|json|javascript|js|css|टेक्स्ट|वर्ड|एक्सेल)\s+(?:file|document|doc|sheet|फाइल|फ़ाइल)"
             r"|text\s+document|word\s+document|excel\s+sheet|txt|docx|xlsx|pptx|spreadsheet|presentation|powerpoint|"
             r"file|फाइल|फ़ाइल|document")
EXT = r"(?:txt|docx|xlsx|pptx|py|html|md|csv|json|js|css)"
PLACE_W = (r"(?:desktop|desk\s+top|डेस्कटॉप|डेस्कटॉप|डेस्कटोप|documents?|डॉक्यूमेंट्स?|downloads?|डाउनलोड्स?|"
           r"pictures|photos|music|videos|home)")
THAT_W = (r"(?:the\s+(?:new\s+|same\s+)?folder|that\s+(?:new\s+)?folder|this\s+(?:new\s+)?folder|"
          r"same\s+folder|new\s+folder|that|this|it|there)")  # longest first: “in that folder”, not “in that”
POST = r"(?:pe|par|mein|me|में|पर|पे|ke\s+andar|के\s+अंदर)"
WHERE_RULES = [
    (r"(?<!\S)(?:on|in|at|inside|into|to)\s+(?:the\s+|my\s+)?(?P<d>[a-z])\s*(?::|\s+drive)(?!\S)", "d"),
    (r"(?<!\S)(?P<d>[a-z])\s*(?::|\s+drive)\s+" + POST + r"(?!\S)", "d"),
    (r"(?<!\S)(?:on|in|at|inside|into|within|to|under)\s+(?:the\s+|my\s+)?(?P<p>" + PLACE_W + r")(?:\s+(?:folder|screen))?(?!\S)", "p"),
    (r"(?<!\S)(?:inside|in|into|within|under)\s+(?:of\s+)?" + THAT_W + r"(?!\S)", "that"),
    (r"(?<!\S)(?:inside|in|into|within)\s+(?:the\s+|my\s+)?(?P<n>[^\s,]+(?:\s+[^\s,]+)?)\s+folder(?!\S)", "n"),
    (r"(?<!\S)(?P<p>" + PLACE_W + r")\s+" + POST + r"(?!\S)", "p"),
    (r"(?<!\S)(?:(?:us|is|उस|इस|usi|उसी)\s+" + FOLDER_WORD + r"\s+" + POST + r"|usme|usmein|usmai|isme|ismein|"
     r"uske\s+andar|iske\s+andar|उसमें|उसमे|इसमें|इसमे|उसके\s+अंदर|इसके\s+अंदर|wahan|waha|वहाँ|वहां)(?!\S)", "that"),
    (r"(?<!\S)(?P<n>\S+)\s+" + FOLDER_WORD + r"\s+(?:mein|me|में|ke\s+andar|के\s+अंदर)(?!\S)", "n"),
    (r"(?<!\S)(?:inside|andar|अंदर)$", "that"),
]
NAMED = r"(?:named|called|titled|name(?:d)?\s+as|with\s+(?:the\s+)?name|by\s+(?:the\s+)?name|naam(?:\s+hai)?|नाम)"
FILLER = {"a", "an", "one", "new", "naya", "nayi", "naye", "नया", "नई", "नए", "empty", "blank", "khali", "खाली", "ek",
          "एक", "the", "my", "also", "another", "too", "bhi", "भी", "hai", "है", "just", "fresh", "plain", "simple",
          "mujhe", "मुझे", "mere", "mera", "मेरे", "मेरा", "liye", "लिए", "please"}
STOP = re.compile(r"(?<!\S)(?:with|containing|having|saying|says|write|written|writing|type|typed|likh\S*|लिख\S*|jisme|"
                  r"जिसमें|jis|open|kholo|खोलो|and|aur|और|in|on|at|for|about|of|to|from|inside|that|it|this|there|then|"
                  r"phir|ka|ki|ke|का|की|के|me|mein|में|par|pe|पर|पे|se|से|folder|file|फाइल|फ़ाइल|फोल्डर|and|or|but|"
                  r"is|are|was|be|kar\w*|कर\S*|do|दो|karna|wala|wali|वाला|वाली)(?!\S)", re.I)
HINDI_KIND = {"टेक्स्ट": "text", "वर्ड": "word", "एक्सेल": "excel", "फाइल": "file", "फ़ाइल": "file"}


def create_clause(part, need_verb):
    """One “make a folder on the desktop” / “usme txt file banao” → (action, args), or None."""
    part = " ".join(part.split())
    verb = re.search(r"(?<!\S)" + MAKE + r"(?!\S)", part, re.I)
    if verb:
        part = (part[:verb.start()] + " " + part[verb.end():]).strip()
    elif re.match(r"new\s", part, re.I):
        part = part[4:]
    elif need_verb:
        return None
    where = None
    for pattern, what in WHERE_RULES:
        while True:
            found = re.search(pattern, part, re.I)
            if not found:
                break
            if where is None:
                where = ("that folder" if what == "that" else found["d"].upper() + " drive" if what == "d" else
                         re.sub(r"\s+", " ", found["p"]).casefold() if what == "p" else found["n"])
                if what == "n" and found["n"].casefold() in FILLER:
                    where = "that folder"  # “naye folder mein”, “in the new folder”
            part = (part[:found.start()] + " " + part[found.end():]).strip()
    part = re.sub(r"\s+dot\s+(" + EXT + r")(?!\S)", r".\1", part, flags=re.I)
    name = None
    named = re.search(r"(?<!\S)" + NAMED + r"\s+(?P<n>.+)$", part, re.I)
    if named and not re.match(r"(?:ka|ki|ke|se|wala|wali|का|की|के|से|वाला|वाली)(?!\S)", named["n"], re.I):
        name, part = named["n"], part[:named.start()]
    else:
        named = re.search(r"^(?P<n>.+?)\s+(?:naam|name|नाम)\s+(?:ka|ki|ke|se|wala|wali|का|की|के|से|वाला|वाली)(?!\S)", part, re.I)
        if named:
            name, part = named["n"], part[named.end():]
            while name.split() and name.split()[0].casefold() in FILLER:
                name = name.split(None, 1)[1] if len(name.split()) > 1 else ""
    folder = re.search(r"(?<!\S)" + FOLDER_WORD + r"(?!\S)", part, re.I)
    kind = re.search(r"(?<!\S)(?:" + FILE_KIND + r")(?!\S)", part, re.I)
    extension = re.search(r"(?<!\S)\S+\." + EXT + r"(?!\S)", part if name is None else name, re.I)
    if bool(folder) + bool(kind) > 1 or not (folder or kind or extension):
        return None
    found = folder or kind
    rest = (part[:found.start()] + " " + part[found.end():]) if found else part
    words = [w for w in rest.split() if w.casefold() not in FILLER]
    if name is None:
        name = " ".join(words)
        if STOP.search(name) or len(words) > 6:
            return None
    elif words:
        return None
    name = name.strip(" ,.“”\"'")
    if len(name.split()) > 8:
        return None
    if folder:
        return ("create_folder", {"name": name, "where": where})
    kind_text = " ".join(HINDI_KIND.get(w, w) for w in (kind[0] if kind else "").casefold().split())
    return ("create_file", {"name": name, "kind": kind_text, "where": where, "content": ""})


def creates(text):
    """“Make a folder on desktop and inside that make a txt file” → create_folder, create_file."""
    if not re.search(r"(?<!\S)(?:" + MAKE + r"|new)(?!\S)", text, re.I):
        return None
    if not re.search(FOLDER_WORD + r"|(?<!\S)(?:" + FILE_KIND + r")(?!\S)|\.\s*" + EXT + r"(?!\S)|\sdot\s+" + EXT, text, re.I):
        return None
    # “a folder with a text file (inside)” makes the file in the folder
    text = re.sub(r"\s+(?:with|having|containing)\s+(?=(?:an?\s+|one\s+|ek\s+)?(?:new\s+|empty\s+|blank\s+)?(?:"
                  + FILE_KIND + "|" + FOLDER_WORD + r")(?!\S))", " and inside it ", text, flags=re.I)
    parts = [p for p in re.split(r"\s*[,;]\s*(?:" + CONNECT + r"\s+)?|\s+" + CONNECT + r"\s+", text, flags=re.I) if p.strip()]
    steps = []
    for part in parts:
        step = create_clause(part, need_verb=not steps)
        if not step:
            return None
        action, args = step
        if args["where"] is None:
            args["where"] = steps[-1][1]["where"] if steps else ""  # the same place as the one before
        steps.append((action, args))
    return make(*steps)


def office_request(text):
    """Match complete requests only. Leave compound and ambiguous ones to the planner."""
    from .timeparse import WORDS
    numbers = "|".join(w for w, v in WORDS.items() if v.isdigit())
    digest = re.fullmatch(
        rf"(?:(?:मेरी|मेरे|meri|mere|my) )?(?:(\d{{1,2}}|{numbers}) )?unread (?:e?mails?|ईमेल्स?) "
        r"(?:की|ki|का|ka) (?:summary|समरी|सारांश) (हिंदी|हिन्दी|hindi|english|अंग्रेजी) "
        r"(?:में|me|mein) (?:सुना दो|सुनाओ|suna do|sunao|बता दो|बताओ|bata do|batao)(?: ना| na)?", text, re.I)
    if not digest:
        digest = re.fullmatch(r"summari[zs]e (?:my )?(?:(\d{1,2}) )?unread e?mails? in (hindi|english)", text, re.I)
    if digest:
        count = (digest[1] or "5").casefold()
        count = int(WORDS.get(count, count))
        if count < 1:
            return None
        lang = "en" if digest[2].casefold() in ("english", "अंग्रेजी") else "hi"
        return make(("summarise_unread_emails", {"count": count, "reply_language": lang}))
    clock = rf"(\d{{1,2}}(?::\d{{2}})?|{numbers})"
    meeting = re.fullmatch(
        rf"(कल|आज|kal|aaj) (सुबह|subah|शाम|shaam) {clock}(?: बजे| baje)? (?:से|se) {clock}"
        r"(?: बजे| baje)? (?:तक|tak),? ([a-zA-Z\u0900-\u0963]+) (?:के साथ|ke saath) "
        r"([\w\u0900-\u0963 -]{1,60}) (?:की|ki) (?:meeting|मीटिंग) (?:calendar|कैलेंडर) "
        r"(?:में|mein|me) (?:डाल दो|dal do|daal do|बना दो|bana do)", text, re.I)
    if meeting:
        day, period, start, end, contact, title = meeting.groups()
        if re.search(r" (?:और|aur|and|then|फिर|phir) ", title, re.I):
            return None
        return make(("create_calendar_event", dict(title=title, attendees=[contact],
                    start=f"{day} {period} {start}", end=f"{day} {period} {end}")))


# Command words that never belong inside a name, a song or a tab title. When a quick rule swallows
# one (“play … Brave open कर … game”), the sentence was more than the rule understood: Sarvam plans it.
COMMANDISH = re.compile(
    r"(?<!\S)(?:search|open|kholo|khol|chalao|chala|band|close|then|text|message|msg|uske|usko|baad|chhod|chhodke|"
    r"karke|tab|tabs|खोलो|खोल|खोलकर|चलाओ|चला|बंद|उसके|उसको|उसपे|बाद|जो|छोड़|छोड़के|करके|"
    r"कर|करो|सारे|सर्च|ओपन|टैब|फिर)(?!\S)", re.I)
NAMED_FIELDS = {"play_music": "query", "draft_whatsapp": "to", "whatsapp_chat": "to", "browser_control": "target",
                "window_control": "target", "open_file": "name", "read_whatsapp": "who", "youtube_play": "query",
                "spotify_play": "query"}


def overreached(plan):
    for step in (plan or {}).get("actions", []):
        value = str(step["args"].get(NAMED_FIELDS.get(step["name"], ""), "") or "")
        song = step["name"] in ("play_music", "youtube_play", "spotify_play")  # titles run long
        if value and (len(COMMANDISH.findall(value)) >= 2 or not song and len(value.split()) > 8):
            return True
        if step["name"] in ("draft_whatsapp", "whatsapp_chat") and re.fullmatch(
                r"band|bandh|close|बंद|बन्द|kar|karo|कर|करो|open|kholo|खोलो|search|सर्च", value.strip(), re.I):
            return True  # “WhatsApp बंद कर” isn't a message to “बंद”
    return False


def local_plan(text):
    plan = quick_plan(text)
    return None if overreached(plan) else plan


def quick_plan(text):
    text = clean(text.strip().rstrip("।.").strip())
    draft = re.fullmatch(r"draft (?:a )?" + WHATSAPP + r"(?: message)? (?:to|for) (.{1,70}?) saying[, :]+(.+)", text, re.I)
    if draft:
        return make(("draft_whatsapp", {"to": draft[1].strip(), "body": draft[2].strip()}))
    focus = re.fullmatch(r"(\d+)\s*(?:मिनट|minutes?|min)\s+(?:का|ka)\s+(?:focus|फोकस)\s+(?:timer|टाइमर)\s+(?:लगाओ|लगा दो|lagao|laga do|set karo)",text,re.I)
    if focus and 1 <= int(focus[1]) <= 120:
        return make(("system_control", {"command": f"focus_{int(focus[1])}"}))
    level = re.fullmatch(r"((?:set )?(?:[\w.]+ ){0,3}(?:volume|brightness) (?:to )?)([a-z]+(?:[ -][a-z]+)?)\s*(?:per ?cent|%)", text, re.I)
    if level and (value := _PERCENT.get(level[2].lower().replace("-", " "))) is not None:
        text = f"{level[1]}{value}%"
    timer = re.fullmatch(r"(?:start|set) (?:a )?(?:(\d+)[ -](?:minute|min)s? (?:focus )?timer|(?:focus )?timer for (\d+) (?:minute|min)s?)",text,re.I)
    if timer and 1 <= int(timer[1] or timer[2]) <= 120:
        return make(("system_control", {"command": f"focus_{int(timer[1] or timer[2])}"}))
    if re.fullmatch(r"(?:stop|cancel) (?:the |my )?(?:focus )?timer",text,re.I):
        return make(("system_control", {"command": "cancel_timer"}))
    office = office_request(text)
    if office:
        return office
    clip = copied(text)
    if clip:
        return clip
    reading = read_request(text)
    if reading:
        return reading
    made = creates(text)
    if made:
        return made
    task = screen_task(text) or screen_goal(text)
    if task:
        return task
    folder = drive_folder(text)
    if folder:
        return folder
    first = browser_first(text)
    if first:
        return first
    played = game(text)
    if played:
        return played
    mail = open_mail(text)
    if mail:
        return mail
    event = calendar_event(text)
    if event:
        return event
    # “On Chrome, open YouTube and search X” → “open Chrome then open YouTube and search X”
    text = re.sub(r"^(?:on|in|using|with|via)\s+(chrome|edge|firefox|brave|opera)\s*[,:]?\s+(?!(?:and|then|tab)\b)",
                  r"open \1 then ", text, flags=re.I)
    # Speech-to-text sometimes adds a leading “To”: “To switch to WhatsApp”.
    text = re.sub(r"^to\s+(?=(?:switch|open|close|minimi[sz]e|maximi[sz]e|go|play|search|show|start)\b)", "",
                  text, flags=re.I)
    controlled = control(text)
    if controlled:
        return controlled
    direct = launches(HINDI_REPLY.sub("", text).rstrip(" ,.।"))
    if direct:
        return direct
    name = canonical(text)
    if known(name) and not re.search(WHATSAPP, text, re.I) or name in ("whatsapp", "whatsapp web"):
        return launches("open " + text)  # just the name: “Chrome”, “Recycle bin”
    direct = site_find(text)
    if direct:
        return direct
    if re.search(WHATSAPP, text, re.I):
        direct = whatsapp(text)
        if direct:
            return direct
    # Only split unambiguous commands. Leave quoted text, messages and
    # dependent clauses intact for the full planner.
    if re.search(r"\b(?:email|mail|text|message|msg|reminder|meeting|schedule)\b|मैसेज|भेज|लिख|याद|रिमाइंडर|मेसेज|टेक्स्ट", text, re.I):
        return None
    clauses = re.split(r"[\s,]+" + CONNECT + r"\s+(?=" + ACTION + r"\s)|\s*[,;]\s*(?=" + ACTION + r"\s)", text, flags=re.I)
    if len(clauses) == 1:
        return single(text)
    actions = []
    for clause in clauses:
        plan = single(clause) or launches(clause)
        if not plan:
            return None
        for step in plan["actions"]:
            name, args = step["name"], step["args"]
            opened = actions[-1] if actions else None
            site = opened and canonical(opened[1].get("name") or opened[1].get("name_or_url") or "")
            # "Open Wikipedia and search India" searches on Wikipedia itself.
            if (name == "web_search" and args["engine"] == "Google" and opened
                    and opened[0] in ("open_app", "open_website") and site in SEARCH
                    and (site == "google" or not re.search(r"google|गूगल", clause, re.I))):
                actions[-1] = ("web_search", {"engine": site, "query": args["query"]})
                continue
            actions.append((name, args))
    return make(*actions)


def search_request(text):
    """Keep the query separate from service names and browser instructions."""
    # Marathi suffixes may be joined to the service name in speech recognition.
    if re.search(r"\s(?:शोध|शोधा|शोधून दाखव)$",text):
        text = re.sub(r"^youtuber\s+", "youtube वर ", text, flags=re.I)
    if re.match(r"^youtube\s+var\s+",text,re.I):
        text = re.sub(r"(?<=[a-zA-Z])Shodh$", " shodh",text)
    text = re.sub(r"^(youtube|you tube|यूट्यूब|युट्युब|यूट्युब|युट्यूब|यू ट्यूब)\s*वर\s+", "youtube वर ", text, flags=re.I)
    prefix = []
    browser = re.fullmatch(r"(chrome|edge|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव)\s+(?:में|पर|pe|mein|खोल के|khol ke|(?:kholo|खोलो)\s+" + CONNECT + r")\s+(.+)", text, re.I)
    if browser:
        prefix.append(("open_app", {"name": canonical(browser[1])}))
        text = browser[2]
    if re.search(r"\s+(?:aur|और|phir|फिर|then)\s+", text, re.I):
        return None
    engine, query = "Google", None
    patterns = [
        r"(?:search|look up|find)\s+(?:for\s+)?(?P<q>.+?)\s+on\s+(?P<e>\S+(?: \S+){0,2})",
        r"search\s+(?P<e>\S+(?: \S+){0,2})\s+for\s+(?P<q>.+)",
        r"(?P<e>\S+?(?: \S+){0,2})(?:\s+|-)(?:pe|par|mein|me|पर|पे|में|वर|var|मध्ये|मधे|madhye)\s+(?P<q>.+?)\s+(?:search|सर्च|खोज|find|dhundo|dhoondo|dhundho|"
        r"ढूंढो|ढूँढो|khojo|खोजो|शोध|शोधा|शोधून दाखव|shodh|shodha)(?:\s+(?:karo|kar do|kar de|करो|कर दो|दो|कर|करा))?",
        r"(?P<q>.+?)\s+(?:search karo|search kar do|सर्च करो|सर्च कर दो|खोजो)",
        r"(?:search|look up|सर्च करो|खोजो)\s+(?:for\s+)?(?P<q>.+)",
    ]
    for pattern in patterns:
        match = re.fullmatch(pattern, text, re.I)
        if match:
            query = match["q"].strip()
            if match.groupdict().get("e"):
                engine = match["e"]
                if canonical(engine) != " ".join(engine.casefold().split()) and canonical(engine) in SEARCH:
                    engine = canonical(engine)  # “यूट्यूब” → youtube
            elif re.match(r"^search ", text, re.I):
                for service in sorted(SEARCH, key=len, reverse=True):
                    if query.casefold().startswith(service + " "):
                        engine, query = service, query[len(service)+1:]
                        break
            break
    if query:
        return make(*prefix, ("web_search", {"engine": engine, "query": query}))


YT = r"(?:youtube|you tube|यूट्यूब|यूट्यूब)"
PLAY = r"(?:चलाओ|चला दो|चला दे|चलाना|बजाओ|बजा दो|play\s+(?:करो|कर दो|कर दे|karo|kar do|kar de)|play|chalao|chala do|chala de|bajao|baja do|lagao|लगाओ|laga do|लगा दो)"


def youtube_play(text):
    """“YouTube खोलो और उसमें गाना चलाओ X”, “YouTube pe X chalao”, “play X on YouTube”."""
    prefix = []
    browser = re.fullmatch(r"(?:open\s+)?(chrome|edge|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव|firefox|brave|opera|क्रोम|एज|फायरफॉक्स|ब्रेव)\s+(?:खोलो|खोल के|खोलकर|kholo|khol ke|पे|पर|में|pe|par|mein|and|then)"
                           r"(?:\s+(?:और|aur|and|then|फिर|phir))?(?:\s+(?:open|खोलो))?\s+(.+)", text, re.I)
    if browser:
        prefix = [("open_app", {"name": canonical(browser[1])})]
        text = browser[2]
    patterns = [
        r"(?:open\s+)?" + YT + r"(?:\s+(?:खोलो|खोल के|खोलकर|खोल|open\s+करो|open\s+karo|open\s+kar\s+ke|kholo|khol\s+ke|kholkar))?"
        r"(?:\s+(?:और|aur|and|then|फिर|phir))?(?:\s+(?:उसमें|उसमे|उस पर|usme|usmein|usmai|us\s+pe|in\s+it|on\s+it))?"
        r"\s+(?:(?:गाना|गाने|gaana|gana|song|video|वीडियो)\s+)?" + PLAY + r"\s+(?P<q>.+)",
        r"(?:open\s+)?" + YT + r"\s+(?:पे|पर|में|pe|par|mein|on)\s+(?P<q>.+?)\s+(?:(?:गाना|gaana|song|video)\s+)?" + PLAY,
        r"(?:" + YT + r"\s+(?:खोल के|खोलकर|kholke|khol ke)\s+)(?P<q>.+?)\s+" + PLAY,
        r"play\s+(?P<q>.+?)\s+(?:on|in)\s+" + YT,
    ]
    for pattern in patterns:
        match = re.fullmatch(pattern, text, re.I)
        if match:
            query = re.sub(r"^(?:(?:गाना|gaana|song|the song)\s+)", "", match["q"].strip(" ,"), flags=re.I)
            query = re.sub(r"\s+(?:गाना|gaana|song|वाला गाना|wala gaana)$", "", query, flags=re.I)
            if query and not re.fullmatch(r"(?:कोई|koi|any|some)(?:\s+\S+)?", query, re.I):
                return make(*prefix, ("open_app", {"name": "youtube"}), ("play_music", {"query": query}))
    return None


SERVICE = r"(?P<svc>youtube\s+music|you\s*tube|यूट्यूब|spotify|स्पॉटिफ़?ाई|yt)"
PLAYS = (r"(?:chalao|chala\s+do|chala\s+de|chalana|chalaiye|chalate\s+hain|chalata\s+(?:hoon|hun|hu)|bajao|baja\s+do|baja\s+de|"
         r"lagao|laga\s+do|laga\s+de|sunao|suna\s+do|play\s+(?:karo|kar\s+do|kar\s+de|kariye|karna|करो|कर\s+दो|कर\s+दे)|play|"
         r"चलाओ|चला\s+दो|चला\s+दे|चलाना|चलाइए|चलाता\s+हूँ|चलाता\s+हूं|चलाते\s+हैं|बजाओ|बजा\s+दो|लगाओ|लगा\s+दो|"
         r"सुनाओ|सुना\s+दो|प्ले\s+करो|प्ले\s+कर\s+दो)")
SONG = r"(?:gaana|gana|gaane|gane|song|songs|video|music|गाना|गाने|वीडियो)"
SERVICE_OPEN = (r"(?:kholo|khol\s+ke|kholkar|khol\s+do|खोलो|खोल\s+के|खोलकर|खोल\s+दो|open\s+(?:karo|kar\s+ke|करो|करके|कर\s+के|"
                r"kar\s+do|kar\s+de|कर\s+दो|कर\s+दे|kar|कर))")
NOT_MUSIC = re.compile(r"\b(?:alarm|reminder|timer|fan|pankha|light|lights|bulb|ac|tv|cooler|heater|geyser|call|meeting|"
                       r"lock|password|pin|mode|theme|wallpaper|filter|brightness|volume|screen|phone|next|previous|agla|"
                       r"pichla|kuch|something|anything|videos?|games?)\b|अलार्म|रिमाइंडर|पंखा|लाइट|कुछ|अगला|पिछला|गेम", re.I)


def music(text):
    """“YouTube pe X chalao”, “open Spotify and play X”, “X play karo YouTube pe”, “X ke gaane chalao”."""
    tune = r"(?:(?P<t>" + SONG + r")\s+)?"
    patterns = [
        r"(?:open\s+)?" + SERVICE + r"(?:\s+" + SERVICE_OPEN + r")?(?:\s*,\s*|\s+)(?:" + CONNECT + r"\s+)?(?:" + HERE + r"\s+)?"
        + tune + PLAYS + r"\s+(?P<q>.+)",
        r"(?:open\s+)?" + SERVICE + r"(?:\s+" + SERVICE_OPEN + r")?(?:\s*,\s*|\s+)(?:" + CONNECT + r"\s+)?(?:(?:" + HERE + r"|" + IN
        + r")\s+)?(?P<q>.+?)\s+" + tune + PLAYS,
        PLAYS + r"\s+(?P<q>.+?)\s+(?:on|in|from|using)\s+" + SERVICE,
        r"(?P<q>.+?)\s+" + tune + PLAYS + r"\s+" + SERVICE + r"\s+" + IN,
        r"(?P<q>.+?)\s+" + SERVICE + r"\s+" + IN + r"\s+" + tune + PLAYS,
        r"(?:play|chalao|bajao|lagao|चलाओ|बजाओ)\s+(?P<q>.+)",
        r"(?P<q>.+?)\s+" + tune + r"(?!play$)" + PLAYS,
    ]
    for pattern in patterns:
        match = re.fullmatch(pattern, text, re.I)
        if not match:
            continue
        query = match["q"].strip(" ,")
        query = re.sub(r"^(?:the\s+song|the|song|gaana|गाना|koi\s+sa|कोई\s+सा)\s+", "", query, flags=re.I)
        query = re.sub(r"\s+(?:ke|के)\s+(?:gaane|gane|songs?|गाने)$", " songs", query, flags=re.I)
        query = re.sub(r"\s+(?:ka|का|wala|वाला|wali|वाली)\s+(?:gaana|gana|song|video|गाना|वीडियो)$|\s+(?:gaana|gana|गाना)$", "",
                       query, flags=re.I)
        if re.fullmatch(r"songs|gaane|gane|गाने", match.groupdict().get("t") or "", re.I) and not query.endswith("songs"):
            query = re.sub(r"\s+(?:ke|के|ka|का|ki|की)$", "", query, flags=re.I) + " songs"  # “अर्श के गाने”
        query = re.sub(r"(songs)\s+songs$", r"\1", query, flags=re.I).strip()
        if (not query or NOT_MUSIC.search(query) or re.search(r"\s" + CONNECT + r"\s+" + ACTION + r"\b", query, re.I)
                or re.fullmatch(r"(?:कोई|koi|any|some|kuch|कुछ)(?:\s+\S+)?|music|songs?|gaana|गाना|it|this|that", query, re.I)
                or known(canonical(query))):
            return None
        service = canonical(match.groupdict().get("svc") or "")
        service = {"yt": "youtube", "you tube": "youtube", "youtube music": "youtube music"}.get(service, service)
        if service in ("youtube", "youtube music", "spotify"):
            return make(("open_app", {"name": service}), ("play_music", {"query": query}))
        return make(("play_music", {"query": query}))
    return None


TIME = (r"(?:show|tell)\s+(?:me\s+)?(?:the\s+)?(?:time|date|day)(?:\s+today)?|what(?:'s|’s|\s+is)\s+the\s+(?:time|date|day)"
        r"(?:\s+(?:today|now|right\s+now))?|what\s+time\s+is\s+it(?:\s+now)?|what\s+(?:day|date)\s+is\s+(?:it|today)(?:\s+today)?"
        r"|(?:aaj\s+)?(?:time|date|tareekh|tarikh|samay|din)\s+(?:kya|kitna|kaun\s+sa)\s+(?:hai|hua|ho\s+gaya)|kitne\s+baje\s+(?:hain|hai|he)"
        r"|(?:abhi\s+)?time\s+(?:batao|bata\s+do)|कितने\s+बजे\s+(?:हैं|है)|(?:आज\s+)?(?:टाइम|समय|तारीख|डेट)\s+(?:क्या|कितना)\s+(?:है|हुआ)"
        r"|(?:टाइम|समय)\s+बताओ")


# Browser games Google can start at once, and how people name them.
GAMES = {"snake": "snake", "chess": "chess", "शतरंज": "chess", "shatranj": "chess", "2048": "2048", "sudoku": "sudoku",
         "solitaire": "solitaire", "tic tac toe": "tic tac toe", "tic-tac-toe": "tic tac toe", "pacman": "pac-man",
         "pac-man": "pac-man", "pac man": "pac-man", "minesweeper": "minesweeper", "tetris": "tetris",
         "dino": "dinosaur game", "dinosaur": "dinosaur game", "ludo": "ludo", "crossword": "crossword",
         "wordle": "wordle", "carrom": "carrom", "memory": "memory game", "pool": "8 ball pool", "8 ball pool": "8 ball pool"}
GAME_NAME = r"(?P<g>" + "|".join(sorted(map(re.escape, GAMES), key=len, reverse=True)) + r")"
GAME_PLAY = (r"(?:play|khelo|khel|khelna|kheliye|khel\s+(?:lo|do|de)|chalao|chala\s+(?:do|de)|chalaiye|start|launch|open|"
             r"chalu\s+(?:karo|kar\s+do|kar\s+de|kar)|चालू\s+(?:करो|कर\s+दो|कर\s+दे|कर)|"
             r"open\s+(?:karo|kar\s+do|kar\s+de|kar|करो|कर\s+दो|कर\s+दे|कर)|"
             r"खेलो|खेल\s*(?:लो|दो|दे)?|खेलना|चलाओ|चला\s*(?:दो|दे)|शुरू\s+करो)(?:\s+(?:karo|kar\s+do|करो|कर\s+दो))?")
ANY = r"(?:(?:koi\s+bhi|koi|any|a|an|one|ek|some|कोई\s+भी|कोई|एक|random|online|free|nice|accha|achha|अच्छा)\s+)*"
GAME_WORD = r"(?:games?|गेम|खेल)"


OPENING = (r"(?:open|khol|kholo|kholiye|khol\s+do|khol\s+de|खोल|खोलो|खोलें|खोलिए|खोल\s+दो|खोल\s+दे)"
           r"(?:\s+(?:kar|karo|kar\s+do|kar\s+de|kardo|karein|कर|करो|कर\s+दो|कर\s+दे|करें|do|दो|de|दे))?"
           r"(?![\w\u0900-\u097F])")
DRIVE = r"(?P<d>[a-z])\s*(?:drive|ड्राइव|:)"
FOLDER_WORD = r"(?:folder|फ़ोल्डर|फोल्डर|directory)"
THERE = (r"(?:(?:,|and|aur|और|then|phir|फिर|uske\s+baad|उसके\s+बाद)\s*)?"
         r"(?:(?:waha|wahan|wahaan|vaha|vahan|वहां|वहाँ|वहा|usme|usmein|उसमें|uske\s+andar|उसके\s+अंदर|"
         r"ke\s+andar|के\s+अंदर|there|in\s+it|inside\s+it|mein|में|me|ka|ki|का|की)\s+)?"
         r"(?:(?:pe|par|पर|se|mein|में|ka|ki|ke|का|की|के)\s+)?")


def screen_task(text):
    """“do on screen: write a LinkedIn post saying …”: the agent loop does it in Live."""
    m = re.fullmatch(r"do\s+(?:it\s+)?on\s+(?:the\s+)?screen\s*:\s*(.{4,400})", " ".join(text.split()), re.I)
    return make(("agent_task", {"goal": m[1].strip()})) if m else None


def drive_folder(text):
    """“d drive khol and waha koa dhaka folder open kar” → open the KOA_DHAKA folder in D:."""
    text = " ".join(text.strip().rstrip("।.!?").split())
    forms = [
        rf"(?:{OPENING}\s+)?(?:the\s+)?{DRIVE}(?:\s+{OPENING})?\s*{THERE}(?:open\s+)?(?:the\s+)?(?P<f>.+?)\s+{FOLDER_WORD}(?:\s+{OPENING})?",
        rf"(?:{OPENING}\s+)(?:the\s+)?(?P<f>.+?)\s+{FOLDER_WORD}\s+(?:in|on|from|inside)\s+(?:the\s+)?{DRIVE}",
        rf"(?:the\s+)?(?P<f>.+?)\s+{FOLDER_WORD}\s+(?:in|on|from|inside)\s+(?:the\s+)?{DRIVE}\s+{OPENING}",
    ]
    for form in forms:
        m = re.fullmatch(form, text, re.I)
        if m and re.search(OPENING, text, re.I):
            name = m["f"].strip(" ,")
            if not name or len(name.split()) > 6 or re.search(r"\b(?:and|aur|और|then|phir)\b", name, re.I):
                return None
            return make(("open_file", {"name": f"{m['d'].upper()}:\\{name}", "kind": "folder"}))
    return None


REEL = r"(?:reels?|रील्?स?|रीलें|रीलों)"
SEE = (r"(?:chala|chalao|chalaa|chalado|chala\s+(?:do|de)|play|dikha|dikhao|dikhado|dikha\s+(?:do|de)|dekh|dekho|"
       r"dekhna|show|watch|scroll|kholo|khol|open|genre|bata|batao|bataa|kaisi|kaisa|kis\s+type|kya\s+hai|"
       r"चला|चलाओ|चला\s*(?:दो|दे)|दिखा|दिखाओ|दिखा\s*(?:दो|दे)|देख|देखो|खोल|खोलो|बता|बताओ|कैसी|कैसा|किस\s+(?:type|टाइप|तरह))")
ON_SCREEN = (r"(?:screen|स्क्रीन)\s+(?:pe|par|per|पे|पर|on)|on\s+(?:the\s+|my\s+)?screen|"
             r"(?:genre|जॉनर|जेनर|ज़ॉनर)\b|"
             r"(?:this|is|ye|yeh|yah|यह|ये|इस|wo|woh|वो|वह|उस)\s+(?:wale\s+|wala\s+|वाले\s+|वाला\s+)?game|"
             r"(?:khel|खेल|play)\s+(?:ke|kar\s*ke|के|कर\s*के)\s+(?:dikha|दिखा)|"
             r"(?:tu|tum|aap|तू|तुम|आप)\s+(?:\w+\s+){0,3}?(?:khel|खेल)|play\s+(?:it|this|the\s+game)\s+for\s+me|"
             r"for\s+me\b.*\bplay|\bplay\b.*\bfor\s+me\b")


DRAWING = (r"\b(?:draw|drawing|sketch|doodle)\b|ड्रॉ|ड्राइंग|चित्र\s+(?:बना|बनाओ|बना\s*दो)|"
           r"(?:paint|पेंट|canvas|whiteboard|व्हाइटबोर्ड)\b.*?(?:bana|banao|banaa|bana\s+(?:do|de)|बना|बनाओ)")


def screen_goal(text):
    """Requests only Planet Live can do, because they need the screen: play or show reels, play the
    game that is open, a game Planet should play itself, questions about what a reel or video shows.
    The whole request goes to Live in the user's words (Live opens what it names first)."""
    said = " ".join(text.split())
    play_after_open = re.search(GAME_NAME + r".*?" + OPENING + r".*?(?:and|aur|or|और|then|phir|फिर)\s+"
                                r"(?:\w+\s+){0,2}?(?:khel|खेल|play)", said, re.I)
    if (re.search(DRAWING, said, re.I)
            or re.search(REEL + r"(?:\s+\S+){0,6}?\s+" + SEE, said, re.I)
            or re.search(r"\b(?:play|watch|show|open)\s+(?:a\s+|the\s+|first\s+|some\s+|me\s+)?" + REEL, said, re.I)
            or re.search(ON_SCREEN, said, re.I) or play_after_open):
        return make(("agent_task", {"goal": said.strip(" .!।")}))
    return None


def game(text):
    """“Koi bhi game chala do”, “play chess”: Google starts a playable game in the results."""
    text = text.strip(" .!।")
    inside = re.search(r"\s+(?:in|on)\s+(" + BRS + r")$", text, re.I)  # “open 2048 game in brave”
    if inside:
        played = game(text[:inside.start()])
        if played:
            return make(("open_app", {"name": inside[1].casefold()}),
                        *[(s["name"], s["args"]) for s in played["actions"]])
    named = (re.fullmatch(GAME_PLAY + r"\s+(?:a\s+|the\s+)?(?:game\s+of\s+)?" + GAME_NAME + r"(?:\s+" + GAME_WORD + r")?(?:\s+online)?", text, re.I)
             or re.fullmatch(GAME_NAME + r"(?:\s+" + GAME_WORD + r")?\s+" + GAME_PLAY, text, re.I))
    if named:
        name = GAMES[named["g"].casefold()]
        if name in SITES:  # a game with its own site opens there, ready to play
            return make(("open_website", {"name_or_url": name}))
        return make(("web_search", {"engine": "Google", "query": "play " + name}))
    anything = (re.fullmatch(GAME_PLAY + r"\s+" + ANY + GAME_WORD, text, re.I)
                or re.fullmatch(ANY + GAME_WORD + r"\s+" + GAME_PLAY, text, re.I))
    if anything:
        return make(("web_search", {"engine": "Google", "query": "play snake"}))
    return None


ORDINAL = (r"(?P<n>first|1st|second|2nd|third|3rd|top|latest|newest|recent|last|pehla|pahla|pehli|doosra|dusra|doosri|"
           r"teesra|tisra|पहला|पहली|दूसरा|दूसरी|तीसरा|तीसरी|सबसे\s+(?:ऊपर|नया|नई)\s*(?:वाला|वाली)?|[1-9])")
MAIL = r"(?:e-?mails?|mails?|ईमेल|मेल|message)"


def open_mail(text):
    """“Gmail open कर and पहला mail खोल”, “open the first email in Gmail”."""
    text = text.strip(" .!।?")
    gmail = r"(?:(?:my|mera|meri|मेरा|मेरी)\s+)?(?:gmail|जीमेल|g\s*mail)(?:'s|’s|s|\s+ka|\s+ki|\s+का|\s+की)?"
    opener = (r"(?:open|kholo|khol|khol\s+do|खोलो|खोल|खोल\s+दो|open\s+(?:karo|kar|kar\s+do|करो|कर|कर\s+दो)|"
              r"dikhao|दिखाओ|padho|पढ़ो)")
    lead = r"(?:" + gmail + r"\s+" + opener + r"(?:\s*,)?\s+(?:and|aur|और|then|phir|फिर|उसके\s+बाद)?\s*(?:(?:usme|उसमें|उसमे|wahan|वहां)\s+)?)?"
    match = (re.fullmatch(lead + r"(?:the\s+|my\s+)?" + ORDINAL + r"\s+" + MAIL + r"(?:\s+(?:in|on|from)\s+" + gmail + r")?\s+" + opener, text, re.I)
             or re.fullmatch(lead + opener + r"\s+(?:the\s+|my\s+)?" + ORDINAL + r"\s+" + MAIL + r"(?:\s+(?:in|on|from)\s+" + gmail + r")?", text, re.I)
             or re.fullmatch(gmail + r"\s+(?:pe|par|पर|पे|में|mein|me)\s+(?:the\s+)?" + ORDINAL + r"\s+" + MAIL + r"\s+" + opener, text, re.I)
             or re.fullmatch(opener + r"\s+(?:the\s+)?" + gmail + r"\s+" + ORDINAL + r"\s+" + MAIL, text, re.I)
             or re.fullmatch(gmail + r"\s+" + ORDINAL + r"\s+" + MAIL + r"\s+" + opener, text, re.I))
    if not match:
        return None
    n = match["n"].casefold()
    from ..actions.gmail import position
    which = "1" if re.match(r"सबसे|top|latest|newest|recent|last", n) else str(position(n))
    return make(("open_email", {"which": which}))


EVENT = r"(?:events?|meetings?|appointments?|इवेंट|मीटिंग|अपॉइंटमेंट|calendar\s+(?:event|entry))"


def calendar_event(text):
    """“Ek event add karein 7 se 8 ke beech, Saturday ko”, “add a gym event tomorrow from 6 to 7”."""
    text = text.strip(" .!।?")
    if not re.search(EVENT + r"|calendar|कैलेंडर", text, re.I):
        return None
    if not re.search(r"(?<!\w)(?:add|daal|dal|daalo|डाल|डालो|bana|banao|बना|बनाओ|create|schedule|set|rakh|rakho|रख|रखो|"
                     r"lagao|लगाओ|karein|करें|karo|करो|kar|कर|put|book)(?!\w)", text, re.I):
        return None
    if not re.search(r"\d", text):
        return None  # no time: the planner asks
    from ..actions.calendar_draft import times
    if times(text)[0] is None:
        return None
    english = re.fullmatch(r"(?:please\s+)?(?:add|create|schedule|put|make)\s+(?:a\s+|an\s+)?(?:calendar\s+)?"
                           + EVENT + r"\s+(?:called\s+|named\s+|for\s+)?(?P<t>[^\d,]{2,40}?)\s+"
                           r"(?P<rest>(?:on|at|from|tomorrow|today|this|next|kal|aaj)\b.*)", text, re.I)
    if english and not re.fullmatch(r"(?:on|at|from)\b.*", english["t"], re.I):
        title = english["t"].strip()
        if re.match(r"with\b", title, re.I):  # “a meeting with Rahul”
            title = ("Meeting " if re.search(r"meeting", text, re.I) else "Event ") + title
        return make(("calendar_draft", {"title": title[:1].upper() + title[1:], "start": english["rest"].strip(), "end": ""}))
    named = (re.search(r"(?:for|about|called|named)\s+(?:the\s+|a\s+|my\s+)?([^\d,]{2,40}?)(?=\s+(?:on|at|from|tomorrow|today|"
                       r"\d)|[,]|$)", text, re.I)
             or re.search(r"(?:(?:ek|एक|a|an)\s+)?([^\d,]{2,30}?)\s+(?:ka|ki|का|की|के\s+लिए|ke\s+liye)\s+" + EVENT, text, re.I)
             or re.search(r"(?:add|create|schedule|book)\s+(?:a|an)\s+([a-z][^\d,]{1,30}?)\s+" + EVENT, text, re.I))
    title = named[1].strip() if named else ""
    title = " ".join(w for w in title.split() if w.casefold() not in ("baje", "बजे", "ko", "को", "pe", "par", "पर"))
    if re.fullmatch(r"(?:an?|ek|एक|new|naya|नया|calendar|my)?", title, re.I):
        title = ""
    title = title or ("Meeting" if re.search(r"meeting|मीटिंग", text, re.I) else "Event")
    return make(("calendar_draft", {"title": title[:1].upper() + title[1:], "start": text, "end": ""}))


def single(text):
    lower = text.casefold()
    spotify = ("open_app", {"name": "spotify"})
    search = search_request(text)
    if search:
        return search
    controlled = control(text)
    if controlled:
        return controlled
    if re.search(WHATSAPP, text, re.I):
        return whatsapp(text)
    if re.fullmatch(TIME, lower):
        return make(("show_time_or_date", {}))
    played = game(text) or music(text)
    if played:
        return played
    youtube = youtube_play(text)
    if youtube:
        return youtube
    if re.fullmatch(r"play .+", lower) and "spotify" not in lower:
        return make(("play_music", {"query": text[5:]}))
    if re.search(r"spotify|स्पॉटिफाई|स्पॉटिफ़ाई", lower):
        match = re.fullmatch(r"(?:यार |please )?(?:open )?(?:spotify|स्पॉटिफ़?ाई)\s+(?:(?:खोल के|खोलकर|खोलो और|khol ke|kholo aur|and play|play|पर|pe)\s+)?(.+?)\s+(?:चला दे|चला दो|चलाओ|play karo|chala do|chala de)", text, re.I)
        english = re.fullmatch(r"(?:open spotify and play (.+)|play (.+) on spotify)", text, re.I)
        query = match[1] if match else next(filter(None, english.groups())) if english else None
        if query:
            return make(spotify, ("play_music", {"query": query}))
        if re.fullmatch(r"(?:यार )?spotify (?:खोलो और गाना चला दो कोई|play|resume)", lower):
            return make(spotify, ("play_music", {"query": "resume"}))
    match = re.fullmatch(r"(?:please )?(?:open|launch|start|खोलो) (.+)|(.+?) (?:खोलो|खोल दो|खोल दे|kholo|khol do|khol de|open karo)", text, re.I)
    if match:
        name = canonical(match[1] or match[2])
        if name in APPS or name in SITES or name in WEB_APPS or place(name) or installed(name):
            return make(("open_app", {"name": name}))
    return None
