/**
 * The bank's white logo on the Mini App bank card, chosen by the card number's first six digits (its BIN).
 * The files are `public/banks/<key>.png` (120px square, transparent), cut from the white logo set the Owner
 * supplied (the Figma Community file «Logos of iranian banks»); the logos are the banks' own marks.
 */
import { asset } from "@/lib/asset";
import { toLatinDigits } from "@/lib/digits";

const BANK_NAMES: Record<string, string> = {
  ansar: "بانک انصار",
  ayandeh: "بانک آینده",
  dey: "بانک دی",
  "eghtesad-novin": "بانک اقتصاد نوین",
  gardeshgari: "بانک گردشگری",
  ghavamin: "بانک قوامین",
  hekmat: "بانک حکمت ایرانیان",
  "iran-zamin": "بانک ایران زمین",
  karafarin: "بانک کارآفرین",
  keshavarzi: "بانک کشاورزی",
  khavarmianeh: "بانک خاورمیانه",
  kosar: "مؤسسهٔ اعتباری کوثر",
  markazi: "بانک مرکزی",
  maskan: "بانک مسکن",
  "mehr-eghtesad": "بانک مهر اقتصاد",
  "mehr-iran": "بانک قرض‌الحسنهٔ مهر ایران",
  melal: "مؤسسهٔ اعتباری ملل",
  mellat: "بانک ملت",
  melli: "بانک ملی ایران",
  parsian: "بانک پارسیان",
  pasargad: "بانک پاسارگاد",
  refah: "بانک رفاه کارگران",
  resalat: "بانک قرض‌الحسنهٔ رسالت",
  saderat: "بانک صادرات ایران",
  saman: "بانک سامان",
  "sanat-madan": "بانک صنعت و معدن",
  sarmayeh: "بانک سرمایه",
  sepah: "بانک سپه",
  shahr: "بانک شهر",
  sina: "بانک سینا",
  tejarat: "بانک تجارت",
  tosee: "مؤسسهٔ اعتباری توسعه",
  "tosee-saderat": "بانک توسعهٔ صادرات ایران",
  "tosee-taavon": "بانک توسعهٔ تعاون",
};

/** Card number prefixes (BIN) of each bank; a bank that issues under several has each of them. */
const BINS: Record<string, string[]> = {
  ansar: ["627381"],
  ayandeh: ["636214"],
  dey: ["502938"],
  "eghtesad-novin": ["627412"],
  gardeshgari: ["505416"],
  ghavamin: ["639599"],
  hekmat: ["636949"],
  "iran-zamin": ["505785"],
  karafarin: ["627488", "502910"],
  keshavarzi: ["603770", "639217"],
  khavarmianeh: ["585947"],
  kosar: ["505801"],
  markazi: ["636795"],
  maskan: ["628023"],
  "mehr-eghtesad": ["639370"],
  "mehr-iran": ["606373"],
  melal: ["606256"],
  mellat: ["610433", "991975"],
  melli: ["603799"],
  parsian: ["622106", "639194", "627884"],
  pasargad: ["502229", "639347"],
  refah: ["589463"],
  resalat: ["504172"],
  saderat: ["603769"],
  saman: ["621986"],
  "sanat-madan": ["627961"],
  sarmayeh: ["639607"],
  sepah: ["589210"],
  shahr: ["502806", "504706"],
  sina: ["639346"],
  tejarat: ["627353", "585983"],
  tosee: ["628157"],
  "tosee-saderat": ["627648", "207177"],
  "tosee-taavon": ["502908"],
};

const BANK_BY_BIN: ReadonlyMap<string, string> = new Map(Object.entries(BINS).flatMap(([key, bins]) => bins.map((bin) => [bin, key] as const)));

export const BANK_KEYS: readonly string[] = Object.keys(BANK_NAMES);

export type BankLogo = { key: string; name: string; src: string };

/** The logo of the bank that issued `cardNumber` (Persian or English digits, spaces allowed), or null. */
export function bankLogo(cardNumber: string): BankLogo | null {
  const bin = toLatinDigits(cardNumber).replace(/\D/g, "").slice(0, 6);
  const key = BANK_BY_BIN.get(bin);
  return key ? { key, name: BANK_NAMES[key], src: asset(`/banks/${key}.png`) } : null;
}
