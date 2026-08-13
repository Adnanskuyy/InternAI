# Retrieval Evaluation — 2026-08-13

- Models: e5-base (top-k: 10)
- Questions: 25
- Expansion: compare

## Findings & Recommendations

- **Environment constraint**: machine is CPU-only (CUDA unavailable). Embedding throughput ~4 texts/s makes e5-small (~1.3 h), LaBSE (~2.5 h) and e5-large (~4-6 h) collection builds impractical this week; only e5-base was evaluated (its collection was already built in Week 2). Model comparison should be re-run on GPU.
- **Baseline (dense-only, e5-base)**: recall@5 0.253, recall@10 0.273, MRR@5 0.261.
- **Query expansion**: dictionary expansion slightly degrades dense retrieval (recall@5 0.253 → 0.240, MRR@5 0.261 → 0.253). Expected: expansion mainly helps lexical (BM25) retrieval; keep for the planned hybrid.
- **Per language** (questions with ≥1 golden hit in top-10): Indonesian 6/15, English 3/6, Arabic 0/4. Arabic queries are the weakest — worth re-testing after switching the passage field strategy.
- **Golden-id specificity**: most misses are topically correct results from the right book (e.g., wudu questions return many Book 4 hadiths at ~0.85 similarity) but not the exact golden row. Reported recall therefore understates topical relevance; consider multi-row golden sets or nDCG-style judgment later.
- **quran:5:6** never appears in top-10 for wudu questions: the combined Arabic+Indonesian `search_text` appears to dilute the query signal. Future improvement: embed language-specific fields separately and merge scores.
- **Next steps**: hybrid semantic+BM25 retrieval, then re-ranking, then answer generation (per roadmap). Re-run the 4-model comparison on GPU when available.

## Summary (base queries)

| model | recall@5 | recall@10 | MRR@5 |
|---|---|---|---|
| e5-base | 0.253 | 0.273 | 0.261 |

## Summary (expanded queries)

| model | recall@5 | recall@10 | MRR@5 |
|---|---|---|---|
| e5-base | 0.240 | 0.260 | 0.253 |

## Q01 [id] Bagaimana tata cara berwudhu yang benar?

Expected: quran:5:6, bukhari:book-4:row-6

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8534 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 179In-book reference : Book 4, Hadith 45USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 179   (deprecated numbering scheme) | حَدَّثَنَا سَعْدُ بْنُ حَفْصٍ، حَدَّثَنَا شَيْبَانُ، عَنْ... | Diriwayatkan dari Zaid bin Khalid: Saya bertanya kepada '... |
| 2 | 0.8525 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 162In-book reference : Book 4, Hadith 28USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 163   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، قَالَ أَخْبَرَنَا... | Dari Abu Hurairah, Rasulullah ﷺ bersabda, "Jika salah seo... |
| 3 | 0.8518 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 165In-book reference : Book 4, Hadith 31USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 166   (deprecated numbering scheme) | حَدَّثَنَا آدَمُ بْنُ أَبِي إِيَاسٍ، قَالَ حَدَّثَنَا شُع... | Dari Muhammad Ibn Ziyad, saya mendengar Abu Huraira berka... |
| 4 | 0.8507 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 161In-book reference : Book 4, Hadith 27USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 162   (deprecated numbering scheme) | حَدَّثَنَا عَبْدَانُ، قَالَ أَخْبَرَنَا عَبْدُ اللَّهِ، ق... | Dari Abu Hurairah, Nabi ﷺ bersabda, "Siapa yang berwudhu,... |
| 5 | 0.8489 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3575In-book reference : Book 61, Hadith 84USC-MSA web (English) reference : Vol. 4, Book 56, Hadith 775   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مُنِيرٍ، سَمِعَ يَزِيدَ، أ... | Anas bin Malik berkata, "Ketika waktu shalat tiba, orang-... |
| 6 | 0.8486 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 167In-book reference : Book 4, Hadith 33USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 168   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا إِسْمَاعِيلُ، قَال... | Diriwayatkan dari Umma 'Atiyah: Bahwa Nabi ﷺ pada saat me... |
| 7 | 0.8486 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 5651In-book reference : Book 75, Hadith 11USC-MSA web (English) reference : Vol. 7, Book 70, Hadith 554   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مُحَمَّدٍ، حَدَّثَنَا سُفْ... | Dari Jabir bin Abdullah: Suatu ketika aku jatuh sakit. Na... |
| 8 | 0.8476 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 723In-book reference : Book 10, Hadith 117USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 690   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْوَلِيدِ، قَالَ حَدَّثَنَا شُعْبَةُ، ع... | Dari Anas bin Malik, Nabi ﷺ bersabda, "Rapatkan barisan k... |
| 9 | 0.8475 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 169In-book reference : Book 4, Hadith 35USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 170   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، قَالَ أَخْبَرَنَا... | Dari Anas bin Malik, ia berkata: "Saya melihat Rasulullah... |
| 10 | 0.8475 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 532In-book reference : Book 9, Hadith 11USC-MSA web (English) reference : Vol. 1, Book 10, Hadith 509   (deprecated numbering scheme) | حَدَّثَنَا حَفْصُ بْنُ عُمَرَ، قَالَ حَدَّثَنَا يَزِيدُ ب... | Dari Anas, Nabi ﷺ bersabda, "Lakukanlah sujud dengan bena... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8534 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 179In-book reference : Book 4, Hadith 45USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 179   (deprecated numbering scheme) | حَدَّثَنَا سَعْدُ بْنُ حَفْصٍ، حَدَّثَنَا شَيْبَانُ، عَنْ... | Diriwayatkan dari Zaid bin Khalid: Saya bertanya kepada '... |
| 2 | 0.8525 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 162In-book reference : Book 4, Hadith 28USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 163   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، قَالَ أَخْبَرَنَا... | Dari Abu Hurairah, Rasulullah ﷺ bersabda, "Jika salah seo... |
| 3 | 0.8518 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 165In-book reference : Book 4, Hadith 31USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 166   (deprecated numbering scheme) | حَدَّثَنَا آدَمُ بْنُ أَبِي إِيَاسٍ، قَالَ حَدَّثَنَا شُع... | Dari Muhammad Ibn Ziyad, saya mendengar Abu Huraira berka... |
| 4 | 0.8507 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 161In-book reference : Book 4, Hadith 27USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 162   (deprecated numbering scheme) | حَدَّثَنَا عَبْدَانُ، قَالَ أَخْبَرَنَا عَبْدُ اللَّهِ، ق... | Dari Abu Hurairah, Nabi ﷺ bersabda, "Siapa yang berwudhu,... |
| 5 | 0.8489 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3575In-book reference : Book 61, Hadith 84USC-MSA web (English) reference : Vol. 4, Book 56, Hadith 775   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مُنِيرٍ، سَمِعَ يَزِيدَ، أ... | Anas bin Malik berkata, "Ketika waktu shalat tiba, orang-... |
| 6 | 0.8486 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 167In-book reference : Book 4, Hadith 33USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 168   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا إِسْمَاعِيلُ، قَال... | Diriwayatkan dari Umma 'Atiyah: Bahwa Nabi ﷺ pada saat me... |
| 7 | 0.8486 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 5651In-book reference : Book 75, Hadith 11USC-MSA web (English) reference : Vol. 7, Book 70, Hadith 554   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مُحَمَّدٍ، حَدَّثَنَا سُفْ... | Dari Jabir bin Abdullah: Suatu ketika aku jatuh sakit. Na... |
| 8 | 0.8476 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 723In-book reference : Book 10, Hadith 117USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 690   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْوَلِيدِ، قَالَ حَدَّثَنَا شُعْبَةُ، ع... | Dari Anas bin Malik, Nabi ﷺ bersabda, "Rapatkan barisan k... |
| 9 | 0.8475 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 169In-book reference : Book 4, Hadith 35USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 170   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، قَالَ أَخْبَرَنَا... | Dari Anas bin Malik, ia berkata: "Saya melihat Rasulullah... |
| 10 | 0.8475 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 532In-book reference : Book 9, Hadith 11USC-MSA web (English) reference : Vol. 1, Book 10, Hadith 509   (deprecated numbering scheme) | حَدَّثَنَا حَفْصُ بْنُ عُمَرَ، قَالَ حَدَّثَنَا يَزِيدُ ب... | Dari Anas, Nabi ﷺ bersabda, "Lakukanlah sujud dengan bena... |

## Q02 [id] Apa saja yang membatalkan wudhu?

Expected: bukhari:book-4:row-1

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8280 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 5625In-book reference : Book 74, Hadith 51USC-MSA web (English) reference : Vol. 7, Book 69, Hadith 529   (deprecated numbering scheme) | حَدَّثَنَا آدَمُ، حَدَّثَنَا ابْنُ أَبِي ذِئْبٍ، عَنِ الز... | Dari Abu Sa'id Al-Khudri, Rasulullah ﷺ melarang membengko... |
| 2 | 0.8256 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 165In-book reference : Book 4, Hadith 31USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 166   (deprecated numbering scheme) | حَدَّثَنَا آدَمُ بْنُ أَبِي إِيَاسٍ، قَالَ حَدَّثَنَا شُع... | Dari Muhammad Ibn Ziyad, saya mendengar Abu Huraira berka... |
| 3 | 0.8250 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 179In-book reference : Book 4, Hadith 45USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 179   (deprecated numbering scheme) | حَدَّثَنَا سَعْدُ بْنُ حَفْصٍ، حَدَّثَنَا شَيْبَانُ، عَنْ... | Diriwayatkan dari Zaid bin Khalid: Saya bertanya kepada '... |
| 4 | 0.8250 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2056In-book reference : Book 34, Hadith 10USC-MSA web (English) reference : Vol. 3, Book 34, Hadith 272   (deprecated numbering scheme) | حَدَّثَنَا أَبُو نُعَيْمٍ، حَدَّثَنَا ابْنُ عُيَيْنَةَ، ع... | Diriwayatkan dari Abbas bin Tamim: bahwa pamannya berkata... |
| 5 | 0.8242 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 132In-book reference : Book 3, Hadith 74USC-MSA web (English) reference : Vol. 1, Book 3, Hadith 134   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا عَبْدُ اللَّهِ بْن... | Dari Ali: Saya sering mengalami keluarnya cairan dari ure... |
| 6 | 0.8240 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 214In-book reference : Book 4, Hadith 80USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 213   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ يُوسُفَ، قَالَ حَدَّثَنَا سُفْي... | Amr bin Amir berkata: Anas berkata, "Nabi ﷺ biasa berwudh... |
| 7 | 0.8232 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 162In-book reference : Book 4, Hadith 28USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 163   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، قَالَ أَخْبَرَنَا... | Dari Abu Hurairah, Rasulullah ﷺ bersabda, "Jika salah seo... |
| 8 | 0.8219 | Al-Quran | QS. Al-Ma'idah [5]:91 | إِنَّمَا يُرِيدُ ٱلشَّيۡطَٰنُ أَن يُوقِعَ بَيۡنَكُمُ ٱلۡع... | Dengan minuman keras dan judi itu, setan hanyalah bermaks... |
| 9 | 0.8216 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 157In-book reference : Book 4, Hadith 23USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 159   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ يُوسُفَ، قَالَ حَدَّثَنَا سُفْي... | Dari Ibn Abbas, ia berkata: "Nabi ﷺ berwudhu dengan mencu... |
| 10 | 0.8213 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 161In-book reference : Book 4, Hadith 27USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 162   (deprecated numbering scheme) | حَدَّثَنَا عَبْدَانُ، قَالَ أَخْبَرَنَا عَبْدُ اللَّهِ، ق... | Dari Abu Hurairah, Nabi ﷺ bersabda, "Siapa yang berwudhu,... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8280 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 5625In-book reference : Book 74, Hadith 51USC-MSA web (English) reference : Vol. 7, Book 69, Hadith 529   (deprecated numbering scheme) | حَدَّثَنَا آدَمُ، حَدَّثَنَا ابْنُ أَبِي ذِئْبٍ، عَنِ الز... | Dari Abu Sa'id Al-Khudri, Rasulullah ﷺ melarang membengko... |
| 2 | 0.8256 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 165In-book reference : Book 4, Hadith 31USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 166   (deprecated numbering scheme) | حَدَّثَنَا آدَمُ بْنُ أَبِي إِيَاسٍ، قَالَ حَدَّثَنَا شُع... | Dari Muhammad Ibn Ziyad, saya mendengar Abu Huraira berka... |
| 3 | 0.8250 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 179In-book reference : Book 4, Hadith 45USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 179   (deprecated numbering scheme) | حَدَّثَنَا سَعْدُ بْنُ حَفْصٍ، حَدَّثَنَا شَيْبَانُ، عَنْ... | Diriwayatkan dari Zaid bin Khalid: Saya bertanya kepada '... |
| 4 | 0.8250 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2056In-book reference : Book 34, Hadith 10USC-MSA web (English) reference : Vol. 3, Book 34, Hadith 272   (deprecated numbering scheme) | حَدَّثَنَا أَبُو نُعَيْمٍ، حَدَّثَنَا ابْنُ عُيَيْنَةَ، ع... | Diriwayatkan dari Abbas bin Tamim: bahwa pamannya berkata... |
| 5 | 0.8242 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 132In-book reference : Book 3, Hadith 74USC-MSA web (English) reference : Vol. 1, Book 3, Hadith 134   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا عَبْدُ اللَّهِ بْن... | Dari Ali: Saya sering mengalami keluarnya cairan dari ure... |
| 6 | 0.8240 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 214In-book reference : Book 4, Hadith 80USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 213   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ يُوسُفَ، قَالَ حَدَّثَنَا سُفْي... | Amr bin Amir berkata: Anas berkata, "Nabi ﷺ biasa berwudh... |
| 7 | 0.8232 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 162In-book reference : Book 4, Hadith 28USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 163   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، قَالَ أَخْبَرَنَا... | Dari Abu Hurairah, Rasulullah ﷺ bersabda, "Jika salah seo... |
| 8 | 0.8219 | Al-Quran | QS. Al-Ma'idah [5]:91 | إِنَّمَا يُرِيدُ ٱلشَّيۡطَٰنُ أَن يُوقِعَ بَيۡنَكُمُ ٱلۡع... | Dengan minuman keras dan judi itu, setan hanyalah bermaks... |
| 9 | 0.8216 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 157In-book reference : Book 4, Hadith 23USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 159   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ يُوسُفَ، قَالَ حَدَّثَنَا سُفْي... | Dari Ibn Abbas, ia berkata: "Nabi ﷺ berwudhu dengan mencu... |
| 10 | 0.8213 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 161In-book reference : Book 4, Hadith 27USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 162   (deprecated numbering scheme) | حَدَّثَنَا عَبْدَانُ، قَالَ أَخْبَرَنَا عَبْدُ اللَّهِ، ق... | Dari Abu Hurairah, Nabi ﷺ bersabda, "Siapa yang berwudhu,... |

## Q03 [en] How should one perform wudu (ablution) before prayer?

Expected: quran:5:6, bukhari:book-4:row-6

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8676 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 388In-book reference : Book 8, Hadith 40USC-MSA web (English) reference : Vol. 1, Book 8, Hadith 385   (deprecated numbering scheme) | حَدَّثَنَا إِسْحَاقُ بْنُ نَصْرٍ، قَالَ حَدَّثَنَا أَبُو ... | Dari Al-Mughira bin Shu'ba: Saya membantu Nabi ﷺ dalam be... |
| 2 | 0.8670 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 5404In-book reference : Book 70, Hadith 32USC-MSA web (English) reference : Vol. 7, Book 65, Hadith 316   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ عَبْدِ الْوَهَّابِ، حَدَّث... | Nabi Muhammad ﷺ memakan daging bahu (dengan mengigit dagi... |
| 3 | 0.8663 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 798In-book reference : Book 10, Hadith 193USC-MSA web (English) reference : Vol. 1, Book 12, Hadith 763   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ أَبِي الأَسْوَدِ، قَالَ حَ... | Anas رضي الله عنه berkata: "Qunut (doa sebelum sujud) bia... |
| 4 | 0.8653 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 214In-book reference : Book 4, Hadith 80USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 213   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ يُوسُفَ، قَالَ حَدَّثَنَا سُفْي... | Amr bin Amir berkata: Anas berkata, "Nabi ﷺ biasa berwudh... |
| 5 | 0.8633 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6954In-book reference : Book 90, Hadith 2USC-MSA web (English) reference : Vol. 9, Book 86, Hadith 86   (deprecated numbering scheme) | حَدَّثَنِي إِسْحَاقُ، حَدَّثَنَا عَبْدُ الرَّزَّاقِ، عَنْ... | Dari Abu Hurairah, Nabi ﷺ bersabda, "Allah tidak menerima... |
| 6 | 0.8632 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 193In-book reference : Book 4, Hadith 59USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 192   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، قَالَ أَخْبَرَنَا... | Diriwayatkan 'Abdullah bin 'Umar: "Pada masa Rasulullah ﷺ... |
| 7 | 0.8616 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 162In-book reference : Book 4, Hadith 28USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 163   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، قَالَ أَخْبَرَنَا... | Dari Abu Hurairah, Rasulullah ﷺ bersabda, "Jika salah seo... |
| 8 | 0.8603 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 498In-book reference : Book 8, Hadith 145USC-MSA web (English) reference : Vol. 1, Book 9, Hadith 477   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا يَحْيَى، عَنْ عُبَ... | Diriwayatkan bahwa Abdullah berkata: "Nabi ﷺ biasa menanc... |
| 9 | 0.8592 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 157In-book reference : Book 4, Hadith 23USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 159   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ يُوسُفَ، قَالَ حَدَّثَنَا سُفْي... | Dari Ibn Abbas, ia berkata: "Nabi ﷺ berwudhu dengan mencu... |
| 10 | 0.8588 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 210In-book reference : Book 4, Hadith 76USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 209   (deprecated numbering scheme) | وَحَدَّثَنَا أَصْبَغُ، قَالَ أَخْبَرَنَا ابْنُ وَهْبٍ، قَ... | Maimunah (semoga Allah meridhoi dia) berkata: Nabi ﷺ maka... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8765 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 798In-book reference : Book 10, Hadith 193USC-MSA web (English) reference : Vol. 1, Book 12, Hadith 763   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ أَبِي الأَسْوَدِ، قَالَ حَ... | Anas رضي الله عنه berkata: "Qunut (doa sebelum sujud) bia... |
| 2 | 0.8763 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 214In-book reference : Book 4, Hadith 80USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 213   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ يُوسُفَ، قَالَ حَدَّثَنَا سُفْي... | Amr bin Amir berkata: Anas berkata, "Nabi ﷺ biasa berwudh... |
| 3 | 0.8763 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 388In-book reference : Book 8, Hadith 40USC-MSA web (English) reference : Vol. 1, Book 8, Hadith 385   (deprecated numbering scheme) | حَدَّثَنَا إِسْحَاقُ بْنُ نَصْرٍ، قَالَ حَدَّثَنَا أَبُو ... | Dari Al-Mughira bin Shu'ba: Saya membantu Nabi ﷺ dalam be... |
| 4 | 0.8761 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 5404In-book reference : Book 70, Hadith 32USC-MSA web (English) reference : Vol. 7, Book 65, Hadith 316   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ عَبْدِ الْوَهَّابِ، حَدَّث... | Nabi Muhammad ﷺ memakan daging bahu (dengan mengigit dagi... |
| 5 | 0.8748 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6954In-book reference : Book 90, Hadith 2USC-MSA web (English) reference : Vol. 9, Book 86, Hadith 86   (deprecated numbering scheme) | حَدَّثَنِي إِسْحَاقُ، حَدَّثَنَا عَبْدُ الرَّزَّاقِ، عَنْ... | Dari Abu Hurairah, Nabi ﷺ bersabda, "Allah tidak menerima... |
| 6 | 0.8735 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 193In-book reference : Book 4, Hadith 59USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 192   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، قَالَ أَخْبَرَنَا... | Diriwayatkan 'Abdullah bin 'Umar: "Pada masa Rasulullah ﷺ... |
| 7 | 0.8719 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 498In-book reference : Book 8, Hadith 145USC-MSA web (English) reference : Vol. 1, Book 9, Hadith 477   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا يَحْيَى، عَنْ عُبَ... | Diriwayatkan bahwa Abdullah berkata: "Nabi ﷺ biasa menanc... |
| 8 | 0.8707 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 132In-book reference : Book 3, Hadith 74USC-MSA web (English) reference : Vol. 1, Book 3, Hadith 134   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا عَبْدُ اللَّهِ بْن... | Dari Ali: Saya sering mengalami keluarnya cairan dari ure... |
| 9 | 0.8706 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 162In-book reference : Book 4, Hadith 28USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 163   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، قَالَ أَخْبَرَنَا... | Dari Abu Hurairah, Rasulullah ﷺ bersabda, "Jika salah seo... |
| 10 | 0.8698 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 499In-book reference : Book 8, Hadith 146USC-MSA web (English) reference : Vol. 1, Book 9, Hadith 478   (deprecated numbering scheme) | حَدَّثَنَا آدَمُ، قَالَ حَدَّثَنَا شُعْبَةُ، قَالَ حَدَّث... | Adam berkata, "Syu'bah berkata, "Aun bin Abi Juhaifah ber... |

## Q04 [ar] ما هي فرائض الوضوء؟

Expected: quran:5:6

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.7993 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 164In-book reference : Book 4, Hadith 30USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 165   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْيَمَانِ، قَالَ أَخْبَرَنَا شُعَيْبٌ، ... | Diriwayatkan Humran: (hamba sahaya `Uthman bin `Affan) sa... |
| 2 | 0.7961 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2119In-book reference : Book 34, Hadith 72USC-MSA web (English) reference : Vol. 3, Book 34, Hadith 330   (deprecated numbering scheme) | حَدَّثَنَا قُتَيْبَةُ، حَدَّثَنَا جَرِيرٌ، عَنِ الأَعْمَش... | Dari Abu Hurairah: Rasulullah ﷺ bersabda, "Shalat salah s... |
| 3 | 0.7958 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 376In-book reference : Book 8, Hadith 28USC-MSA web (English) reference : Vol. 1, Book 8, Hadith 373   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ عَرْعَرَةَ، قَالَ حَدَّثَنِي عُ... | Dari Abu Juhaifa: Aku melihat Rasulullah ﷺ di dalam sebua... |
| 4 | 0.7919 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 274In-book reference : Book 5, Hadith 26USC-MSA web (English) reference : Vol. 1, Book 5, Hadith 273   (deprecated numbering scheme) | حَدَّثَنَا يُوسُفُ بْنُ عِيسَى، قَالَ أَخْبَرَنَا الْفَضْ... | Diriwayatkan dari Maimunah: Air diletakkan untuk berwudhu... |
| 5 | 0.7912 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 192In-book reference : Book 4, Hadith 58USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 191   (deprecated numbering scheme) | حَدَّثَنَا سُلَيْمَانُ بْنُ حَرْبٍ، قَالَ حَدَّثَنَا وُهَ... | Telah menceritakan kepada kami Sulaiman bin Harb, ia berk... |
| 6 | 0.7903 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 186In-book reference : Book 4, Hadith 52USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 186   (deprecated numbering scheme) | حَدَّثَنَا مُوسَى، قَالَ حَدَّثَنَا وُهَيْبٌ، عَنْ عَمْرٍ... | Telah menceritakan kepada kami Musa, dia berkata: Telah m... |
| 7 | 0.7902 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 139In-book reference : Book 4, Hadith 5USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 141   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مَسْلَمَةَ، عَنْ مَالِكٍ، ... | Dari Usamah bin Zaid, bahwa Rasulullah ﷺ berangkat dari A... |
| 8 | 0.7898 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1669, 1670In-book reference : Book 25, Hadith 150USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 730   (deprecated numbering scheme) | حَدَّثَنَا قُتَيْبَةُ، حَدَّثَنَا إِسْمَاعِيلُ بْنُ جَعْف... | Dari Usama bin Zaid: Saya mengendarai di belakang Rasulul... |
| 9 | 0.7895 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 647In-book reference : Book 10, Hadith 44USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 620   (deprecated numbering scheme) | حَدَّثَنَا مُوسَى بْنُ إِسْمَاعِيلَ، قَالَ حَدَّثَنَا عَب... | Dari Abu Hurairah, Rasulullah ﷺ bersabda: “Shalat seseora... |
| 10 | 0.7891 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6433In-book reference : Book 81, Hadith 22USC-MSA web (English) reference : Vol. 8, Book 76, Hadith 441   (deprecated numbering scheme) | حَدَّثَنَا سَعْدُ بْنُ حَفْصٍ، حَدَّثَنَا شَيْبَانُ، عَنْ... | Diriwayatkan dari Ibn `Abbas: Saya membawa air kepada `Ut... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.7993 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 164In-book reference : Book 4, Hadith 30USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 165   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْيَمَانِ، قَالَ أَخْبَرَنَا شُعَيْبٌ، ... | Diriwayatkan Humran: (hamba sahaya `Uthman bin `Affan) sa... |
| 2 | 0.7961 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2119In-book reference : Book 34, Hadith 72USC-MSA web (English) reference : Vol. 3, Book 34, Hadith 330   (deprecated numbering scheme) | حَدَّثَنَا قُتَيْبَةُ، حَدَّثَنَا جَرِيرٌ، عَنِ الأَعْمَش... | Dari Abu Hurairah: Rasulullah ﷺ bersabda, "Shalat salah s... |
| 3 | 0.7958 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 376In-book reference : Book 8, Hadith 28USC-MSA web (English) reference : Vol. 1, Book 8, Hadith 373   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ عَرْعَرَةَ، قَالَ حَدَّثَنِي عُ... | Dari Abu Juhaifa: Aku melihat Rasulullah ﷺ di dalam sebua... |
| 4 | 0.7919 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 274In-book reference : Book 5, Hadith 26USC-MSA web (English) reference : Vol. 1, Book 5, Hadith 273   (deprecated numbering scheme) | حَدَّثَنَا يُوسُفُ بْنُ عِيسَى، قَالَ أَخْبَرَنَا الْفَضْ... | Diriwayatkan dari Maimunah: Air diletakkan untuk berwudhu... |
| 5 | 0.7912 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 192In-book reference : Book 4, Hadith 58USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 191   (deprecated numbering scheme) | حَدَّثَنَا سُلَيْمَانُ بْنُ حَرْبٍ، قَالَ حَدَّثَنَا وُهَ... | Telah menceritakan kepada kami Sulaiman bin Harb, ia berk... |
| 6 | 0.7903 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 186In-book reference : Book 4, Hadith 52USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 186   (deprecated numbering scheme) | حَدَّثَنَا مُوسَى، قَالَ حَدَّثَنَا وُهَيْبٌ، عَنْ عَمْرٍ... | Telah menceritakan kepada kami Musa, dia berkata: Telah m... |
| 7 | 0.7902 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 139In-book reference : Book 4, Hadith 5USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 141   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مَسْلَمَةَ، عَنْ مَالِكٍ، ... | Dari Usamah bin Zaid, bahwa Rasulullah ﷺ berangkat dari A... |
| 8 | 0.7898 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1669, 1670In-book reference : Book 25, Hadith 150USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 730   (deprecated numbering scheme) | حَدَّثَنَا قُتَيْبَةُ، حَدَّثَنَا إِسْمَاعِيلُ بْنُ جَعْف... | Dari Usama bin Zaid: Saya mengendarai di belakang Rasulul... |
| 9 | 0.7895 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 647In-book reference : Book 10, Hadith 44USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 620   (deprecated numbering scheme) | حَدَّثَنَا مُوسَى بْنُ إِسْمَاعِيلَ، قَالَ حَدَّثَنَا عَب... | Dari Abu Hurairah, Rasulullah ﷺ bersabda: “Shalat seseora... |
| 10 | 0.7891 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6433In-book reference : Book 81, Hadith 22USC-MSA web (English) reference : Vol. 8, Book 76, Hadith 441   (deprecated numbering scheme) | حَدَّثَنَا سَعْدُ بْنُ حَفْصٍ، حَدَّثَنَا شَيْبَانُ، عَنْ... | Diriwayatkan dari Ibn `Abbas: Saya membawa air kepada `Ut... |

## Q05 [id] Bagaimana tata cara shalat yang benar?

Expected: bukhari:book-10:row-28

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8609 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 723In-book reference : Book 10, Hadith 117USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 690   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْوَلِيدِ، قَالَ حَدَّثَنَا شُعْبَةُ، ع... | Dari Anas bin Malik, Nabi ﷺ bersabda, "Rapatkan barisan k... |
| 2 | 0.8571 | Al-Quran | QS. An-Nisa [4]:103 | فَإِذَا قَضَيۡتُمُ ٱلصَّلَوٰةَ فَٱذۡكُرُواْ ٱللَّهَ قِيَٰ... | Selanjutnya, apabila kamu telah menyelesaikan salat(mu), ... |
| 3 | 0.8508 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 625In-book reference : Book 10, Hadith 22USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 598   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ بَشَّارٍ، قَالَ حَدَّثَنَا غُنْ... | Anas bin Malik berkata: "Ketika Mu'adh-dhin mengumandangk... |
| 4 | 0.8505 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 827In-book reference : Book 10, Hadith 221USC-MSA web (English) reference : Vol. 1, Book 12, Hadith 790   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مَسْلَمَةَ، عَنْ مَالِكٍ، ... | Dari Abdullah bin Abdullah, ia berkata: "Saya melihat Abd... |
| 5 | 0.8490 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 7381In-book reference : Book 97, Hadith 11USC-MSA web (English) reference : Vol. 9, Book 93, Hadith 478   (deprecated numbering scheme) | حَدَّثَنَا أَحْمَدُ بْنُ يُونُسَ، حَدَّثَنَا زُهَيْرٌ، حَ... | Kami biasa shalat di belakang Nabi ﷺ dan mengucapkan: "Sa... |
| 6 | 0.8486 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6358In-book reference : Book 80, Hadith 55USC-MSA web (English) reference : Vol. 8, Book 75, Hadith 369   (deprecated numbering scheme) | حَدَّثَنَا إِبْرَاهِيمُ بْنُ حَمْزَةَ، حَدَّثَنَا ابْنُ أ... | Telah menceritakan kepada kami Ibrahim bin Hamzah, ia ber... |
| 7 | 0.8473 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 532In-book reference : Book 9, Hadith 11USC-MSA web (English) reference : Vol. 1, Book 10, Hadith 509   (deprecated numbering scheme) | حَدَّثَنَا حَفْصُ بْنُ عُمَرَ، قَالَ حَدَّثَنَا يَزِيدُ ب... | Dari Anas, Nabi ﷺ bersabda, "Lakukanlah sujud dengan bena... |
| 8 | 0.8465 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 743In-book reference : Book 10, Hadith 137USC-MSA web (English) reference : Vol. 1, Book 12, Hadith 710   (deprecated numbering scheme) | حَدَّثَنَا حَفْصُ بْنُ عُمَرَ، قَالَ حَدَّثَنَا شُعْبَةُ،... | Diriwayatkan dari Anas bin Malik: Nabi, Abu Bakr, dan Uma... |
| 9 | 0.8463 | Al-Quran | QS. Al-A'raf [7]:29 | قُلۡ أَمَرَ رَبِّي بِٱلۡقِسۡطِۖ وَأَقِيمُواْ وُجُوهَكُمۡ ... | Katakanlah, "Tuhanku menyuruhku berlaku adil. Hadapkanlah... |
| 10 | 0.8452 | Al-Quran | QS. Al-Baqarah [2]:239 | فَإِنۡ خِفۡتُمۡ فَرِجَالًا أَوۡ رُكۡبَانٗاۖ فَإِذَآ أَمِ... | Jika kamu takut (ada bahaya), salatlah sambil berjalan ka... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8615 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 723In-book reference : Book 10, Hadith 117USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 690   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْوَلِيدِ، قَالَ حَدَّثَنَا شُعْبَةُ، ع... | Dari Anas bin Malik, Nabi ﷺ bersabda, "Rapatkan barisan k... |
| 2 | 0.8580 | Al-Quran | QS. An-Nisa [4]:103 | فَإِذَا قَضَيۡتُمُ ٱلصَّلَوٰةَ فَٱذۡكُرُواْ ٱللَّهَ قِيَٰ... | Selanjutnya, apabila kamu telah menyelesaikan salat(mu), ... |
| 3 | 0.8514 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 7381In-book reference : Book 97, Hadith 11USC-MSA web (English) reference : Vol. 9, Book 93, Hadith 478   (deprecated numbering scheme) | حَدَّثَنَا أَحْمَدُ بْنُ يُونُسَ، حَدَّثَنَا زُهَيْرٌ، حَ... | Kami biasa shalat di belakang Nabi ﷺ dan mengucapkan: "Sa... |
| 4 | 0.8502 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4837In-book reference : Book 65, Hadith 358USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 361   (deprecated numbering scheme) | حَدَّثَنَا الْحَسَنُ بْنُ عَبْدِ الْعَزِيزِ، حَدَّثَنَا ع... | Dari Aisyah: Nabi ﷺ biasa melakukan shalat malam (dalam w... |
| 5 | 0.8493 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 751In-book reference : Book 10, Hadith 145USC-MSA web (English) reference : Vol. 1, Book 12, Hadith 718   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا أَبُو الأَحْوَصِ، ... | Aisyah berkata: "Saya bertanya kepada Rasulullah ﷺ tentan... |
| 6 | 0.8485 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 694In-book reference : Book 10, Hadith 89USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 663   (deprecated numbering scheme) | حَدَّثَنَا الْفَضْلُ بْنُ سَهْلٍ، قَالَ حَدَّثَنَا الْحَس... | Diriwayatkan dari Abu Hurairah: "Rasulullah ﷺ bersabda: '... |
| 7 | 0.8484 | Al-Quran | QS. Hud [11]:114 | وَأَقِمِ ٱلصَّلَوٰةَ طَرَفَيِ ٱلنَّهَارِ وَزُلَفٗا مِّنَ ... | Dan laksanakanlah salat pada kedua ujung siang (pagi dan ... |
| 8 | 0.8483 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 714In-book reference : Book 10, Hadith 109USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 682   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مَسْلَمَةَ، عَنْ مَالِكِ ب... | Dari Abu Hurairah: Suatu ketika Rasulullah ﷺ shalat dua r... |
| 9 | 0.8481 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 7250In-book reference : Book 95, Hadith 5USC-MSA web (English) reference : Vol. 9, Book 91, Hadith 356   (deprecated numbering scheme) | حَدَّثَنَا إِسْمَاعِيلُ، حَدَّثَنِي مَالِكٌ، عَنْ أَيُّوب... | Telah menceritakan kepada kami Ismail, telah menceritakan... |
| 10 | 0.8472 | Al-Quran | QS. Al-Baqarah [2]:239 | فَإِنۡ خِفۡتُمۡ فَرِجَالًا أَوۡ رُكۡبَانٗاۖ فَإِذَآ أَمِ... | Jika kamu takut (ada bahaya), salatlah sambil berjalan ka... |

## Q06 [id] Apa hukum orang yang meninggalkan shalat?

Expected: quran:74:43, bukhari:book-9:row-30

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8367 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 137In-book reference : Book 4, Hadith 3USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 139   (deprecated numbering scheme) | حَدَّثَنَا عَلِيٌّ، قَالَ حَدَّثَنَا سُفْيَانُ، قَالَ حَد... | Dari Abbad bin Tamim, pamanku bertanya kepada Rasulullah ... |
| 2 | 0.8351 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 177In-book reference : Book 4, Hadith 43USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 177   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْوَلِيدِ، قَالَ حَدَّثَنَا ابْنُ عُيَي... | Diriwayatkan bahwa Abbad bin Tamim berkata: Pamanku berka... |
| 3 | 0.8253 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 594In-book reference : Book 9, Hadith 69USC-MSA web (English) reference : Vol. 1, Book 10, Hadith 568   (deprecated numbering scheme) | حَدَّثَنَا مُعَاذُ بْنُ فَضَالَةَ، قَالَ حَدَّثَنَا هِشَا... | Telah menceritakan kepada kami Mu'adz bin Fadalah, ia ber... |
| 4 | 0.8251 | Al-Quran | QS. Maryam [19]:59 | ۞فَخَلَفَ مِنۢ بَعۡدِهِمۡ خَلۡفٌ أَضَاعُواْ ٱلصَّلَوٰةَ و... | Kemudian datanglah setelah mereka, pengganti yang mengaba... |
| 5 | 0.8243 | Al-Quran | QS. As-Saffat [37]:90 | فَتَوَلَّوۡاْ عَنۡهُ مُدۡبِرِينَ | Lalu mereka berpaling dari dia dan pergi meninggalkannya |
| 6 | 0.8235 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 553In-book reference : Book 9, Hadith 30USC-MSA web (English) reference : Vol. 1, Book 10, Hadith 528   (deprecated numbering scheme) | حَدَّثَنَا مُسْلِمُ بْنُ إِبْرَاهِيمَ، قَالَ حَدَّثَنَا ه... | Diriwayatkan dari Abu Al-Malih: 'Kami bersama Buraida dal... |
| 7 | 0.8234 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 701In-book reference : Book 10, Hadith 96USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 669   (deprecated numbering scheme) | وَحَدَّثَنِي مُحَمَّدُ بْنُ بَشَّارٍ، قَالَ حَدَّثَنَا غُ... | Dari Jabir bin Abdullah, ia berkata: "Mu'adh bin Jabal bi... |
| 8 | 0.8229 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 552In-book reference : Book 9, Hadith 29USC-MSA web (English) reference : Vol. 1, Book 10, Hadith 527   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، قَالَ أَخْبَرَنَا... | Telah menceritakan kepada kami Abdullah bin Yusuf, ia ber... |
| 9 | 0.8226 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3229In-book reference : Book 59, Hadith 40USC-MSA web (English) reference : Vol. 4, Book 54, Hadith 452   (deprecated numbering scheme) | حَدَّثَنَا إِبْرَاهِيمُ بْنُ الْمُنْذِرِ، حَدَّثَنَا مُحَ... | Diriwayatkan dari Abu Huraira: Nabi ﷺ bersabda, "Selama s... |
| 10 | 0.8214 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 900In-book reference : Book 11, Hadith 24USC-MSA web (English) reference : Vol. 2, Book 13, Hadith 23   (deprecated numbering scheme) | حَدَّثَنَا يُوسُفُ بْنُ مُوسَى، حَدَّثَنَا أَبُو أُسَامَة... | Dari Ibn Umar: Salah satu istri Umar (bin Al-Khattab) bia... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8367 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 137In-book reference : Book 4, Hadith 3USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 139   (deprecated numbering scheme) | حَدَّثَنَا عَلِيٌّ، قَالَ حَدَّثَنَا سُفْيَانُ، قَالَ حَد... | Dari Abbad bin Tamim, pamanku bertanya kepada Rasulullah ... |
| 2 | 0.8351 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 177In-book reference : Book 4, Hadith 43USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 177   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْوَلِيدِ، قَالَ حَدَّثَنَا ابْنُ عُيَي... | Diriwayatkan bahwa Abbad bin Tamim berkata: Pamanku berka... |
| 3 | 0.8253 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 594In-book reference : Book 9, Hadith 69USC-MSA web (English) reference : Vol. 1, Book 10, Hadith 568   (deprecated numbering scheme) | حَدَّثَنَا مُعَاذُ بْنُ فَضَالَةَ، قَالَ حَدَّثَنَا هِشَا... | Telah menceritakan kepada kami Mu'adz bin Fadalah, ia ber... |
| 4 | 0.8251 | Al-Quran | QS. Maryam [19]:59 | ۞فَخَلَفَ مِنۢ بَعۡدِهِمۡ خَلۡفٌ أَضَاعُواْ ٱلصَّلَوٰةَ و... | Kemudian datanglah setelah mereka, pengganti yang mengaba... |
| 5 | 0.8243 | Al-Quran | QS. As-Saffat [37]:90 | فَتَوَلَّوۡاْ عَنۡهُ مُدۡبِرِينَ | Lalu mereka berpaling dari dia dan pergi meninggalkannya |
| 6 | 0.8235 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 553In-book reference : Book 9, Hadith 30USC-MSA web (English) reference : Vol. 1, Book 10, Hadith 528   (deprecated numbering scheme) | حَدَّثَنَا مُسْلِمُ بْنُ إِبْرَاهِيمَ، قَالَ حَدَّثَنَا ه... | Diriwayatkan dari Abu Al-Malih: 'Kami bersama Buraida dal... |
| 7 | 0.8234 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 701In-book reference : Book 10, Hadith 96USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 669   (deprecated numbering scheme) | وَحَدَّثَنِي مُحَمَّدُ بْنُ بَشَّارٍ، قَالَ حَدَّثَنَا غُ... | Dari Jabir bin Abdullah, ia berkata: "Mu'adh bin Jabal bi... |
| 8 | 0.8229 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 552In-book reference : Book 9, Hadith 29USC-MSA web (English) reference : Vol. 1, Book 10, Hadith 527   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، قَالَ أَخْبَرَنَا... | Telah menceritakan kepada kami Abdullah bin Yusuf, ia ber... |
| 9 | 0.8226 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3229In-book reference : Book 59, Hadith 40USC-MSA web (English) reference : Vol. 4, Book 54, Hadith 452   (deprecated numbering scheme) | حَدَّثَنَا إِبْرَاهِيمُ بْنُ الْمُنْذِرِ، حَدَّثَنَا مُحَ... | Diriwayatkan dari Abu Huraira: Nabi ﷺ bersabda, "Selama s... |
| 10 | 0.8214 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 900In-book reference : Book 11, Hadith 24USC-MSA web (English) reference : Vol. 2, Book 13, Hadith 23   (deprecated numbering scheme) | حَدَّثَنَا يُوسُفُ بْنُ مُوسَى، حَدَّثَنَا أَبُو أُسَامَة... | Dari Ibn Umar: Salah satu istri Umar (bin Al-Khattab) bia... |

## Q07 [en] What is the importance of prayer (salat) in Islam?

Expected: quran:29:45, quran:2:43

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8449 | Al-Quran | QS. Al-'Ankabut [29]:45 | ٱتۡلُ مَآ أُوحِيَ إِلَيۡكَ مِنَ ٱلۡكِتَٰبِ وَأَقِمِ ٱلصّ... | Recite, [O Muhammad], what has been revealed to you of th... |
| 2 | 0.8438 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1138In-book reference : Book 19, Hadith 19USC-MSA web (English) reference : Vol. 2, Book 21, Hadith 239   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا يَحْيَى، عَنْ شُعْ... | Diriwayatkan Ibn `Abbas: Shalat Nabi ﷺ adalah sebanyak ti... |
| 3 | 0.8430 | Al-Quran | QS. An-Nisa [4]:103 | فَإِذَا قَضَيۡتُمُ ٱلصَّلَوٰةَ فَٱذۡكُرُواْ ٱللَّهَ قِيَٰ... | And when you have completed the prayer, remember Allah st... |
| 4 | 0.8420 | Al-Quran | QS. Al-'Alaq [96]:10 | عَبۡدًا إِذَا صَلَّىٰٓ | A servant when he prays |
| 5 | 0.8417 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2011In-book reference : Book 31, Hadith 4USC-MSA web (English) reference : Vol. 3, Book 32, Hadith 228   (deprecated numbering scheme) | حَدَّثَنَا إِسْمَاعِيلُ، قَالَ حَدَّثَنِي مَالِكٌ، عَنِ ا... | Aisyah (istri Nabi) berkata: "Rasulullah ﷺ biasa shalat (... |
| 6 | 0.8410 | Al-Quran | QS. Al-Isra [17]:110 | قُلِ ٱدۡعُواْ ٱللَّهَ أَوِ ٱدۡعُواْ ٱلرَّحۡمَٰنَۖ أَيّٗا ... | Say, "Call upon Allah or call upon the Most Merciful. Whi... |
| 7 | 0.8388 | Al-Quran | QS. Al-Ma'idah [5]:91 | إِنَّمَا يُرِيدُ ٱلشَّيۡطَٰنُ أَن يُوقِعَ بَيۡنَكُمُ ٱلۡع... | Satan only wants to cause between you animosity and hatre... |
| 8 | 0.8381 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 723In-book reference : Book 10, Hadith 117USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 690   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْوَلِيدِ، قَالَ حَدَّثَنَا شُعْبَةُ، ع... | Dari Anas bin Malik, Nabi ﷺ bersabda, "Rapatkan barisan k... |
| 9 | 0.8376 | Al-Quran | QS. Al-Ma'idah [5]:58 | وَإِذَا نَادَيۡتُمۡ إِلَى ٱلصَّلَوٰةِ ٱتَّخَذُوهَا هُزُوٗ... | And when you call to prayer, they take it in ridicule and... |
| 10 | 0.8369 | Al-Quran | QS. An-Nahl [16]:69 | ثُمَّ كُلِي مِن كُلِّ ٱلثَّمَرَٰتِ فَٱسۡلُكِي سُبُلَ رَبّ... | Then eat from all the fruits and follow the ways of your ... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8449 | Al-Quran | QS. Al-'Ankabut [29]:45 | ٱتۡلُ مَآ أُوحِيَ إِلَيۡكَ مِنَ ٱلۡكِتَٰبِ وَأَقِمِ ٱلصّ... | Recite, [O Muhammad], what has been revealed to you of th... |
| 2 | 0.8438 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1138In-book reference : Book 19, Hadith 19USC-MSA web (English) reference : Vol. 2, Book 21, Hadith 239   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا يَحْيَى، عَنْ شُعْ... | Diriwayatkan Ibn `Abbas: Shalat Nabi ﷺ adalah sebanyak ti... |
| 3 | 0.8430 | Al-Quran | QS. An-Nisa [4]:103 | فَإِذَا قَضَيۡتُمُ ٱلصَّلَوٰةَ فَٱذۡكُرُواْ ٱللَّهَ قِيَٰ... | And when you have completed the prayer, remember Allah st... |
| 4 | 0.8420 | Al-Quran | QS. Al-'Alaq [96]:10 | عَبۡدًا إِذَا صَلَّىٰٓ | A servant when he prays |
| 5 | 0.8417 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2011In-book reference : Book 31, Hadith 4USC-MSA web (English) reference : Vol. 3, Book 32, Hadith 228   (deprecated numbering scheme) | حَدَّثَنَا إِسْمَاعِيلُ، قَالَ حَدَّثَنِي مَالِكٌ، عَنِ ا... | Aisyah (istri Nabi) berkata: "Rasulullah ﷺ biasa shalat (... |
| 6 | 0.8410 | Al-Quran | QS. Al-Isra [17]:110 | قُلِ ٱدۡعُواْ ٱللَّهَ أَوِ ٱدۡعُواْ ٱلرَّحۡمَٰنَۖ أَيّٗا ... | Say, "Call upon Allah or call upon the Most Merciful. Whi... |
| 7 | 0.8388 | Al-Quran | QS. Al-Ma'idah [5]:91 | إِنَّمَا يُرِيدُ ٱلشَّيۡطَٰنُ أَن يُوقِعَ بَيۡنَكُمُ ٱلۡع... | Satan only wants to cause between you animosity and hatre... |
| 8 | 0.8381 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 723In-book reference : Book 10, Hadith 117USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 690   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْوَلِيدِ، قَالَ حَدَّثَنَا شُعْبَةُ، ع... | Dari Anas bin Malik, Nabi ﷺ bersabda, "Rapatkan barisan k... |
| 9 | 0.8376 | Al-Quran | QS. Al-Ma'idah [5]:58 | وَإِذَا نَادَيۡتُمۡ إِلَى ٱلصَّلَوٰةِ ٱتَّخَذُوهَا هُزُوٗ... | And when you call to prayer, they take it in ridicule and... |
| 10 | 0.8369 | Al-Quran | QS. An-Nahl [16]:69 | ثُمَّ كُلِي مِن كُلِّ ٱلثَّمَرَٰتِ فَٱسۡلُكِي سُبُلَ رَبّ... | Then eat from all the fruits and follow the ways of your ... |

## Q08 [ar] ما حكم ترك الصلاة؟

Expected: quran:74:43

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8218 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 177In-book reference : Book 4, Hadith 43USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 177   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْوَلِيدِ، قَالَ حَدَّثَنَا ابْنُ عُيَي... | Diriwayatkan bahwa Abbad bin Tamim berkata: Pamanku berka... |
| 2 | 0.8156 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 137In-book reference : Book 4, Hadith 3USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 139   (deprecated numbering scheme) | حَدَّثَنَا عَلِيٌّ، قَالَ حَدَّثَنَا سُفْيَانُ، قَالَ حَد... | Dari Abbad bin Tamim, pamanku bertanya kepada Rasulullah ... |
| 3 | 0.8124 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1629In-book reference : Book 25, Hadith 113USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 695   (deprecated numbering scheme) | حَدَّثَنَا إِبْرَاهِيمُ بْنُ الْمُنْذِرِ، حَدَّثَنَا أَبُ... | Dari Abdullah: Aku mendengar Nabi ﷺ melarang shalat pada ... |
| 4 | 0.8119 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 712In-book reference : Book 10, Hadith 107USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 680   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا عَبْدُ اللَّهِ بْن... | Dari Aisha: Ketika Nabi ﷺ sakit dalam sakitnya yang fatal... |
| 5 | 0.8118 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1683In-book reference : Book 25, Hadith 163USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 743   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ رَجَاءٍ، حَدَّثَنَا إِسْرَ... | Abdurrahman bin Yazid berkata: "Kami pergi bersama Abdull... |
| 6 | 0.8113 | Al-Quran | QS. An-Nur [24]:58 | يَـٰٓأَيُّهَا ٱلَّذِينَ ءَامَنُواْ لِيَسۡتَـٔۡذِنكُمُ ٱلّ... | O you who have believed, let those whom your right hands ... |
| 7 | 0.8113 | Al-Quran | QS. Al-Ma'idah [5]:106 | يَـٰٓأَيُّهَا ٱلَّذِينَ ءَامَنُواْ شَهَٰدَةُ بَيۡنِكُمۡ إ... | O you who have believed, testimony [should be taken] amon... |
| 8 | 0.8112 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 581In-book reference : Book 9, Hadith 57USC-MSA web (English) reference : Vol. 1, Book 10, Hadith 555   (deprecated numbering scheme) | حَدَّثَنَا حَفْصُ بْنُ عُمَرَ، قَالَ حَدَّثَنَا هِشَامٌ، ... | Diriwayatkan bahwa Umar berkata: 'Nabi ﷺ melarang shalat ... |
| 9 | 0.8100 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3189In-book reference : Book 58, Hadith 30USC-MSA web (English) reference : Vol. 4, Book 53, Hadith 412   (deprecated numbering scheme) | حَدَّثَنَا عَلِيُّ بْنُ عَبْدِ اللَّهِ، حَدَّثَنَا جَرِير... | Dari Ibn Abbas, bahwa Rasulullah ﷺ bersabda pada hari pem... |
| 10 | 0.8100 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1167In-book reference : Book 19, Hadith 46USC-MSA web (English) reference : Vol. 2, Book 21, Hadith 264   (deprecated numbering scheme) | حَدَّثَنَا الْمَكِّيُّ بْنُ إِبْرَاهِيمَ، عَنْ عَبْدِ الل... | Diriwayatkan dari Abu Qatadah bin Rabi Al-Ansari; Nabi ﷺ ... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8218 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 177In-book reference : Book 4, Hadith 43USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 177   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْوَلِيدِ، قَالَ حَدَّثَنَا ابْنُ عُيَي... | Diriwayatkan bahwa Abbad bin Tamim berkata: Pamanku berka... |
| 2 | 0.8156 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 137In-book reference : Book 4, Hadith 3USC-MSA web (English) reference : Vol. 1, Book 4, Hadith 139   (deprecated numbering scheme) | حَدَّثَنَا عَلِيٌّ، قَالَ حَدَّثَنَا سُفْيَانُ، قَالَ حَد... | Dari Abbad bin Tamim, pamanku bertanya kepada Rasulullah ... |
| 3 | 0.8124 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1629In-book reference : Book 25, Hadith 113USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 695   (deprecated numbering scheme) | حَدَّثَنَا إِبْرَاهِيمُ بْنُ الْمُنْذِرِ، حَدَّثَنَا أَبُ... | Dari Abdullah: Aku mendengar Nabi ﷺ melarang shalat pada ... |
| 4 | 0.8119 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 712In-book reference : Book 10, Hadith 107USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 680   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا عَبْدُ اللَّهِ بْن... | Dari Aisha: Ketika Nabi ﷺ sakit dalam sakitnya yang fatal... |
| 5 | 0.8118 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1683In-book reference : Book 25, Hadith 163USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 743   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ رَجَاءٍ، حَدَّثَنَا إِسْرَ... | Abdurrahman bin Yazid berkata: "Kami pergi bersama Abdull... |
| 6 | 0.8113 | Al-Quran | QS. An-Nur [24]:58 | يَـٰٓأَيُّهَا ٱلَّذِينَ ءَامَنُواْ لِيَسۡتَـٔۡذِنكُمُ ٱلّ... | O you who have believed, let those whom your right hands ... |
| 7 | 0.8113 | Al-Quran | QS. Al-Ma'idah [5]:106 | يَـٰٓأَيُّهَا ٱلَّذِينَ ءَامَنُواْ شَهَٰدَةُ بَيۡنِكُمۡ إ... | O you who have believed, testimony [should be taken] amon... |
| 8 | 0.8112 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 581In-book reference : Book 9, Hadith 57USC-MSA web (English) reference : Vol. 1, Book 10, Hadith 555   (deprecated numbering scheme) | حَدَّثَنَا حَفْصُ بْنُ عُمَرَ، قَالَ حَدَّثَنَا هِشَامٌ، ... | Diriwayatkan bahwa Umar berkata: 'Nabi ﷺ melarang shalat ... |
| 9 | 0.8100 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3189In-book reference : Book 58, Hadith 30USC-MSA web (English) reference : Vol. 4, Book 53, Hadith 412   (deprecated numbering scheme) | حَدَّثَنَا عَلِيُّ بْنُ عَبْدِ اللَّهِ، حَدَّثَنَا جَرِير... | Dari Ibn Abbas, bahwa Rasulullah ﷺ bersabda pada hari pem... |
| 10 | 0.8100 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1167In-book reference : Book 19, Hadith 46USC-MSA web (English) reference : Vol. 2, Book 21, Hadith 264   (deprecated numbering scheme) | حَدَّثَنَا الْمَكِّيُّ بْنُ إِبْرَاهِيمَ، عَنْ عَبْدِ الل... | Diriwayatkan dari Abu Qatadah bin Rabi Al-Ansari; Nabi ﷺ ... |

## Q09 [id] Bagaimana tata cara puasa di bulan Ramadhan?

Expected: quran:2:183, quran:2:184, quran:2:185

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8569 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1914In-book reference : Book 30, Hadith 24USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 138   (deprecated numbering scheme) | حَدَّثَنَا مُسْلِمُ بْنُ إِبْرَاهِيمَ، حَدَّثَنَا هِشَامٌ... | Dari Abu Hurairah, Nabi ﷺ bersabda, "Janganlah salah seor... |
| 2 | 0.8560 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1906In-book reference : Book 30, Hadith 16USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 130   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مَسْلَمَةَ، عَنْ مَالِكٍ، ... | Dari Abdullah bin Umar رضي الله عنهما, bahwa Rasulullah ﷺ... |
| 3 | 0.8558 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 38In-book reference : Book 2, Hadith 31USC-MSA web (English) reference : Vol. 1, Book 2, Hadith 38   (deprecated numbering scheme) | حَدَّثَنَا ابْنُ سَلاَمٍ، قَالَ أَخْبَرَنَا مُحَمَّدُ بْن... | Ibn Salam berkata: Muhammad bin Fudail berkata: Yahya bin... |
| 4 | 0.8552 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2953In-book reference : Book 56, Hadith 165USC-MSA web (English) reference : Vol. 4, Book 52, Hadith 202   (deprecated numbering scheme) | حَدَّثَنَا عَلِيُّ بْنُ عَبْدِ اللَّهِ، حَدَّثَنَا سُفْيَ... | Diriwayatkan dari Ibn Abbas: Suatu ketika Nabi ﷺ berangka... |
| 5 | 0.8545 | Al-Quran | QS. Al-Baqarah [2]:185 | شَهۡرُ رَمَضَانَ ٱلَّذِيٓ أُنزِلَ فِيهِ ٱلۡقُرۡءَانُ هُدٗ... | Bulan Ramadan adalah (bulan) yang di dalamnya diturunkan ... |
| 6 | 0.8540 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4501In-book reference : Book 65, Hadith 28USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 28   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا يَحْيَى، عَنْ عُبَيْدِ ا... | Dari Ibn Umar: Puasa pada hari 'Ashura' (yaitu 10 Muharra... |
| 7 | 0.8515 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2001In-book reference : Book 30, Hadith 106USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 219   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْيَمَانِ، أَخْبَرَنَا شُعَيْبٌ، عَنِ ا... | Dari Aisyah: Rasulullah ﷺ memerintahkan (kaum Muslimin) u... |
| 8 | 0.8513 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1909In-book reference : Book 30, Hadith 19USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 133   (deprecated numbering scheme) | حَدَّثَنَا آدَمُ، حَدَّثَنَا شُعْبَةُ، حَدَّثَنَا مُحَمَّ... | Dari Abu Huraira: Nabi ﷺ atau Abu Al-Qasim bersabda, "Mul... |
| 9 | 0.8511 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1971In-book reference : Book 30, Hadith 78USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 192   (deprecated numbering scheme) | حَدَّثَنَا مُوسَى بْنُ إِسْمَاعِيلَ، حَدَّثَنَا أَبُو عَو... | Dari Ibn Abbas: Nabi ﷺ tidak pernah berpuasa sebulan penu... |
| 10 | 0.8510 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1893In-book reference : Book 30, Hadith 3USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 117   (deprecated numbering scheme) | حَدَّثَنَا قُتَيْبَةُ بْنُ سَعِيدٍ، حَدَّثَنَا اللَّيْثُ،... | Telah menceritakan kepada kami Qutaibah bin Sa'id, telah ... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8492 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1906In-book reference : Book 30, Hadith 16USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 130   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مَسْلَمَةَ، عَنْ مَالِكٍ، ... | Dari Abdullah bin Umar رضي الله عنهما, bahwa Rasulullah ﷺ... |
| 2 | 0.8478 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 38In-book reference : Book 2, Hadith 31USC-MSA web (English) reference : Vol. 1, Book 2, Hadith 38   (deprecated numbering scheme) | حَدَّثَنَا ابْنُ سَلاَمٍ، قَالَ أَخْبَرَنَا مُحَمَّدُ بْن... | Ibn Salam berkata: Muhammad bin Fudail berkata: Yahya bin... |
| 3 | 0.8470 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1909In-book reference : Book 30, Hadith 19USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 133   (deprecated numbering scheme) | حَدَّثَنَا آدَمُ، حَدَّثَنَا شُعْبَةُ، حَدَّثَنَا مُحَمَّ... | Dari Abu Huraira: Nabi ﷺ atau Abu Al-Qasim bersabda, "Mul... |
| 4 | 0.8464 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1898In-book reference : Book 30, Hadith 8USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 122   (deprecated numbering scheme) | حَدَّثَنَا قُتَيْبَةُ، حَدَّثَنَا إِسْمَاعِيلُ بْنُ جَعْف... | Dari Abu Hurairah: Rasulullah ﷺ bersabda, "Ketika Ramadan... |
| 5 | 0.8457 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1914In-book reference : Book 30, Hadith 24USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 138   (deprecated numbering scheme) | حَدَّثَنَا مُسْلِمُ بْنُ إِبْرَاهِيمَ، حَدَّثَنَا هِشَامٌ... | Dari Abu Hurairah, Nabi ﷺ bersabda, "Janganlah salah seor... |
| 6 | 0.8453 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2953In-book reference : Book 56, Hadith 165USC-MSA web (English) reference : Vol. 4, Book 52, Hadith 202   (deprecated numbering scheme) | حَدَّثَنَا عَلِيُّ بْنُ عَبْدِ اللَّهِ، حَدَّثَنَا سُفْيَ... | Diriwayatkan dari Ibn Abbas: Suatu ketika Nabi ﷺ berangka... |
| 7 | 0.8448 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2011In-book reference : Book 31, Hadith 4USC-MSA web (English) reference : Vol. 3, Book 32, Hadith 228   (deprecated numbering scheme) | حَدَّثَنَا إِسْمَاعِيلُ، قَالَ حَدَّثَنِي مَالِكٌ، عَنِ ا... | Aisyah (istri Nabi) berkata: "Rasulullah ﷺ biasa shalat (... |
| 8 | 0.8426 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1952In-book reference : Book 30, Hadith 59USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 173   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ خَالِدٍ، حَدَّثَنَا مُحَمَّدُ ب... | Dari Aisyah, bahwa Rasulullah ﷺ bersabda: "Barangsiapa ya... |
| 9 | 0.8426 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1900In-book reference : Book 30, Hadith 10USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 124   (deprecated numbering scheme) | حَدَّثَنَا يَحْيَى بْنُ بُكَيْرٍ، قَالَ حَدَّثَنِي اللَّي... | Dari Ibn 'Umar: Saya mendengar Rasulullah ﷺ bersabda, "Ke... |
| 10 | 0.8425 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2025In-book reference : Book 33, Hadith 1USC-MSA web (English) reference : Vol. 3, Book 33, Hadith 242   (deprecated numbering scheme) | حَدَّثَنَا إِسْمَاعِيلُ بْنُ عَبْدِ اللَّهِ، قَالَ حَدَّث... | Abdullah bin Umar berkata: Rasulullah (s.a.w) biasa melak... |

## Q10 [id] Apa saja yang membatalkan puasa?

Expected: bukhari:book-30:row-40

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8194 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6669In-book reference : Book 83, Hadith 47USC-MSA web (English) reference : Vol. 8, Book 78, Hadith 662   (deprecated numbering scheme) | حَدَّثَنِي يُوسُفُ بْنُ مُوسَى، حَدَّثَنَا أَبُو أُسَامَة... | Dari Abu Hurairah: Nabi ﷺ bersabda, "Jika seseorang makan... |
| 2 | 0.8191 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4501In-book reference : Book 65, Hadith 28USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 28   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا يَحْيَى، عَنْ عُبَيْدِ ا... | Dari Ibn Umar: Puasa pada hari 'Ashura' (yaitu 10 Muharra... |
| 3 | 0.8189 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1661In-book reference : Book 25, Hadith 142USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 723   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مَسْلَمَةَ، عَنْ مَالِكٍ، ... | Telah menceritakan kepada kami Abdullah bin Muslimah, dar... |
| 4 | 0.8185 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1960In-book reference : Book 30, Hadith 67USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 181   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا بِشْرُ بْنُ الْمُفَضَّلِ... | Diriwayatkan dari Ar-Rubi' bint Mu'awadh: "Nabi ﷺ mengutu... |
| 5 | 0.8181 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1993In-book reference : Book 30, Hadith 99USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 213   (deprecated numbering scheme) | حَدَّثَنَا إِبْرَاهِيمُ بْنُ مُوسَى، أَخْبَرَنَا هِشَامٌ،... | Diriwayatkan dari Abu Huraira: "Dua puasa dan dua jenis j... |
| 6 | 0.8175 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1892In-book reference : Book 30, Hadith 2USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 116   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا إِسْمَاعِيلُ، عَنْ أَيُّ... | Dari Ibn Umar: Nabi ﷺ berpuasa pada tanggal 10 Muharram (... |
| 7 | 0.8170 | Al-Quran | QS. Al-A'raf [7]:34 | وَلِكُلِّ أُمَّةٍ أَجَلٞۖ فَإِذَا جَآءَ أَجَلُهُمۡ لَا ي... | Dan setiap umat mempunyai ajal (batas waktu). Apabila aja... |
| 8 | 0.8169 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2001In-book reference : Book 30, Hadith 106USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 219   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْيَمَانِ، أَخْبَرَنَا شُعَيْبٌ، عَنِ ا... | Dari Aisyah: Rasulullah ﷺ memerintahkan (kaum Muslimin) u... |
| 9 | 0.8168 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1971In-book reference : Book 30, Hadith 78USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 192   (deprecated numbering scheme) | حَدَّثَنَا مُوسَى بْنُ إِسْمَاعِيلَ، حَدَّثَنَا أَبُو عَو... | Dari Ibn Abbas: Nabi ﷺ tidak pernah berpuasa sebulan penu... |
| 10 | 0.8157 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 7492In-book reference : Book 97, Hadith 118USC-MSA web (English) reference : Vol. 9, Book 93, Hadith 584   (deprecated numbering scheme) | حَدَّثَنَا أَبُو نُعَيْمٍ، حَدَّثَنَا الأَعْمَشُ، عَنْ أَ... | Telah menceritakan kepada kami Abu Nu'aim, telah mencerit... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8194 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6669In-book reference : Book 83, Hadith 47USC-MSA web (English) reference : Vol. 8, Book 78, Hadith 662   (deprecated numbering scheme) | حَدَّثَنِي يُوسُفُ بْنُ مُوسَى، حَدَّثَنَا أَبُو أُسَامَة... | Dari Abu Hurairah: Nabi ﷺ bersabda, "Jika seseorang makan... |
| 2 | 0.8191 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4501In-book reference : Book 65, Hadith 28USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 28   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا يَحْيَى، عَنْ عُبَيْدِ ا... | Dari Ibn Umar: Puasa pada hari 'Ashura' (yaitu 10 Muharra... |
| 3 | 0.8189 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1661In-book reference : Book 25, Hadith 142USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 723   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مَسْلَمَةَ، عَنْ مَالِكٍ، ... | Telah menceritakan kepada kami Abdullah bin Muslimah, dar... |
| 4 | 0.8185 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1960In-book reference : Book 30, Hadith 67USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 181   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا بِشْرُ بْنُ الْمُفَضَّلِ... | Diriwayatkan dari Ar-Rubi' bint Mu'awadh: "Nabi ﷺ mengutu... |
| 5 | 0.8181 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1993In-book reference : Book 30, Hadith 99USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 213   (deprecated numbering scheme) | حَدَّثَنَا إِبْرَاهِيمُ بْنُ مُوسَى، أَخْبَرَنَا هِشَامٌ،... | Diriwayatkan dari Abu Huraira: "Dua puasa dan dua jenis j... |
| 6 | 0.8175 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1892In-book reference : Book 30, Hadith 2USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 116   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا إِسْمَاعِيلُ، عَنْ أَيُّ... | Dari Ibn Umar: Nabi ﷺ berpuasa pada tanggal 10 Muharram (... |
| 7 | 0.8170 | Al-Quran | QS. Al-A'raf [7]:34 | وَلِكُلِّ أُمَّةٍ أَجَلٞۖ فَإِذَا جَآءَ أَجَلُهُمۡ لَا ي... | Dan setiap umat mempunyai ajal (batas waktu). Apabila aja... |
| 8 | 0.8169 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2001In-book reference : Book 30, Hadith 106USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 219   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْيَمَانِ، أَخْبَرَنَا شُعَيْبٌ، عَنِ ا... | Dari Aisyah: Rasulullah ﷺ memerintahkan (kaum Muslimin) u... |
| 9 | 0.8168 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1971In-book reference : Book 30, Hadith 78USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 192   (deprecated numbering scheme) | حَدَّثَنَا مُوسَى بْنُ إِسْمَاعِيلَ، حَدَّثَنَا أَبُو عَو... | Dari Ibn Abbas: Nabi ﷺ tidak pernah berpuasa sebulan penu... |
| 10 | 0.8157 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 7492In-book reference : Book 97, Hadith 118USC-MSA web (English) reference : Vol. 9, Book 93, Hadith 584   (deprecated numbering scheme) | حَدَّثَنَا أَبُو نُعَيْمٍ، حَدَّثَنَا الأَعْمَشُ، عَنْ أَ... | Telah menceritakan kepada kami Abu Nu'aim, telah mencerit... |

## Q11 [en] Why do Muslims fast during the month of Ramadan?

Expected: quran:2:183

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8694 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1914In-book reference : Book 30, Hadith 24USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 138   (deprecated numbering scheme) | حَدَّثَنَا مُسْلِمُ بْنُ إِبْرَاهِيمَ، حَدَّثَنَا هِشَامٌ... | Dari Abu Hurairah, Nabi ﷺ bersabda, "Janganlah salah seor... |
| 2 | 0.8665 | Al-Quran | QS. Al-Baqarah [2]:185 | شَهۡرُ رَمَضَانَ ٱلَّذِيٓ أُنزِلَ فِيهِ ٱلۡقُرۡءَانُ هُدٗ... | The month of Ramadhan [is that] in which was revealed the... |
| 3 | 0.8657 | Al-Quran | QS. Al-Baqarah [2]:184 | أَيَّامٗا مَّعۡدُودَٰتٖۚ فَمَن كَانَ مِنكُم مَّرِيضًا أَو... | [Fasting for] a limited number of days. So whoever among ... |
| 4 | 0.8652 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1952In-book reference : Book 30, Hadith 59USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 173   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ خَالِدٍ، حَدَّثَنَا مُحَمَّدُ ب... | Dari Aisyah, bahwa Rasulullah ﷺ bersabda: "Barangsiapa ya... |
| 5 | 0.8650 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2011In-book reference : Book 31, Hadith 4USC-MSA web (English) reference : Vol. 3, Book 32, Hadith 228   (deprecated numbering scheme) | حَدَّثَنَا إِسْمَاعِيلُ، قَالَ حَدَّثَنِي مَالِكٌ، عَنِ ا... | Aisyah (istri Nabi) berkata: "Rasulullah ﷺ biasa shalat (... |
| 6 | 0.8641 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1971In-book reference : Book 30, Hadith 78USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 192   (deprecated numbering scheme) | حَدَّثَنَا مُوسَى بْنُ إِسْمَاعِيلَ، حَدَّثَنَا أَبُو عَو... | Dari Ibn Abbas: Nabi ﷺ tidak pernah berpuasa sebulan penu... |
| 7 | 0.8638 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3831In-book reference : Book 63, Hadith 56USC-MSA web (English) reference : Vol. 5, Book 58, Hadith 172   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا يَحْيَى، قَالَ هِشَامٌ ح... | Aisyah berkata: 'Ashura' (yaitu, hari kesepuluh bulan Muh... |
| 8 | 0.8631 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1969In-book reference : Book 30, Hadith 76USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 190   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، أَخْبَرَنَا مَالِ... | Diriwayatkan Aisyah: "Rasulullah ﷺ biasa berpuasa sampai-... |
| 9 | 0.8624 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2006In-book reference : Book 30, Hadith 111USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 224   (deprecated numbering scheme) | حَدَّثَنَا عُبَيْدُ اللَّهِ بْنُ مُوسَى، عَنِ ابْنِ عُيَي... | Ubaidullah bin Musa menceritakan dari Ibn Uyaynah, dari U... |
| 10 | 0.8611 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1898In-book reference : Book 30, Hadith 8USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 122   (deprecated numbering scheme) | حَدَّثَنَا قُتَيْبَةُ، حَدَّثَنَا إِسْمَاعِيلُ بْنُ جَعْف... | Dari Abu Hurairah: Rasulullah ﷺ bersabda, "Ketika Ramadan... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8694 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1914In-book reference : Book 30, Hadith 24USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 138   (deprecated numbering scheme) | حَدَّثَنَا مُسْلِمُ بْنُ إِبْرَاهِيمَ، حَدَّثَنَا هِشَامٌ... | Dari Abu Hurairah, Nabi ﷺ bersabda, "Janganlah salah seor... |
| 2 | 0.8665 | Al-Quran | QS. Al-Baqarah [2]:185 | شَهۡرُ رَمَضَانَ ٱلَّذِيٓ أُنزِلَ فِيهِ ٱلۡقُرۡءَانُ هُدٗ... | The month of Ramadhan [is that] in which was revealed the... |
| 3 | 0.8657 | Al-Quran | QS. Al-Baqarah [2]:184 | أَيَّامٗا مَّعۡدُودَٰتٖۚ فَمَن كَانَ مِنكُم مَّرِيضًا أَو... | [Fasting for] a limited number of days. So whoever among ... |
| 4 | 0.8652 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1952In-book reference : Book 30, Hadith 59USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 173   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ خَالِدٍ، حَدَّثَنَا مُحَمَّدُ ب... | Dari Aisyah, bahwa Rasulullah ﷺ bersabda: "Barangsiapa ya... |
| 5 | 0.8650 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2011In-book reference : Book 31, Hadith 4USC-MSA web (English) reference : Vol. 3, Book 32, Hadith 228   (deprecated numbering scheme) | حَدَّثَنَا إِسْمَاعِيلُ، قَالَ حَدَّثَنِي مَالِكٌ، عَنِ ا... | Aisyah (istri Nabi) berkata: "Rasulullah ﷺ biasa shalat (... |
| 6 | 0.8641 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1971In-book reference : Book 30, Hadith 78USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 192   (deprecated numbering scheme) | حَدَّثَنَا مُوسَى بْنُ إِسْمَاعِيلَ، حَدَّثَنَا أَبُو عَو... | Dari Ibn Abbas: Nabi ﷺ tidak pernah berpuasa sebulan penu... |
| 7 | 0.8638 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3831In-book reference : Book 63, Hadith 56USC-MSA web (English) reference : Vol. 5, Book 58, Hadith 172   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا يَحْيَى، قَالَ هِشَامٌ ح... | Aisyah berkata: 'Ashura' (yaitu, hari kesepuluh bulan Muh... |
| 8 | 0.8631 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1969In-book reference : Book 30, Hadith 76USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 190   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، أَخْبَرَنَا مَالِ... | Diriwayatkan Aisyah: "Rasulullah ﷺ biasa berpuasa sampai-... |
| 9 | 0.8624 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2006In-book reference : Book 30, Hadith 111USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 224   (deprecated numbering scheme) | حَدَّثَنَا عُبَيْدُ اللَّهِ بْنُ مُوسَى، عَنِ ابْنِ عُيَي... | Ubaidullah bin Musa menceritakan dari Ibn Uyaynah, dari U... |
| 10 | 0.8611 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1898In-book reference : Book 30, Hadith 8USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 122   (deprecated numbering scheme) | حَدَّثَنَا قُتَيْبَةُ، حَدَّثَنَا إِسْمَاعِيلُ بْنُ جَعْف... | Dari Abu Hurairah: Rasulullah ﷺ bersabda, "Ketika Ramadan... |

## Q12 [id] Berapa ukuran zakat fitrah yang harus dikeluarkan?

Expected: bukhari:book-24:row-103

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8418 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1503In-book reference : Book 24, Hadith 103USC-MSA web (English) reference : Vol. 2, Book 25, Hadith 579   (deprecated numbering scheme) | حَدَّثَنَا يَحْيَى بْنُ مُحَمَّدِ بْنِ السَّكَنِ، حَدَّثَ... | Dari Ibn Umar: Rasulullah ﷺ mewajibkan pembayaran satu Sh... |
| 2 | 0.8341 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1504In-book reference : Book 24, Hadith 104USC-MSA web (English) reference : Vol. 2, Book 25, Hadith 580   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، أَخْبَرَنَا مَالِ... | Dari Ibn 'Umar: "Rasulullah ﷺ mewajibkan zakat fitrah sat... |
| 3 | 0.8341 | Al-Quran | QS. At-Tawbah [9]:60 | ۞إِنَّمَا ٱلصَّدَقَٰتُ لِلۡفُقَرَآءِ وَٱلۡمَسَٰكِينِ وَٱ... | Sesungguhnya zakat itu hanyalah untuk orang-orang fakir, ... |
| 4 | 0.8327 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1506In-book reference : Book 24, Hadith 106USC-MSA web (English) reference : Vol. 2, Book 25, Hadith 582   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، أَخْبَرَنَا مَالِ... | Abu Sa'id Al-Khudri berkata: "Kami biasa mengeluarkan zak... |
| 5 | 0.8297 | Al-Quran | QS. At-Talaq [65]:7 | لِيُنفِقۡ ذُو سَعَةٖ مِّن سَعَتِهِۦۖ وَمَن قُدِرَ عَلَيۡه... | Hendaklah orang yang mempunyai keluasan memberi nafkah me... |
| 6 | 0.8295 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1403In-book reference : Book 24, Hadith 8USC-MSA web (English) reference : Vol. 2, Book 24, Hadith 486   (deprecated numbering scheme) | حَدَّثَنَا عَلِيُّ بْنُ عَبْدِ اللَّهِ، حَدَّثَنَا هَاشِم... | Rasulullah ﷺ bersabda: "Barangsiapa yang diberikan Allah ... |
| 7 | 0.8290 | Al-Quran | QS. Al-Baqarah [2]:215 | يَسۡـَٔلُونَكَ مَاذَا يُنفِقُونَۖ قُلۡ مَآ أَنفَقۡتُم مّ... | Mereka bertanya kepadamu (Muhammad) tentang apa yang haru... |
| 8 | 0.8279 | Al-Quran | QS. Al-Hashr [59]:7 | مَّآ أَفَآءَ ٱللَّهُ عَلَىٰ رَسُولِهِۦ مِنۡ أَهۡلِ ٱلۡق... | Harta rampasan fai` yang diberikan Allah kepada Rasul-Nya... |
| 9 | 0.8271 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1512In-book reference : Book 24, Hadith 112USC-MSA web (English) reference : Vol. 2, Book 25, Hadith 588   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا يَحْيَى، عَنْ عُبَيْدِ ا... | Diriwayatkan dari Ibn Umar: "Rasulullah ﷺ telah mewajibka... |
| 10 | 0.8263 | Al-Quran | QS. An-Nisa [4]:40 | إِنَّ ٱللَّهَ لَا يَظۡلِمُ مِثۡقَالَ ذَرَّةٖۖ وَإِن تَكُ ... | (Sungguh, Allah tidak akan menzalimi seseorang walaupun s... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8492 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1503In-book reference : Book 24, Hadith 103USC-MSA web (English) reference : Vol. 2, Book 25, Hadith 579   (deprecated numbering scheme) | حَدَّثَنَا يَحْيَى بْنُ مُحَمَّدِ بْنِ السَّكَنِ، حَدَّثَ... | Dari Ibn Umar: Rasulullah ﷺ mewajibkan pembayaran satu Sh... |
| 2 | 0.8465 | Al-Quran | QS. At-Tawbah [9]:60 | ۞إِنَّمَا ٱلصَّدَقَٰتُ لِلۡفُقَرَآءِ وَٱلۡمَسَٰكِينِ وَٱ... | Sesungguhnya zakat itu hanyalah untuk orang-orang fakir, ... |
| 3 | 0.8459 | Al-Quran | QS. At-Talaq [65]:7 | لِيُنفِقۡ ذُو سَعَةٖ مِّن سَعَتِهِۦۖ وَمَن قُدِرَ عَلَيۡه... | Hendaklah orang yang mempunyai keluasan memberi nafkah me... |
| 4 | 0.8454 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1403In-book reference : Book 24, Hadith 8USC-MSA web (English) reference : Vol. 2, Book 24, Hadith 486   (deprecated numbering scheme) | حَدَّثَنَا عَلِيُّ بْنُ عَبْدِ اللَّهِ، حَدَّثَنَا هَاشِم... | Rasulullah ﷺ bersabda: "Barangsiapa yang diberikan Allah ... |
| 5 | 0.8440 | Al-Quran | QS. Ar-Rum [30]:39 | وَمَآ ءَاتَيۡتُم مِّن رِّبٗا لِّيَرۡبُوَاْ فِيٓ أَمۡوَٰل... | Dan suatu riba (tambahan) yang kamu berikan agar harta ma... |
| 6 | 0.8431 | Al-Quran | QS. Al-Baqarah [2]:215 | يَسۡـَٔلُونَكَ مَاذَا يُنفِقُونَۖ قُلۡ مَآ أَنفَقۡتُم مّ... | Mereka bertanya kepadamu (Muhammad) tentang apa yang haru... |
| 7 | 0.8423 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1506In-book reference : Book 24, Hadith 106USC-MSA web (English) reference : Vol. 2, Book 25, Hadith 582   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، أَخْبَرَنَا مَالِ... | Abu Sa'id Al-Khudri berkata: "Kami biasa mengeluarkan zak... |
| 8 | 0.8420 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1504In-book reference : Book 24, Hadith 104USC-MSA web (English) reference : Vol. 2, Book 25, Hadith 580   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، أَخْبَرَنَا مَالِ... | Dari Ibn 'Umar: "Rasulullah ﷺ mewajibkan zakat fitrah sat... |
| 9 | 0.8401 | Al-Quran | QS. An-Nisa [4]:40 | إِنَّ ٱللَّهَ لَا يَظۡلِمُ مِثۡقَالَ ذَرَّةٖۖ وَإِن تَكُ ... | (Sungguh, Allah tidak akan menzalimi seseorang walaupun s... |
| 10 | 0.8386 | Al-Quran | QS. Al-Mujadila [58]:13 | ءَأَشۡفَقۡتُمۡ أَن تُقَدِّمُواْ بَيۡنَ يَدَيۡ نَجۡوَىٰكُم... | Apakah kamu takut akan (menjadi miskin) karena kamu membe... |

## Q13 [id] Siapa saja golongan yang berhak menerima zakat?

Expected: quran:9:60

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8349 | Al-Quran | QS. At-Tawbah [9]:60 | ۞إِنَّمَا ٱلصَّدَقَٰتُ لِلۡفُقَرَآءِ وَٱلۡمَسَٰكِينِ وَٱ... | Sesungguhnya zakat itu hanyalah untuk orang-orang fakir, ... |
| 2 | 0.8319 | Al-Quran | QS. As-Saffat [37]:41 | أُوْلَـٰٓئِكَ لَهُمۡ رِزۡقٞ مَّعۡلُومٞ | mereka itu memperoleh rezeki yang sudah ditentukan |
| 3 | 0.8301 | Al-Quran | QS. Adh-Dhariyat [51]:19 | وَفِيٓ أَمۡوَٰلِهِمۡ حَقّٞ لِّلسَّآئِلِ وَٱلۡمَحۡرُومِ | Dan pada harta benda mereka ada hak untuk orang miskin ya... |
| 4 | 0.8291 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1403In-book reference : Book 24, Hadith 8USC-MSA web (English) reference : Vol. 2, Book 24, Hadith 486   (deprecated numbering scheme) | حَدَّثَنَا عَلِيُّ بْنُ عَبْدِ اللَّهِ، حَدَّثَنَا هَاشِم... | Rasulullah ﷺ bersabda: "Barangsiapa yang diberikan Allah ... |
| 5 | 0.8288 | Al-Quran | QS. Al-Mu'minun [23]:4 | وَٱلَّذِينَ هُمۡ لِلزَّكَوٰةِ فَٰعِلُونَ | dan orang yang menunaikan zakat |
| 6 | 0.8275 | Al-Quran | QS. Al-Anfal [8]:74 | وَٱلَّذِينَ ءَامَنُواْ وَهَاجَرُواْ وَجَٰهَدُواْ فِي سَبِ... | Dan orang-orang yang beriman dan berhijrah serta berjihad... |
| 7 | 0.8270 | Al-Quran | QS. At-Talaq [65]:7 | لِيُنفِقۡ ذُو سَعَةٖ مِّن سَعَتِهِۦۖ وَمَن قُدِرَ عَلَيۡه... | Hendaklah orang yang mempunyai keluasan memberi nafkah me... |
| 8 | 0.8263 | Al-Quran | QS. Al-A'raf [7]:32 | قُلۡ مَنۡ حَرَّمَ زِينَةَ ٱللَّهِ ٱلَّتِيٓ أَخۡرَجَ لِعِب... | Katakanlah (Muhammad), "Siapakah yang mengharamkan perhia... |
| 9 | 0.8258 | Al-Quran | QS. Al-Hajj [22]:41 | ٱلَّذِينَ إِن مَّكَّنَّـٰهُمۡ فِي ٱلۡأَرۡضِ أَقَامُواْ ٱل... | (Yaitu) orang-orang yang jika Kami berikan kedudukan di b... |
| 10 | 0.8249 | Al-Quran | QS. Al-Hashr [59]:8 | لِلۡفُقَرَآءِ ٱلۡمُهَٰجِرِينَ ٱلَّذِينَ أُخۡرِجُواْ مِن ... | (Harta rampasan itu juga) untuk orang-orang fakir yang be... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8349 | Al-Quran | QS. At-Tawbah [9]:60 | ۞إِنَّمَا ٱلصَّدَقَٰتُ لِلۡفُقَرَآءِ وَٱلۡمَسَٰكِينِ وَٱ... | Sesungguhnya zakat itu hanyalah untuk orang-orang fakir, ... |
| 2 | 0.8319 | Al-Quran | QS. As-Saffat [37]:41 | أُوْلَـٰٓئِكَ لَهُمۡ رِزۡقٞ مَّعۡلُومٞ | mereka itu memperoleh rezeki yang sudah ditentukan |
| 3 | 0.8301 | Al-Quran | QS. Adh-Dhariyat [51]:19 | وَفِيٓ أَمۡوَٰلِهِمۡ حَقّٞ لِّلسَّآئِلِ وَٱلۡمَحۡرُومِ | Dan pada harta benda mereka ada hak untuk orang miskin ya... |
| 4 | 0.8291 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1403In-book reference : Book 24, Hadith 8USC-MSA web (English) reference : Vol. 2, Book 24, Hadith 486   (deprecated numbering scheme) | حَدَّثَنَا عَلِيُّ بْنُ عَبْدِ اللَّهِ، حَدَّثَنَا هَاشِم... | Rasulullah ﷺ bersabda: "Barangsiapa yang diberikan Allah ... |
| 5 | 0.8288 | Al-Quran | QS. Al-Mu'minun [23]:4 | وَٱلَّذِينَ هُمۡ لِلزَّكَوٰةِ فَٰعِلُونَ | dan orang yang menunaikan zakat |
| 6 | 0.8275 | Al-Quran | QS. Al-Anfal [8]:74 | وَٱلَّذِينَ ءَامَنُواْ وَهَاجَرُواْ وَجَٰهَدُواْ فِي سَبِ... | Dan orang-orang yang beriman dan berhijrah serta berjihad... |
| 7 | 0.8270 | Al-Quran | QS. At-Talaq [65]:7 | لِيُنفِقۡ ذُو سَعَةٖ مِّن سَعَتِهِۦۖ وَمَن قُدِرَ عَلَيۡه... | Hendaklah orang yang mempunyai keluasan memberi nafkah me... |
| 8 | 0.8263 | Al-Quran | QS. Al-A'raf [7]:32 | قُلۡ مَنۡ حَرَّمَ زِينَةَ ٱللَّهِ ٱلَّتِيٓ أَخۡرَجَ لِعِب... | Katakanlah (Muhammad), "Siapakah yang mengharamkan perhia... |
| 9 | 0.8258 | Al-Quran | QS. Al-Hajj [22]:41 | ٱلَّذِينَ إِن مَّكَّنَّـٰهُمۡ فِي ٱلۡأَرۡضِ أَقَامُواْ ٱل... | (Yaitu) orang-orang yang jika Kami berikan kedudukan di b... |
| 10 | 0.8249 | Al-Quran | QS. Al-Hashr [59]:8 | لِلۡفُقَرَآءِ ٱلۡمُهَٰجِرِينَ ٱلَّذِينَ أُخۡرِجُواْ مِن ... | (Harta rampasan itu juga) untuk orang-orang fakir yang be... |

## Q14 [en] What are the five pillars of Islam?

Expected: bukhari:book-2:row-1

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8290 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 8In-book reference : Book 2, Hadith 1USC-MSA web (English) reference : Vol. 1, Book 2, Hadith 8   (deprecated numbering scheme) | حَدَّثَنَا عُبَيْدُ اللَّهِ بْنُ مُوسَى، قَالَ أَخْبَرَنَ... | Ibn 'Umar berkata: Rasulullah ﷺ bersabda: Islam dibangun ... |
| 2 | 0.8225 | Al-Quran | QS. Al-Fajr [89]:7 | إِرَمَ ذَاتِ ٱلۡعِمَادِ | [With] Iram - who had lofty pillars |
| 3 | 0.8202 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4820In-book reference : Book 65, Hadith 342USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 345   (deprecated numbering scheme) | حَدَّثَنَا عَبْدَانُ، عَنْ أَبِي حَمْزَةَ، عَنِ الأَعْمَش... | Dari Abdullah: Lima hal telah berlalu, yaitu asap, kekala... |
| 4 | 0.8187 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4825In-book reference : Book 65, Hadith 347USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 350   (deprecated numbering scheme) | حَدَّثَنَا يَحْيَى، حَدَّثَنَا وَكِيعٌ، عَنِ الأَعْمَشِ، ... | Diriwayatkan dari Abdullah: Lima hal telah berlalu: Al-Li... |
| 5 | 0.8177 | Al-Quran | QS. Ali 'Imran [3]:5 | إِنَّ ٱللَّهَ لَا يَخۡفَىٰ عَلَيۡهِ شَيۡءٞ فِي ٱلۡأَرۡضِ ... | Indeed, from Allah nothing is hidden in the earth nor in ... |
| 6 | 0.8150 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2829In-book reference : Book 56, Hadith 45USC-MSA web (English) reference : Vol. 4, Book 52, Hadith 82   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، أَخْبَرَنَا مَالِ... | Dari Abu Hurairah, Rasulullah ﷺ bersabda: "Para syuhada a... |
| 7 | 0.8149 | Al-Quran | QS. Ibrahim [14]:5 | وَلَقَدۡ أَرۡسَلۡنَا مُوسَىٰ بِـَٔايَٰتِنَآ أَنۡ أَخۡرِج... | And We certainly sent Moses with Our signs, [saying], "Br... |
| 8 | 0.8136 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4778In-book reference : Book 65, Hadith 300USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 301   (deprecated numbering scheme) | حَدَّثَنَا يَحْيَى بْنُ سُلَيْمَانَ، قَالَ حَدَّثَنِي ابْ... | Diriwayatkan Abdullah bin Umar: Nabi ﷺ bersabda, "Kunci-k... |
| 9 | 0.8128 | Al-Quran | QS. Fatir [35]:5 | يَـٰٓأَيُّهَا ٱلنَّاسُ إِنَّ وَعۡدَ ٱللَّهِ حَقّٞۖ فَلَا ... | O mankind, indeed the promise of Allah is truth, so let n... |
| 10 | 0.8126 | Al-Quran | QS. Al-Fatihah [1]:5 | إِيَّاكَ نَعۡبُدُ وَإِيَّاكَ نَسۡتَعِينُ | It is You we worship and You we ask for help |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8290 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 8In-book reference : Book 2, Hadith 1USC-MSA web (English) reference : Vol. 1, Book 2, Hadith 8   (deprecated numbering scheme) | حَدَّثَنَا عُبَيْدُ اللَّهِ بْنُ مُوسَى، قَالَ أَخْبَرَنَ... | Ibn 'Umar berkata: Rasulullah ﷺ bersabda: Islam dibangun ... |
| 2 | 0.8225 | Al-Quran | QS. Al-Fajr [89]:7 | إِرَمَ ذَاتِ ٱلۡعِمَادِ | [With] Iram - who had lofty pillars |
| 3 | 0.8202 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4820In-book reference : Book 65, Hadith 342USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 345   (deprecated numbering scheme) | حَدَّثَنَا عَبْدَانُ، عَنْ أَبِي حَمْزَةَ، عَنِ الأَعْمَش... | Dari Abdullah: Lima hal telah berlalu, yaitu asap, kekala... |
| 4 | 0.8187 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4825In-book reference : Book 65, Hadith 347USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 350   (deprecated numbering scheme) | حَدَّثَنَا يَحْيَى، حَدَّثَنَا وَكِيعٌ، عَنِ الأَعْمَشِ، ... | Diriwayatkan dari Abdullah: Lima hal telah berlalu: Al-Li... |
| 5 | 0.8177 | Al-Quran | QS. Ali 'Imran [3]:5 | إِنَّ ٱللَّهَ لَا يَخۡفَىٰ عَلَيۡهِ شَيۡءٞ فِي ٱلۡأَرۡضِ ... | Indeed, from Allah nothing is hidden in the earth nor in ... |
| 6 | 0.8150 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2829In-book reference : Book 56, Hadith 45USC-MSA web (English) reference : Vol. 4, Book 52, Hadith 82   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، أَخْبَرَنَا مَالِ... | Dari Abu Hurairah, Rasulullah ﷺ bersabda: "Para syuhada a... |
| 7 | 0.8149 | Al-Quran | QS. Ibrahim [14]:5 | وَلَقَدۡ أَرۡسَلۡنَا مُوسَىٰ بِـَٔايَٰتِنَآ أَنۡ أَخۡرِج... | And We certainly sent Moses with Our signs, [saying], "Br... |
| 8 | 0.8136 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4778In-book reference : Book 65, Hadith 300USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 301   (deprecated numbering scheme) | حَدَّثَنَا يَحْيَى بْنُ سُلَيْمَانَ، قَالَ حَدَّثَنِي ابْ... | Diriwayatkan Abdullah bin Umar: Nabi ﷺ bersabda, "Kunci-k... |
| 9 | 0.8128 | Al-Quran | QS. Fatir [35]:5 | يَـٰٓأَيُّهَا ٱلنَّاسُ إِنَّ وَعۡدَ ٱللَّهِ حَقّٞۖ فَلَا ... | O mankind, indeed the promise of Allah is truth, so let n... |
| 10 | 0.8126 | Al-Quran | QS. Al-Fatihah [1]:5 | إِيَّاكَ نَعۡبُدُ وَإِيَّاكَ نَسۡتَعِينُ | It is You we worship and You we ask for help |

## Q15 [id] Kapan ibadah haji menjadi wajib bagi seorang muslim?

Expected: quran:3:97

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8385 | Al-Quran | QS. Ali 'Imran [3]:97 | فِيهِ ءَايَٰتُۢ بَيِّنَٰتٞ مَّقَامُ إِبۡرَٰهِيمَۖ وَمَن د... | Di sana terdapat tanda-tanda yang jelas, (di antaranya) m... |
| 2 | 0.8251 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1562In-book reference : Book 25, Hadith 48USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 633   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، أَخْبَرَنَا مَالِ... | Diriwayatkan Aisyah: Kami berangkat bersama Rasulullah ﷺ ... |
| 3 | 0.8243 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4657In-book reference : Book 65, Hadith 179USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 180   (deprecated numbering scheme) | حَدَّثَنَا إِسْحَاقُ، حَدَّثَنَا يَعْقُوبُ بْنُ إِبْرَاهِ... | Diriwayatkan Humaid bin `Abdur-Rahman: Abu Hurairah berka... |
| 4 | 0.8224 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1085In-book reference : Book 18, Hadith 6USC-MSA web (English) reference : Vol. 2, Book 20, Hadith 191   (deprecated numbering scheme) | حَدَّثَنَا مُوسَى بْنُ إِسْمَاعِيلَ، قَالَ حَدَّثَنَا وُه... | Ibn Abbas berkata: "Nabi ﷺ dan para sahabatnya tiba di Me... |
| 5 | 0.8217 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2003In-book reference : Book 30, Hadith 108USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 221   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مَسْلَمَةَ، عَنْ مَالِكٍ، ... | Telah menceritakan kepada kami Abdullah bin Muslimah, dar... |
| 6 | 0.8217 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 8In-book reference : Book 2, Hadith 1USC-MSA web (English) reference : Vol. 1, Book 2, Hadith 8   (deprecated numbering scheme) | حَدَّثَنَا عُبَيْدُ اللَّهِ بْنُ مُوسَى، قَالَ أَخْبَرَنَ... | Ibn 'Umar berkata: Rasulullah ﷺ bersabda: Islam dibangun ... |
| 7 | 0.8214 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1853In-book reference : Book 28, Hadith 33USC-MSA web (English) reference : Vol. 3, Book 29, Hadith 78   (deprecated numbering scheme) | حَدَّثَنَا أَبُو عَاصِمٍ، عَنِ ابْنِ جُرَيْجٍ، عَنِ ابْنِ... | Telah menceritakan kepada kami Abu Asim, dari Ibn Jurayj,... |
| 8 | 0.8209 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1529In-book reference : Book 25, Hadith 17USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 604   (deprecated numbering scheme) | حَدَّثَنَا قُتَيْبَةُ، حَدَّثَنَا حَمَّادٌ، عَنْ عَمْرٍو،... | Diriwayatkan dari Ibn Abbas: Nabi ﷺ menetapkan Dhul-Hulai... |
| 9 | 0.8208 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4363In-book reference : Book 64, Hadith 389USC-MSA web (English) reference : Vol. 5, Book 59, Hadith 649   (deprecated numbering scheme) | حَدَّثَنَا سُلَيْمَانُ بْنُ دَاوُدَ أَبُو الرَّبِيعِ، حَد... | Dari Abu Hurairah: Bahwa pada saat Haji yang di mana Nabi... |
| 10 | 0.8207 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1622In-book reference : Book 25, Hadith 107USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 689   (deprecated numbering scheme) | حَدَّثَنَا يَحْيَى بْنُ بُكَيْرٍ، حَدَّثَنَا اللَّيْثُ، ق... | Abu Huraira menceritakan bahwa pada tahun sebelum Haji te... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8486 | Al-Quran | QS. Ali 'Imran [3]:97 | فِيهِ ءَايَٰتُۢ بَيِّنَٰتٞ مَّقَامُ إِبۡرَٰهِيمَۖ وَمَن د... | Di sana terdapat tanda-tanda yang jelas, (di antaranya) m... |
| 2 | 0.8396 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1562In-book reference : Book 25, Hadith 48USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 633   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، أَخْبَرَنَا مَالِ... | Diriwayatkan Aisyah: Kami berangkat bersama Rasulullah ﷺ ... |
| 3 | 0.8378 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2003In-book reference : Book 30, Hadith 108USC-MSA web (English) reference : Vol. 3, Book 31, Hadith 221   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مَسْلَمَةَ، عَنْ مَالِكٍ، ... | Telah menceritakan kepada kami Abdullah bin Muslimah, dar... |
| 4 | 0.8373 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 8In-book reference : Book 2, Hadith 1USC-MSA web (English) reference : Vol. 1, Book 2, Hadith 8   (deprecated numbering scheme) | حَدَّثَنَا عُبَيْدُ اللَّهِ بْنُ مُوسَى، قَالَ أَخْبَرَنَ... | Ibn 'Umar berkata: Rasulullah ﷺ bersabda: Islam dibangun ... |
| 5 | 0.8372 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1853In-book reference : Book 28, Hadith 33USC-MSA web (English) reference : Vol. 3, Book 29, Hadith 78   (deprecated numbering scheme) | حَدَّثَنَا أَبُو عَاصِمٍ، عَنِ ابْنِ جُرَيْجٍ، عَنِ ابْنِ... | Telah menceritakan kepada kami Abu Asim, dari Ibn Jurayj,... |
| 6 | 0.8368 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4657In-book reference : Book 65, Hadith 179USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 180   (deprecated numbering scheme) | حَدَّثَنَا إِسْحَاقُ، حَدَّثَنَا يَعْقُوبُ بْنُ إِبْرَاهِ... | Diriwayatkan Humaid bin `Abdur-Rahman: Abu Hurairah berka... |
| 7 | 0.8362 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4860In-book reference : Book 65, Hadith 381USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 383   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مُحَمَّدٍ، أَخْبَرَنَا هِش... | Diriwayatkan dari Abu Huraira: Rasulullah ﷺ bersabda, "Ba... |
| 8 | 0.8362 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1810In-book reference : Book 27, Hadith 5USC-MSA web (English) reference : Vol. 3, Book 28, Hadith 37   (deprecated numbering scheme) | حَدَّثَنَا أَحْمَدُ بْنُ مُحَمَّدٍ، أَخْبَرَنَا عَبْدُ ال... | Dari Salim, (Abdullah) bin `Umar biasa berkata: "Bukankah... |
| 9 | 0.8360 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1085In-book reference : Book 18, Hadith 6USC-MSA web (English) reference : Vol. 2, Book 20, Hadith 191   (deprecated numbering scheme) | حَدَّثَنَا مُوسَى بْنُ إِسْمَاعِيلَ، قَالَ حَدَّثَنَا وُه... | Ibn Abbas berkata: "Nabi ﷺ dan para sahabatnya tiba di Me... |
| 10 | 0.8349 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4363In-book reference : Book 64, Hadith 389USC-MSA web (English) reference : Vol. 5, Book 59, Hadith 649   (deprecated numbering scheme) | حَدَّثَنَا سُلَيْمَانُ بْنُ دَاوُدَ أَبُو الرَّبِيعِ، حَد... | Dari Abu Hurairah: Bahwa pada saat Haji yang di mana Nabi... |

## Q16 [id] Apa saja rukun-rukun haji?

Expected: bukhari:book-25:row-109

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8330 | Al-Quran | QS. Ali 'Imran [3]:97 | فِيهِ ءَايَٰتُۢ بَيِّنَٰتٞ مَّقَامُ إِبۡرَٰهِيمَۖ وَمَن د... | Di sana terdapat tanda-tanda yang jelas, (di antaranya) m... |
| 2 | 0.8322 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1562In-book reference : Book 25, Hadith 48USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 633   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، أَخْبَرَنَا مَالِ... | Diriwayatkan Aisyah: Kami berangkat bersama Rasulullah ﷺ ... |
| 3 | 0.8321 | Al-Quran | QS. Al-Hajj [22]:27 | وَأَذِّن فِي ٱلنَّاسِ بِٱلۡحَجِّ يَأۡتُوكَ رِجَالٗا وَعَل... | Dan serulah manusia untuk mengerjakan haji, niscaya merek... |
| 4 | 0.8303 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1810In-book reference : Book 27, Hadith 5USC-MSA web (English) reference : Vol. 3, Book 28, Hadith 37   (deprecated numbering scheme) | حَدَّثَنَا أَحْمَدُ بْنُ مُحَمَّدٍ، أَخْبَرَنَا عَبْدُ ال... | Dari Salim, (Abdullah) bin `Umar biasa berkata: "Bukankah... |
| 5 | 0.8286 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 8In-book reference : Book 2, Hadith 1USC-MSA web (English) reference : Vol. 1, Book 2, Hadith 8   (deprecated numbering scheme) | حَدَّثَنَا عُبَيْدُ اللَّهِ بْنُ مُوسَى، قَالَ أَخْبَرَنَ... | Ibn 'Umar berkata: Rasulullah ﷺ bersabda: Islam dibangun ... |
| 6 | 0.8268 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4657In-book reference : Book 65, Hadith 179USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 180   (deprecated numbering scheme) | حَدَّثَنَا إِسْحَاقُ، حَدَّثَنَا يَعْقُوبُ بْنُ إِبْرَاهِ... | Diriwayatkan Humaid bin `Abdur-Rahman: Abu Hurairah berka... |
| 7 | 0.8245 | Al-Quran | QS. Al-Baqarah [2]:197 | ٱلۡحَجُّ أَشۡهُرٞ مَّعۡلُومَٰتٞۚ فَمَن فَرَضَ فِيهِنَّ ٱل... | (Musim) haji itu (pada) bulan-bulan yang telah dimaklumi.... |
| 8 | 0.8242 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1860In-book reference : Book 28, Hadith 40USC-MSA web (English) reference : Vol. 3, Book 29, Hadith 84   (deprecated numbering scheme) | وَقَالَ لِي أَحْمَدُ بْنُ مُحَمَّدٍ حَدَّثَنَا إِبْرَاهِي... | Diriwayatkan dari kakek Ibrahim bahwa 'Umar (ra) dalam ha... |
| 9 | 0.8241 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1721In-book reference : Book 25, Hadith 199USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 779   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ عَبْدِ اللَّهِ بْنِ حَوْشَبٍ، ح... | Dari Ibn 'Abbas: Nabi ﷺ ditanya tentang seseorang yang me... |
| 10 | 0.8239 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1516In-book reference : Book 25, Hadith 4USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 591   (deprecated numbering scheme) | وَقَالَ أَبَانُ حَدَّثَنَا مَالِكُ بْنُ دِينَارٍ، عَنِ ال... | Diriwayatkan dari Aisyah: Nabi ﷺ mengirimkan saudaraku, '... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8330 | Al-Quran | QS. Ali 'Imran [3]:97 | فِيهِ ءَايَٰتُۢ بَيِّنَٰتٞ مَّقَامُ إِبۡرَٰهِيمَۖ وَمَن د... | Di sana terdapat tanda-tanda yang jelas, (di antaranya) m... |
| 2 | 0.8322 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1562In-book reference : Book 25, Hadith 48USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 633   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ يُوسُفَ، أَخْبَرَنَا مَالِ... | Diriwayatkan Aisyah: Kami berangkat bersama Rasulullah ﷺ ... |
| 3 | 0.8321 | Al-Quran | QS. Al-Hajj [22]:27 | وَأَذِّن فِي ٱلنَّاسِ بِٱلۡحَجِّ يَأۡتُوكَ رِجَالٗا وَعَل... | Dan serulah manusia untuk mengerjakan haji, niscaya merek... |
| 4 | 0.8303 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1810In-book reference : Book 27, Hadith 5USC-MSA web (English) reference : Vol. 3, Book 28, Hadith 37   (deprecated numbering scheme) | حَدَّثَنَا أَحْمَدُ بْنُ مُحَمَّدٍ، أَخْبَرَنَا عَبْدُ ال... | Dari Salim, (Abdullah) bin `Umar biasa berkata: "Bukankah... |
| 5 | 0.8286 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 8In-book reference : Book 2, Hadith 1USC-MSA web (English) reference : Vol. 1, Book 2, Hadith 8   (deprecated numbering scheme) | حَدَّثَنَا عُبَيْدُ اللَّهِ بْنُ مُوسَى، قَالَ أَخْبَرَنَ... | Ibn 'Umar berkata: Rasulullah ﷺ bersabda: Islam dibangun ... |
| 6 | 0.8268 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4657In-book reference : Book 65, Hadith 179USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 180   (deprecated numbering scheme) | حَدَّثَنَا إِسْحَاقُ، حَدَّثَنَا يَعْقُوبُ بْنُ إِبْرَاهِ... | Diriwayatkan Humaid bin `Abdur-Rahman: Abu Hurairah berka... |
| 7 | 0.8245 | Al-Quran | QS. Al-Baqarah [2]:197 | ٱلۡحَجُّ أَشۡهُرٞ مَّعۡلُومَٰتٞۚ فَمَن فَرَضَ فِيهِنَّ ٱل... | (Musim) haji itu (pada) bulan-bulan yang telah dimaklumi.... |
| 8 | 0.8242 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1860In-book reference : Book 28, Hadith 40USC-MSA web (English) reference : Vol. 3, Book 29, Hadith 84   (deprecated numbering scheme) | وَقَالَ لِي أَحْمَدُ بْنُ مُحَمَّدٍ حَدَّثَنَا إِبْرَاهِي... | Diriwayatkan dari kakek Ibrahim bahwa 'Umar (ra) dalam ha... |
| 9 | 0.8241 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1721In-book reference : Book 25, Hadith 199USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 779   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ عَبْدِ اللَّهِ بْنِ حَوْشَبٍ، ح... | Dari Ibn 'Abbas: Nabi ﷺ ditanya tentang seseorang yang me... |
| 10 | 0.8239 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1516In-book reference : Book 25, Hadith 4USC-MSA web (English) reference : Vol. 2, Book 26, Hadith 591   (deprecated numbering scheme) | وَقَالَ أَبَانُ حَدَّثَنَا مَالِكُ بْنُ دِينَارٍ، عَنِ ال... | Diriwayatkan dari Aisyah: Nabi ﷺ mengirimkan saudaraku, '... |

## Q17 [ar] ما هي أركان الإسلام؟

Expected: bukhari:book-2:row-1

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.7991 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4777In-book reference : Book 65, Hadith 299USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 300   (deprecated numbering scheme) | حَدَّثَنِي إِسْحَاقُ، عَنْ جَرِيرٍ، عَنْ أَبِي حَيَّانَ، ... | Diriwayatkan dari Abu Hurairah: Suatu hari ketika Rasulul... |
| 2 | 0.7989 | Al-Quran | QS. Ar-Rahman [55]:54 | مُتَّكِـِٔينَ عَلَىٰ فُرُشِۭ بَطَآئِنُهَا مِنۡ إِسۡتَبۡر... | [They are] reclining on beds whose linings are of silk br... |
| 3 | 0.7936 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3092, 3093In-book reference : Book 57, Hadith 2USC-MSA web (English) reference : Vol. 4, Book 53, Hadith 325   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ الْعَزِيزِ بْنُ عَبْدِ اللَّهِ، حَدَّثَ... | Dari Aisyah (ibu para mukmin) setelah wafatnya Rasulullah... |
| 4 | 0.7934 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3378In-book reference : Book 60, Hadith 52USC-MSA web (English) reference : Vol. 4, Book 55, Hadith 561   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ مِسْكِينٍ أَبُو الْحَسَنِ، حَدَ... | Dari Ibn Umar: Ketika Rasulullah ﷺ mendarat di Al-Hijr pa... |
| 5 | 0.7932 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4585In-book reference : Book 65, Hadith 107USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 109   (deprecated numbering scheme) | حَدَّثَنَا عَلِيُّ بْنُ عَبْدِ اللَّهِ، حَدَّثَنَا مُحَمّ... | Diriwayatkan dari Urwah: Az-Zubair berselisih dengan seor... |
| 6 | 0.7931 | Al-Quran | QS. Ar-Ra'd [13]:2 | ٱللَّهُ ٱلَّذِي رَفَعَ ٱلسَّمَٰوَٰتِ بِغَيۡرِ عَمَدٖ تَرَ... | It is Allah who erected the heavens without pillars that ... |
| 7 | 0.7929 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1058In-book reference : Book 16, Hadith 17USC-MSA web (English) reference : Vol. 2, Book 18, Hadith 166   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مُحَمَّدٍ، قَالَ حَدَّثَنَ... | Aisyah رضي الله عنها berkata: "Pada masa Rasulullah ﷺ, ma... |
| 8 | 0.7928 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1484In-book reference : Book 24, Hadith 84USC-MSA web (English) reference : Vol. 2, Book 24, Hadith 561   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا يَحْيَى، حَدَّثَنَا مَال... | Telah menceritakan kepada kami Musaddad, telah menceritak... |
| 9 | 0.7923 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3439, 3440In-book reference : Book 60, Hadith 110USC-MSA web (English) reference : Vol. 4, Book 55, Hadith 649   (deprecated numbering scheme) | حَدَّثَنَا إِبْرَاهِيمُ بْنُ الْمُنْذِرِ، حَدَّثَنَا أَبُ... | Telah menceritakan kepada kami Ibrahim bin Al-Mundzir, te... |
| 10 | 0.7923 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 835In-book reference : Book 10, Hadith 228USC-MSA web (English) reference : Vol. 1, Book 12, Hadith 797   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا يَحْيَى، عَنِ الأَ... | Dari Abdullah: Ketika kami shalat bersama Nabi ﷺ, kami bi... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.7991 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4777In-book reference : Book 65, Hadith 299USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 300   (deprecated numbering scheme) | حَدَّثَنِي إِسْحَاقُ، عَنْ جَرِيرٍ، عَنْ أَبِي حَيَّانَ، ... | Diriwayatkan dari Abu Hurairah: Suatu hari ketika Rasulul... |
| 2 | 0.7989 | Al-Quran | QS. Ar-Rahman [55]:54 | مُتَّكِـِٔينَ عَلَىٰ فُرُشِۭ بَطَآئِنُهَا مِنۡ إِسۡتَبۡر... | [They are] reclining on beds whose linings are of silk br... |
| 3 | 0.7936 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3092, 3093In-book reference : Book 57, Hadith 2USC-MSA web (English) reference : Vol. 4, Book 53, Hadith 325   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ الْعَزِيزِ بْنُ عَبْدِ اللَّهِ، حَدَّثَ... | Dari Aisyah (ibu para mukmin) setelah wafatnya Rasulullah... |
| 4 | 0.7934 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3378In-book reference : Book 60, Hadith 52USC-MSA web (English) reference : Vol. 4, Book 55, Hadith 561   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ مِسْكِينٍ أَبُو الْحَسَنِ، حَدَ... | Dari Ibn Umar: Ketika Rasulullah ﷺ mendarat di Al-Hijr pa... |
| 5 | 0.7932 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4585In-book reference : Book 65, Hadith 107USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 109   (deprecated numbering scheme) | حَدَّثَنَا عَلِيُّ بْنُ عَبْدِ اللَّهِ، حَدَّثَنَا مُحَمّ... | Diriwayatkan dari Urwah: Az-Zubair berselisih dengan seor... |
| 6 | 0.7931 | Al-Quran | QS. Ar-Ra'd [13]:2 | ٱللَّهُ ٱلَّذِي رَفَعَ ٱلسَّمَٰوَٰتِ بِغَيۡرِ عَمَدٖ تَرَ... | It is Allah who erected the heavens without pillars that ... |
| 7 | 0.7929 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1058In-book reference : Book 16, Hadith 17USC-MSA web (English) reference : Vol. 2, Book 18, Hadith 166   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مُحَمَّدٍ، قَالَ حَدَّثَنَ... | Aisyah رضي الله عنها berkata: "Pada masa Rasulullah ﷺ, ma... |
| 8 | 0.7928 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1484In-book reference : Book 24, Hadith 84USC-MSA web (English) reference : Vol. 2, Book 24, Hadith 561   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا يَحْيَى، حَدَّثَنَا مَال... | Telah menceritakan kepada kami Musaddad, telah menceritak... |
| 9 | 0.7923 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 3439, 3440In-book reference : Book 60, Hadith 110USC-MSA web (English) reference : Vol. 4, Book 55, Hadith 649   (deprecated numbering scheme) | حَدَّثَنَا إِبْرَاهِيمُ بْنُ الْمُنْذِرِ، حَدَّثَنَا أَبُ... | Telah menceritakan kepada kami Ibrahim bin Al-Mundzir, te... |
| 10 | 0.7923 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 835In-book reference : Book 10, Hadith 228USC-MSA web (English) reference : Vol. 1, Book 12, Hadith 797   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا يَحْيَى، عَنِ الأَ... | Dari Abdullah: Ketika kami shalat bersama Nabi ﷺ, kami bi... |

## Q18 [id] Bagaimana peran niat dalam sebuah amal ibadah?

Expected: bukhari:book-1:row-1

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8162 | Al-Quran | QS. Al-Hajj [22]:41 | ٱلَّذِينَ إِن مَّكَّنَّـٰهُمۡ فِي ٱلۡأَرۡضِ أَقَامُواْ ٱل... | (Yaitu) orang-orang yang jika Kami berikan kedudukan di b... |
| 2 | 0.8118 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6499In-book reference : Book 81, Hadith 88USC-MSA web (English) reference : Vol. 8, Book 76, Hadith 506   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا يَحْيَى، عَنْ سُفْيَانَ،... | Nabi ﷺ bersabda, "Barangsiapa yang memperdengarkan amal b... |
| 3 | 0.8117 | Al-Quran | QS. Ar-Ra'd [13]:22 | وَٱلَّذِينَ صَبَرُواْ ٱبۡتِغَآءَ وَجۡهِ رَبِّهِمۡ وَأَقَ... | Dan orang yang sabar karena mengharap keridaan Tuhannya, ... |
| 4 | 0.8104 | Al-Quran | QS. Al-Bayyinah [98]:5 | وَمَآ أُمِرُوٓاْ إِلَّا لِيَعۡبُدُواْ ٱللَّهَ مُخۡلِصِين... | Padahal mereka hanya diperintah menyembah Allah dengan ik... |
| 5 | 0.8103 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 55In-book reference : Book 2, Hadith 48USC-MSA web (English) reference : Vol. 1, Book 2, Hadith 53   (deprecated numbering scheme) | حَدَّثَنَا حَجَّاجُ بْنُ مِنْهَالٍ، قَالَ حَدَّثَنَا شُعْ... | Dari Abu Mas'ud, Nabi ﷺ bersabda: "Jika seorang lelaki me... |
| 6 | 0.8091 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 5294In-book reference : Book 68, Hadith 43USC-MSA web (English) reference : Vol. 7, Book 63, Hadith 216   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا بِشْرُ بْنُ الْمُفَضَّلِ... | Diriwayatkan dari Abu Hurairah: Abul Qasim (Nabi ﷺ) bersa... |
| 7 | 0.8088 | Al-Quran | QS. Al-'Ankabut [29]:45 | ٱتۡلُ مَآ أُوحِيَ إِلَيۡكَ مِنَ ٱلۡكِتَٰبِ وَأَقِمِ ٱلصّ... | Bacalah Kitab (Alquran) yang telah diwahyukan kepadamu (M... |
| 8 | 0.8081 | Al-Quran | QS. An-Naml [27]:3 | ٱلَّذِينَ يُقِيمُونَ ٱلصَّلَوٰةَ وَيُؤۡتُونَ ٱلزَّكَوٰةَ ... | (yaitu) orang-orang yang melaksanakan salat dan menunaika... |
| 9 | 0.8077 | Al-Quran | QS. An-Nisa [4]:114 | ۞لَّا خَيۡرَ فِي كَثِيرٖ مِّن نَّجۡوَىٰهُمۡ إِلَّا مَنۡ أ... | Tidak ada kebaikan dari banyak pembicaraan rahasia mereka... |
| 10 | 0.8076 | Al-Quran | QS. Al-Kahf [18]:46 | ٱلۡمَالُ وَٱلۡبَنُونَ زِينَةُ ٱلۡحَيَوٰةِ ٱلدُّنۡيَاۖ وَٱ... | Harta dan anak-anak adalah perhiasan kehidupan dunia teta... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8162 | Al-Quran | QS. Al-Hajj [22]:41 | ٱلَّذِينَ إِن مَّكَّنَّـٰهُمۡ فِي ٱلۡأَرۡضِ أَقَامُواْ ٱل... | (Yaitu) orang-orang yang jika Kami berikan kedudukan di b... |
| 2 | 0.8118 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6499In-book reference : Book 81, Hadith 88USC-MSA web (English) reference : Vol. 8, Book 76, Hadith 506   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا يَحْيَى، عَنْ سُفْيَانَ،... | Nabi ﷺ bersabda, "Barangsiapa yang memperdengarkan amal b... |
| 3 | 0.8117 | Al-Quran | QS. Ar-Ra'd [13]:22 | وَٱلَّذِينَ صَبَرُواْ ٱبۡتِغَآءَ وَجۡهِ رَبِّهِمۡ وَأَقَ... | Dan orang yang sabar karena mengharap keridaan Tuhannya, ... |
| 4 | 0.8104 | Al-Quran | QS. Al-Bayyinah [98]:5 | وَمَآ أُمِرُوٓاْ إِلَّا لِيَعۡبُدُواْ ٱللَّهَ مُخۡلِصِين... | Padahal mereka hanya diperintah menyembah Allah dengan ik... |
| 5 | 0.8103 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 55In-book reference : Book 2, Hadith 48USC-MSA web (English) reference : Vol. 1, Book 2, Hadith 53   (deprecated numbering scheme) | حَدَّثَنَا حَجَّاجُ بْنُ مِنْهَالٍ، قَالَ حَدَّثَنَا شُعْ... | Dari Abu Mas'ud, Nabi ﷺ bersabda: "Jika seorang lelaki me... |
| 6 | 0.8091 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 5294In-book reference : Book 68, Hadith 43USC-MSA web (English) reference : Vol. 7, Book 63, Hadith 216   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، حَدَّثَنَا بِشْرُ بْنُ الْمُفَضَّلِ... | Diriwayatkan dari Abu Hurairah: Abul Qasim (Nabi ﷺ) bersa... |
| 7 | 0.8088 | Al-Quran | QS. Al-'Ankabut [29]:45 | ٱتۡلُ مَآ أُوحِيَ إِلَيۡكَ مِنَ ٱلۡكِتَٰبِ وَأَقِمِ ٱلصّ... | Bacalah Kitab (Alquran) yang telah diwahyukan kepadamu (M... |
| 8 | 0.8081 | Al-Quran | QS. An-Naml [27]:3 | ٱلَّذِينَ يُقِيمُونَ ٱلصَّلَوٰةَ وَيُؤۡتُونَ ٱلزَّكَوٰةَ ... | (yaitu) orang-orang yang melaksanakan salat dan menunaika... |
| 9 | 0.8077 | Al-Quran | QS. An-Nisa [4]:114 | ۞لَّا خَيۡرَ فِي كَثِيرٖ مِّن نَّجۡوَىٰهُمۡ إِلَّا مَنۡ أ... | Tidak ada kebaikan dari banyak pembicaraan rahasia mereka... |
| 10 | 0.8076 | Al-Quran | QS. Al-Kahf [18]:46 | ٱلۡمَالُ وَٱلۡبَنُونَ زِينَةُ ٱلۡحَيَوٰةِ ٱلدُّنۡيَاۖ وَٱ... | Harta dan anak-anak adalah perhiasan kehidupan dunia teta... |

## Q19 [id] Apa itu tauhid dan apa dalilnya?

Expected: quran:112:1, quran:112:2, quran:112:3, quran:112:4, quran:47:19

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8304 | Al-Quran | QS. Az-Zukhruf [43]:28 | وَجَعَلَهَا كَلِمَةَۢ بَاقِيَةٗ فِي عَقِبِهِۦ لَعَلَّهُمۡ... | Dan (Ibrahim) menjadikan (kalimat tauhid) itu kalimat yan... |
| 2 | 0.8299 | Al-Quran | QS. Al-Mu'minun [23]:52 | وَإِنَّ هَٰذِهِۦٓ أُمَّتُكُمۡ أُمَّةٗ وَٰحِدَةٗ وَأَنَا۠ ... | Dan sungguh, (agama tauhid) inilah agama kamu, agama yang... |
| 3 | 0.8274 | Al-Quran | QS. Al-Ma'idah [5]:71 | وَحَسِبُوٓاْ أَلَّا تَكُونَ فِتۡنَةٞ فَعَمُواْ وَصَمُّواْ... | Dan mereka mengira bahwa tidak akan terjadi bencana apa p... |
| 4 | 0.8253 | Al-Quran | QS. At-Tawbah [9]:31 | ٱتَّخَذُوٓاْ أَحۡبَارَهُمۡ وَرُهۡبَٰنَهُمۡ أَرۡبَابٗا مِّ... | Mereka menjadikan orang-orang alim (Yahudi) dan rahib-rah... |
| 5 | 0.8235 | Al-Quran | QS. Al-Hadid [57]:24 | ٱلَّذِينَ يَبۡخَلُونَ وَيَأۡمُرُونَ ٱلنَّاسَ بِٱلۡبُخۡلِۗ... | yaitu orang-orang yang kikir dan menyuruh orang lain berb... |
| 6 | 0.8209 | Al-Quran | QS. Al-Ma'idah [5]:60 | قُلۡ هَلۡ أُنَبِّئُكُم بِشَرّٖ مِّن ذَٰلِكَ مَثُوبَةً عِن... | Katakanlah (Muhammad), "Apakah akan aku beritakan kepadam... |
| 7 | 0.8208 | Al-Quran | QS. Al-Anbya [21]:92 | إِنَّ هَٰذِهِۦٓ أُمَّتُكُمۡ أُمَّةٗ وَٰحِدَةٗ وَأَنَا۠ رَ... | Sungguh, (agama tauhid) inilah agama kamu, agama yang sat... |
| 8 | 0.8196 | Al-Quran | QS. Al-Ma'idah [5]:46 | وَقَفَّيۡنَا عَلَىٰٓ ءَاثَٰرِهِم بِعِيسَى ٱبۡنِ مَرۡيَمَ ... | Dan Kami teruskan jejak mereka dengan mengutus Isa putra ... |
| 9 | 0.8192 | Al-Quran | QS. Al-Ma'idah [5]:16 | يَهۡدِي بِهِ ٱللَّهُ مَنِ ٱتَّبَعَ رِضۡوَٰنَهُۥ سُبُلَ ٱل... | Dengan Kitab itulah Allah memberi petunjuk kepada orang y... |
| 10 | 0.8190 | Al-Quran | QS. Al-Baqarah [2]:247 | وَقَالَ لَهُمۡ نَبِيُّهُمۡ إِنَّ ٱللَّهَ قَدۡ بَعَثَ لَكُ... | Dan nabi mereka berkata kepada mereka, "Sesungguhnya Alla... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8304 | Al-Quran | QS. Az-Zukhruf [43]:28 | وَجَعَلَهَا كَلِمَةَۢ بَاقِيَةٗ فِي عَقِبِهِۦ لَعَلَّهُمۡ... | Dan (Ibrahim) menjadikan (kalimat tauhid) itu kalimat yan... |
| 2 | 0.8299 | Al-Quran | QS. Al-Mu'minun [23]:52 | وَإِنَّ هَٰذِهِۦٓ أُمَّتُكُمۡ أُمَّةٗ وَٰحِدَةٗ وَأَنَا۠ ... | Dan sungguh, (agama tauhid) inilah agama kamu, agama yang... |
| 3 | 0.8274 | Al-Quran | QS. Al-Ma'idah [5]:71 | وَحَسِبُوٓاْ أَلَّا تَكُونَ فِتۡنَةٞ فَعَمُواْ وَصَمُّواْ... | Dan mereka mengira bahwa tidak akan terjadi bencana apa p... |
| 4 | 0.8253 | Al-Quran | QS. At-Tawbah [9]:31 | ٱتَّخَذُوٓاْ أَحۡبَارَهُمۡ وَرُهۡبَٰنَهُمۡ أَرۡبَابٗا مِّ... | Mereka menjadikan orang-orang alim (Yahudi) dan rahib-rah... |
| 5 | 0.8235 | Al-Quran | QS. Al-Hadid [57]:24 | ٱلَّذِينَ يَبۡخَلُونَ وَيَأۡمُرُونَ ٱلنَّاسَ بِٱلۡبُخۡلِۗ... | yaitu orang-orang yang kikir dan menyuruh orang lain berb... |
| 6 | 0.8209 | Al-Quran | QS. Al-Ma'idah [5]:60 | قُلۡ هَلۡ أُنَبِّئُكُم بِشَرّٖ مِّن ذَٰلِكَ مَثُوبَةً عِن... | Katakanlah (Muhammad), "Apakah akan aku beritakan kepadam... |
| 7 | 0.8208 | Al-Quran | QS. Al-Anbya [21]:92 | إِنَّ هَٰذِهِۦٓ أُمَّتُكُمۡ أُمَّةٗ وَٰحِدَةٗ وَأَنَا۠ رَ... | Sungguh, (agama tauhid) inilah agama kamu, agama yang sat... |
| 8 | 0.8196 | Al-Quran | QS. Al-Ma'idah [5]:46 | وَقَفَّيۡنَا عَلَىٰٓ ءَاثَٰرِهِم بِعِيسَى ٱبۡنِ مَرۡيَمَ ... | Dan Kami teruskan jejak mereka dengan mengutus Isa putra ... |
| 9 | 0.8192 | Al-Quran | QS. Al-Ma'idah [5]:16 | يَهۡدِي بِهِ ٱللَّهُ مَنِ ٱتَّبَعَ رِضۡوَٰنَهُۥ سُبُلَ ٱل... | Dengan Kitab itulah Allah memberi petunjuk kepada orang y... |
| 10 | 0.8190 | Al-Quran | QS. Al-Baqarah [2]:247 | وَقَالَ لَهُمۡ نَبِيُّهُمۡ إِنَّ ٱللَّهَ قَدۡ بَعَثَ لَكُ... | Dan nabi mereka berkata kepada mereka, "Sesungguhnya Alla... |

## Q20 [en] How should a Muslim make dua (supplication) to Allah?

Expected: bukhari:book-80:row-23

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8630 | Al-Quran | QS. Al-Isra [17]:110 | قُلِ ٱدۡعُواْ ٱللَّهَ أَوِ ٱدۡعُواْ ٱلرَّحۡمَٰنَۖ أَيّٗا ... | Say, "Call upon Allah or call upon the Most Merciful. Whi... |
| 2 | 0.8580 | Al-Quran | QS. Ar-Ra'd [13]:14 | لَهُۥ دَعۡوَةُ ٱلۡحَقِّۚ وَٱلَّذِينَ يَدۡعُونَ مِن دُونِه... | To Him [alone] is the supplication of truth. And those th... |
| 3 | 0.8576 | Al-Quran | QS. At-Tawbah [9]:105 | وَقُلِ ٱعۡمَلُواْ فَسَيَرَى ٱللَّهُ عَمَلَكُمۡ وَرَسُولُه... | And say, "Do [as you will], for Allah will see your deeds... |
| 4 | 0.8575 | Al-Quran | QS. An-Nisa [4]:103 | فَإِذَا قَضَيۡتُمُ ٱلصَّلَوٰةَ فَٱذۡكُرُواْ ٱللَّهَ قِيَٰ... | And when you have completed the prayer, remember Allah st... |
| 5 | 0.8570 | Al-Quran | QS. Al-'Ankabut [29]:45 | ٱتۡلُ مَآ أُوحِيَ إِلَيۡكَ مِنَ ٱلۡكِتَٰبِ وَأَقِمِ ٱلصّ... | Recite, [O Muhammad], what has been revealed to you of th... |
| 6 | 0.8555 | Al-Quran | QS. At-Talaq [65]:2 | فَإِذَا بَلَغۡنَ أَجَلَهُنَّ فَأَمۡسِكُوهُنَّ بِمَعۡرُوفٍ... | And when they have [nearly] fulfilled their term, either ... |
| 7 | 0.8553 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 619In-book reference : Book 10, Hadith 17USC-MSA web (English) reference : Vol. 1, Book 11, Hadith 593   (deprecated numbering scheme) | حَدَّثَنَا أَبُو نُعَيْمٍ، قَالَ حَدَّثَنَا شَيْبَانُ، عَ... | Aisyah berkata: "Rasulullah ﷺ biasa mengerjakan dua rakaa... |
| 8 | 0.8553 | Al-Quran | QS. Al-Ma'idah [5]:112 | إِذۡ قَالَ ٱلۡحَوَارِيُّونَ يَٰعِيسَى ٱبۡنَ مَرۡيَمَ هَلۡ... | [And remember] when the disciples said, "O Jesus, Son of ... |
| 9 | 0.8551 | Al-Quran | QS. Al-Baqarah [2]:265 | وَمَثَلُ ٱلَّذِينَ يُنفِقُونَ أَمۡوَٰلَهُمُ ٱبۡتِغَآءَ م... | And the example of those who spend their wealth seeking m... |
| 10 | 0.8550 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 963In-book reference : Book 13, Hadith 12USC-MSA web (English) reference : Vol. 2, Book 15, Hadith 80   (deprecated numbering scheme) | حَدَّثَنَا يَعْقُوبُ بْنُ إِبْرَاهِيمَ، قَالَ حَدَّثَنَا ... | Ibnu Umar berkata: Rasulullah, Abu Bakr, dan Umar biasa m... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8688 | Al-Quran | QS. Al-Isra [17]:110 | قُلِ ٱدۡعُواْ ٱللَّهَ أَوِ ٱدۡعُواْ ٱلرَّحۡمَٰنَۖ أَيّٗا ... | Say, "Call upon Allah or call upon the Most Merciful. Whi... |
| 2 | 0.8664 | Al-Quran | QS. At-Tawbah [9]:105 | وَقُلِ ٱعۡمَلُواْ فَسَيَرَى ٱللَّهُ عَمَلَكُمۡ وَرَسُولُه... | And say, "Do [as you will], for Allah will see your deeds... |
| 3 | 0.8648 | Al-Quran | QS. An-Nisa [4]:103 | فَإِذَا قَضَيۡتُمُ ٱلصَّلَوٰةَ فَٱذۡكُرُواْ ٱللَّهَ قِيَٰ... | And when you have completed the prayer, remember Allah st... |
| 4 | 0.8643 | Al-Quran | QS. Al-'Ankabut [29]:45 | ٱتۡلُ مَآ أُوحِيَ إِلَيۡكَ مِنَ ٱلۡكِتَٰبِ وَأَقِمِ ٱلصّ... | Recite, [O Muhammad], what has been revealed to you of th... |
| 5 | 0.8642 | Al-Quran | QS. Al-Jumu'ah [62]:9 | يَـٰٓأَيُّهَا ٱلَّذِينَ ءَامَنُوٓاْ إِذَا نُودِيَ لِلصَّل... | O you who have believed, when [the adhan] is called for t... |
| 6 | 0.8632 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6460In-book reference : Book 81, Hadith 49USC-MSA web (English) reference : Vol. 8, Book 76, Hadith 467   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ مُحَمَّدٍ، حَدَّثَنَا مُحَ... | Ya Allah! Berikanlah makanan kepada keluarga Muhammad. |
| 7 | 0.8629 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 498In-book reference : Book 8, Hadith 145USC-MSA web (English) reference : Vol. 1, Book 9, Hadith 477   (deprecated numbering scheme) | حَدَّثَنَا مُسَدَّدٌ، قَالَ حَدَّثَنَا يَحْيَى، عَنْ عُبَ... | Diriwayatkan bahwa Abdullah berkata: "Nabi ﷺ biasa menanc... |
| 8 | 0.8614 | Al-Quran | QS. Taha [20]:97 | قَالَ فَٱذۡهَبۡ فَإِنَّ لَكَ فِي ٱلۡحَيَوٰةِ أَن تَقُولَ ... | [Moses] said, "Then go. And indeed, it is [decreed] for y... |
| 9 | 0.8606 | Al-Quran | QS. Al-Ma'idah [5]:112 | إِذۡ قَالَ ٱلۡحَوَارِيُّونَ يَٰعِيسَى ٱبۡنَ مَرۡيَمَ هَلۡ... | [And remember] when the disciples said, "O Jesus, Son of ... |
| 10 | 0.8604 | Al-Quran | QS. Ar-Ra'd [13]:14 | لَهُۥ دَعۡوَةُ ٱلۡحَقِّۚ وَٱلَّذِينَ يَدۡعُونَ مِن دُونِه... | To Him [alone] is the supplication of truth. And those th... |

## Q21 [id] Bagaimana adab berbakti kepada kedua orang tua?

Expected: quran:17:23, bukhari:book-78:row-1

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8400 | Al-Quran | QS. Al-Isra [17]:23 | ۞وَقَضَىٰ رَبُّكَ أَلَّا تَعۡبُدُوٓاْ إِلَّآ إِيَّاهُ وَ... | Dan Tuhanmu telah memerintahkan agar kamu jangan menyemba... |
| 2 | 0.8359 | Al-Quran | QS. Luqman [31]:14 | وَوَصَّيۡنَا ٱلۡإِنسَٰنَ بِوَٰلِدَيۡهِ حَمَلَتۡهُ أُمُّهُ... | Dan Kami perintahkan kepada manusia (agar berbuat baik) k... |
| 3 | 0.8316 | Al-Quran | QS. Al-'Ankabut [29]:8 | وَوَصَّيۡنَا ٱلۡإِنسَٰنَ بِوَٰلِدَيۡهِ حُسۡنٗاۖ وَإِن جَٰ... | Dan Kami wajibkan kepada manusia agar (berbuat) kebaikan ... |
| 4 | 0.8295 | Al-Quran | QS. Al-Ahqaf [46]:15 | وَوَصَّيۡنَا ٱلۡإِنسَٰنَ بِوَٰلِدَيۡهِ إِحۡسَٰنًاۖ حَمَلَ... | Dan Kami perintahkan kepada manusia agar berbuat baik kep... |
| 5 | 0.8265 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 7534In-book reference : Book 97, Hadith 159USC-MSA web (English) reference : Vol. 9, Book 93, Hadith 625   (deprecated numbering scheme) | حَدَّثَنِي سُلَيْمَانُ، حَدَّثَنَا شُعْبَةُ، عَنِ الْوَلِ... | Telah menceritakan kepada kami Sulaiman, telah menceritak... |
| 6 | 0.8265 | Al-Quran | QS. Maryam [19]:14 | وَبَرَّۢا بِوَٰلِدَيۡهِ وَلَمۡ يَكُن جَبَّارًا عَصِيّٗا | dan sangat berbakti kepada kedua orang tuanya, dan dia bu... |
| 7 | 0.8238 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2747In-book reference : Book 55, Hadith 10USC-MSA web (English) reference : Vol. 4, Book 51, Hadith 10   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ يُوسُفَ، عَنْ وَرْقَاءَ، عَنِ ا... | Diriwayatkan Ibn 'Abbas: "Kebiasaan (di zaman dahulu) ada... |
| 8 | 0.8237 | Al-Quran | QS. Al-Isra [17]:24 | وَٱخۡفِضۡ لَهُمَا جَنَاحَ ٱلذُّلِّ مِنَ ٱلرَّحۡمَةِ وَقُل... | Dan rendahkanlah dirimu terhadap keduanya dengan penuh ka... |
| 9 | 0.8219 | Al-Quran | QS. An-Nisa [4]:2 | وَءَاتُواْ ٱلۡيَتَٰمَىٰٓ أَمۡوَٰلَهُمۡۖ وَلَا تَتَبَدَّلُ... | Dan berikanlah kepada anak-anak yatim (yang sudah dewasa)... |
| 10 | 0.8215 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6739In-book reference : Book 85, Hadith 16USC-MSA web (English) reference : Vol. 8, Book 80, Hadith 731   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ يُوسُفَ، عَنْ وَرْقَاءَ، عَنِ ا... | Dari Ibn Abbas: (Pada masa awal Islam), warisan biasanya ... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8400 | Al-Quran | QS. Al-Isra [17]:23 | ۞وَقَضَىٰ رَبُّكَ أَلَّا تَعۡبُدُوٓاْ إِلَّآ إِيَّاهُ وَ... | Dan Tuhanmu telah memerintahkan agar kamu jangan menyemba... |
| 2 | 0.8359 | Al-Quran | QS. Luqman [31]:14 | وَوَصَّيۡنَا ٱلۡإِنسَٰنَ بِوَٰلِدَيۡهِ حَمَلَتۡهُ أُمُّهُ... | Dan Kami perintahkan kepada manusia (agar berbuat baik) k... |
| 3 | 0.8316 | Al-Quran | QS. Al-'Ankabut [29]:8 | وَوَصَّيۡنَا ٱلۡإِنسَٰنَ بِوَٰلِدَيۡهِ حُسۡنٗاۖ وَإِن جَٰ... | Dan Kami wajibkan kepada manusia agar (berbuat) kebaikan ... |
| 4 | 0.8295 | Al-Quran | QS. Al-Ahqaf [46]:15 | وَوَصَّيۡنَا ٱلۡإِنسَٰنَ بِوَٰلِدَيۡهِ إِحۡسَٰنًاۖ حَمَلَ... | Dan Kami perintahkan kepada manusia agar berbuat baik kep... |
| 5 | 0.8265 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 7534In-book reference : Book 97, Hadith 159USC-MSA web (English) reference : Vol. 9, Book 93, Hadith 625   (deprecated numbering scheme) | حَدَّثَنِي سُلَيْمَانُ، حَدَّثَنَا شُعْبَةُ، عَنِ الْوَلِ... | Telah menceritakan kepada kami Sulaiman, telah menceritak... |
| 6 | 0.8265 | Al-Quran | QS. Maryam [19]:14 | وَبَرَّۢا بِوَٰلِدَيۡهِ وَلَمۡ يَكُن جَبَّارًا عَصِيّٗا | dan sangat berbakti kepada kedua orang tuanya, dan dia bu... |
| 7 | 0.8238 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2747In-book reference : Book 55, Hadith 10USC-MSA web (English) reference : Vol. 4, Book 51, Hadith 10   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ يُوسُفَ، عَنْ وَرْقَاءَ، عَنِ ا... | Diriwayatkan Ibn 'Abbas: "Kebiasaan (di zaman dahulu) ada... |
| 8 | 0.8237 | Al-Quran | QS. Al-Isra [17]:24 | وَٱخۡفِضۡ لَهُمَا جَنَاحَ ٱلذُّلِّ مِنَ ٱلرَّحۡمَةِ وَقُل... | Dan rendahkanlah dirimu terhadap keduanya dengan penuh ka... |
| 9 | 0.8219 | Al-Quran | QS. An-Nisa [4]:2 | وَءَاتُواْ ٱلۡيَتَٰمَىٰٓ أَمۡوَٰلَهُمۡۖ وَلَا تَتَبَدَّلُ... | Dan berikanlah kepada anak-anak yatim (yang sudah dewasa)... |
| 10 | 0.8215 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6739In-book reference : Book 85, Hadith 16USC-MSA web (English) reference : Vol. 8, Book 80, Hadith 731   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ يُوسُفَ، عَنْ وَرْقَاءَ، عَنِ ا... | Dari Ibn Abbas: (Pada masa awal Islam), warisan biasanya ... |

## Q22 [id] Apa hukum riba dalam Islam?

Expected: quran:2:275

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8493 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4544In-book reference : Book 65, Hadith 67USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 67   (deprecated numbering scheme) | حَدَّثَنَا قَبِيصَةُ بْنُ عُقْبَةَ، حَدَّثَنَا سُفْيَانُ،... | Ibn Abbas berkata: Ayat terakhir yang diturunkan kepada N... |
| 2 | 0.8485 | Al-Quran | QS. An-Nisa [4]:161 | وَأَخۡذِهِمُ ٱلرِّبَوٰاْ وَقَدۡ نُهُواْ عَنۡهُ وَأَكۡلِهِ... | dan karena mereka menjalankan riba, padahal sungguh merek... |
| 3 | 0.8468 | Al-Quran | QS. Al-Baqarah [2]:275 | ٱلَّذِينَ يَأۡكُلُونَ ٱلرِّبَوٰاْ لَا يَقُومُونَ إِلَّا ك... | (Orang-orang yang memakan riba tidak dapat berdiri melain... |
| 4 | 0.8434 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2170In-book reference : Book 34, Hadith 121USC-MSA web (English) reference : Vol. 3, Book 34, Hadith 379   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْوَلِيدِ، حَدَّثَنَا اللَّيْثُ، عَنِ ا... | Dari Ibn ‘Umar: Nabi ﷺ bersabda, "Jual beli gandum dengan... |
| 5 | 0.8404 | Al-Quran | QS. Ali 'Imran [3]:130 | يَـٰٓأَيُّهَا ٱلَّذِينَ ءَامَنُواْ لَا تَأۡكُلُواْ ٱلرِّب... | (Wahai orang-orang yang beriman! Janganlah kamu memakan r... |
| 6 | 0.8389 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 459In-book reference : Book 8, Hadith 107USC-MSA web (English) reference : Vol. 1, Book 8, Hadith 449   (deprecated numbering scheme) | حَدَّثَنَا عَبْدَانُ، عَنْ أَبِي حَمْزَةَ، عَنِ الأَعْمَش... | Diriwayatkan Aisyah: Ketika ayat-ayat dari Surat Al-Baqar... |
| 7 | 0.8341 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4540In-book reference : Book 65, Hadith 63USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 64   (deprecated numbering scheme) | حَدَّثَنَا عُمَرُ بْنُ حَفْصِ بْنِ غِيَاثٍ، حَدَّثَنَا أَ... | Dari Aisyah: Ketika ayat-ayat dari akhir Surah Al-Baqarah... |
| 8 | 0.8337 | Al-Quran | QS. Ar-Ra'd [13]:41 | أَوَلَمۡ يَرَوۡاْ أَنَّا نَأۡتِي ٱلۡأَرۡضَ نَنقُصُهَا مِن... | Dan apakah mereka tidak melihat bahwa Kami mendatangi dae... |
| 9 | 0.8324 | Al-Quran | QS. Al-Baqarah [2]:276 | يَمۡحَقُ ٱللَّهُ ٱلرِّبَوٰاْ وَيُرۡبِي ٱلصَّدَقَٰتِۗ وَٱل... | (Allah memusnahkan riba dan menyuburkan sedekah.107)Allah... |
| 10 | 0.8323 | Al-Quran | QS. Al-Hashr [59]:7 | مَّآ أَفَآءَ ٱللَّهُ عَلَىٰ رَسُولِهِۦ مِنۡ أَهۡلِ ٱلۡق... | Harta rampasan fai` yang diberikan Allah kepada Rasul-Nya... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8493 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4544In-book reference : Book 65, Hadith 67USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 67   (deprecated numbering scheme) | حَدَّثَنَا قَبِيصَةُ بْنُ عُقْبَةَ، حَدَّثَنَا سُفْيَانُ،... | Ibn Abbas berkata: Ayat terakhir yang diturunkan kepada N... |
| 2 | 0.8485 | Al-Quran | QS. An-Nisa [4]:161 | وَأَخۡذِهِمُ ٱلرِّبَوٰاْ وَقَدۡ نُهُواْ عَنۡهُ وَأَكۡلِهِ... | dan karena mereka menjalankan riba, padahal sungguh merek... |
| 3 | 0.8468 | Al-Quran | QS. Al-Baqarah [2]:275 | ٱلَّذِينَ يَأۡكُلُونَ ٱلرِّبَوٰاْ لَا يَقُومُونَ إِلَّا ك... | (Orang-orang yang memakan riba tidak dapat berdiri melain... |
| 4 | 0.8434 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2170In-book reference : Book 34, Hadith 121USC-MSA web (English) reference : Vol. 3, Book 34, Hadith 379   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْوَلِيدِ، حَدَّثَنَا اللَّيْثُ، عَنِ ا... | Dari Ibn ‘Umar: Nabi ﷺ bersabda, "Jual beli gandum dengan... |
| 5 | 0.8404 | Al-Quran | QS. Ali 'Imran [3]:130 | يَـٰٓأَيُّهَا ٱلَّذِينَ ءَامَنُواْ لَا تَأۡكُلُواْ ٱلرِّب... | (Wahai orang-orang yang beriman! Janganlah kamu memakan r... |
| 6 | 0.8389 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 459In-book reference : Book 8, Hadith 107USC-MSA web (English) reference : Vol. 1, Book 8, Hadith 449   (deprecated numbering scheme) | حَدَّثَنَا عَبْدَانُ، عَنْ أَبِي حَمْزَةَ، عَنِ الأَعْمَش... | Diriwayatkan Aisyah: Ketika ayat-ayat dari Surat Al-Baqar... |
| 7 | 0.8341 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4540In-book reference : Book 65, Hadith 63USC-MSA web (English) reference : Vol. 6, Book 60, Hadith 64   (deprecated numbering scheme) | حَدَّثَنَا عُمَرُ بْنُ حَفْصِ بْنِ غِيَاثٍ، حَدَّثَنَا أَ... | Dari Aisyah: Ketika ayat-ayat dari akhir Surah Al-Baqarah... |
| 8 | 0.8337 | Al-Quran | QS. Ar-Ra'd [13]:41 | أَوَلَمۡ يَرَوۡاْ أَنَّا نَأۡتِي ٱلۡأَرۡضَ نَنقُصُهَا مِن... | Dan apakah mereka tidak melihat bahwa Kami mendatangi dae... |
| 9 | 0.8324 | Al-Quran | QS. Al-Baqarah [2]:276 | يَمۡحَقُ ٱللَّهُ ٱلرِّبَوٰاْ وَيُرۡبِي ٱلصَّدَقَٰتِۗ وَٱل... | (Allah memusnahkan riba dan menyuburkan sedekah.107)Allah... |
| 10 | 0.8323 | Al-Quran | QS. Al-Hashr [59]:7 | مَّآ أَفَآءَ ٱللَّهُ عَلَىٰ رَسُولِهِۦ مِنۡ أَهۡلِ ٱلۡق... | Harta rampasan fai` yang diberikan Allah kepada Rasul-Nya... |

## Q23 [en] What does Islam teach about honesty and truthfulness?

Expected: quran:9:119, quran:33:70

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8273 | Al-Quran | QS. Al-Ma'idah [5]:119 | قَالَ ٱللَّهُ هَٰذَا يَوۡمُ يَنفَعُ ٱلصَّـٰدِقِينَ صِدۡقُ... | Allah will say, "This is the Day when the truthful will b... |
| 2 | 0.8265 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6094In-book reference : Book 78, Hadith 121USC-MSA web (English) reference : Vol. 8, Book 73, Hadith 116   (deprecated numbering scheme) | حَدَّثَنَا عُثْمَانُ بْنُ أَبِي شَيْبَةَ، حَدَّثَنَا جَرِ... | Dari Abdullah: Nabi ﷺ bersabda, "Kebenaran membawa kepada... |
| 3 | 0.8244 | Al-Quran | QS. An-Nisa [4]:122 | وَٱلَّذِينَ ءَامَنُواْ وَعَمِلُواْ ٱلصَّـٰلِحَٰتِ سَنُدۡخ... | But the ones who believe and do righteous deeds - We will... |
| 4 | 0.8196 | Al-Quran | QS. Al-Hajj [22]:54 | وَلِيَعۡلَمَ ٱلَّذِينَ أُوتُواْ ٱلۡعِلۡمَ أَنَّهُ ٱلۡحَقّ... | And so those who were given knowledge may know that it is... |
| 5 | 0.8193 | Al-Quran | QS. An-Nisa [4]:58 | ۞إِنَّ ٱللَّهَ يَأۡمُرُكُمۡ أَن تُؤَدُّواْ ٱلۡأَمَٰنَٰتِ ... | Indeed, Allah commands you to render trusts to whom they ... |
| 6 | 0.8183 | Al-Quran | QS. Yunus [10]:35 | قُلۡ هَلۡ مِن شُرَكَآئِكُم مَّن يَهۡدِيٓ إِلَى ٱلۡحَقِّۚ... | Say, "Are there of your 'partners' any who guides to the ... |
| 7 | 0.8171 | Al-Quran | QS. Al-Ma'idah [5]:8 | يَـٰٓأَيُّهَا ٱلَّذِينَ ءَامَنُواْ كُونُواْ قَوَّـٰمِينَ ... | O you who have believed, be persistently standing firm fo... |
| 8 | 0.8164 | Al-Quran | QS. An-Nisa [4]:29 | يَـٰٓأَيُّهَا ٱلَّذِينَ ءَامَنُواْ لَا تَأۡكُلُوٓاْ أَمۡو... | O you who have believed, do not consume one another's wea... |
| 9 | 0.8161 | Al-Quran | QS. Yusuf [12]:101 | ۞رَبِّ قَدۡ ءَاتَيۡتَنِي مِنَ ٱلۡمُلۡكِ وَعَلَّمۡتَنِي مِ... | My Lord, You have given me [something] of sovereignty and... |
| 10 | 0.8161 | Al-Quran | QS. Al-A'raf [7]:26 | يَٰبَنِيٓ ءَادَمَ قَدۡ أَنزَلۡنَا عَلَيۡكُمۡ لِبَاسٗا يُو... | O children of Adam, We have bestowed upon you clothing to... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8273 | Al-Quran | QS. Al-Ma'idah [5]:119 | قَالَ ٱللَّهُ هَٰذَا يَوۡمُ يَنفَعُ ٱلصَّـٰدِقِينَ صِدۡقُ... | Allah will say, "This is the Day when the truthful will b... |
| 2 | 0.8265 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6094In-book reference : Book 78, Hadith 121USC-MSA web (English) reference : Vol. 8, Book 73, Hadith 116   (deprecated numbering scheme) | حَدَّثَنَا عُثْمَانُ بْنُ أَبِي شَيْبَةَ، حَدَّثَنَا جَرِ... | Dari Abdullah: Nabi ﷺ bersabda, "Kebenaran membawa kepada... |
| 3 | 0.8244 | Al-Quran | QS. An-Nisa [4]:122 | وَٱلَّذِينَ ءَامَنُواْ وَعَمِلُواْ ٱلصَّـٰلِحَٰتِ سَنُدۡخ... | But the ones who believe and do righteous deeds - We will... |
| 4 | 0.8196 | Al-Quran | QS. Al-Hajj [22]:54 | وَلِيَعۡلَمَ ٱلَّذِينَ أُوتُواْ ٱلۡعِلۡمَ أَنَّهُ ٱلۡحَقّ... | And so those who were given knowledge may know that it is... |
| 5 | 0.8193 | Al-Quran | QS. An-Nisa [4]:58 | ۞إِنَّ ٱللَّهَ يَأۡمُرُكُمۡ أَن تُؤَدُّواْ ٱلۡأَمَٰنَٰتِ ... | Indeed, Allah commands you to render trusts to whom they ... |
| 6 | 0.8183 | Al-Quran | QS. Yunus [10]:35 | قُلۡ هَلۡ مِن شُرَكَآئِكُم مَّن يَهۡدِيٓ إِلَى ٱلۡحَقِّۚ... | Say, "Are there of your 'partners' any who guides to the ... |
| 7 | 0.8171 | Al-Quran | QS. Al-Ma'idah [5]:8 | يَـٰٓأَيُّهَا ٱلَّذِينَ ءَامَنُواْ كُونُواْ قَوَّـٰمِينَ ... | O you who have believed, be persistently standing firm fo... |
| 8 | 0.8164 | Al-Quran | QS. An-Nisa [4]:29 | يَـٰٓأَيُّهَا ٱلَّذِينَ ءَامَنُواْ لَا تَأۡكُلُوٓاْ أَمۡو... | O you who have believed, do not consume one another's wea... |
| 9 | 0.8161 | Al-Quran | QS. Yusuf [12]:101 | ۞رَبِّ قَدۡ ءَاتَيۡتَنِي مِنَ ٱلۡمُلۡكِ وَعَلَّمۡتَنِي مِ... | My Lord, You have given me [something] of sovereignty and... |
| 10 | 0.8161 | Al-Quran | QS. Al-A'raf [7]:26 | يَٰبَنِيٓ ءَادَمَ قَدۡ أَنزَلۡنَا عَلَيۡكُمۡ لِبَاسٗا يُو... | O children of Adam, We have bestowed upon you clothing to... |

## Q24 [id] Bagaimana cara bertaubat dari dosa?

Expected: quran:66:8, quran:39:53

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8454 | Al-Quran | QS. Al-Ma'idah [5]:39 | فَمَن تَابَ مِنۢ بَعۡدِ ظُلۡمِهِۦ وَأَصۡلَحَ فَإِنَّ ٱللّ... | Tetapi barang siapa bertobat setelah melakukan kejahatan ... |
| 2 | 0.8452 | Al-Quran | QS. An-Nisa [4]:48 | إِنَّ ٱللَّهَ لَا يَغۡفِرُ أَن يُشۡرَكَ بِهِۦ وَيَغۡفِرُ ... | Sesungguhnya Allah tidak akan mengampuni (dosa) karena me... |
| 3 | 0.8449 | Al-Quran | QS. Ali 'Imran [3]:135 | وَٱلَّذِينَ إِذَا فَعَلُواْ فَٰحِشَةً أَوۡ ظَلَمُوٓاْ أَن... | dan (juga) orang-orang yang apabila mengerjakan perbuatan... |
| 4 | 0.8437 | Al-Quran | QS. At-Tawbah [9]:66 | لَا تَعۡتَذِرُواْ قَدۡ كَفَرۡتُم بَعۡدَ إِيمَٰنِكُمۡۚ إِن... | Tidak perlu kamu meminta maaf, karena kamu telah kafir se... |
| 5 | 0.8422 | Al-Quran | QS. An-Nisa [4]:64 | وَمَآ أَرۡسَلۡنَا مِن رَّسُولٍ إِلَّا لِيُطَاعَ بِإِذۡنِ... | (Dan Kami tidak mengutus seorang rasul melainkan untuk di... |
| 6 | 0.8420 | Al-Quran | QS. Al-Fath [48]:2 | لِّيَغۡفِرَ لَكَ ٱللَّهُ مَا تَقَدَّمَ مِن ذَنۢبِكَ وَمَا... | Agar Allah memberikan ampunan kepadamu (Muhammad) atas do... |
| 7 | 0.8414 | Al-Quran | QS. An-Nisa [4]:116 | إِنَّ ٱللَّهَ لَا يَغۡفِرُ أَن يُشۡرَكَ بِهِۦ وَيَغۡفِرُ ... | Allah tidak akan mengampuni dosa syirik (mempersekutukan ... |
| 8 | 0.8414 | Al-Quran | QS. An-Nisa [4]:18 | وَلَيۡسَتِ ٱلتَّوۡبَةُ لِلَّذِينَ يَعۡمَلُونَ ٱلسَّيِّـَٔ... | Dan tobat itu tidaklah (diterima Allah) dari mereka yang ... |
| 9 | 0.8409 | Al-Quran | QS. Nuh [71]:4 | يَغۡفِرۡ لَكُم مِّن ذُنُوبِكُمۡ وَيُؤَخِّرۡكُمۡ إِلَىٰٓ أ... | niscaya Dia mengampuni sebagian dosa-dosamu dan menangguh... |
| 10 | 0.8406 | Al-Quran | QS. Al-'Ankabut [29]:17 | إِنَّمَا تَعۡبُدُونَ مِن دُونِ ٱللَّهِ أَوۡثَٰنٗا وَتَخۡل... | (Sesungguhnya yang kamu sembah selain Allah hanyalah berh... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.8454 | Al-Quran | QS. Al-Ma'idah [5]:39 | فَمَن تَابَ مِنۢ بَعۡدِ ظُلۡمِهِۦ وَأَصۡلَحَ فَإِنَّ ٱللّ... | Tetapi barang siapa bertobat setelah melakukan kejahatan ... |
| 2 | 0.8452 | Al-Quran | QS. An-Nisa [4]:48 | إِنَّ ٱللَّهَ لَا يَغۡفِرُ أَن يُشۡرَكَ بِهِۦ وَيَغۡفِرُ ... | Sesungguhnya Allah tidak akan mengampuni (dosa) karena me... |
| 3 | 0.8449 | Al-Quran | QS. Ali 'Imran [3]:135 | وَٱلَّذِينَ إِذَا فَعَلُواْ فَٰحِشَةً أَوۡ ظَلَمُوٓاْ أَن... | dan (juga) orang-orang yang apabila mengerjakan perbuatan... |
| 4 | 0.8437 | Al-Quran | QS. At-Tawbah [9]:66 | لَا تَعۡتَذِرُواْ قَدۡ كَفَرۡتُم بَعۡدَ إِيمَٰنِكُمۡۚ إِن... | Tidak perlu kamu meminta maaf, karena kamu telah kafir se... |
| 5 | 0.8422 | Al-Quran | QS. An-Nisa [4]:64 | وَمَآ أَرۡسَلۡنَا مِن رَّسُولٍ إِلَّا لِيُطَاعَ بِإِذۡنِ... | (Dan Kami tidak mengutus seorang rasul melainkan untuk di... |
| 6 | 0.8420 | Al-Quran | QS. Al-Fath [48]:2 | لِّيَغۡفِرَ لَكَ ٱللَّهُ مَا تَقَدَّمَ مِن ذَنۢبِكَ وَمَا... | Agar Allah memberikan ampunan kepadamu (Muhammad) atas do... |
| 7 | 0.8414 | Al-Quran | QS. An-Nisa [4]:116 | إِنَّ ٱللَّهَ لَا يَغۡفِرُ أَن يُشۡرَكَ بِهِۦ وَيَغۡفِرُ ... | Allah tidak akan mengampuni dosa syirik (mempersekutukan ... |
| 8 | 0.8414 | Al-Quran | QS. An-Nisa [4]:18 | وَلَيۡسَتِ ٱلتَّوۡبَةُ لِلَّذِينَ يَعۡمَلُونَ ٱلسَّيِّـَٔ... | Dan tobat itu tidaklah (diterima Allah) dari mereka yang ... |
| 9 | 0.8409 | Al-Quran | QS. Nuh [71]:4 | يَغۡفِرۡ لَكُم مِّن ذُنُوبِكُمۡ وَيُؤَخِّرۡكُمۡ إِلَىٰٓ أ... | niscaya Dia mengampuni sebagian dosa-dosamu dan menangguh... |
| 10 | 0.8406 | Al-Quran | QS. Al-'Ankabut [29]:17 | إِنَّمَا تَعۡبُدُونَ مِن دُونِ ٱللَّهِ أَوۡثَٰنٗا وَتَخۡل... | (Sesungguhnya yang kamu sembah selain Allah hanyalah berh... |

## Q25 [ar] كيف يفرح الله بتوبة عبده؟

Expected: bukhari:book-80:row-6

### e5-base (base)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.7997 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2780In-book reference : Book 55, Hadith 43USC-MSA web (English) reference : Vol. 4, Book 51, Hadith 39   (deprecated numbering scheme) | وَقَالَ لِي عَلِيُّ بْنُ عَبْدِ اللَّهِ حَدَّثَنَا يَحْيَ... | Ibn 'Abbas (ra) berkata, "Seorang laki-laki dari suku Ban... |
| 2 | 0.7986 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1301In-book reference : Book 23, Hadith 59USC-MSA web (English) reference : Vol. 2, Book 23, Hadith 388   (deprecated numbering scheme) | حَدَّثَنَا بِشْرُ بْنُ الْحَكَمِ، حَدَّثَنَا سُفْيَانُ بْ... | Diriwayatkan dari Anas bin Malik: Salah satu anak Abu Tal... |
| 3 | 0.7983 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2781In-book reference : Book 55, Hadith 44USC-MSA web (English) reference : Vol. 4, Book 51, Hadith 40   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ سَابِقٍ، أَوِ الْفَضْلُ بْنُ يَ... | Dari Jabir bin `Abdullah Al-Ansari: Ayahku syahid pada ha... |
| 4 | 0.7979 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4373, 4374In-book reference : Book 64, Hadith 399USC-MSA web (English) reference : Vol. 5, Book 59, Hadith 659   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْيَمَانِ، أَخْبَرَنَا شُعَيْبٌ، عَنْ ع... | Diriwayatkan dari Ibn Abbas: Musailima Al-Kadhdhab datang... |
| 5 | 0.7967 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6948In-book reference : Book 89, Hadith 9USC-MSA web (English) reference : Vol. 9, Book 85, Hadith 81   (deprecated numbering scheme) | حَدَّثَنَا حُسَيْنُ بْنُ مَنْصُورٍ، حَدَّثَنَا أَسْبَاطُ ... | Diriwayatkan dari Ibn 'Abbas: mengenai ayat ilahi: "Wahai... |
| 6 | 0.7958 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 7197In-book reference : Book 93, Hadith 58USC-MSA web (English) reference : Vol. 9, Book 89, Hadith 305   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدٌ، أَخْبَرَنَا عَبْدَةُ، حَدَّثَنَا هِ... | Telah menceritakan kepada kami Muhammad, telah mengabarka... |
| 7 | 0.7953 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 5461In-book reference : Book 70, Hadith 90USC-MSA web (English) reference : Vol. 7, Book 65, Hadith 371   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ أَبِي الأَسْوَدِ، حَدَّثَن... | Telah menceritakan kepada kami Abdullah bin Abi Al-Aswad,... |
| 8 | 0.7951 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6507In-book reference : Book 81, Hadith 96USC-MSA web (English) reference : Vol. 8, Book 76, Hadith 514   (deprecated numbering scheme) | حَدَّثَنَا حَجَّاجٌ، حَدَّثَنَا هَمَّامٌ، حَدَّثَنَا قَتَ... | Dari 'Ubada bin As-Samit: Nabi ﷺ bersabda, "Siapa yang me... |
| 9 | 0.7949 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4146In-book reference : Book 64, Hadith 190USC-MSA web (English) reference : Vol. 5, Book 59, Hadith 467   (deprecated numbering scheme) | حَدَّثَنِي بِشْرُ بْنُ خَالِدٍ، أَخْبَرَنَا مُحَمَّدُ بْن... | Kami pergi menemui `Aisyah sementara Hassan bin Thabit be... |
| 10 | 0.7949 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2764In-book reference : Book 55, Hadith 27USC-MSA web (English) reference : Vol. 4, Book 51, Hadith 26   (deprecated numbering scheme) | حَدَّثَنَا هَارُونُ، حَدَّثَنَا أَبُو سَعِيدٍ، مَوْلَى بَ... | Dari Ibn Umar, di masa hidup Rasulullah ﷺ, Umar memberika... |

### e5-base (expanded)

| rank | score | source | reference | text | translation |
|---|---|---|---|---|---|
| 1 | 0.7997 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2780In-book reference : Book 55, Hadith 43USC-MSA web (English) reference : Vol. 4, Book 51, Hadith 39   (deprecated numbering scheme) | وَقَالَ لِي عَلِيُّ بْنُ عَبْدِ اللَّهِ حَدَّثَنَا يَحْيَ... | Ibn 'Abbas (ra) berkata, "Seorang laki-laki dari suku Ban... |
| 2 | 0.7986 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 1301In-book reference : Book 23, Hadith 59USC-MSA web (English) reference : Vol. 2, Book 23, Hadith 388   (deprecated numbering scheme) | حَدَّثَنَا بِشْرُ بْنُ الْحَكَمِ، حَدَّثَنَا سُفْيَانُ بْ... | Diriwayatkan dari Anas bin Malik: Salah satu anak Abu Tal... |
| 3 | 0.7983 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2781In-book reference : Book 55, Hadith 44USC-MSA web (English) reference : Vol. 4, Book 51, Hadith 40   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدُ بْنُ سَابِقٍ، أَوِ الْفَضْلُ بْنُ يَ... | Dari Jabir bin `Abdullah Al-Ansari: Ayahku syahid pada ha... |
| 4 | 0.7979 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4373, 4374In-book reference : Book 64, Hadith 399USC-MSA web (English) reference : Vol. 5, Book 59, Hadith 659   (deprecated numbering scheme) | حَدَّثَنَا أَبُو الْيَمَانِ، أَخْبَرَنَا شُعَيْبٌ، عَنْ ع... | Diriwayatkan dari Ibn Abbas: Musailima Al-Kadhdhab datang... |
| 5 | 0.7967 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6948In-book reference : Book 89, Hadith 9USC-MSA web (English) reference : Vol. 9, Book 85, Hadith 81   (deprecated numbering scheme) | حَدَّثَنَا حُسَيْنُ بْنُ مَنْصُورٍ، حَدَّثَنَا أَسْبَاطُ ... | Diriwayatkan dari Ibn 'Abbas: mengenai ayat ilahi: "Wahai... |
| 6 | 0.7958 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 7197In-book reference : Book 93, Hadith 58USC-MSA web (English) reference : Vol. 9, Book 89, Hadith 305   (deprecated numbering scheme) | حَدَّثَنَا مُحَمَّدٌ، أَخْبَرَنَا عَبْدَةُ، حَدَّثَنَا هِ... | Telah menceritakan kepada kami Muhammad, telah mengabarka... |
| 7 | 0.7953 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 5461In-book reference : Book 70, Hadith 90USC-MSA web (English) reference : Vol. 7, Book 65, Hadith 371   (deprecated numbering scheme) | حَدَّثَنَا عَبْدُ اللَّهِ بْنُ أَبِي الأَسْوَدِ، حَدَّثَن... | Telah menceritakan kepada kami Abdullah bin Abi Al-Aswad,... |
| 8 | 0.7951 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 6507In-book reference : Book 81, Hadith 96USC-MSA web (English) reference : Vol. 8, Book 76, Hadith 514   (deprecated numbering scheme) | حَدَّثَنَا حَجَّاجٌ، حَدَّثَنَا هَمَّامٌ، حَدَّثَنَا قَتَ... | Dari 'Ubada bin As-Samit: Nabi ﷺ bersabda, "Siapa yang me... |
| 9 | 0.7949 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 4146In-book reference : Book 64, Hadith 190USC-MSA web (English) reference : Vol. 5, Book 59, Hadith 467   (deprecated numbering scheme) | حَدَّثَنِي بِشْرُ بْنُ خَالِدٍ، أَخْبَرَنَا مُحَمَّدُ بْن... | Kami pergi menemui `Aisyah sementara Hassan bin Thabit be... |
| 10 | 0.7949 | Sahih al-Bukhari | Reference : Sahih al-Bukhari 2764In-book reference : Book 55, Hadith 27USC-MSA web (English) reference : Vol. 4, Book 51, Hadith 26   (deprecated numbering scheme) | حَدَّثَنَا هَارُونُ، حَدَّثَنَا أَبُو سَعِيدٍ، مَوْلَى بَ... | Dari Ibn Umar, di masa hidup Rasulullah ﷺ, Umar memberika... |
