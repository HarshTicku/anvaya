# Getting the real reason for a missed dose

Status: built, not committed. Not yet tried on a live voice call.

## Intent
When a medicine was missed or only partly taken, find out why, so the family and doctor can act on it.
The call stays short and professional.

**Goals:** a usable reason even when the first answer is vague or off-track.
**Non-goals:** persuading the patient, giving advice, changing other questions beyond the two call changes below.
**Failure even if it works:** the patient feels interrogated, or the call gets noticeably longer.

## Approaches
| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | Fixed follow-up lines; the AI only decides which case the answer is | Predictable and safe, less varied | **Chosen** |
| B | AI writes the follow-up | More natural, can drift into advice or odd phrasing | Rejected |

## Flow
First question, unchanged: "Kyun reh gayi?" It is skipped if the reason was already given.

| The answer is | Example | Anvaya says | Then |
|---|---|---|---|
| Forgot | "bhool gaya" | acknowledgement, as today | next |
| Side effect | "chakkar aate hain" | "Yeh kab se ho raha hai?" | family alert, as today |
| Ran out | "khatam ho gayi" | as today | family alert, as today |
| Felt fine, so skipped | "theek lag raha tha" | acknowledgement, as today | next |
| Another clear reason (fasting, travelling, cost, hard to swallow) | "vrat tha" | acknowledgement | save their words, next |
| Refusal | "mujhe nahi leni" | "Theek hai ji. Main aapke bete ko bata dungi." | family alert, next |
| **Vague** | "bas aise hi", "pata nahi" | "Yaad nahi raha, ya lene se koi takleef hui?" | read the reply with this same table |
| **Unrelated** | "aaj mausam accha hai" | "Ji. Aur {medicine} kyun reh gayi?" | read the reply with this same table |

"Bete" follows the caregiver's relation, as in existing lines.

## Lines in every language
The flow is decided once; each patient hears it in their own set language.

| Line | Hindi | Tamil | Marathi | English |
|---|---|---|---|---|
| First question (existing) | Koi baat nahi. Kyun reh gayi? | பரவாயில்லை. ஏன் விட்டுப்போச்சு? | Kahi harkat nahi. Kay jhala, ka rahili? | That's alright. What happened, what made you miss it? |
| Vague (new) | Yaad nahi raha, ya lene se koi takleef hui? | மறந்துட்டீங்களா, இல்ல சாப்பிட்டா ஏதாவது தொந்தரவு இருக்கா? | Visarlat ka, ki ghetlyavar kahi tras jhala? | Did you forget, or did it cause you any trouble? |
| Unrelated (new) | Ji. Aur {medicine} kyun reh gayi? | சரிங்க. {medicine} ஏன் விட்டுப்போச்சு? | Bara. Aani {medicine} ka rahili? | I see. And why did you miss the {medicine}? |
| Refusal (new) | Theek hai ji. Main aapke {son} ko bata dungi. | சரிங்க, உங்க {son} சொல்லிடுறேன். | Bara, mi tumchya {son} sangte. | That's alright. I'll let your {son} know. |
| Still unclear (existing) | Koi baat nahi. Main aapke {son} ko bata dungi, woh dekh lenge. | பரவாயில்லைங்க, உங்க {son} சொல்லிடுறேன், அவங்க பாத்துக்குவாங்க. | Harkat nahi, mi tumchya {son} sangte, te baghtil. | That's okay, I'll let your {son} know. |

The new Hindi vague line replaces the earlier "Bhool gaye the…" wording, so it suits men and women.
`{son}` is the caregiver's relation word in that language. `{medicine}` is the name plus its look
("Metformin, safed gol goli"), as in every other line that names a medicine.

## Wait time by question (proposed)
How long a pause ends the patient's answer. Today it is 1.5 s for every question.

| Answer expected | Questions | Pause |
|---|---|---|
| Yes or no | greeting, "le li?" | 1.0 s |
| A few words | sleep, appetite, "since when?" | 1.5 s |
| Open | reason and its follow-up, "what happened?", "anything else?" | 2.2 s |

The wait for no answer at all stays 8 s. The server sends the pause with each question and the phone screen uses it.
The times are estimates to tune on real calls.

## Sleep and appetite: morning call only
Today both are asked on every call, so the evening call asks about "last night's sleep".
- Ask both on the morning call only. The evening call skips them.
- A patient with no morning call is asked on the evening call (my call, please check).
- If the morning call is missed or ends early, they are not moved to the evening.
- The follow-up "Kya hua, thoda bataiye?" stays attached to these two, so it also happens only when they are asked.

## Second missed medicine: "same reason?"
If an earlier medicine in the call already has a reason, ask this instead of "Kyun reh gayi?":

| Hindi | Tamil | Marathi | English |
|---|---|---|---|
| {medicine} bhi isi wajah se reh gayi? | {medicine} கூட அதே காரணத்தால விட்டுப்போச்சா? | {medicine} pan tyach karanane rahili ka? | Did you miss {medicine} for the same reason? |

- "Yes" saves the same reason, with the same family alert. "Since when?" is not asked again.
- A different reason in the answer is used directly. "No" or unclear asks "Kyun reh gayi?", with its one follow-up.
- If the earlier reason was "not given", the shortcut is not used.

## Shorter greeting
The closing question becomes: "Abhi baat karein?" / "இப்போ பேசலாமா?" / "Aata bolaycha?" / "Can we talk now?"

## Rules
- One follow-up at most for each missed medicine.
- Still vague or unrelated after it: save their exact words as "reason not given", say
  "Koi baat nahi. Main aapke bete ko bata dungi, woh dekh lenge.", alert the family (normal priority), next.
- A refusal that includes a reason ("nahi leni, chakkar aate hain") counts as that reason.
- A health remark that is not the reason (knee pain) is noted for the family, then she asks again using the unrelated line.
- Red flags and silence behave as today. Partial doses and recheck calls use the same flow.

## My calls, please check
- Two new saved reasons, "refused" and "not given", shown on the dashboard and doctor report.
- Only refusal and "not given" add new family alerts.
- The follow-up offers two choices, not three, so it is easy to answer.
- The Tamil and Marathi lines are my drafts and need a native speaker's check.

## Constraints
- The finale design lists a live demo on 13 Dec 2026 and keeps the script unchanged for it. Proposal: build this after the demo.

## Left to the builder
How the AI reports vague, unrelated and refusal; pre-recording the new lines; tests.
