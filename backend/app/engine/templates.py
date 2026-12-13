"""Every line Anvaya speaks. Lines are fixed templates (never LLM-generated) so the
language and the safety wording stay exactly as designed. Each entry: (text, english_gloss)."""

LINES: dict[str, dict[str, tuple[str, str]]] = {
    "hi": {
        "greeting_outbound": ("Namaste {honorific}, main Anvaya. {slot_word} ki dawai ka samay ho gaya. Do minute baat karein?",
                              "Hello {honorific}, I'm Anvaya. It's time for your {slot_en} medicines. Can we talk for two minutes?"),
        "greeting_inbound": ("Namaste {honorific}, main Anvaya. Boliye, kya baat hai?",
                             "Hello {honorific}, I'm Anvaya. Tell me, what's the matter?"),
        "ask_dose": ("{brand}, {look}, le li?", "{brand}, {look_en}, taken?"),
        "ask_dose_simple": ("{brand}, {look} — li ya nahi?", "{brand}, the {look_en} — taken or not?"),
        "ask_reason": ("Koi baat nahi. Kyun reh gayi?", "That's okay. Why was it missed?"),
        "ask_since": ("Yeh kab se ho raha hai?", "Since when has this been happening?"),
        "ask_sleep": ("Raat ko neend kaisi aayi?", "How did you sleep last night?"),
        "ask_appetite": ("Aur bhookh theek lag rahi hai?", "And is your appetite okay?"),
        "wellbeing_followup": ("Kya hua, thoda bataiye?", "What happened? Tell me a little."),
        "ask_stock": ("{brand}, {look}. Kitni goliyan bachi hain?", "{brand}, the {look_en}. How many tablets are left?"),
        "confirm_number": ("{number_words} goliyan, sahi hai na?", "{number} tablets, is that right?"),
        "close_next": ("Bahut achha ji. {next_time} phir baat karenge. Apna khayal rakhiye. Namaste.", "Thank you. We'll talk again {next_time_en}. Take care, goodbye."),
        "bye_later": ("Koi baat nahi ji. Main aadhe ghante mein phir phone karti hoon. Namaste.", "No problem. I'll call again in half an hour. Goodbye."),
        "are_you_there": ("Hello? Aawaz aa rahi hai?", "Hello? Can you hear me?"),
        "bye_silence": ("Lagta hai abhi baat nahi ho paa rahi. Koi baat nahi, main thodi der mein phir phone karti hoon. Namaste.",
                        "Looks like we can't talk right now. I'll call again shortly. Goodbye."),
        "noisy": ("Aawaz saaf nahi aa rahi. Phone thoda munh ke paas rakh lijiye.", "I can't hear clearly. Please hold the phone a little closer."),
        "red_flag": ("Yeh zaroori hai. Main abhi aapke {relation_word} ko bata rahi hoon. Takleef badhe toh 108 par call karein.",
                     "This is important. I'm telling your {relation_en} right now. If it gets worse, call 108."),
        "anything_else": ("Ji, samajh gayi. Aur kuch batana hai?", "I understand. Anything else?"),
        "anything_else_q": ("Aur kuch batana hai?", "Anything else?"),
        "caregiver_urgent": ("Namaste, main Anvaya. {honorific} ne abhi {symptom_word} ki baat ki hai. Kripya unhe turant call karein.",
                            "Hello, I'm Anvaya. {honorific} just mentioned {symptom_word}. Please call them right away."),
        "concern_recorded": ("Achha ji. Yeh sab main aapke {relation_word} ko bata dungi. Apna khayal rakhiye. Namaste.",
                             "Alright. I'll tell your {relation_en} all of this. Take care, goodbye."),
        "pending_ok": ("Achha, toh abhi le lijiye. Main bees minute mein phir pooch lungi.",
                       "Okay, take it now. I'll check again in twenty minutes."),
        "correction_readback": ("Achha, toh {brand}, {look} — {status_word}. Samajh gayi.", "Okay, so {brand}, the {look_en}: {status_en}. Got it."),
        "extra_noted": ("Achha, main aapke {relation_word} ko bata dungi.", "I see, I'll let your {relation_en} know."),
        "ran_out_ok": ("Koi baat nahi, main aapke {relation_word} ko bata dungi, woh mangwa denge.", "That's okay, I'll tell your {relation_en}, they'll get more."),
        "unclear_saved": ("Koi baat nahi. Main aapke {relation_word} ko bata dungi, woh dekh lenge.", "That's okay. I'll let your {relation_en} know, they'll check."),
        "reask": ("Maaf kijiye, theek se sunai nahi diya.", "Sorry, I didn't catch that."),
        "say_yes_no": ("Bas haan ya na bol dijiye.", "Just yes or no is fine."),
        "noted": ("Ji, samajh gayi.", "I understand."),
        "health_only": ("Ji. Main sehat aur dawai ki baat ke liye hoon. Sehat ki koi baat batani hai?", "I'm here for your health and medicines. Anything about your health?"),
        "hold_on": ("Ji, main ruki hoon. Aaram se.", "Of course, I'll wait. Take your time."),
        "greeting_inbound_meds": ("Namaste {honorific}, main Anvaya. Pehle aaj ki dawai pooch leti hoon, phir aapki baat sunti hoon.", "Hello {honorific}, I'm Anvaya. Let me first ask about today's medicines, then I'll listen to you."),
        "followup_ask": ("{when} aapne {what} ki baat batayi thi. Ab kaisa hai?", "{when_en} you mentioned {what_en}. How is it now?"),
        "ack_followup_better": ("Yeh sunke achha laga.", "Good to hear that."),
        "ack_followup_same": ("Achha, abhi bhi hai. Main aapke {relation_word} ko bata dungi.", "I see, it's still there. I'll let your {relation_en} know."),
        "ack_poor_sleep": ("Achha, neend theek se nahi hui, samajh sakti hoon.", "I see, you didn't sleep well."),
        "ack_low_appetite": ("Achha, bhookh kam lag rahi hai, samajh sakti hoon.", "I see, your appetite is low."),
        "ack_forgot": ("Achha, bhool gaye the, koi baat nahi.", "I see, you forgot. That's alright."),
        "ack_side_effect": ("Achha, isse takleef hoti hai, samajh sakti hoon.", "I see, it troubles you."),
        "ack_felt_fine": ("Achha, tabiyat theek lag rahi thi.", "I see, you were feeling fine."),
    },
    "ta": {
        "greeting_outbound": ("வணக்கம் {honorific}, நான் அன்வயா. {slot_word} மாத்திரை நேரம் ஆச்சு. இரண்டு நிமிஷம் பேசலாமா?",
                              "Hello {honorific}, I'm Anvaya. It's time for your {slot_en} medicines. Can we talk for two minutes?"),
        "greeting_inbound": ("வணக்கம் {honorific}, நான் அன்வயா. சொல்லுங்க, என்ன ஆச்சு?",
                             "Hello {honorific}, I'm Anvaya. Tell me, what's the matter?"),
        "ask_dose": ("{brand}, {look}, சாப்பிட்டீங்களா?", "{brand}, {look_en}, taken?"),
        "ask_dose_simple": ("{brand}, {look} — சாப்பிட்டீங்களா இல்லையா?", "{brand}, the {look_en} — taken or not?"),
        "ask_reason": ("பரவாயில்லை. ஏன் விட்டுப்போச்சு?", "That's okay. Why was it missed?"),
        "ask_since": ("எத்தனை நாளா இப்படி இருக்கு?", "Since when has this been happening?"),
        "ask_sleep": ("ராத்திரி நல்லா தூங்குனீங்களா?", "How did you sleep last night?"),
        "ask_appetite": ("பசி நல்லா எடுக்குதா?", "And is your appetite okay?"),
        "wellbeing_followup": ("என்ன ஆச்சு, கொஞ்சம் சொல்லுங்க?", "What happened? Tell me a little."),
        "ask_stock": ("{brand}, {look}. இன்னும் எத்தனை மாத்திரை இருக்கு?", "{brand}, the {look_en}. How many tablets are left?"),
        "confirm_number": ("{number_words} மாத்திரை இருக்கு, சரிதானே?", "{number} tablets, is that right?"),
        "close_next": ("சரிங்க, மறுபடி {next_time} பேசலாம். உடம்பைப் பாத்துக்கோங்க. வணக்கம்.", "Thank you. We'll talk again {next_time_en}. Take care, goodbye."),
        "bye_later": ("சரி, அரை மணி நேரம் கழிச்சு மறுபடி கூப்பிடுறேன். வணக்கம்.", "Okay, I'll call again in half an hour. Goodbye."),
        "are_you_there": ("ஹலோ, கேக்குதுங்களா?", "Hello? Can you hear me?"),
        "bye_silence": ("இப்போ பேச முடியலை போல. கொஞ்ச நேரத்துல மறுபடி கூப்பிடுறேன். வணக்கம்.",
                        "Looks like we can't talk right now. I'll call again shortly. Goodbye."),
        "noisy": ("சத்தம் சரியா கேக்கலை. போனை கொஞ்சம் வாய்கிட்ட வெச்சு பேசுங்க.", "I can't hear clearly. Please hold the phone a little closer."),
        "red_flag": ("இது முக்கியம். நான் இப்போதே உங்கள் {relation_word} சொல்கிறேன். அதிகமானால் 108-க்கு அழையுங்கள்.",
                     "This is important. I'm telling your {relation_en} right now. If it gets worse, call 108."),
        "anything_else": ("சரிங்க. வேற ஏதாவது சொல்லணுமா?", "I understand. Anything else?"),
        "anything_else_q": ("வேற ஏதாவது சொல்லணுமா?", "Anything else?"),
        "caregiver_urgent": ("வணக்கம், நான் அன்வயா. {honorific} இப்போது {symptom_word} பற்றி சொன்னார். தயவுசெய்து உடனே அவரை அழையுங்கள்.",
                            "Hello, I'm Anvaya. {honorific} just mentioned {symptom_word}. Please call them right away."),
        "concern_recorded": ("சரிங்க. இதெல்லாம் உங்க {relation_word} சொல்லிடுறேன். உடம்பைப் பாத்துக்கோங்க. வணக்கம்.",
                             "Alright. I'll tell your {relation_en} all of this. Take care, goodbye."),
        "pending_ok": ("சரிங்க, இப்போ போட்டுக்கோங்க. இருபது நிமிஷம் கழிச்சு மறுபடி கேக்குறேன்.",
                       "Okay, take it now. I'll check again in twenty minutes."),
        "correction_readback": ("சரி, அப்போ {brand}, {look} — {status_word}. புரிஞ்சுது.", "Okay, so {brand}, the {look_en}: {status_en}. Got it."),
        "extra_noted": ("சரி, உங்க {relation_word} சொல்லிடுறேன்.", "I see, I'll let your {relation_en} know."),
        "ran_out_ok": ("பரவாயில்லைங்க, உங்க {relation_word} சொல்லிடுறேன், வாங்கி வெச்சுடுவாங்க.", "That's okay, I'll tell your {relation_en}, they'll get more."),
        "unclear_saved": ("பரவாயில்லைங்க, உங்க {relation_word} சொல்லிடுறேன், அவங்க பாத்துக்குவாங்க.", "That's okay. I'll let your {relation_en} know, they'll check."),
        "reask": ("மன்னிச்சுக்கோங்க, சரியா கேக்கலை.", "Sorry, I didn't catch that."),
        "say_yes_no": ("ஆமா இல்லை மட்டும் சொல்லுங்க.", "Just say yes or no."),
        "noted": ("சரிங்க, புரிஞ்சுது.", "I understand."),
        "health_only": ("சரிங்க. நான் உடல்நலம், மாத்திரை விஷயத்துக்காக தான். உடம்பு பத்தி ஏதாவது சொல்லணுமா?", "I'm here for your health and medicines. Anything about your health?"),
        "hold_on": ("சரிங்க, காத்திருக்கேன். மெதுவா வாங்க.", "Of course, I'll wait. Take your time."),
        "greeting_inbound_meds": ("வணக்கம் {honorific}, நான் அன்வயா. முதல்ல இன்னைக்கு மாத்திரை பத்தி கேக்கறேன், அப்புறம் நீங்க சொல்றதை கேக்கறேன்.", "Hello {honorific}, I'm Anvaya. Let me first ask about today's medicines, then I'll listen to you."),
        "followup_ask": ("{when} {what} பத்தி சொன்னீங்க. இப்போ எப்படி இருக்கு?", "{when_en} you mentioned {what_en}. How is it now?"),
        "ack_followup_better": ("கேக்க சந்தோஷமா இருக்கு.", "Good to hear that."),
        "ack_followup_same": ("சரி, இன்னும் இருக்கு. உங்க {relation_word} சொல்லிடுறேன்.", "I see, it's still there. I'll let your {relation_en} know."),
        "ack_poor_sleep": ("சரி, தூக்கம் சரியா வரலை, புரியுது.", "I see, you didn't sleep well."),
        "ack_low_appetite": ("சரி, பசி கம்மியா இருக்கு, புரியுது.", "I see, your appetite is low."),
        "ack_forgot": ("சரி, மறந்துட்டீங்க, பரவாயில்லை.", "I see, you forgot. That's alright."),
        "ack_side_effect": ("சரி, அது ஒத்துக்கலை, புரியுது.", "I see, it troubles you."),
        "ack_felt_fine": ("சரி, நல்லா இருக்குன்னு தோணுச்சு.", "I see, you were feeling fine."),
    },
    "mr": {
        "greeting_outbound": ("Namaskar {honorific}, mi Anvaya. {slot_word} aushadhachi vel jhali. Don minute bolaycha?",
                              "Hello {honorific}, I'm Anvaya. It's time for your {slot_en} medicines. Can we talk for two minutes?"),
        "greeting_inbound": ("Namaskar {honorific}, mi Anvaya. Sanga, kay jhala?", "Hello {honorific}, I'm Anvaya. Tell me, what's the matter?"),
        "ask_dose": ("{brand}, {look}, ghetli ka?", "{brand}, {look_en}, taken?"),
        "ask_dose_simple": ("{brand}, {look} — ghetli ka nahi?", "{brand}, the {look_en} — taken or not?"),
        "ask_reason": ("Kahi harkat nahi. Kay jhala, ka rahili?", "That's okay. Why was it missed?"),
        "ask_since": ("He kadhipasun hotay?", "Since when has this been happening?"),
        "ask_sleep": ("Jhop kashi jhali?", "How did you sleep?"),
        "ask_appetite": ("Bhuk barobar aahe ka?", "Is your appetite okay?"),
        "wellbeing_followup": ("Thoda sanga, kay tras aahe?", "Tell me a little, what's the trouble?"),
        "ask_stock": ("{brand}, {look}. Kiti golya urlya aahet?", "{brand}, the {look_en}. How many tablets are left?"),
        "confirm_number": ("{number_words} golya, barobar na?", "{number} tablets, is that right?"),
        "close_next": ("Bara, {next_time} parat bolu. Kaalji ghya. Namaskar.", "Thank you. We'll talk again {next_time_en}. Take care, goodbye."),
        "bye_later": ("Harkat nahi, ardhya tasane parat phone karte. Namaskar.", "No problem. I'll call again in half an hour. Goodbye."),
        "are_you_there": ("Halo, awaaj yetoy ka?", "Hello? Can you hear me?"),
        "bye_silence": ("Atta bolna hot nahi vatatay. Thodya velane parat call karte. Namaskar.",
                        "Looks like we can't talk right now. I'll call again shortly. Goodbye."),
        "noisy": ("Awaaj nit yet nahi. Phone thoda tondajaval dhara.", "I can't hear clearly. Please hold the phone a little closer."),
        "red_flag": ("He mahatvacha aahe. Mi atta tumchya {relation_word} sangte. Tras vadhla tar 108 la call kara.",
                     "This is important. I'm telling your {relation_en} right now. If it gets worse, call 108."),
        "anything_else": ("Bara. Ajun kahi sangaycha aahe ka?", "I understand. Anything else?"),
        "anything_else_q": ("Ajun kahi sangaycha aahe?", "Anything else?"),
        "caregiver_urgent": ("Namaskar, mi Anvaya. {honorific} ni nukatach {symptom_word} baddal sangitla. Krupaya tyanna lagech phone kara.",
                            "Hello, I'm Anvaya. {honorific} just mentioned {symptom_word}. Please call them right away."),
        "concern_recorded": ("Bara. He sagla mi tumchya {relation_word} sangte. Kaalji ghya. Namaskar.",
                             "Alright. I'll tell your {relation_en} all of this. Take care, goodbye."),
        "pending_ok": ("Bara, atta ghya. Vees minitani parat vicharte.", "Okay, take it now. I'll check again in twenty minutes."),
        "correction_readback": ("Bara, mhanje {brand}, {look} — {status_word}. Samajla.", "Okay, so {brand}, the {look_en}: {status_en}. Got it."),
        "extra_noted": ("Bara, mi tumchya {relation_word} sangte.", "I see, I'll let your {relation_en} know."),
        "ran_out_ok": ("Harkat nahi, mi tumchya {relation_word} sangte, te aanun detil.", "That's okay, I'll tell your {relation_en}, they'll get more."),
        "unclear_saved": ("Harkat nahi, mi tumchya {relation_word} sangte, te baghtil.", "That's okay. I'll let your {relation_en} know, they'll check."),
        "reask": ("Maaf kara, nit aikla nahi.", "Sorry, I didn't catch that."),
        "say_yes_no": ("Fakta ho kiva nahi sanga.", "Just say yes or no."),
        "noted": ("Bara, samajla.", "I understand."),
        "health_only": ("Bara. Mi tabyet aani aushadhansathi aahe. Tabyetibaddal kahi sangaycha aahe ka?", "I'm here for your health and medicines. Anything about your health?"),
        "hold_on": ("Ho, mi thambte. Aaramat.", "Of course, I'll wait. Take your time."),
        "greeting_inbound_meds": ("Namaskar {honorific}, mi Anvaya. Aadhi aajchi aushadha vicharte, mag tumcha aikte.", "Hello {honorific}, I'm Anvaya. Let me first ask about today's medicines, then I'll listen to you."),
        "followup_ask": ("{when} tumhi {what} baddal sangitla hota. Aata kasa vatatay?", "{when_en} you mentioned {what_en}. How is it now?"),
        "ack_followup_better": ("He aikun bara vatla.", "Good to hear that."),
        "ack_followup_same": ("Bara, ajun aahe. Mi tumchya {relation_word} sangte.", "I see, it's still there. I'll let your {relation_en} know."),
        "ack_poor_sleep": ("Bara, jhop nit nahi jhali, samajla.", "I see, you didn't sleep well."),
        "ack_low_appetite": ("Bara, bhook kami aahe, samajla.", "I see, your appetite is low."),
        "ack_forgot": ("Bara, visarlat, harkat nahi.", "I see, you forgot. That's alright."),
        "ack_side_effect": ("Bara, tyane tras hoto, samajla.", "I see, it troubles you."),
        "ack_felt_fine": ("Bara, bara vatat hota.", "I see, you were feeling fine."),
    },
    "en": {
        "greeting_outbound": ("Namaste {honorific}, I'm Anvaya. It's time for your {slot_word} medicines. Can we talk for two minutes?",
                              "Hello {honorific}, I'm Anvaya. It's time for your {slot_en} medicines. Can we talk for two minutes?"),
        "greeting_inbound": ("Namaste {honorific}, I'm Anvaya. Tell me, what's the matter?", "Hello {honorific}, I'm Anvaya. Tell me, what's the matter?"),
        "ask_dose": ("{brand}, {look}, did you take it?", "{brand}, {look_en}, taken?"),
        "ask_dose_simple": ("{brand}, the {look} — did you take it?", "{brand}, the {look_en} — taken or not?"),
        "ask_reason": ("That's alright. What happened, what made you miss it?", "That's okay. Why was it missed?"),
        "ask_since": ("Since when has this been happening?", "Since when?"),
        "ask_sleep": ("How did you sleep?", "How did you sleep?"),
        "ask_appetite": ("And are you eating well?", "And is your appetite okay?"),
        "wellbeing_followup": ("Tell me a little, what's the trouble?", "Tell me a little, what's the trouble?"),
        "ask_stock": ("{brand}, the {look}. How many tablets are left?", "{brand}, the {look_en}. How many tablets are left?"),
        "confirm_number": ("{number_words} tablets, is that right?", "{number} tablets, is that right?"),
        "close_next": ("Thank you. I'll call again in the {next_time}. Take care, goodbye.", "Thank you. We'll talk again {next_time_en}. Take care, goodbye."),
        "bye_later": ("Okay, I'll call again in half an hour. Goodbye.", "Okay, I'll call again in half an hour. Goodbye."),
        "are_you_there": ("Hello? Can you hear me?", "Are you there?"),
        "bye_silence": ("Looks like we can't talk right now. I'll call again shortly. Goodbye.",
                        "Looks like we can't talk right now. I'll call again shortly. Goodbye."),
        "noisy": ("Please come a little closer to the phone.", "Please come a little closer to the phone."),
        "red_flag": ("This is important. I'm telling your {relation_word} right now. If it gets worse, call 108.",
                     "This is important. I'm telling your {relation_en} right now. If it gets worse, call 108."),
        "anything_else": ("I see. Is there anything else?", "I understand. Anything else?"),
        "anything_else_q": ("Anything else?", "Anything else?"),
        "caregiver_urgent": ("Hello, this is Anvaya. {honorific} just mentioned {symptom_word}. Please call them right away.",
                            "Hello, this is Anvaya. {honorific} just mentioned {symptom_word}. Please call them right away."),
        "concern_recorded": ("Thank you for telling me. I'll let your {relation_word} know. Take care, goodbye.",
                             "Alright. I'll tell your {relation_en} all of this. Take care, goodbye."),
        "pending_ok": ("Okay, please take it now. I'll ask again in twenty minutes.", "Okay, please take it now. I'll ask again in twenty minutes."),
        "correction_readback": ("Got it, so {brand}, the {look}: {status_word}.", "Okay, so {brand}, the {look_en}: {status_en}. Got it."),
        "extra_noted": ("I see. I'll let your {relation_word} know.", "I see, I'll let your {relation_en} know."),
        "ran_out_ok": ("That's okay, I'll tell your {relation_word} so they can get more.", "That's okay, I'll tell your {relation_en}, they'll get more."),
        "unclear_saved": ("That's okay, I'll let your {relation_word} know.", "That's okay, I'll let your {relation_en} know."),
        "reask": ("Sorry, I didn't catch that.", "Sorry, could you say that again?"),
        "say_yes_no": ("Just say yes or no.", "Just say yes or no."),
        "noted": ("I see, thank you for telling me.", "I understand."),
        "health_only": ("I see. I'm here for your health and medicines. Is there anything about your health?", "I'm here for your health and medicines. Anything about your health?"),
        "hold_on": ("Of course, I'll wait. Take your time.", "Of course, I'll wait. Take your time."),
        "greeting_inbound_meds": ("Hello {honorific}, I'm Anvaya. Let me first ask about today's medicines, then I'll listen to you.", "Hello {honorific}, I'm Anvaya. Let me first ask about today's medicines, then I'll listen to you."),
        "followup_ask": ("{when} you mentioned {what}. How is it now?", "{when_en} you mentioned {what_en}. How is it now?"),
        "ack_followup_better": ("Good to hear that.", "Good to hear that."),
        "ack_followup_same": ("I see, it's still there. I'll let your {relation_word} know.", "I see, it's still there. I'll let your {relation_en} know."),
        "ack_poor_sleep": ("I see, you didn't sleep well.", "I see, you didn't sleep well."),
        "ack_low_appetite": ("I see, your appetite is low.", "I see, your appetite is low."),
        "ack_forgot": ("I see, you forgot. That's alright.", "I see, you forgot. That's alright."),
        "ack_side_effect": ("I see, it troubles you.", "I see, it troubles you."),
        "ack_felt_fine": ("I see, you were feeling fine.", "I see, you were feeling fine."),
    },
}

KEYS = list(LINES["hi"].keys())

# Spoken the instant the patient stops talking, while the reply is being prepared (masks latency).
# Neutral sounds only: they play BEFORE the reply is known (could be a red flag), so never "theek hai"/"okay".
ACKS = {"hi": ["Ji.", "Hmm."], "mr": ["Hmm.", "Ho."],
        "ta": ["ம்ம்.", "அப்படியா."], "en": ["Mm.", "I see."]}

# Spoken to a caregiver by the urgent call: the red-flag kind (see keywords.RED_FLAGS) in each language.
SYMPTOM_WORD = {
    "hi": {"chest_pain": "seene mein dard", "breathlessness": "saans phoolna", "fainting": "behoshi",
           "confusion": "uljhan", "blood_in_cough": "khansi mein khoon",
           "sugar_high": "sugar zyada", "sugar_low": "sugar kam", "bp_high": "BP zyada", "bp_low": "BP kam",
           "_": "ek zaroori takleef"},
    "ta": {"chest_pain": "நெஞ்சு வலி", "breathlessness": "மூச்சுத் திணறல்", "fainting": "மயக்கம்",
           "confusion": "குழப்பம்", "blood_in_cough": "இருமலில் ரத்தம்",
           "sugar_high": "சர்க்கரை அதிகம்", "sugar_low": "சர்க்கரை குறைவு", "bp_high": "ரத்த அழுத்தம் அதிகம்",
           "bp_low": "ரத்த அழுத்தம் குறைவு", "_": "ஒரு முக்கியமான உடல்நலப் பிரச்சினை"},
    "mr": {"chest_pain": "chhatit dukh", "breathlessness": "dam lagne", "fainting": "chakkar yene",
           "confusion": "gondhal", "blood_in_cough": "khokalyatun rakta",
           "sugar_high": "sakhar jasta", "sugar_low": "sakhar kami", "bp_high": "BP jasta", "bp_low": "BP kami",
           "_": "ek mahatvachi tras"},
    "en": {"chest_pain": "chest pain", "breathlessness": "breathlessness", "fainting": "fainting",
           "confusion": "confusion", "blood_in_cough": "blood in cough",
           "sugar_high": "high sugar", "sugar_low": "low sugar", "bp_high": "high BP", "bp_low": "low BP",
           "_": "a serious health problem"},
}

SLOT_WORD = {"hi": {"morning": "Subah", "evening": "Shaam"}, "ta": {"morning": "காலை", "evening": "மாலை"},
             "mr": {"morning": "Sakalchya", "evening": "Sandhyakalchya"}, "en": {"morning": "morning", "evening": "evening"}}
RELATION_WORD = {"hi": {"son": "bete", "daughter": "beti", "other": "parivaar"},
                 "ta": {"son": "மகனுக்கு", "daughter": "மகளுக்கு", "other": "குடும்பத்தினருக்கு"},
                 "mr": {"son": "mulala", "daughter": "mulila", "other": "kutumbala"},
                 "en": {"son": "son", "daughter": "daughter", "other": "family"}}
STATUS_WORD = {"hi": {"taken": "le li", "missed": "nahi li", "partial": "aadhi li", "unclear": "pakka pata nahi chala", "pending": "abhi leni hai"},
               "ta": {"taken": "சாப்பிட்டீங்க", "missed": "சாப்பிடலை", "partial": "பாதி சாப்பிட்டீங்க", "unclear": "தெரியலை", "pending": "இன்னும் இல்லை"},
               "mr": {"taken": "ghetli", "missed": "nahi ghetli", "partial": "ardhi ghetli", "unclear": "mahit nahi", "pending": "baaki aahe"},
               "en": {"taken": "taken", "missed": "not taken", "partial": "partly taken", "unclear": "unclear", "pending": "pending"}}

class _Safe(dict):
    def __missing__(self, key):
        return ""


def line(lang: str, key: str, **kw) -> tuple[str, str]:
    table = LINES.get(lang, LINES["en"])
    text, en = table.get(key) or LINES["en"][key]
    return text.format_map(_Safe(kw)).strip(), en.format_map(_Safe(kw)).strip()


def time_words(lang: str, slot: str, hhmm: str) -> tuple[str, str]:
    h, m = map(int, hhmm.split(":"))
    h12 = h % 12 or 12
    mins = f":{m:02d}" if m else ""
    en = f"{'morning' if slot == 'morning' else 'evening'} at {h12}{mins} {'am' if h < 12 else 'pm'}"
    if lang == "hi":
        return f"{SLOT_WORD['hi'][slot].lower()} {h12}{mins} baje", en
    if lang == "ta":
        return f"{SLOT_WORD['ta'][slot]} {h12}{mins} மணிக்கு", en
    if lang == "mr":
        return f"{'sakali' if slot == 'morning' else 'sandhyakali'} {h12}{mins} vajta", en
    return en, en




def close_time_words(lang: str, slot: str, hhmm: str) -> tuple[str, str]:
    """Time words for the goodbye line. Shared by the engine and TTS warm-up so the cached audio matches."""
    words, en = time_words(lang, slot, hhmm)
    if lang != "en":  # starts a sentence in hi/mr ("Shaam 8 baje phir baat karenge")
        words = words[:1].upper() + words[1:]
    return words, en


# Follow-up on a problem she reported before: "Kal aapne chakkar ki baat batayi thi. Ab kaisa hai?"
FOLLOWUP_WHEN = {  # reported today, 1 day ago, 2 days ago, earlier
    "hi": ["Aaj", "Kal", "Parson", "Pichhli baar"],
    "ta": ["இன்னைக்கு", "நேத்து", "முந்தாநாள்", "போன தடவை"],
    "mr": ["Aaj", "Kaal", "Parva", "Maagchya veli"],
    "en": ["Earlier today", "Yesterday", "The day before yesterday", "Last time"],
}
FOLLOWUP_WHAT = {
    "hi": {"dizziness": "chakkar", "nausea": "ji machlane", "headache": "sir dard", "stomach_pain": "pet dard",
           "knee_pain": "ghutne ke dard", "back_pain": "kamar dard", "breathlessness": "saans phoolne",
           "chest_pain": "seene mein dard", "side_effect": "dawai se takleef", "": "tabiyat"},
    "ta": {"dizziness": "தலைசுற்றல்", "nausea": "குமட்டல்", "headache": "தலைவலி", "stomach_pain": "வயிற்று வலி",
           "knee_pain": "முட்டி வலி", "back_pain": "முதுகு வலி", "breathlessness": "மூச்சு வாங்குறது",
           "chest_pain": "நெஞ்சு வலி", "side_effect": "மாத்திரை பிரச்சனை", "": "உடம்பு"},
    "mr": {"dizziness": "chakkar", "nausea": "malmal", "headache": "doke dukhi", "stomach_pain": "pot dukhi",
           "knee_pain": "gudghe dukhi", "back_pain": "kambar dukhi", "breathlessness": "dham lagne",
           "chest_pain": "chhatit dukhne", "side_effect": "aushadhacha tras", "": "tabyet"},
    "en": {"dizziness": "feeling dizzy", "nausea": "nausea", "headache": "a headache", "stomach_pain": "stomach pain",
           "knee_pain": "knee pain", "back_pain": "back pain", "breathlessness": "shortness of breath",
           "chest_pain": "chest pain", "side_effect": "a problem with a medicine", "": "not feeling well"},
}


def followup_words(lang: str, name: str, days_ago: int) -> dict:
    when = FOLLOWUP_WHEN.get(lang, FOLLOWUP_WHEN["en"])
    what = FOLLOWUP_WHAT.get(lang, FOLLOWUP_WHAT["en"])
    i = min(max(days_ago, 0), 3)
    return {"when": when[i], "what": what.get(name, what[""]),
            "when_en": FOLLOWUP_WHEN["en"][i], "what_en": FOLLOWUP_WHAT["en"].get(name, FOLLOWUP_WHAT["en"][""])}
