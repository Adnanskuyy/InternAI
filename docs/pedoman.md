Berikut adalah format Markdown yang telah dirapikan, dibersihkan dari *noise* (seperti header/footer halaman PDF), dan distrukturkan khusus agar mudah dibaca dan diparsing oleh LLM (menggunakan *code blocks*, tabel, dan hierarki *heading* yang jelas). 

Anda dapat menyalin teks di bawah ini dan menyimpannya sebagai file `.md` (misalnya `Pedoman_RAG_Dalil_Islam.md`).

***

# Pedoman Pengembangan Sistem RAG Dalil Islam
**Disesuaikan dengan Source Truth Aktual: Al-Qur'an Uthmani dan Sahih al-Bukhari**  
*Pedoman implementasi Python untuk peserta magang / tim pengembang*

## 1. Tujuan
Membangun sistem *Retrieval-Augmented Generation* (RAG) yang menjawab pertanyaan agama berdasarkan data yang benar-benar tersedia pada *source truth*. LLM hanya menyusun penjelasan dari *evidence* hasil *retrieval* dan tidak menjadi sumber dalil.

## 2. Source Truth Aktual yang Diterima

| Sumber | Lokasi | Struktur | Jumlah |
| :--- | :--- | :--- | :--- |
| **Al-Qur'an Indonesia** | `quran-uthmani-id.json` | 114 surah -> `verses[]` | 6.236 ayat |
| **Al-Qur'an English** | `quran-uthmani-en.json` | 114 surah -> `verses[]` | 6.236 ayat |
| **Sahih al-Bukhari** | `hadist/bukhari/bukhari_1.json` s.d. `bukhari_97.json` | 1 file per book, array hadis | 7.277 record |

> **Catatan:** File `index.js`, folder `__MACOSX`, dan `.DS_Store` bukan source dalil dan harus diabaikan oleh pipeline Python.  
> **Fathul Qarib** dan **Fathul Mu'in** belum terdapat pada arsip ini. Sistem harus menyiapkan mekanisme ekspansi, tetapi tidak boleh membuat schema raw atau isi kitab secara asumsi. Setelah file kitab diberikan, adapter dibuat sesuai struktur file aslinya.

## 3. Prinsip Source Truth: Raw Tidak Diubah
Struktur raw pada arsip adalah kontrak data. Jangan mengonversi atau menulis ulang file *source truth* menjadi schema baru. Schema universal hanya dibuat pada layer *processed/index*.

```text
source_truth/
├── quran-uthmani-id.json
├── quran-uthmani-en.json
└── hadist/
    └── bukhari/
        ├── bukhari_1.json
        ...
        └── bukhari_97.json

[Read-Only] -> Raw Adapter -> Normalized Document -> Search Index / Qdrant
```

## 4. Struktur Raw Al-Qur'an Aktual
File `quran-uthmani-id.json` berupa array 114 surah. Setiap surah mempunyai metadata surah dan array `verses`.

```json
[
  {
    "id": 1,
    "name": "ةحتافلا",
    "transliteration": "Al-Fatihah",
    "translation": "Pembukaan",
    "type": "meccan",
    "total_verses": 7,
    "verses": [
      {
        "id": 1,
        "text": "بِسْمِ اللَّهِ...",
        "translation": "Dengan nama Allah..."
      }
    ]
  }
]
```
*Catatan: `quran-uthmani-en.json` mempunyai struktur sama, tetapi `translation` pada level surah dan ayat menggunakan bahasa Inggris.*

## 5. Struktur Raw Sahih al-Bukhari Aktual
Setiap `bukhari_N.json` berupa array. Setiap hadis mempunyai empat field yang konsisten: `reference`, `arabic`, `english`, `indonesian`.

```json
[
  {
    "reference": "Reference: Sahih al-Bukhari 1... In-book reference: Book 1, Hadith 1...",
    "arabic": "...",
    "english": "...",
    "indonesian": "..."
  }
]
```
Field `reference` memuat beberapa skema penomoran sekaligus. Karena terdapat referensi dengan suffix seperti `690b`, `1390b`, atau `1390c`, `source_id` **tidak boleh** dibentuk hanya dari angka hadis utama yang diparsing sebagai integer.

## 6. Source ID yang Aman

### 6.1 Al-Qur'an
```python
source_id = f"quran:{surah_id}:{verse_id}" 
# contoh: quran:2:183
```

### 6.2 Sahih al-Bukhari
Gunakan identitas yang tidak bergantung pada parser nomor utama saja. Kombinasi file book dan index record stabil terhadap suffix pada reference.
```python
source_id = f"bukhari:book-{book_file_no}:row-{row_no}"
# metadata tambahan tetap menyimpan raw reference 
# contoh: bukhari:book-10:row-85
```
*Jika parser reference berhasil, hasil parsing disimpan sebagai metadata sekunder, bukan primary key.*

## 7. Layer Normalisasi Internal
Semua raw source diubah ke satu `NormalizedDocument` hanya di memori atau folder `processed`. Raw file tidak disentuh.

```python
from pydantic import BaseModel
from typing import Optional, Literal

class NormalizedDocument(BaseModel):
    source_id: str
    source_type: Literal["quran", "hadith", "kitab"]
    source_name: str
    reference: str
    arabic: str
    indonesian: Optional[str] = None
    english: Optional[str] = None
    search_text: str
    metadata: dict
```

## 8. Quran Adapter

```python
def iter_quran(path: str, language: str):
    data = load_json(path)
    for surah in data:
        for verse in surah["verses"]:
            yield {
                "source_id": f"quran:{surah['id']}:{verse['id']}",
                "source_type": "quran",
                "source_name": "Al-Quran",
                "reference": f"QS.{surah['transliteration']}[{surah['id']}]:{verse['id']}",
                "arabic": verse["text"],
                "translation": verse["translation"],
                "metadata": {
                    "surah_id": surah["id"],
                    "surah_name_ar": surah["name"],
                    "surah_name": surah["transliteration"],
                    "surah_translation": surah["translation"],
                    "revelation_type": surah["type"],
                    "total_verses": surah["total_verses"],
                    "language": language
                }
            }
```
*Untuk jawaban Indonesia, `quran-uthmani-id.json` menjadi translation utama. File English dapat dipakai untuk retrieval tambahan atau tampilan bilingual jika diperlukan.*

## 9. Bukhari Adapter

```python
import re

REFERENCE_RE = re.compile(r"Sahih al-Bukhari\s+(\d+[a-z]?)", re.I)
BOOK_HADITH_RE = re.compile(r"Book\s+(\d+),\s*Hadith\s+(\d+)", re.I)

def iter_bukhari(book_file: str, book_file_no: int):
    rows = load_json(book_file)
    for row_no, item in enumerate(rows, start=1):
        raw_ref = item["reference"]
        primary = parse_optional(REFERENCE_RE, raw_ref)
        in_book = parse_optional(BOOK_HADITH_RE, raw_ref)
        
        yield {
            "source_id": f"bukhari:book-{book_file_no}:row-{row_no}",
            "source_type": "hadith",
            "source_name": "Sahih al-Bukhari",
            "reference": raw_ref,
            "arabic": item["arabic"],
            "indonesian": item["indonesian"],
            "english": item["english"],
            "metadata": {
                "book_file_no": book_file_no,
                "row_no": row_no,
                "primary_reference": primary,
                "in_book_reference": in_book
            }
        }
```
*Jangan menghapus atau mengganti raw reference. Citation akhir sebaiknya menampilkan reference yang telah diparsing dengan format bersih, tetapi tetap menyimpan `raw_reference` untuk audit.*

## 10. Validasi Source Aktual
Validator harus mengikuti struktur file nyata, bukan schema generik sebelumnya.

### 10.1 Al-Qur'an
- Root harus `list` dan berjumlah 114 surah.
- Setiap surah wajib memiliki `id`, `name`, `transliteration`, `translation`, `type`, `total_verses`, `verses`.
- Jumlah `verses` harus sama dengan `total_verses`.
- Setiap verse wajib memiliki `id`, `text`, `translation`.
- Pasangan `surah_id` + `verse_id` harus unik.
- Jumlah total ayat pada dataset aktual harus **6.236**.

### 10.2 Sahih al-Bukhari
- Harus ditemukan `bukhari_1.json` sampai `bukhari_97.json`.
- Setiap file root harus `list`.
- Setiap record wajib memiliki `reference`, `arabic`, `english`, `indonesian` dan tidak kosong.
- Jangan menganggap nomor utama selalu integer unik karena terdapat suffix huruf pada sejumlah reference.
- `source_id` internal harus unik untuk seluruh **7.277** record.

## 11. Search Text yang Dipakai untuk Embedding

### 11.1 Qur'an
```python
search_text = f"""
Al-Quran {reference}
Surah: {surah_name}
Arabic: {arabic}
Indonesian: {indonesian_translation}
English: {english_translation_optional}
"""
```

### 11.2 Bukhari
```python
search_text = f"""
Sahih al-Bukhari {clean_reference}
Arabic: {arabic}
Indonesian: {indonesian}
English: {english}
"""
```
*Bahasa Arab dan Indonesia harus ikut embedding. Bahasa Inggris pada Bukhari dapat membantu recall istilah yang berbeda, tetapi hasil jawaban Indonesia tetap mengambil translation Indonesia dari source.*

## 12. Chunking
- **12.1 Qur'an**: Default: 1 ayat = 1 document. Untuk retrieval konteks, sistem boleh membuat *context window* dinamis ayat sebelum/sesudah setelah ayat utama ditemukan. Jangan menggabungkan raw source.
- **12.2 Bukhari**: Default: 1 record JSON = 1 document. Hadis **tidak boleh** dipotong menjadi chunk karakter karena dapat memisahkan sanad/matan. Jika sebuah record sangat panjang, tetap pertahankan record utuh sebagai evidence dan gunakan model embedding yang mendukung panjang teks yang memadai atau strategi *summary-index* yang tetap menunjuk ke record utuh.

## 13. Arsitektur Expandable untuk Kitab
Karena raw Fathul Qarib dan Fathul Mu'in belum ada pada arsip, jangan menetapkan field raw mereka saat ini. Buat adapter contract berikut:

```python
from typing import Protocol, Iterator
from pathlib import Path

class SourceAdapter(Protocol):
    source_name: str
    
    def validate_raw(self, path: Path) -> list[str]: ...
    def iter_documents(self, path: Path) -> Iterator[NormalizedDocument]: ...

# adapter yang aktif sekarang: QuranAdapter, BukhariAdapter
# setelah file kitab diterima: FathulQaribAdapter, FathulMuinAdapter
```
*Saat kitab ditambahkan, raw file tetap dipertahankan apa adanya. Adapter bertugas memetakan struktur kitab aktual menjadi `NormalizedDocument`.*

## 14. Source Registry Aktual

```json
{
  "sources": [
    {
      "id": "quran_id",
      "type": "quran",
      "adapter": "QuranAdapter",
      "path": "quran-uthmani-id.json",
      "language": "id",
      "enabled": true
    },
    {
      "id": "quran_en",
      "type": "quran",
      "adapter": "QuranAdapter",
      "path": "quran-uthmani-en.json",
      "language": "en",
      "enabled": true
    },
    {
      "id": "bukhari",
      "type": "hadith",
      "adapter": "BukhariAdapter",
      "path_glob": "hadist/bukhari/bukhari_*.json",
      "enabled": true
    },
    {
      "id": "fathul_qarib",
      "type": "kitab",
      "enabled": false
    },
    {
      "id": "fathul_muin",
      "type": "kitab",
      "enabled": false
    }
  ]
}
```

## 15. Struktur Project Python yang Disesuaikan

```text
islamic-rag/
├── app/
│   ├── main.py
│   ├── adapters/
│   │   ├── base.py
│   │   ├── quran.py
│   │   └── bukhari.py
│   ├── models/
│   │   └── document.py
│   ├── indexing/
│   │   ├── normalizer.py
│   │   ├── embedding.py
│   │   └── indexer.py
│   ├── retrieval/
│   │   ├── exact.py
│   │   ├── bm25.py
│   │   ├── vector.py
│   │   ├── hybrid.py
│   │   └── reranker.py
│   ├── context/
│   │   ├── state.py
│   │   ├── resolver.py
│   │   └── rewriter.py
│   ├── rag/
│   │   ├── query_analyzer.py
│   │   ├── terminology.py
│   │   ├── evidence.py
│   │   ├── answer.py
│   │   ├── verifier.py
│   │   └── citation.py
│   └── api/
│       └── routes.py
├── source_truth/          # read-only
├── data/processed/
├── config/sources.json
├── scripts/
│   ├── validate_sources.py
│   └── build_index.py
├── evaluation/
└── tests/
```

## 16. Empat Komponen untuk Sinonim dan Follow-up

### 16.1 Intent & Topic Classifier
Mengklasifikasikan domain/topik untuk membantu retrieval, tanpa menentukan hukum.
```json
{
  "intent": "fiqh_question",
  "topic": "thaharah",
  "subtopic": "wudhu",
  "issue": "nullifier_touch",
  "source_preference": null
}
```

### 16.2 Terminology / Synonym Normalizer
Menangani variasi Indonesia, Arab, transliterasi, dan istilah pesantren. Dictionary terverifikasi lebih diutamakan; LLM hanya menambah query untuk recall.
```json
{
  "wudhu": ["wudu", "وضوء", "الوضوء"],
  "jamak": ["jama", "jama'", "صلاة الجماعة"],
  "qunut_subuh": ["qunut subuh", "قنوت الصبح"]
}
```

### 16.3 Context Resolver + Conversation State
Menyimpan konteks terstruktur seperti topik, source preference, entitas, dan evidence IDs. Jawaban LLM sebelumnya **tidak pernah** menjadi source truth.
```json
{
  "conversation_id": "conv-123",
  "active_topic": "thaharah",
  "active_issue": "water_impurity",
  "active_sources": ["quran_id", "bukhari"],
  "last_evidence_ids": ["quran:...", "bukhari:..."]
}
```

### 16.4 Standalone Question Generator
Pertanyaan follow-up diubah menjadi query mandiri sebelum retrieval.
- **Turn 1:** "Bagaimana hukum air sedikit terkena najis?"
- **Turn 2:** "Kalau tidak berubah warna dan baunya?"
- **Standalone query:** "Bagaimana hukum air sedikit yang terkena najis apabila warna dan baunya tidak berubah?"

## 17. Pipeline Input sampai Jawaban

```text
User Input 
  -> Conversation State Loader 
  -> Context Resolver 
  -> Intent & Topic Classifier 
  -> Terminology Normalizer 
  -> Standalone Question Generator 
  -> Query Expansion (ID + AR + EN opsional)
  -> Exact Reference Detection 
  -> Hybrid Retrieval (Quran Adapter Index + Bukhari Adapter Index)
  -> Candidate Fusion / RRF 
  -> Reranker 
  -> Evidence Builder 
  -> Answer Generator 
  -> Claim Verifier + Citation Validator 
  -> Conversation State Update 
  -> FINAL ANSWER + Dalil + Reference
```

## 18. Exact Reference Detection
Exact lookup harus berjalan sebelum semantic search ketika pengguna menyebut ayat atau hadis spesifik.
- `"Al-Baqarah 183"` -> `quran:2:183`
- `"QS 2:183"` -> `quran:2:183`
- `"Bukhari 1"` -> cari `primary_reference` yang tepat, lalu validasi raw reference.
- Reference dengan suffix huruf seperti `690b` harus dipertahankan sebagai string, bukan integer.

## 19. Hybrid Retrieval
Gunakan tiga jalur: exact lookup, lexical/BM25, dan vector semantic retrieval. Hasil digabung menggunakan *Reciprocal Rank Fusion* (RRF) atau weighted fusion, lalu rerank.

```python
exact_results = exact_search(query)
bm25_results = bm25_search(expanded_queries)
vector_results = vector_search(expanded_queries)

candidates = rrf_fusion(exact_results, bm25_results, vector_results)
final_evidence = rerank(question, candidates)
```

## 20. Retrieval Seimbang per Source
Saat source kitab belum tersedia, retrieval aktif hanya dari Qur'an dan Bukhari. Ambil kandidat per source agar salah satu source tidak mendominasi.

```python
quran_candidates = retrieve(source_type="quran", top_k=15)
bukhari_candidates = retrieve(source_type="hadith", top_k=20)

candidates = fuse(quran_candidates, bukhari_candidates)
```
*Setelah Fathul Qarib/Fathul Mu'in tersedia, tambahkan pool kandidat kitab tanpa mengubah pipeline utama.*

## 21. Evidence Object

```json
{
  "evidence_id": "EV-001",
  "source_id": "quran:2:183",
  "source_type": "quran",
  "source_name": "Al-Quran",
  "reference": "QS. Al-Baqarah[2]:183",
  "arabic": "...",
  "indonesian": "...",
  "score": 0.94,
  "raw_locator": {
    "file": "quran-uthmani-id.json",
    "surah_id": 2,
    "verse_id": 183
  }
}
```
*Untuk Bukhari, `raw_locator` minimal memuat file `bukhari_N.json` dan `row_no` sehingga evidence dapat ditelusuri kembali ke source truth tanpa ambigu.*

## 22. Aturan Answer Generator
1. Jawab **hanya** berdasarkan evidence yang diberikan.
2. **Tidak boleh** menciptakan ayat, hadis, nomor, nama kitab, halaman, atau pendapat ulama.
3. Citation **wajib** mengacu ke `evidence_id`.
4. Jika evidence tidak cukup, nyatakan basis data saat ini belum cukup.
5. **Jangan** menyimpulkan hukum dari ketiadaan hasil retrieval.
6. Jika pertanyaan memerlukan fiqh kitab sedangkan Fathul Qarib/Fathul Mu'in belum tersedia, sistem harus menyatakan keterbatasan source, bukan mengisi dari memori LLM.

## 23. Structured Output

```json
{
  "conversation_id": "conv-123",
  "answer": {
    "summary": "...",
    "sections": [
      {
        "text": "...",
        "evidence_ids": ["EV-001"]
      }
    ],
    "conclusion": "..."
  },
  "evidences": [],
  "confidence": "high",
  "limitations": []
}
```

## 24. Follow-up: Setiap Turn Retrieval Ulang
Follow-up tidak boleh dijawab hanya dari jawaban sebelumnya.
- **Turn 1 User:** "Apa dalil tentang niat?" -> retrieval Quran + Bukhari -> evidence disimpan sebagai ID
- **Turn 2 User:** "Hadis yang tadi maksudnya apa?" -> resolve "hadis yang tadi" ke `last_evidence_ids` -> ambil ulang record asli dari index/source -> generate explanation -> verify citation.

## 25. API Multi-turn

```http
POST /api/v1/ask
Content-Type: application/json

{
  "conversation_id": "conv-123",
  "question": "Hadis yang tadi maksudnya apa?",
  "options": {
    "sources": ["quran_id", "bukhari"]
  }
}
```

## 26. Penanganan Keterbatasan Source
Sistem harus mengetahui capability sumber yang sedang aktif.
```json
{
  "quran_id": true,
  "quran_en": true,
  "bukhari": true,
  "fathul_qarib": false,
  "fathul_muin": false
}
```
*Contoh: jika pengguna bertanya "menurut Fathul Mu'in bagaimana?" sebelum data Fathul Mu'in tersedia, response harus menyatakan bahwa source tersebut belum ada di knowledge base saat ini.*

## 27. Evaluasi Retrieval
- Recall@5
- Recall@10
- MRR (Mean Reciprocal Rank)
- Hit Rate
- Precision@K
- Exact Reference Accuracy

*Evaluation set harus menggunakan `source_id`/`raw_locator` aktual. Jangan membuat `expected_source_id` yang tidak ada di arsip.*

## 28. Evaluasi Context dan Follow-up
- Follow-up Detection Accuracy
- Standalone Question Correctness
- Context Switch Accuracy
- Evidence Reference Resolution Accuracy
- Retrieval Recall@10 setelah context resolution
- Citation Correctness per turn

## 29. Tahapan Kerja Anak Magang

| Minggu | Fokus | Deliverable |
| :---: | :--- | :--- |
| **1** | Audit & Adapter | Validator raw Quran/Bukhari, adapter, source registry |
| **2** | Normalization & Index | NormalizedDocument, search_text, Qdrant indexing |
| **3** | Retrieval | Exact + BM25 + vector, source balancing |
| **4** | Query Understanding | Intent, topic, terminology Indonesia-Arab, query expansion |
| **5** | Context | Conversation state, follow-up resolver, standalone question |
| **6** | Reranking & Evidence | Fusion, reranker, Evidence Object, raw locator |
| **7** | Answer & Verification | Structured answer, claim verifier, citation validator |
| **8** | API & Evaluation | FastAPI, multi-turn test, retrieval metrics, regression test |

## 30. Definition of Done (DoD)
- [ ] Raw source truth tidak dimodifikasi.
- [ ] Validator mengenali 114 surah dan 6.236 ayat pada masing-masing file Qur'an.
- [ ] Validator mengenali 97 file Bukhari dan 7.277 record dengan field wajib lengkap.
- [ ] Semua normalized document mempunyai `source_id` unik dan `raw_locator`.
- [ ] Bukhari reference suffix seperti `690b` tidak hilang akibat parsing integer.
- [ ] Exact, BM25, vector, fusion, dan reranker berjalan.
- [ ] Sinonim Indonesia-Arab dan query expansion berjalan.
- [ ] Follow-up diubah menjadi standalone question dan melakukan retrieval ulang.
- [ ] Semua klaim jawaban memiliki evidence yang dapat dilacak ke file raw.
- [ ] Jika source yang diminta belum tersedia, sistem menyatakan keterbatasan.
- [ ] Penambahan Fathul Qarib/Fathul Mu'in cukup melalui adapter + registry setelah raw file diterima.

## 31. Arsitektur Final

```text
[USER] 
   │
[FastAPI]
   │
[Conversation State] <-> [Context Resolver] <-> [Intent/Topic Classifier]
   │
[Terminology/Synonym Layer]
   │
[Standalone Question Rewriter]
   │
[Query Expansion (ID + AR)]
   │
   ├──> Exact Search ───────────────────────┐
   ├──> BM25 Search ────────────────────────┤
   └──> Vector Search ──────────────────────┤
                                            │
 (Quran Normalized) <──> (Bukhari Normalized)
                                            │
                                  [Candidate Fusion / RRF]
                                            │
                                       [Reranker]
                                            │
                                     [Evidence Pack]
                                            │
                                     [Answer Generator]
                                            │
                                 [Claim + Citation Verification]
                                            │
                                     [State Update]
                                            │
                           [FINAL ANSWER + REFERENCES]
                                            │
                              (Future adapters: Fathul Qarib / 
                               Fathul Mu'in / kitab lain)
```