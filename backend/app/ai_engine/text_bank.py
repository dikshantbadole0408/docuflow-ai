"""Narration template bank (English + Hindi).

These templates are *structural documentary prose*. They deliberately contain no
invented facts: every specific claim in a generated script comes from the
research notes, which in turn only store what a real source returned. This keeps
the generator honest when no LLM is configured.
"""
from __future__ import annotations

CHAPTER_TITLES = {
    "en": {
        "hook": "Cold Open",
        "background": "The World Before",
        "investigation": "Into the Record",
        "turning_point": "The Turning Point",
        "human_element": "The Human Cost",
        "evidence": "What the Evidence Shows",
        "impact": "The Aftermath",
        "legacy": "Legacy",
        "conclusion": "Closing",
    },
    "hi": {
        "hook": "शुरुआती झलक",
        "background": "उस दौर की दुनिया",
        "investigation": "अभिलेखों की खोज",
        "turning_point": "निर्णायक मोड़",
        "human_element": "इंसानी पहलू",
        "evidence": "साक्ष्य क्या कहते हैं",
        "impact": "परिणाम",
        "legacy": "विरासत",
        "conclusion": "समापन",
    },
}

# Which chapter type each scene position gets (middle repeats intelligently).
MIDDLE_ORDER = [
    "background", "investigation", "turning_point", "human_element",
    "evidence", "impact", "legacy",
]

SCENE_TYPE_MUSIC = {
    "hook": "dramatic",
    "background": "historical",
    "investigation": "mystery",
    "turning_point": "dramatic",
    "human_element": "emotional",
    "evidence": "educational",
    "impact": "emotional",
    "legacy": "historical",
    "conclusion": "ambient",
}

SCENE_TYPE_IMAGE = {
    "hook": "cinematic wide establishing shot, dramatic sky, documentary photography",
    "background": "historical archive atmosphere, old maps and documents, warm light",
    "investigation": "close up of archival documents, evidence, research desk, moody light",
    "turning_point": "dramatic moment, silhouette against strong light, cinematic",
    "human_element": "portrait of people in period setting, documentary realism",
    "evidence": "artefacts and detail shots, museum lighting, macro documentary",
    "impact": "wide landscape of changed world, muted tones, cinematic",
    "legacy": "monument or enduring landmark at golden hour, documentary",
    "conclusion": "sunset horizon, contemplative wide shot, cinematic",
}

EN: dict[str, list[str]] = {
    "hook": [
        "There is a version of this story that almost everyone knows. It is short, tidy, and incomplete.",
        "What if the most familiar account of {topic} was only the surface of something far larger?",
        "For a long time, {topic} was explained in a single sentence. The record does not cooperate.",
        "Every generation inherits a story about {topic}, and every generation quietly edits it.",
        "Some subjects refuse to stay in the past. {topic} is one of them.",
        "Before the conclusions, before the arguments, there is a moment where everything was still uncertain.",
        "The details that decide how we understand {topic} are usually the details nobody repeats.",
        "The truth about {topic} was never hidden. It was simply scattered across sources nobody put together.",
        "We begin where the certainty ends.",
    ],
    "background": [
        "To understand what happened, we have to understand the world that made it possible.",
        "The conditions of that era mattered more than any single decision.",
        "This was a time when old certainties were being tested on every side.",
        "What looks inevitable today was, at the time, only one possibility among many.",
        "The people living through it had no script to follow and no guarantee of the outcome.",
        "Behind the headline events sat quieter forces: trade, weather, politics, and fear.",
        "Sources from the period describe an atmosphere of expectation and unease at the same time.",
        "Power at that moment was distributed in ways that are difficult to imagine now.",
        "To read these accounts is to be reminded how narrow the margin really was.",
    ],
    "investigation": [
        "The record is not a single document but a stack of them, written by people with different reasons to remember differently.",
        "Historians return to the same handful of sources and still disagree about what they mean.",
        "What survives in the archive is rarely what mattered most. It is what someone chose to write down.",
        "Each account carries the fingerprints of the person who produced it.",
        "Once you compare the versions side by side, the gaps start to line up.",
        "Some details appear in one source and vanish from every later retelling.",
        "The absence of evidence is itself a kind of evidence, and it demands an explanation.",
        "Careful readers notice what the documents avoid as much as what they state.",
        "The further back you trace the story, the less solid the ground becomes.",
    ],
    "turning_point": [
        "Then came the moment when the story could no longer continue in the same direction.",
        "One decision changed the calculus for everyone who came after.",
        "What happened next was not gradual. It was a rupture.",
        "The chain of events that followed moved faster than anyone had prepared for.",
        "In a matter of days, positions that had seemed permanent became untenable.",
        "This is the point where accounts diverge most sharply.",
        "From here, the consequences stopped being local.",
        "No one in the room could have known how far the effects would travel.",
        "The records agree on the sequence, and almost nothing else.",
    ],
    "human_element": [
        "Numbers are how we measure events. They are not how events were lived.",
        "Behind every statistic is a household making decisions with incomplete information.",
        "The letters and testimonies that survive describe ordinary concerns under extraordinary pressure.",
        "People adapted, negotiated, and sometimes resisted, often in ways the official record ignores.",
        "What carried through was not ideology but routine: work, family, obligation.",
        "The cost was distributed unevenly, and it always is.",
        "Those who lived it rarely described it in the language later generations used.",
        "Memory is selective, and it selects for what can be told.",
        "To hear these voices is to understand why the simple version survives: it is easier to carry.",
    ],
    "evidence": [
        "So what can we actually establish, and what remains interpretation?",
        "The strongest claims are the ones supported by more than one independent source.",
        "Where the record is thin, the honest answer is uncertainty, not certainty dressed up.",
        "Physical evidence and written testimony rarely agree perfectly, and the disagreements are informative.",
        "Each piece confirms a small part of the picture while leaving the edges soft.",
        "Dating, provenance, and context all have to hold before a detail can be trusted.",
        "It is worth separating what the sources state from what later writers inferred.",
        "The evidence supports a narrower conclusion than the popular version suggests.",
        "What remains unresolved is not a failure of research. It is the shape of the past itself.",
    ],
    "impact": [
        "The consequences arrived slowly, then all at once.",
        "Institutions changed, and so did the vocabulary people used to describe them.",
        "What began as a local event became a reference point for decades of argument.",
        "The effects reached people who never knew the original story at all.",
        "Economic life, political language, and public memory all carry the mark.",
        "Some of the changes were immediate and visible. Others only became clear a generation later.",
        "The people who benefited and the people who paid were rarely the same.",
        "Every later account had to position itself relative to this moment.",
        "The aftermath is where the story stops being history and becomes inheritance.",
    ],
    "legacy": [
        "What survives is not the event itself, but the way it is retold.",
        "The debate has never really closed, only changed shape.",
        "Later generations kept returning, because the questions did not resolve.",
        "What we call legacy is usually a compromise between memory and convenience.",
        "The evidence sits in archives, waiting for someone to ask a better question.",
        "Each retelling reveals as much about the teller as about the subject.",
        "The story endures because it touches something we still recognise.",
        "Understanding it properly requires holding certainty and doubt at the same time.",
        "The past here is not settled. It is still being argued over.",
    ],
    "conclusion": [
        "The full picture is larger than any single telling, and that is where the real interest lies.",
        "What we know is smaller than what happened, and more useful than the myth.",
        "The record does not give us a clean ending, only a more honest one.",
        "If this story stays with you, it will be because of the questions, not the answers.",
        "The past rarely offers closure. It offers perspective.",
        "Understanding this means accepting that certainty was never the point.",
        "What remains is the evidence, the argument, and the responsibility to keep looking.",
        "That is the part of the story that still belongs to us.",
        "Some histories are inherited. Others have to be earned.",
    ],
    "elaboration": [
        "That distinction matters more than it first appears.",
        "The scale is difficult to hold in mind, which is precisely why it is worth stating plainly.",
        "Nothing about this was accidental, and nothing about it was simple.",
        "Context is not decoration. It is the mechanism that makes the rest legible.",
        "The detail is small; the implication is not.",
        "This is where careful history and convenient history part company.",
        "It is a reminder that the record is never neutral, only available.",
        "The pattern repeats often enough that it stops looking like coincidence.",
        "Put simply: the story is bigger than the headline.",
    ],
}

HI: dict[str, list[str]] = {
    "hook": [
        "इस कहानी का एक संस्करण लगभग हर किसी को पता है। वह छोटा है, साफ़-सुथरा है, और अधूरा भी।",
        "क्या हो अगर {topic} के बारे में सबसे परिचित कहानी केवल एक बड़ी सच्चाई की सतह हो?",
        "बहुत समय तक {topic} को एक ही वाक्य में समझाया जाता रहा। अभिलेख इससे सहमत नहीं हैं।",
        "हर पीढ़ी इस कहानी को विरासत में लेती है और हर पीढ़ी उसमें चुपचाप कुछ बदल देती है।",
        "कुछ विषय अतीत में नहीं रह पाते। {topic} उन्हीं में से एक है।",
        "निष्कर्षों से पहले, बहसों से पहले, एक ऐसा क्षण होता है जब सब कुछ अनिश्चित था।",
        "जो ब्यौरे {topic} की समझ तय करते हैं, वही सबसे कम दोहराए जाते हैं।",
        "सच कभी छिपाया नहीं गया। वह केवल अलग-अलग स्रोतों में बिखरा रह गया।",
        "शुरुआत वहीं से करते हैं जहाँ निश्चितता समाप्त होती है।",
    ],
    "background": [
        "यह समझने के लिए हमें उस दुनिया को देखना होगा जिसने इस घटना को संभव बनाया।",
        "उस युग की परिस्थितियाँ किसी एक फैसले से अधिक महत्वपूर्ण थीं।",
        "यह ऐसा समय था जब हर ओर पुरानी मान्यताएँ परखी जा रही थीं।",
        "जो आज अनिवार्य लगता है, तब केवल एक संभावना था।",
        "उस दौर के लोगों के पास कोई तैयार रास्ता नहीं था और न ही परिणाम की कोई गारंटी।",
        "सुर्खियों के पीछे व्यापार, मौसम, राजनीति और भय जैसी शांत शक्तियाँ काम कर रही थीं।",
        "उस काल के स्रोत एक साथ उम्मीद और बेचैनी का माहौल बताते हैं।",
        "उस समय शक्ति का बँटवारा आज की कल्पना से बहुत अलग था।",
        "इन विवरणों को पढ़ते हुए एहसास होता है कि अंतर कितना कम था।",
    ],
    "investigation": [
        "अभिलेख कोई एक दस्तावेज़ नहीं, बल्कि ऐसे काग़ज़ों का ढेर है जिन्हें अलग-अलग कारणों से लिखा गया।",
        "इतिहासकार एक ही स्रोतों पर लौटते हैं और फिर भी उनके अर्थ पर सहमत नहीं होते।",
        "संग्रह में जो बचता है वह अक्सर सबसे महत्वपूर्ण नहीं होता, केवल लिखे जाने योग्य होता है।",
        "हर विवरण अपने लेखक की छाप लिए होता है।",
        "जब आप संस्करणों की तुलना करते हैं, तो खाली जगहें एक क्रम में दिखने लगती हैं।",
        "कुछ ब्यौरे एक स्रोत में मिलते हैं और बाद की हर कहानी से गायब हो जाते हैं।",
        "साक्ष्य का अभाव भी एक तरह का साक्ष्य है, और उसकी व्याख्या ज़रूरी है।",
        "ध्यान से पढ़ने वाला यह भी देखता है कि दस्तावेज़ किस बात से बचते हैं।",
        "जितना पीछे जाएँगे, ज़मीन उतनी ही कम मज़बूत मिलेगी।",
    ],
    "turning_point": [
        "फिर वह क्षण आया जब कहानी उसी दिशा में आगे नहीं बढ़ सकती थी।",
        "एक फैसले ने बाद आने वाले हर व्यक्ति के लिए समीकरण बदल दिया।",
        "इसके बाद जो हुआ वह धीरे-धीरे नहीं, झटके में हुआ।",
        "घटनाओं की श्रृंखला उस गति से बढ़ी जिसके लिए कोई तैयार नहीं था।",
        "कुछ ही दिनों में वे स्थितियाँ टूट गईं जो स्थायी लगती थीं।",
        "यहीं से विवरण सबसे अधिक टकराते हैं।",
        "यहाँ से परिणाम स्थानीय नहीं रहे।",
        "उस कमरे में कोई नहीं जान सकता था कि असर कितनी दूर तक जाएगा।",
        "क्रम पर स्रोत सहमत हैं, बाकी लगभग हर बात पर नहीं।",
    ],
    "human_element": [
        "आँकड़े घटनाओं को मापते हैं। वे यह नहीं बताते कि वे कैसे जिए गए।",
        "हर आँकड़े के पीछे एक परिवार है जो अधूरी जानकारी में निर्णय ले रहा था।",
        "बचे हुए पत्र और गवाहियाँ असाधारण दबाव में सामान्य चिंताओं की बात करते हैं।",
        "लोगों ने ढलना सीखा, मोल-भाव किया और कभी-कभी विरोध किया, अक्सर ऐसे तरीकों से जिन्हें आधिकारिक रिकॉर्ड नज़रअंदाज़ करता है।",
        "जो बचा वह विचारधारा नहीं, बल्कि दिनचर्या थी: काम, परिवार, ज़िम्मेदारी।",
        "कीमत असमान रूप से चुकाई गई, और हमेशा ऐसा ही होता है।",
        "जिन्होंने इसे जिया, वे अक्सर उस भाषा में नहीं बोले जो बाद की पीढ़ियों ने अपनाई।",
        "स्मृति चुनाव करती है, और वह वही चुनती है जो सुनाया जा सके।",
        "इन आवाज़ों को सुनकर समझ आता है कि सरल संस्करण क्यों टिका रहता है।",
    ],
    "evidence": [
        "तो असल में हम क्या साबित कर सकते हैं और क्या व्याख्या है?",
        "सबसे मज़बूत दावे वे हैं जिन्हें एक से अधिक स्वतंत्र स्रोत समर्थन देते हैं।",
        "जहाँ रिकॉर्ड पतला है, वहाँ ईमानदार जवाब अनिश्चितता है, नकली निश्चितता नहीं।",
        "भौतिक साक्ष्य और लिखित गवाही शायद ही कभी पूरी तरह मेल खाते हैं, और यही अंतर जानकारी देता है।",
        "हर टुकड़ा तस्वीर का छोटा हिस्सा पुष्ट करता है और किनारे धुँधले रह जाते हैं।",
        "किसी ब्यौरे पर भरोसा करने से पहले उसकी तिथि, स्रोत और संदर्भ जाँचने पड़ते हैं।",
        "यह अलग करना ज़रूरी है कि स्रोत क्या कहते हैं और बाद के लेखकों ने क्या अनुमान लगाया।",
        "साक्ष्य लोकप्रिय कहानी से कहीं संकीर्ण निष्कर्ष देते हैं।",
        "जो अनसुलझा है वह शोध की विफलता नहीं, अतीत का स्वरूप है।",
    ],
    "impact": [
        "परिणाम धीरे-धीरे आए, और फिर एक साथ।",
        "संस्थाएँ बदलीं, और वह शब्दावली भी बदली जिससे लोग उन्हें समझते थे।",
        "जो स्थानीय घटना थी, वह दशकों की बहस का संदर्भ बन गई।",
        "असर उन लोगों तक पहुँचा जिन्होंने मूल कहानी कभी जानी ही नहीं।",
        "आर्थिक जीवन, राजनीतिक भाषा और सार्वजनिक स्मृति पर उसकी छाप है।",
        "कुछ बदलाव तुरंत दिखे, कुछ एक पीढ़ी बाद समझ आए।",
        "जिन्हें लाभ हुआ और जिन्होंने कीमत चुकाई, वे शायद ही एक ही लोग थे।",
        "बाद के हर विवरण को इस क्षण के सापेक्ष अपनी जगह बनानी पड़ी।",
        "परिणाम के दौर में ही कहानी इतिहास से विरासत बन जाती है।",
    ],
    "legacy": [
        "जो बचता है वह घटना नहीं, बल्कि उसके दोबारा सुनाए जाने का तरीका है।",
        "बहस कभी बंद नहीं हुई, केवल आकार बदलती रही।",
        "आने वाली पीढ़ियाँ लौटती रहीं, क्योंकि सवाल हल नहीं हुए।",
        "जिसे हम विरासत कहते हैं वह अक्सर स्मृति और सुविधा के बीच समझौता होता है।",
        "साक्ष्य संग्रहों में पड़ा है, किसी बेहतर सवाल का इंतज़ार करता हुआ।",
        "हर पुनर्कथन बताता है कि सुनाने वाला क्या मानता है।",
        "कहानी टिकती है क्योंकि वह आज भी किसी चीज़ को छू जाती है।",
        "इसे ठीक से समझने के लिए निश्चितता और संदेह दोनों साथ रखने पड़ते हैं।",
        "यहाँ अतीत तय नहीं है। उस पर बहस अभी जारी है।",
    ],
    "conclusion": [
        "पूरी तस्वीर किसी एक कथन से बड़ी है, और असली रुचि वहीं है।",
        "हम जो जानते हैं वह जो हुआ उससे छोटा है, पर मिथक से अधिक उपयोगी है।",
        "रिकॉर्ड हमें साफ़ अंत नहीं देता, केवल एक अधिक ईमानदार अंत देता है।",
        "अगर यह कहानी आपके साथ रहती है, तो सवालों की वजह से रहेगी, जवाबों की नहीं।",
        "अतीत शायद ही अंत देता है। वह दृष्टि देता है।",
        "इसे समझने का अर्थ है यह मानना कि निश्चितता कभी लक्ष्य थी ही नहीं।",
        "जो बचा है वह साक्ष्य है, तर्क है, और ढूँढ़ते रहने की ज़िम्मेदारी।",
        "कहानी का वह हिस्सा आज भी हमारा है।",
        "कुछ इतिहास विरासत में मिलते हैं। कुछ कमाए जाते हैं।",
    ],
    "elaboration": [
        "यह अंतर पहली नज़र में जितना छोटा लगता है, उससे अधिक महत्वपूर्ण है।",
        "इस पैमाने को मन में पकड़ना मुश्किल है, इसलिए इसे सीधे शब्दों में कहना ज़रूरी है।",
        "इसमें कुछ भी संयोग नहीं था और कुछ भी सरल नहीं था।",
        "संदर्भ सजावट नहीं है। वही तंत्र है जो बाकी सब समझ में आता है।",
        "ब्यौरा छोटा है, पर उसका अर्थ नहीं।",
        "यहीं सावधान इतिहास और सुविधाजनक इतिहास अलग होते हैं।",
        "यह याद दिलाता है कि रिकॉर्ड तटस्थ नहीं होता, केवल उपलब्ध होता है।",
        "यह पैटर्न इतनी बार दोहराता है कि संयोग नहीं लगता।",
        "सीधे शब्दों में: कहानी सुर्खी से बड़ी है।",
    ],
}

BANK = {"en": EN, "hi": HI}


def sentences(lang: str, kind: str) -> list[str]:
    bank = BANK.get(lang, EN)
    return bank.get(kind) or bank["elaboration"]


def chapter_title(lang: str, kind: str) -> str:
    return CHAPTER_TITLES.get(lang, CHAPTER_TITLES["en"]).get(kind, kind.replace("_", " ").title())
