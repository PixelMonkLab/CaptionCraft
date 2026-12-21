"""English words that Hindi speakers use, as they get written in Devanagari.

When the speech engine writes an English word in Hindi letters (वीडियो, सब्सक्राइब,
यूट्यूब), we turn it back into proper English (video, subscribe, YouTube).
Exact spellings are matched first; other spellings of the same word are caught
by a sound-alike key.
"""
from __future__ import annotations

import unicodedata
from typing import Dict, Optional

# english -> Devanagari spellings (space-separated). Brand casing is kept.
_RAW = """
video: वीडियो विडियो वीडियोस वीडियोज़
videos: वीडियोज वीडियोस्
channel: चैनल चेनल
channels: चैनल्स
subscribe: सब्सक्राइब सबस्क्राइब सब्स्क्राइब
subscriber: सब्सक्राइबर
subscribers: सब्सक्राइबर्स सबस्क्राइबर्स
like: लाइक
likes: लाइक्स
share: शेयर
comment: कमेंट कॉमेंट
comments: कमेंट्स
follow: फॉलो फोलो फ़ॉलो
followers: फॉलोअर्स फ़ॉलोअर्स
reel: रील
reels: रील्स
story: स्टोरी
stories: स्टोरीज़ स्टोरीज
post: पोस्ट
posts: पोस्ट्स
link: लिंक
description: डिस्क्रिप्शन डिस्क्रिप्सन
icon: आइकन आईकॉन
bell: बेल
notification: नोटिफिकेशन
notifications: नोटिफिकेशंस नोटिफिकेशन्स
app: ऐप एप ऐप्प
apps: ऐप्स एप्स
mobile: मोबाइल मोबाईल
phone: फोन फ़ोन
smartphone: स्मार्टफोन स्मार्टफ़ोन
laptop: लैपटॉप लैपटोप
computer: कंप्यूटर कम्प्यूटर
internet: इंटरनेट इन्टरनेट
online: ऑनलाइन ओनलाइन
offline: ऑफलाइन
website: वेबसाइट
software: सॉफ्टवेयर सॉफ़्टवेयर
update: अपडेट
updates: अपडेट्स
download: डाउनलोड
upload: अपलोड
install: इंस्टॉल इनस्टॉल इंस्टाल
setting: सेटिंग
settings: सेटिंग्स
option: ऑप्शन ओप्शन
options: ऑप्शंस ऑप्शन्स
button: बटन
click: क्लिक
screen: स्क्रीन
file: फाइल फ़ाइल
files: फाइल्स फ़ाइल्स
folder: फोल्डर फ़ोल्डर
edit: एडिट
editing: एडिटिंग
editor: एडिटर
camera: कैमरा
photo: फोटो फ़ोटो
photos: फोटोज़ फोटोज फोटोस
image: इमेज
audio: ऑडियो
music: म्यूजिक म्यूज़िक
song: सॉन्ग
sound: साउंड
mic: माइक
light: लाइट
battery: बैटरी
charger: चार्जर
data: डेटा डाटा
password: पासवर्ड
account: अकाउंट अकॉउंट
login: लॉगिन
email: ईमेल
message: मैसेज मेसेज
messages: मैसेजेस
chat: चैट
call: कॉल
number: नंबर
search: सर्च
Google: गूगल
YouTube: यूट्यूब यूट्यूब यू-ट्यूब
Instagram: इंस्टाग्राम इन्स्टाग्राम इंस्टा
Facebook: फेसबुक
WhatsApp: व्हाट्सएप व्हाट्सऐप व्हाट्सअप वॉट्सऐप
Twitter: ट्विटर
Telegram: टेलीग्राम टेलिग्राम
Amazon: अमेज़न अमेजन अमेजॉन
Flipkart: फ्लिपकार्ट
iPhone: आईफोन आईफ़ोन
Android: एंड्रॉयड एंड्रॉइड एंड्रायड
Windows: विंडोज विंडोज़
AI: एआई
ChatGPT: चैटजीपीटी
CapCut: कैपकट
content: कंटेंट कॉन्टेंट
creator: क्रिएटर
creators: क्रिएटर्स
viral: वायरल
trending: ट्रेंडिंग
trend: ट्रेंड
views: व्यूज़ व्यूज
live: लाइव
stream: स्ट्रीम
streaming: स्ट्रीमिंग
thumbnail: थंबनेल
title: टाइटल
subtitle: सबटाइटल
subtitles: सबटाइटल्स
caption: कैप्शन
captions: कैप्शंस कैप्शन्स
tutorial: ट्यूटोरियल
tips: टिप्स
tricks: ट्रिक्स
trick: ट्रिक
hack: हैक
review: रिव्यू
unboxing: अनबॉक्सिंग
vlog: व्लॉग
blog: ब्लॉग
brand: ब्रांड
sponsor: स्पॉन्सर
actually: एक्चुअली
basically: बेसिकली
really: रियली
simply: सिंपली
exactly: एग्जैक्टली एग्ज़ैक्टली
obviously: ऑब्वियसली
seriously: सीरियसली
okay: ओके ओक्के
sorry: सॉरी
thanks: थैंक्स
thank: थैंक
please: प्लीज़ प्लीज
welcome: वेलकम
hello: हेलो हैलो
bye: बाय
guys: गाइज़ गाइज
friends: फ्रेंड्स फ्रेंड्स
friend: फ्रेंड
family: फैमिली
problem: प्रॉब्लम प्रोब्लम
problems: प्रॉब्लम्स
solution: सॉल्यूशन सोल्यूशन
idea: आइडिया आईडिया
plan: प्लान
time: टाइम
timing: टाइमिंग
important: इम्पोर्टेंट इंपॉर्टेंट इम्पॉर्टेन्ट
simple: सिंपल सिम्पल
easy: ईज़ी ईजी
best: बेस्ट
good: गुड
nice: नाइस
perfect: परफेक्ट
amazing: अमेज़िंग अमेजिंग
awesome: ऑसम
super: सुपर
special: स्पेशल
different: डिफरेंट डिफ़रेंट
same: सेम
normal: नॉर्मल नार्मल
free: फ्री फ़्री
price: प्राइस
offer: ऑफर ऑफ़र
discount: डिस्काउंट
sale: सेल
product: प्रोडक्ट
products: प्रोडक्ट्स
quality: क्वालिटी
business: बिज़नेस बिजनेस
company: कंपनी कम्पनी
office: ऑफिस ऑफ़िस
job: जॉब
work: वर्क
team: टीम
project: प्रोजेक्ट
meeting: मीटिंग
market: मार्केट
money: मनी
income: इनकम
salary: सैलरी
bank: बैंक
loan: लोन
card: कार्ड
payment: पेमेंट
shop: शॉप
shopping: शॉपिंग
order: ऑर्डर
delivery: डिलीवरी
school: स्कूल
college: कॉलेज
class: क्लास
student: स्टूडेंट
students: स्टूडेंट्स
teacher: टीचर
exam: एग्जाम एग्ज़ाम
test: टेस्ट
result: रिजल्ट रिज़ल्ट
course: कोर्स
study: स्टडी
doctor: डॉक्टर
hospital: हॉस्पिटल
health: हेल्थ
fitness: फिटनेस
gym: जिम
workout: वर्कआउट
diet: डाइट
weight: वेट
protein: प्रोटीन
food: फूड
recipe: रेसिपी
kitchen: किचन
chicken: चिकन
pizza: पिज़्ज़ा पिज्जा
coffee: कॉफी कॉफ़ी
hotel: होटल
room: रूम
car: कार
bike: बाइक
train: ट्रेन
station: स्टेशन
ticket: टिकट
travel: ट्रैवल
trip: ट्रिप
city: सिटी
game: गेम
games: गेम्स
gaming: गेमिंग
match: मैच
cricket: क्रिकेट
player: प्लेयर
movie: मूवी
movies: मूवीज़ मूवीज
series: सीरीज़ सीरीज
episode: एपिसोड
part: पार्ट
start: स्टार्ट
end: एंड
finish: फिनिश
stop: स्टॉप
step: स्टेप
steps: स्टेप्स
process: प्रोसेस
system: सिस्टम
level: लेवल
point: पॉइंट पॉइन्ट
topic: टॉपिक
question: क्वेश्चन
answer: आंसर
example: एग्जांपल एग्ज़ाम्पल एक्ज़ाम्पल
information: इंफॉर्मेशन इनफार्मेशन इन्फॉर्मेशन
details: डिटेल्स
detail: डिटेल
full: फुल
total: टोटल
second: सेकंड
seconds: सेकंड्स
percent: परसेंट
size: साइज़ साइज
color: कलर
black: ब्लैक
white: व्हाइट
red: रेड
blue: ब्लू
green: ग्रीन
style: स्टाइल
design: डिज़ाइन डिजाइन
font: फॉन्ट
text: टेक्स्ट
effect: इफेक्ट
effects: इफेक्ट्स
filter: फिल्टर
transition: ट्रांजिशन
background: बैकग्राउंड
template: टेम्पलेट टेम्प्लेट
export: एक्सपोर्ट
format: फॉर्मेट फॉर्मैट
resolution: रेज़ोल्यूशन रिज़ॉल्यूशन
frame: फ्रेम
timeline: टाइमलाइन
mode: मोड
feature: फीचर
features: फीचर्स
version: वर्जन वर्ज़न
tool: टूल
tools: टूल्स
social: सोशल
media: मीडिया
marketing: मार्केटिंग
digital: डिजिटल
smart: स्मार्ट
technology: टेक्नोलॉजी
tech: टेक
check: चेक
change: चेंज
try: ट्राई
use: यूज़ यूज
enjoy: एंजॉय एन्जॉय
support: सपोर्ट
help: हेल्प
save: सेव
select: सेलेक्ट सिलेक्ट
open: ओपन
close: क्लोज़ क्लोज
next: नेक्स्ट
back: बैक
final: फाइनल फ़ाइनल
finally: फाइनली
first: फर्स्ट
last: लास्ट
main: मेन
characters: कैरेक्टर्स करैक्टर्स कैरक्टर्स
character: कैरेक्टर करैक्टर कैरक्टर
Gemini: जेमिनी जैमिनी जेमनाई जैमनाई जमनाई जेमनी जेमिनाई जैमिनाई
ideas: आइडियाज़ आइडियाज आईडियाज़ आइडियास
twist: ट्विस्ट
animated: एनिमेटेड एनीमेटेड
animation: एनिमेशन एनीमेशन
hook: हुक
relatable: रिलेटेबल
box: बॉक्स
line: लाइन
lines: लाइन्स लाइंस
scroll: स्क्रॉल स्क्रोल
pack: पैक
feed: फीड फ़ीड
situation: सिचुएशन सिचुएशंस
situations: सिचुएशन्स
emotion: इमोशन
emotions: इमोशन्स इमोशंस
emotional: इमोशनल
relations: रिलेशन्स रिलेशंस
mistake: मिस्टेक
mistakes: मिस्टेक्स
copy: कॉपी
famous: फेमस
cartoon: कार्टून
platform: प्लेटफॉर्म प्लेटफ़ॉर्म
platforms: प्लेटफॉर्म्स प्लेटफ़ॉर्म्स
remove: रिमूव
structure: स्ट्रक्चर
Flow: फ्लो
Edits: एडिट्स
episodes: एपिसोड्स
basics: बेसिक्स
basic: बेसिक
clear: क्लियर
clip: क्लिप
clips: क्लिप्स
location: लोकेशन
locations: लोकेशन्स लोकेशंस
Ask: आस्क
paste: पेस्ट
explain: एक्सप्लेन
side: साइड
interesting: इंटरेस्टिंग इन्टरेस्टिंग
natural: नेचुरल
it: इट
prompt: प्रॉम्प्ट प्रोम्प्ट
prompts: प्रॉम्प्ट्स प्रोम्प्ट्स
scene: सीन
scenes: सीन्स
shot: शॉट
shots: शॉट्स
script: स्क्रिप्ट
voice: वॉइस वॉयस
voiceover: वॉइसओवर
cute: क्यूट
funny: फनी फ़नी
comedy: कॉमेडी
angle: एंगल
zoom: ज़ूम जूम
speed: स्पीड
slow: स्लो
motion: मोशन
generate: जनरेट
create: क्रिएट
reference: रेफरेंस रेफ़रेंस
consistent: कंसिस्टेंट
premium: प्रीमियम
subscription: सब्सक्रिप्शन
Canva: कैनवा
InShot: इनशॉट
Midjourney: मिडजर्नी
Veo: वीओ
character's: कैरेक्टर'स
dialogue: डायलॉग
dialogues: डायलॉग्स
input: इनपुट
output: आउटपुट
quick: क्विक
suit: सूट
agent: एजेंट एजेन्ट
skill: स्किल
planner: प्लानर
travel-planner: ट्रैवल-प्लानर
slash: स्लैश
brief: ब्रीफ
dates: डेट्स
date: डेट
table: टेबल
destination: डेस्टिनेशन
destinations: डेस्टिनेशंस डेस्टिनेशन्स
budget: बजट
trip: ट्रिप
visa: वीज़ा वीजा
passport: पासपोर्ट
flight: फ्लाइट
season: सीज़न सीजन
rates: रेट्स
rate: रेट
booking: बुकिंग
instructions: इंस्ट्रक्शंस इंस्ट्रक्शन्स
menu: मेन्यू मेनू
send: सेंड
planning: प्लानिंग
rules: रूल्स
surprise: सरप्राइज़ सरप्राइज
jet: जेट
lag: लैग
lighting: लाइटिंग
park: पार्क
shorts: शॉर्ट्स
short: शॉर्ट
easy: ईज़ी ईजी
"""

EXACT: Dict[str, str] = {}
for _line in _RAW.strip().splitlines():
    _en, _, _deva = _line.partition(":")
    for _d in _deva.split():
        EXACT[unicodedata.normalize("NFC", _d)] = _en.strip()

_KEYS: Optional[Dict[str, str]] = None


def _keys() -> Dict[str, str]:
    global _KEYS
    if _KEYS is None:
        from .hinglish import phonetic_key
        _KEYS = {}
        for d, en in EXACT.items():
            k = phonetic_key(d)
            if len(k) >= 6:
                _KEYS.setdefault(k, en)
    return _KEYS


def english_for(deva_word: str) -> Optional[str]:
    """English spelling for a Devanagari-written English word, or None."""
    w = unicodedata.normalize("NFC", deva_word)
    if w in EXACT:
        return EXACT[w]
    from .hinglish import COMMON, phonetic_key
    if w in COMMON:            # a real Hindi word - never replace it
        return None
    k = phonetic_key(w)
    return _keys().get(k) if len(k) >= 6 else None
