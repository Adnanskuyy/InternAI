# Graded Golden Set Proposal — Week 6

**Date:** 2026-08-19
**Status:** APPROVED — grades committed to `evaluation/questions.json` (2026-08-19)

## Method

For each of the 25 questions in `evaluation/questions.json`, the existing `expected` source_ids are assigned grade 3 (exact/definitive answer). Candidate grade-1/2 entries were drawn from documents that surfaced in the retrieved top-10 of any prior run (dense base, dense expanded, or hybrid — from the week 3 and week 4 evaluation reports) and judged topically relevant against the document content shown in those reports (which mirror the committed source truth). Grade 2 = directly answers the question; grade 1 = topically related with partial support. Grade 0 (irrelevant) is implicit for everything unlisted. Drafting is deliberately conservative: if a retrieved document is a distractor, it is left ungraded so the reranker's job is to push genuinely relevant docs above distractors.

## Proposals

### Q01 (id) — Bagaimana tata cara berwudhu yang benar?

- grade 3: `quran:5:6` — exact/definitive: the verse detailing wudu obligations
- grade 3: `bukhari:book-4:row-6` — exact/definitive: hadith detailing the Prophet's wudu
- grade 2: `bukhari:book-4:row-45` — Zaid bin Khalid asks the Prophet about wudu; directly describes wudu practice
- grade 2: `bukhari:book-4:row-28` — Abu Hurairah: "when one of you performs wudu…" — describes wudu procedure
- grade 2: `bukhari:book-4:row-31` — Abu Hurairah on wudu (washing steps)
- grade 2: `bukhari:book-4:row-27` — Abu Hurairah: "whoever performs wudu…" — wudu practice
- grade 1: `quran:4:43` — purity/tayammum context when water is unavailable for wudu; topically related

### Q02 (id) — Apa saja yang membatalkan wudhu?

- grade 3: `bukhari:book-4:row-1` — exact/definitive: hadith on what invalidates wudu
- grade 2: `bukhari:book-3:row-74` — Ali: frequent emission of fluid from the urethra — directly about things that break wudu
- grade 1: `bukhari:book-4:row-45` — wudu hadith, topically related
- grade 1: `bukhari:book-4:row-31` — wudu hadith, topically related
- grade 1: `bukhari:book-4:row-80` — Anas: the Prophet's wudu habit, topically related

### Q03 (en) — How should one perform wudu (ablution) before prayer?

- grade 3: `quran:5:6` — exact/definitive
- grade 3: `bukhari:book-4:row-6` — exact/definitive
- grade 2: `bukhari:book-4:row-80` — Anas: the Prophet's wudu practice
- grade 2: `bukhari:book-4:row-28` — Abu Hurairah on wudu procedure
- grade 2: `bukhari:book-4:row-23` — Ibn Abbas: the Prophet washed specific parts in wudu
- grade 1: `bukhari:book-8:row-40` — Al-Mughira helped the Prophet perform wudu; topically related

### Q04 (ar) — ما هي فرائض الوضوء؟ (What are the obligations of wudu?)

- grade 3: `quran:5:6` — exact/definitive
- grade 1: `bukhari:book-4:row-30` — Humran narrates the Prophet's wudu; related to wudu obligations (partial)
- grade 1: `bukhari:book-4:row-5` — Usamah: the Prophet's wudu; related
- grade 1: `bukhari:book-4:row-58` — wudu narration; related
- grade 1: `bukhari:book-4:row-52` — wudu narration; related

### Q05 (id) — Bagaimana tata cara shalat yang benar?

- grade 3: `bukhari:book-10:row-28` — exact/definitive: hadith on the Prophet's prayer manner
- grade 2: `bukhari:book-9:row-11` — "do sujud correctly" — directly about performing prayer properly
- grade 2: `bukhari:book-10:row-117` — "straighten the rows" — directly about prayer practice
- grade 1: `bukhari:book-10:row-22` — prayer call/practice narration; related
- grade 1: `quran:4:103` — guidance about prayer and remembrance; related

### Q06 (id) — Apa hukum orang yang meninggalkan shalat?

- grade 3: `quran:74:43` — exact/definitive: the people of Hell confess they abandoned prayer
- grade 3: `bukhari:book-9:row-30` — exact/definitive: hadith on abandoning prayer
- grade 2: `quran:19:59` — "successors who neglected prayer" — directly on abandoning prayer
- grade 2: `bukhari:book-9:row-69` — hadith on the ruling of neglecting prayer
- grade 1: `bukhari:book-4:row-3` — related hadith about prayer/wudu practice; related

### Q07 (en) — What is the importance of prayer (salat) in Islam?

- grade 3: `quran:29:45` — exact/definitive: prayer prevents immorality
- grade 3: `quran:2:43` — exact/definitive: establish prayer
- grade 2: `quran:2:238` — "guard the prayers" — directly on prayer's importance
- grade 2: `quran:17:78` — establish prayer at set times — directly on prayer
- grade 1: `quran:4:103` — prayer and remembrance; related

### Q08 (ar) — ما حكم ترك الصلاة؟ (What is the ruling on abandoning prayer?)

- grade 3: `quran:74:43` — exact/definitive
- grade 1: `bukhari:book-4:row-43` — related hadith (prayer practice context); partial
- grade 1: `bukhari:book-4:row-3` — related hadith; partial
- grade 1: `bukhari:book-9:row-57` — Umar: the Prophet forbade prayer at certain times; related

### Q09 (id) — Bagaimana tata cara puasa di bulan Ramadhan?

- grade 3: `quran:2:183` — exact/definitive: fasting prescribed
- grade 3: `quran:2:184` — exact/definitive: fasting days and concessions
- grade 3: `quran:2:185` — exact/definitive: the month of Ramadan, fasting rules
- grade 2: `bukhari:book-30:row-16` — hadith on Ramadan fasting practice
- grade 2: `bukhari:book-30:row-24` — Abu Hurairah on fasting in Ramadan
- grade 2: `bukhari:book-30:row-19` — Abu Hurairah: "whoever fasts Ramadan with faith…" — directly on Ramadan fasting
- grade 1: `bukhari:book-30:row-78` — Ibn Abbas on the Prophet's fasting habits; related

### Q10 (id) — Apa saja yang membatalkan puasa?

- grade 3: `bukhari:book-30:row-40` — exact/definitive: hadith on what invalidates fasting
- grade 2: `bukhari:book-30:row-67` — Ar-Rubi' bint Mu'awadh: the Prophet's instruction on fasting — directly on fasting practice
- grade 1: `bukhari:book-30:row-106` — Aisyah on fasting practice; related
- grade 1: `bukhari:book-83:row-47` — Abu Hurairah: "whoever eats…" — related to fasting-breaking behavior

### Q11 (en) — Why do Muslims fast during the month of Ramadan?

- grade 3: `quran:2:183` — exact/definitive: fasting prescribed for god-consciousness
- grade 2: `quran:2:185` — the month of Ramadan and its purpose
- grade 2: `quran:2:184` — fasting days and their rationale
- grade 1: `bukhari:book-30:row-24` — hadith on Ramadan fasting; related

### Q12 (id) — Berapa ukuran zakat fitrah yang harus dikeluarkan?

- grade 3: `bukhari:book-24:row-103` — exact/definitive: the measure of zakat fitrah
- grade 2: `bukhari:book-24:row-104` — Ibn Umar: the Prophet made zakat fitrah obligatory at one sa' — directly on the measure
- grade 2: `bukhari:book-24:row-106` — Abu Sa'id Al-Khudri: we paid zakat fitrah of one sa' — directly on the measure
- grade 2: `bukhari:book-24:row-112` — Ibn Umar: the Prophet made zakat fitrah obligatory — directly on the measure

### Q13 (id) — Siapa saja golongan yang berhak menerima zakat?

- grade 3: `quran:9:60` — exact/definitive: the eight categories of zakat recipients
- grade 2: `quran:51:19` — the poor have a right in wealth — directly on zakat beneficiaries
- grade 2: `quran:23:4` — those who pay zakat — directly on zakat
- grade 1: `quran:59:8` — wealth for the poor emigrants; related

### Q14 (en) — What are the five pillars of Islam?

- grade 3: `bukhari:book-2:row-1` — exact/definitive: Islam built on five pillars
- grade 2: `bukhari:book-65:row-299` — Abu Hurairah: the Prophet was asked about Islam and its pillars — directly on the five pillars
- grade 1: none — the other retrieved candidates (tales of "five things" re: past events, syuhada rewards) are distractors, not the five pillars

### Q15 (id) — Kapan ibadah haji menjadi wajib bagi seorang muslim?

- grade 3: `quran:3:97` — exact/definitive: pilgrimage is a duty for those who can afford it
- grade 2: `quran:22:27` — "proclaim the pilgrimage to the people" — directly on hajj obligation
- grade 2: `quran:2:196` — complete the hajj and umrah for Allah — directly on hajj
- grade 1: `bukhari:book-25:row-48` — Aisyah: the Prophet's hajj; related

### Q16 (id) — Apa saja rukun-rukun haji?

- grade 3: `bukhari:book-25:row-109` — exact/definitive: hadith on the rites/pillars of hajj
- grade 2: `quran:3:97` — the rites of hajj and its obligation — directly on hajj pillars
- grade 2: `quran:22:27` — proclamation of hajj — related to hajj rites
- grade 1: `bukhari:book-28:row-40` — Umar in hajj (about the rites); related

### Q17 (ar) — ما هي أركان الإسلام؟ (What are the pillars of Islam?)

- grade 3: `bukhari:book-2:row-1` — exact/definitive
- grade 2: `bukhari:book-65:row-299` — Abu Hurairah: the Prophet answered about Islam and its pillars — directly on the pillars
- grade 1: none — remaining retrieved candidates are distractors

### Q18 (id) — Bagaimana peran niat dalam sebuah amal ibadah?

- grade 3: `bukhari:book-1:row-1` — exact/definitive: "actions are by intentions"
- grade 2: `bukhari:book-81:row-88` — whoever shows off his deeds (riya) — directly about intention/sincerity in deeds
- grade 2: `bukhari:book-34:row-71` — Aisyah: a campaign (niat dalam amal) — directly about intention in deeds
- grade 1: `quran:98:5` — worship Allah sincerely — related to sincerity of intention
- grade 1: `quran:22:41` — those who establish prayer and pay zakat — related

### Q19 (id) — Apa itu tauhid dan apa dalilnya?

- grade 3: `quran:112:1` — exact/definitive: "Say: He is Allah, the One"
- grade 3: `quran:112:2` — exact/definitive
- grade 3: `quran:112:3` — exact/definitive
- grade 3: `quran:112:4` — exact/definitive
- grade 3: `quran:47:19` — exact/definitive: "know that there is no god but Allah"
- grade 2: `quran:43:28` — Ibrahim made the word of tawhid enduring — directly on tawhid
- grade 2: `quran:23:52` — "this religion of yours is one religion" — directly on tawhid
- grade 2: `quran:21:92` — "this religion of yours is one religion" — directly on tawhid
- grade 1: `quran:9:31` — taking rabbis and monks as lords — negation of shirk, related

### Q20 (en) — How should a Muslim make dua (supplication) to Allah?

- grade 3: `bukhari:book-80:row-23` — exact/definitive: hadith on the etiquette of supplication
- grade 2: `quran:17:110` — call upon Allah, do not raise your voice too much — directly on how to make dua
- grade 2: `quran:13:14` — "to Him is the true supplication" — directly on dua
- grade 1: `quran:4:103` — remember Allah after prayer — related
- grade 1: `bukhari:book-10:row-17` — Aisyah: the Prophet's qunut/dua — related

### Q21 (id) — Bagaimana adab berbakti kepada kedua orang tua?

- grade 3: `quran:17:23` — exact/definitive: honor parents
- grade 3: `bukhari:book-78:row-1` — exact/definitive: hadith on honoring parents
- grade 2: `quran:31:14` — we commanded man to be good to parents — directly on dutifulness to parents
- grade 2: `quran:29:8` — be good to parents — directly on dutifulness
- grade 2: `quran:46:15` — be good to parents — directly on dutifulness
- grade 2: `quran:17:24` — lower your wing of humility to them — directly on the adab of parents
- grade 1: `bukhari:book-78:row-4` — hadith on good conduct; related

### Q22 (id) — Apa hukum riba dalam Islam?

- grade 3: `quran:2:275` — exact/definitive: the ruling on usury
- grade 2: `quran:4:161` — they practiced usury though forbidden — directly on the prohibition
- grade 2: `quran:3:130` — do not devour usury — directly on the prohibition
- grade 2: `quran:2:276` — Allah destroys usury — directly on the ruling
- grade 1: `bukhari:book-34:row-121` — Ibn Umar on bartering grain (riba al-fadl) — related

### Q23 (en) — What does Islam teach about honesty and truthfulness?

- grade 3: `quran:9:119` — exact/definitive: be with the truthful
- grade 3: `quran:33:70` — exact/definitive: speak truthfully
- grade 2: `quran:5:119` — the day the truthful benefit from their truthfulness — directly on truthfulness
- grade 2: `bukhari:book-78:row-121` — truthfulness leads to goodness, goodness to Paradise — directly on truthfulness
- grade 1: `quran:4:58` — fulfilling trusts — related to integrity

### Q24 (id) — Bagaimana cara bertaubat dari dosa?

- grade 3: `quran:66:8` — exact/definitive: sincere repentance
- grade 3: `quran:39:53` — exact/definitive: do not despair of Allah's mercy, He forgives all sins
- grade 2: `quran:3:135` — those who sin then seek forgiveness and do not persist — directly on how to repent
- grade 2: `quran:4:18` — repentance is not accepted from those who persist until death — directly on the conditions of repentance
- grade 2: `quran:4:48` — Allah does not forgive shirk but forgives all else — directly on the scope of forgiveness
- grade 1: `quran:5:39` — whoever repents after wrongdoing, Allah accepts it — related

### Q25 (ar) — كيف يفرح الله بتوبة عبده؟ (How does Allah rejoice over His servant's repentance?)

- grade 3: `bukhari:book-80:row-6` — exact/definitive: the hadith of Allah's joy over repentance
- grade 2: `bukhari:book-55:row-43` — Ibn Abbas: a man asking about repentance — directly on repentance
- grade 1: `bukhari:book-23:row-59` — related hadith on repentance/forgiveness context; related

## Summary

- Grade-3 entries: 38 (all existing expected source_ids)
- Grade-2 entries: 51
- Grade-1 entries: 33
- Total graded entries: 122 across 25 questions