# Multi-Turn Context Evaluation — 2026-08-15

- Conversations: 12 (turns: 35)
- Retrieval: hybrid (BM25+RRF), top-k 10

## Summary

| metric | score | ok/total |
|---|---|---|
| follow_up_detection_accuracy | 1.000 | 35/35 |
| standalone_question_correctness | 1.000 | 11/11 |
| context_switch_accuracy | 1.000 | 6/6 |
| evidence_reference_resolution_accuracy | 0.000 | 0/6 |
| recall_at_10_after_resolution | 0.345 | 10/29 |
| citation_correctness_per_turn | 1.000 | 319/319 |

## Per-turn results

| conv | turn | expected kind | actual kind | follow-up ok | standalone ok | evidence ids |
|---|---|---|---|---|---|---|
| conv-01-wudhu | 0 | first_turn | first_turn | True | True | quran:4:43|bukhari:book-4:row-45|bukhari:book-66:row-87|quran:11:87|quran:3:86|bukhari:book-4:row-28|bukhari:book-94:row-7|quran:10:35|bukhari:book-4:row-31|quran:17:48 |
| conv-01-wudhu | 1 | anaphoric | anaphoric | True | True | quran:4:43|quran:47:21|bukhari:book-4:row-28|bukhari:book-80:row-14|bukhari:book-10:row-117|quran:2:249|quran:33:53|bukhari:book-45:row-2|bukhari:book-4:row-45|quran:10:35 |
| conv-01-wudhu | 2 | evidence_reference | evidence_reference | True | True | bukhari:book-4:row-28|bukhari:book-80:row-14|bukhari:book-10:row-117|bukhari:book-45:row-2|bukhari:book-4:row-45 |
| conv-02-air-najis | 0 | first_turn | first_turn | True | True | bukhari:book-96:row-40|quran:4:43|quran:11:40|bukhari:book-4:row-85|bukhari:book-4:row-66|bukhari:book-5:row-17|quran:13:41|quran:2:249|bukhari:book-4:row-89|quran:44:48 |
| conv-02-air-najis | 1 | anaphoric | anaphoric | True | True | quran:4:43|bukhari:book-9:row-7|quran:10:47|bukhari:book-6:row-17|quran:11:40|quran:2:249|bukhari:book-85:row-32|bukhari:book-72:row-58|bukhari:book-11:row-34|quran:35:28 |
| conv-02-air-najis | 2 | evidence_reference | evidence_reference | True | True | bukhari:book-9:row-7|bukhari:book-6:row-17|bukhari:book-85:row-32|bukhari:book-72:row-58|bukhari:book-11:row-34 |
| conv-03-puasa | 0 | first_turn | first_turn | True | True | bukhari:book-86:row-36|quran:35:2|quran:7:34|bukhari:book-83:row-47|quran:2:215|quran:10:49|bukhari:book-66:row-83|bukhari:book-65:row-28|quran:57:4|bukhari:book-25:row-142 |
| conv-03-puasa | 1 | anaphoric | anaphoric | True | True | bukhari:book-30:row-40|quran:2:61|bukhari:book-83:row-47|quran:5:95|bukhari:book-65:row-8|quran:22:62|quran:5:89|bukhari:book-30:row-67|quran:2:184|bukhari:book-83:row-41 |
| conv-03-puasa | 2 | evidence_reference | evidence_reference | True | True | bukhari:book-30:row-40|bukhari:book-83:row-47|bukhari:book-65:row-8|bukhari:book-30:row-67|bukhari:book-83:row-41 |
| conv-04-zakat | 0 | first_turn | first_turn | True | True | quran:9:60|bukhari:book-24:row-54|bukhari:book-24:row-103|quran:43:11|bukhari:book-24:row-104|quran:73:20|bukhari:book-30:row-1|quran:65:7|quran:2:215|bukhari:book-24:row-83 |
| conv-04-zakat | 1 | anaphoric | anaphoric | True | True | bukhari:book-65:row-25|quran:43:11|quran:9:60|bukhari:book-24:row-103|bukhari:book-35:row-5|bukhari:book-24:row-8|quran:59:7|quran:25:72|bukhari:book-24:row-104|bukhari:book-90:row-5 |
| conv-04-zakat | 2 | standalone | standalone | True | True | bukhari:book-85:row-14|quran:3:13|quran:4:7|bukhari:book-2:row-37|bukhari:book-85:row-12|quran:13:10|quran:30:38|bukhari:book-73:row-28|bukhari:book-85:row-9|bukhari:book-41:row-16 |
| conv-05-zakat-riba | 0 | first_turn | first_turn | True | True | bukhari:book-88:row-7|quran:9:60|quran:3:13|bukhari:book-24:row-8|bukhari:book-24:row-104|quran:37:41|quran:13:10|bukhari:book-96:row-16|bukhari:book-24:row-9|quran:16:93 |
| conv-05-zakat-riba | 1 | context_switch | context_switch | True | True | bukhari:book-34:row-121|bukhari:book-65:row-67|quran:28:85|quran:4:161|bukhari:book-86:row-79|quran:2:276|quran:2:275|quran:19:29|bukhari:book-25:row-70|quran:3:130 |
| conv-05-zakat-riba | 2 | anaphoric | anaphoric | True | True | bukhari:book-34:row-121|bukhari:book-86:row-58|quran:2:275|quran:18:60|quran:6:122|bukhari:book-65:row-67|bukhari:book-65:row-215|quran:18:55|quran:4:161|quran:18:25 |
| conv-06-tauhid | 0 | first_turn | first_turn | True | True | quran:43:28|quran:5:71|bukhari:book-67:row-57|quran:20:69|bukhari:book-62:row-103|quran:23:52|bukhari:book-67:row-62|bukhari:book-46:row-39|quran:3:180|bukhari:book-64:row-296 |
| conv-06-tauhid | 1 | anaphoric | anaphoric | True | True | bukhari:book-85:row-37|quran:58:8|quran:57:24|bukhari:book-24:row-48|bukhari:book-58:row-20|bukhari:book-52:row-47|quran:5:60|quran:9:91|bukhari:book-49:row-2|bukhari:book-46:row-41 |
| conv-07-haji | 0 | first_turn | first_turn | True | True | quran:3:97|bukhari:book-65:row-44|bukhari:book-25:row-48|quran:16:89|bukhari:book-18:row-6|quran:2:196|bukhari:book-63:row-57|bukhari:book-65:row-179|quran:22:27|quran:2:197 |
| conv-07-haji | 1 | standalone | standalone | True | True | bukhari:book-25:row-48|quran:3:97|quran:2:215|bukhari:book-25:row-54|bukhari:book-27:row-5|quran:22:27|quran:35:2|bukhari:book-2:row-1|bukhari:book-25:row-50|quran:68:38 |
| conv-07-haji | 2 | evidence_reference | evidence_reference | True | True | bukhari:book-25:row-48|bukhari:book-25:row-54|bukhari:book-27:row-5|bukhari:book-2:row-1|bukhari:book-25:row-50 |
| conv-08-shalat | 0 | first_turn | first_turn | True | True | quran:4:103|bukhari:book-8:row-41|bukhari:book-10:row-117|quran:11:87|bukhari:book-10:row-221|bukhari:book-10:row-22|quran:7:29|bukhari:book-12:row-5|quran:96:11|quran:98:5 |
| conv-08-shalat | 1 | anaphoric | anaphoric | True | True | quran:4:103|quran:6:68|bukhari:book-21:row-26|bukhari:book-10:row-117|bukhari:book-95:row-4|bukhari:book-22:row-9|quran:11:114|quran:4:102|bukhari:book-10:row-168|bukhari:book-10:row-109 |
| conv-08-shalat | 2 | standalone | standalone | True | True | bukhari:book-4:row-3|bukhari:book-10:row-32|quran:19:59|quran:4:60|bukhari:book-78:row-133|quran:37:90|quran:2:234|bukhari:book-4:row-43|quran:5:49|bukhari:book-9:row-69 |
| conv-08-shalat | 3 | evidence_reference | evidence_reference | True | True | quran:19:59|quran:4:60|quran:37:90|quran:2:234|quran:5:49 |
| conv-09-taubat-zakat | 0 | first_turn | first_turn | True | True | quran:5:39|bukhari:book-46:row-21|quran:40:21|bukhari:book-78:row-99|bukhari:book-34:row-4|quran:4:48|bukhari:book-65:row-358|quran:24:11|bukhari:book-69:row-20|quran:3:167 |
| conv-09-taubat-zakat | 1 | anaphoric | anaphoric | True | True | quran:3:135|quran:8:38|bukhari:book-88:row-3|bukhari:book-65:row-358|bukhari:book-30:row-11|bukhari:book-68:row-25|quran:40:21|bukhari:book-78:row-99|bukhari:book-88:row-2|quran:22:60 |
| conv-09-taubat-zakat | 2 | context_switch | context_switch | True | True | quran:9:60|quran:43:11|bukhari:book-24:row-54|bukhari:book-24:row-103|bukhari:book-30:row-1|quran:73:20|bukhari:book-24:row-104|quran:65:7|quran:2:215|bukhari:book-24:row-83 |
| conv-10-en-wudu | 0 | first_turn | first_turn | True | True | bukhari:book-4:row-61|quran:62:9|quran:8:3|bukhari:book-10:row-193|bukhari:book-81:row-22|quran:17:110|quran:39:9|bukhari:book-8:row-145|quran:4:103|quran:2:125 |
| conv-10-en-wudu | 1 | anaphoric | anaphoric | True | True | quran:67:30|quran:80:7|bukhari:book-7:row-13|bukhari:book-42:row-3|bukhari:book-7:row-12|bukhari:book-74:row-54|quran:28:23|quran:18:41|quran:11:44|quran:78:25 |
| conv-10-en-wudu | 2 | evidence_reference | evidence_reference | True | True | bukhari:book-7:row-13|bukhari:book-42:row-3|bukhari:book-7:row-12|bukhari:book-74:row-54 |
| conv-11-ar-wudu | 0 | first_turn | first_turn | True | True | quran:80:38|bukhari:book-4:row-30|bukhari:book-4:row-60|bukhari:book-4:row-52|bukhari:book-81:row-22|quran:75:22|bukhari:book-8:row-28|bukhari:book-75:row-36|quran:93:1|bukhari:book-4:row-65 |
| conv-11-ar-wudu | 1 | anaphoric | anaphoric | True | True | bukhari:book-4:row-58|quran:56:31|bukhari:book-4:row-60|bukhari:book-61:row-88|bukhari:book-81:row-22|quran:81:11|bukhari:book-42:row-16|quran:7:108|bukhari:book-75:row-36|quran:26:33 |
| conv-12-adab-riba | 0 | first_turn | first_turn | True | True | bukhari:book-97:row-159|quran:19:14|bukhari:book-78:row-4|quran:31:14|quran:17:23|quran:2:83|bukhari:book-55:row-10|bukhari:book-9:row-6|quran:46:15|bukhari:book-85:row-16 |
| conv-12-adab-riba | 1 | anaphoric | anaphoric | True | True | bukhari:book-78:row-4|quran:19:14|bukhari:book-97:row-159|quran:17:23|bukhari:book-65:row-353|quran:31:14|quran:46:15|bukhari:book-9:row-6|quran:19:73|bukhari:book-10:row-52 |
| conv-12-adab-riba | 2 | context_switch | context_switch | True | True | bukhari:book-34:row-121|bukhari:book-65:row-67|quran:4:161|quran:28:85|bukhari:book-86:row-79|quran:2:276|quran:2:275|bukhari:book-25:row-70|quran:19:29|bukhari:book-8:row-107 |
