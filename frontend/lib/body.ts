// Where a reported symptom sits on the body map, and which 3D icon stands for it.
// Plain substring rules on the symptom names the backend records (English snake_case, e.g. "knee_pain").
import type { Muscle } from "react-body-highlighter";

export type BodyPart = { region: string; muscles: Muscle[]; icon: string };

const RULES: [RegExp, BodyPart][] = [
  [/sleep|insomnia|tired|fatigue|weak/, { region: "Sleep & energy", muscles: ["head"], icon: "sleeping_face" }],
  [/dizz|head|confus|faint|vertigo|memory/, { region: "Head", muscles: ["head"], icon: "brain" }],
  [/blood/, { region: "Chest", muscles: ["chest"], icon: "drop_of_blood" }],
  [/breath|cough|lung|wheez/, { region: "Lungs", muscles: ["chest"], icon: "lungs" }],
  [/chest|heart|palpit/, { region: "Heart", muscles: ["chest"], icon: "anatomical_heart" }],
  [/appetite|hunger|food/, { region: "Appetite", muscles: ["abs"], icon: "green_salad" }],
  [/stomach|nausea|vomit|acid|gas|belly|abdom|diarr|constip/, { region: "Stomach", muscles: ["abs", "obliques"], icon: "green_salad" }],
  [/knee|joint/, { region: "Knees", muscles: ["knees"], icon: "bone" }],
  [/leg|foot|feet|swell|ankle|calf|cramp/, { region: "Legs", muscles: ["calves", "quadriceps"], icon: "bone" }],
  [/neck|throat/, { region: "Neck", muscles: ["neck"], icon: "stethoscope" }],
  [/arm|hand|shoulder|wrist|finger|numb/, { region: "Arms", muscles: ["forearm", "front-deltoids"], icon: "bone" }],
  [/back/, { region: "Back", muscles: ["obliques"], icon: "bone" }],
];

const GENERAL: BodyPart = { region: "General", muscles: [], icon: "stethoscope" };

export function bodyPart(name: string): BodyPart {
  const n = name.toLowerCase();
  return RULES.find(([re]) => re.test(n))?.[1] ?? GENERAL;
}

export const RED_FLAGS = new Set(["chest_pain", "breathlessness", "fainting", "confusion", "blood_in_cough"]);
// Containers, not symptoms (same list as backend services/insights.py)
export const NOT_SYMPTOMS = new Set(["concern", "note", "wellbeing_note", "side_effect"]);

export const pretty = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
