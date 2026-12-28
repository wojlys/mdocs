[Powrót do README](../README_pl.md)

# Baza danych — mdocs 0.1.0

SQLite jest centralnym magazynem danych programu `mdocs`. Przechowuje dokumentację po ekstrakcji tekstu, chunki, indeks pełnotekstowy, embeddingi i historię rewizji.

Dokument opisuje strukturę bazy, sposób odczytu danych za pomocą `sqlite3` oraz operacje administracyjne, takie jak tworzenie kopii zapasowej, przywracanie danych i odbudowa indeksu FTS5. W przykładach korzystamy z kontenerów Podman oraz schematu bazy w wersji `1`, używanego przez `mdocs 0.1.0`.

Jeżeli interesuje Cię sposób przetwarzania dokumentów przed zapisaniem ich w bazie, zobacz [Architekturę programu](ARCHITECTURE_pl.md).

## Spis treści

- [1. Lokalizacja i inicjalizacja bazy](#1-lokalizacja-i-inicjalizacja-bazy)
- [2. Dostęp do bazy za pomocą SQLite](#2-dostęp-do-bazy-za-pomocą-sqlite)
- [3. Schemat i relacje](#3-schemat-i-relacje)
- [4. Tabele aplikacji](#4-tabele-aplikacji)
- [5. Indeks pełnotekstowy FTS5](#5-indeks-pełnotekstowy-fts5)
- [6. Wersje dokumentacji i rewizje](#6-wersje-dokumentacji-i-rewizje)
- [7. Przykładowe zapytania diagnostyczne](#7-przykładowe-zapytania-diagnostyczne)
- [8. Kopia zapasowa i odtwarzanie danych](#8-kopia-zapasowa-i-odtwarzanie-danych)
- [9. Odbudowa indeksu i sprawdzanie spójności](#9-odbudowa-indeksu-i-sprawdzanie-spójności)
- [10. Współbieżność i rozmiar bazy](#10-współbieżność-i-rozmiar-bazy)
- [11. Zakres operacji administracyjnych w wersji 0.1.0](#11-zakres-operacji-administracyjnych-w-wersji-010)

## 1. Lokalizacja i inicjalizacja bazy

W standardowym obrazie kontenera plik bazy znajduje się pod ścieżką `/data/mdocs.sqlite3`. Lokalizację można zmienić za pomocą ustawienia `db_path` lub odpowiadającej mu zmiennej środowiskowej `MDOCS_DB_PATH`. W dostarczonym obrazie zmienna `MDOCS_DB_PATH` ma już ustawioną wartość domyślną, dlatego samo zmodyfikowanie `db_path` w TOML nie musi wystarczyć.

Katalog `/data` powinien znajdować się na trwałym nośniku, dostępnym niezależnie od cyklu życia kontenera. Przykładowo można zamontować katalog hosta w kontenerze jako bind mount.

```bash
export MDOCS_IMAGE=localhost/mdocs:0.1.0
export MDOCS_TOOLS_IMAGE=localhost/mdocs-tools:0.1.0
export DATA_DIR="$HOME/mdocs-tutorial/data"
```

Dostosuj `DATA_DIR` do rzeczywistej lokalizacji istniejącej bazy. Przykłady zakładają katalog przygotowany zgodnie z [tutorialem](TUTORIAL_pl.md#13-katalogi-testowe) i standardową ścieżkę bazy wewnątrz kontenera.

W systemie bez aktywnego SELinux można pominąć opcję montowania `:z` w przykładach.

### 1.1. Utworzenie schematu

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" db init
```

Przykładowa odpowiedź:

```text
/data/mdocs.sqlite3
```

Polecenie tworzy schemat nowej bazy, ustawia tryb WAL i zapisuje numer wersji schematu. Ponowne wywołanie nie kasuje istniejących danych. W przypadku istniejącej bazy program sprawdza zgodność wersji schematu; nie wykonuje automatycznych migracji.

`config init` służy wyłącznie do utworzenia pliku konfiguracyjnego, a nie do tworzenia tabel SQLite.

### 1.2. Pliki w katalogu danych

W czasie pracy programu można zaobserwować następujące pliki:

| Plik | Przeznaczenie |
| --- | --- |
| `config.toml` | Konfiguracja programu; nie jest częścią bazy SQLite. |
| `mdocs.sqlite3` | Główny plik bazy danych. |
| `mdocs.sqlite3-wal` | Write-Ahead Log — zapis zmienionych stron bazy, w tym zatwierdzonych transakcji, które mogą nie znajdować się jeszcze w pliku głównym. |
| `mdocs.sqlite3-shm` | Plik współdzielonej pamięci używany przez SQLite do koordynowania dostępu i obsługi indeksu WAL. |

Przykład z lokalnego testu (rozmiary w bajtach):

```text
   597  config.toml
 53248  mdocs.sqlite3
 32768  mdocs.sqlite3-shm
     0  mdocs.sqlite3-wal
```

Pliki pomocnicze mogą pojawiać się i znikać w zależności od działania SQLite i otwartych połączeń. WAL o rozmiarze zero nie oznacza uszkodzenia bazy. Nie usuwaj ręcznie plików WAL lub SHM ani nie przenoś osobno pliku głównego pracującej bazy.

```mermaid
flowchart LR
    A["Proces indeksowania<br/>zapis transakcji"] --> B[("mdocs.sqlite3-wal")]
    B -->|Checkpoint SQLite| C[("mdocs.sqlite3")]
    D["Odczyt CLI / MCP"] --> B
    D --> C
    E["mdocs.sqlite3-shm<br/>koordynacja dostępu"] -.-> A
    E -.-> D
```

Checkpoint to operacja SQLite przenosząca zatwierdzone zmiany z WAL do głównego pliku bazy. Nie jest to odpowiednik polecenia `mdocs db rebuild`.

## 2. Dostęp do bazy za pomocą SQLite

Polecenia w tej sekcji służą do diagnostyki **tylko do odczytu**. Do zarządzania bazą używaj w pierwszej kolejności CLI programu `mdocs`.

### 2.1. Dostęp z kontenera diagnostycznego

Wariant `mdocs-tools` ma taki sam entrypoint jak standardowy obraz, ale zawiera dodatkowe narzędzia diagnostyczne, w tym `sqlite3`, `curl`, `jq` i `strace`.

```bash
podman run --rm -it --network none \
  -v "$DATA_DIR:/data:z" \
  --entrypoint sqlite3 "$MDOCS_TOOLS_IMAGE" \
  -readonly /data/mdocs.sqlite3
```

- `--entrypoint sqlite3` zastępuje domyślne polecenie `mdocs` programem SQLite CLI.
- `-readonly` otwiera wskazaną bazę tylko do odczytu.
- `-it` umożliwia interaktywną pracę.
- Katalog danych pozostaje zamontowany w zwykłym trybie zapisu, ponieważ SQLite w trybie WAL może potrzebować dostępu do plików pomocniczych lub ich utworzenia. Ograniczenie zapisu dotyczy połączenia `sqlite3`, nie całego kontenera.

Alternatywnie można wejść do powłoki kontenera:

```bash
podman run --rm -it --network none \
  -v "$DATA_DIR:/data:z" \
  --entrypoint /bin/sh "$MDOCS_TOOLS_IMAGE"
```

Następnie wewnątrz kontenera:

```bash
ls -la /data
sqlite3 -readonly /data/mdocs.sqlite3
```

Jeżeli plik nie jest dostępny z hosta ze względu na mapowanie identyfikatorów użytkowników rootless Podman, użycie tego samego obrazu diagnostycznego i tego samego montowania co przy indeksowaniu pozwala uniknąć zmiany praw istniejących danych.

### 2.2. Odczyt z hosta

Jeśli na hoście masz zainstalowane narzędzie `sqlite3` i odpowiednie uprawnienia do plików bazy:

```bash
sqlite3 -readonly "$DATA_DIR/mdocs.sqlite3"
```

W interaktywnej sesji SQLite:

```text
.databases
.tables
.schema documents
.headers on
.mode column
```

Polecenia rozpoczynające się kropką są poleceniami powłoki SQLite CLI, a nie instrukcjami SQL. Nie dodawaj do nich średnika. Zapytania SQL kończy się średnikiem.

Oczekiwany zestaw tabel w `mdocs 0.1.0`:

```text
chunks              chunks_fts_data     documents
chunks_fts          chunks_fts_docsize  embeddings
chunks_fts_config   chunks_fts_idx      schema_version
```

Jeżeli `.tables` niczego nie zwraca:

1. Użyj `.databases`, aby sprawdzić pełną ścieżkę do otwartej bazy.
2. Upewnij się, że plik jest tym samym plikiem, który kontener widzi jako `/data/mdocs.sqlite3`.
3. Sprawdź efektywną konfigurację przez `mdocs config show` oraz zastosowane montowanie Podmana.
4. Sprawdź, czy baza została zainicjalizowana poleceniem `mdocs db init`. Nie inicjalizuj nieznanego pliku wyłącznie po to, aby pojawiły się tabele.
5. Jeżeli problem występuje tylko z hosta, sprawdź prawa dostępu do katalogu i plików WAL/SHM oraz wykonaj kontrolę z kontenera diagnostycznego.

Komunikat `r/o` w wyniku `.databases` oznacza połączenie tylko do odczytu. Nie świadczy o braku tabel.

Aby zakończyć sesję SQLite, wpisz `.quit`.

## 3. Schemat i relacje

```mermaid
erDiagram
    documents ||--o{ chunks : zawiera
    chunks ||--o{ embeddings : posiada
    documents {
        INTEGER id PK
        TEXT source
        TEXT uri
        TEXT title
        TEXT version
        INTEGER revision
        TEXT content_hash
        REAL mtime
        TEXT fetched_at
        INTEGER active
    }
    chunks {
        INTEGER id PK
        INTEGER doc_id FK
        INTEGER ordinal
        TEXT title
        TEXT heading
        TEXT text
    }
    embeddings {
        INTEGER chunk_id PK, FK
        TEXT model_key PK
        INTEGER dim
        BLOB vector
    }
```

Relacje pomiędzy głównymi tabelami:

- Jeden rekord `documents` odpowiada konkretnej rewizji dokumentu i może zawierać wiele chunków w tabeli `chunks`.
- Jeden chunk może mieć wiele embeddingów w tabeli `embeddings`, po jednym dla każdego klucza modelu.
- Klucze obce wiążą `chunks.doc_id` z `documents.id`, a `embeddings.chunk_id` z `chunks.id`.
- Relacje mają zdefiniowaną regułę `ON DELETE CASCADE`. Przy fizycznym usunięciu dokumentu, jeżeli obsługa kluczy obcych jest włączona dla danego połączenia, jego chunki i embeddingi zostaną również usunięte. `mdocs` włącza klucze obce w swoich połączeniach.

Tabele pomocnicze FTS5 nie są objęte powyższymi relacjami kluczy obcych. Indeks synchronizują wyzwalacze na tabeli `chunks`.

### 3.1. Zestawienie tabel

| Tabela | Rodzaj | Zawartość |
| --- | --- | --- |
| `documents` | Aplikacyjna | Metadane poszczególnych rewizji dokumentów. |
| `chunks` | Aplikacyjna | Tekst dokumentów podzielony na fragmenty. |
| `embeddings` | Aplikacyjna | Wektory chunków powiązane z konfiguracją konkretnego modelu. |
| `schema_version` | Aplikacyjna | Numer wersji schematu bazy. |
| `chunks_fts` | Wirtualna, FTS5 | Interfejs indeksu pełnotekstowego. |
| `chunks_fts_data` | Wewnętrzna FTS5 | Dane indeksu, w tym zakodowane segmenty oraz informacje zbiorcze. |
| `chunks_fts_idx` | Wewnętrzna FTS5 | Struktury pomagające odnajdywać dane segmentów indeksu. |
| `chunks_fts_docsize` | Wewnętrzna FTS5 | Informacje o liczbie tokenów w indeksowanych kolumnach poszczególnych rekordów. |
| `chunks_fts_config` | Wewnętrzna FTS5 | Ustawienia i metadane konfiguracyjne modułu FTS5. |

Tabel wewnętrznych FTS5 nie należy samodzielnie modyfikować. Ich implementacja należy do SQLite.

## 4. Tabele aplikacji

### 4.1. documents

Tabela zawiera jeden rekord dla każdej zapisanej rewizji dokumentu. Nie zawiera pełnej treści dokumentu — ta znajduje się w tabeli `chunks`.

| Kolumna | Typ SQLite | Znaczenie |
| --- | --- | --- |
| `id` | `INTEGER` | Klucz główny. W odpowiedziach wyszukiwania występuje jako `doc_id`. |
| `source` | `TEXT` | Przestrzeń nazw, np. `homelab`. |
| `uri` | `TEXT` | Adres dokumentu, np. `file:///docs/storage.txt` lub URL z kotwicą HTML. |
| `title` | `TEXT` | Tytuł ustalony podczas ekstrakcji. |
| `version` | `TEXT` | Dowolna etykieta wersji dokumentacji. Domyślna wartość to pusty ciąg. |
| `revision` | `INTEGER` | Numer kolejnej rewizji, od `1`, w ramach tej samej kombinacji `source`, `uri`, `version`. |
| `content_hash` | `TEXT` | Skrót SHA-256 tytułu, wyodrębnionego tekstu i wyniku chunkingu. |
| `mtime` | `REAL` | Czas modyfikacji pliku źródłowego jako znacznik Unix w sekundach, jeśli dostępny; w przeciwnym razie `NULL`. |
| `fetched_at` | `TEXT` | Czas ostatniego zapisu lub odświeżenia metadanych tej rewizji, w formacie ISO 8601 (UTC). |
| `active` | `INTEGER` | `1` — aktywna rewizja; `0` — nieaktywna. |

Wszystkie kolumny poza `mtime` i kluczem głównym nadawanym przez SQLite mają ograniczenie `NOT NULL`. Klucz główny jest typu `INTEGER PRIMARY KEY`.

Kombinacja `(source, uri, version, revision)` jest unikalna. Częściowy indeks unikalny `docs_active` wymusza, żeby dla danej kombinacji `(source, uri, version)` istniała najwyżej jedna aktywna rewizja. Po synchronizacji może nie być żadnej aktywnej rewizji.

### 4.2. chunks

Tabela zawiera tekst każdego zapisanego chunka oraz metadane potrzebne do wyszukiwania.

| Kolumna | Typ SQLite | Znaczenie |
| --- | --- | --- |
| `id` | `INTEGER` | Klucz główny chunka, w wynikach wyszukiwania jako `chunk_id`. |
| `doc_id` | `INTEGER` | Klucz obcy do konkretnej rewizji dokumentu. |
| `ordinal` | `INTEGER` | Kolejność chunka w ramach rewizji, liczona od `0`. |
| `title` | `TEXT` | Tytuł dokumentu, zapisany również na poziomie chunka dla indeksu FTS5 i embeddingów. |
| `heading` | `TEXT` | Hierarchia nagłówków, jeśli została rozpoznana. Może być pustym ciągiem. |
| `text` | `TEXT` | Pełny tekst chunka, nie tylko fragment widoczny jako `snippet` w wynikach. |

Każda para `(doc_id, ordinal)` jest unikalna. Wszystkie kolumny poza kluczem głównym nadawanym przez SQLite mają ograniczenie `NOT NULL`.

`ordinal` nie jest globalnie unikalny, a `id` chunka nie określa jego pozycji w dokumencie. Podczas pobierania dokumentu za pomocą `get_document` parametr `offset` wskazuje numer `ordinal`, a nie wartość `chunk_id`.

Nie istnieje osobna kolumna `active` w tej tabeli. Aktywność chunka wynika z wartości `documents.active` powiązanej rewizji.

### 4.3. embeddings

Tabela przechowuje wektory utworzone przez usługę embeddingową.

| Kolumna | Typ SQLite | Znaczenie |
| --- | --- | --- |
| `chunk_id` | `INTEGER` | Identyfikator chunka. |
| `model_key` | `TEXT` | Skrót SHA-256 pary pełnego adresu `embedding_url` i nazwy `embedding_model`, rozdzielonych znakiem NUL. |
| `dim` | `INTEGER` | Liczba wymiarów wektora. |
| `vector` | `BLOB` | Znormalizowany wektor liczb `float32` zapisany w kolejności little-endian. |

Klucz główny jest złożony z `(chunk_id, model_key)`. Wszystkie kolumny mają ograniczenie `NOT NULL`. Jednemu chunkowi może odpowiadać kilka wektorów, jeśli używano różnych endpointów lub nazw modeli.

```mermaid
flowchart LR
    A["Chunk<br/>id = 360"] --> B["model_key A<br/>dim = 1024"]
    A --> C["model_key B<br/>dim = 2560"]
    B --> D["BLOB<br/>4096 bajtów"]
    C --> E["BLOB<br/>10240 bajtów"]
```

Wymiary drugiego modelu na diagramie są przykładowe. Każda liczba `float32` zajmuje 4 bajty, zatem rozmiar samego wektora wynosi `dim × 4`. Nie uwzględnia to innych kolumn, indeksów i narzutu SQLite.

Nazwa modelu ani URL nie są przechowywane oddzielnie w tej tabeli. Sam skrót `model_key` nie pozwala odtworzyć tych wartości. Warto zachować konfigurację używaną do generowania embeddingów wraz z kopią bazy.

Wyszukiwanie wektorowe filtruje zapisane wektory według `model_key` i wymiaru wektora zapytania. Wektory historycznych rewizji pozostają zapisane, ale nie są wykorzystywane przez zwykłe wyszukiwanie.

### 4.4. schema_version

| Kolumna | Typ SQLite | Znaczenie |
| --- | --- | --- |
| `version` | `INTEGER` | Klucz główny określający wersję schematu bazy. |

```sql
SELECT version FROM schema_version;
```

W `mdocs 0.1.0` wynik powinien wynosić `1`. Jest to wersja struktury bazy, a nie wersja aplikacji ani etykieta wersji dokumentacji.

Nie zmieniaj tej wartości ręcznie, aby wymusić odczyt bazy utworzonej przez inną wersję aplikacji. Zmiana numeru nie przeprowadza migracji struktury tabel.

## 5. Indeks pełnotekstowy FTS5

FTS5 umożliwia wyszukiwanie słów w wielu dokumentach bez odczytywania każdego fragmentu tekstu osobno przez aplikację.

```mermaid
flowchart LR
    A[("chunks<br/>title, heading, text")] -->|INSERT / UPDATE / DELETE| B["Wyzwalacze SQLite"]
    B --> C[("chunks_fts<br/>indeks pełnotekstowy")]
    D["Zapytanie FTS5"] --> C
    C --> E["rowid + ranking BM25"]
    E --> F["JOIN chunks i documents"]
    F --> G["Wyniki aktywnych rewizji"]
```

Tabela wirtualna `chunks_fts` indeksuje pola `title`, `heading` i `text`. Wykorzystuje istniejącą tabelę `chunks` jako zewnętrzne źródło treści (external content), a jej `rowid` odpowiada `chunks.id`.

Schemat definicji tabeli:

```sql
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    title, heading, text,
    content='chunks',
    content_rowid='id',
    tokenize='porter unicode61'
);
```

Indeks zawiera wewnętrzne struktury potrzebne do wyszukiwania — nie jest niezależnym dokumentem ani drugą tabelą z pełną kopią źródłowego tekstu.

### 5.1. Automatyczna synchronizacja indeksu

| Wyzwalacz | Operacja na `chunks` | Działanie |
| --- | --- | --- |
| `chunks_ai` | `INSERT` | Dodaje nowe pola do indeksu FTS5. |
| `chunks_au` | `UPDATE` | Usuwa poprzednie dane indeksu i dodaje wartości po zmianie. |
| `chunks_ad` | `DELETE` | Usuwa dane usuniętego chunka z indeksu. |

Zapis dokumentu, jego chunków i aktualizacja FTS5 odbywają się w tej samej transakcji. Po prawidłowym indeksowaniu nie trzeba ręcznie przebudowywać FTS5.

Zmiana `documents.active` nie uruchamia tych wyzwalaczy, ponieważ dotyczy innej tabeli. Historyczny tekst nadal występuje w indeksie FTS5, lecz program odrzuca jego rekordy za pomocą filtra `active = 1`.

### 5.2. Przykład bezpośredniego wyszukiwania SQL

Poniższe zapytanie odtwarza podstawowy sposób wyszukiwania tekstowego w `mdocs`, łącznie z wagami BM25 dla tytułu, nagłówka i treści:

```sql
SELECT c.id AS chunk_id,
       c.doc_id,
       c.ordinal,
       d.title,
       -bm25(chunks_fts, 3.0, 2.0, 1.0) AS score,
       snippet(chunks_fts, 2, '[', ']', ' … ', 40) AS snippet
FROM chunks_fts
JOIN chunks c ON c.id = chunks_fts.rowid
JOIN documents d ON d.id = c.doc_id
WHERE chunks_fts MATCH '"RAIDZ2"'
  AND d.active = 1
  AND d.source = 'homelab'
  AND d.version = '1.0'
ORDER BY score DESC, c.id
LIMIT 3;
```

Bezpośredni SQL nie wykonuje przygotowania zapytania wejściowego tak jak CLI. W przykładzie samodzielnie podajemy poprawną składnię operatora `MATCH`. Wyniki nie obejmują wyszukiwania wektorowego, RRF ani rerankingu.

Więcej informacji o metodach wyszukiwania: [Architektura programu](ARCHITECTURE_pl.md#6-wyszukiwanie-tekstowe).

## 6. Wersje dokumentacji i rewizje

`version` jest dodatkową etykietą tekstową nadawaną przez administratora. `revision` jest wyliczanym automatycznie numerem kolejnego zapisu dokumentu w ramach tej etykiety, przestrzeni nazw i URI.

Wynik rzeczywistego testu dla dokumentu `storage.txt`:

| `id` | `source` | `version` | `revision` | `active` |
| --- | --- | --- | --- | --- |
| `1` | homelab | 1.0 | 1 | 0 |
| `91` | homelab | 1.0 | 2 | 1 |
| `92` | homelab | 2.0 | 1 | 1 |

Identyfikatory są charakterystyczne dla bazy testowej i mogą być inne w Twojej bazie.

```mermaid
flowchart LR
    A["version 1.0<br/>revision 1<br/>active = 1"] -->|Zmiana treści| B["revision 1<br/>active = 0"]
    A -->|Zmiana treści| C["revision 2<br/>active = 1"]
    C -->|Brak pliku podczas kompletnego lokalnego sync| D["revision 2<br/>active = 0"]
    D -->|Powrót identycznej treści| C
    D -->|Powrót zmienionej treści| E["revision 3<br/>active = 1"]
```

- Identyczny skrót najnowszej aktywnej rewizji: `unchanged`, bez kolejnego rekordu dokumentu.
- Inny skrót: `updated`, kolejna rewizja; poprzednia pozostaje w bazie jako nieaktywna.
- Nowy klucz dokumentu: `added`, pierwsza rewizja.
- Brak dokumentu podczas kompletnego lokalnego skanowania z `--sync`: `removed`, dezaktywacja bez fizycznego usunięcia.
- Ponowne odnalezienie najnowszej nieaktywnej rewizji o identycznym skrócie: `added`, reaktywacja istniejącego rekordu bez zwiększania numeru rewizji.

Wszystkie chunki dotychczasowych rewizji oraz ich wcześniej obliczone embeddingi pozostają w bazie.

Nieaktywna rewizja nie jest zwracana przez zwykłe wyszukiwanie, ale jej treść nadal można pobrać poleceniem `mdocs get` lub narzędziem MCP `get_document`. Narzędzie `document_history` umożliwia odczyt listy rewizji na podstawie identyfikatora dowolnej z nich.

## 7. Przykładowe zapytania diagnostyczne

Poniższe instrukcje SQL wykonuj w sesji `sqlite3 -readonly`. Są to niezależne przykłady, które można zastosować do własnej bazy po dostosowaniu przestrzeni nazw, wersji lub URI.

### 7.1. Liczniki bazy

Standardowe polecenie:

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" db stats
```

Wynik testu po zakończeniu indeksowania i generowania embeddingów:

```json
{
  "active_documents": 92,
  "revisions": 94,
  "chunks": 363,
  "embeddings": 362
}
```

| Licznik | Co liczy |
| --- | --- |
| `active_documents` | Rekordy `documents` z `active = 1`. |
| `revisions` | Wszystkie rekordy `documents`, również nieaktywne. |
| `chunks` | Wszystkie rekordy `chunks`, również należące do nieaktywnych rewizji. |
| `embeddings` | Wszystkie zapisane wektory, wszystkich modeli, również dla nieaktywnych rewizji. |

Odpowiednik SQL:

```sql
SELECT
    (SELECT COUNT(*) FROM documents WHERE active = 1) AS active_documents,
    (SELECT COUNT(*) FROM documents) AS revisions,
    (SELECT COUNT(*) FROM chunks) AS chunks,
    (SELECT COUNT(*) FROM embeddings) AS embeddings;
```

Wynik testowy oznacza, że w bazie znajdują się dwie nieaktywne rewizje (`94 - 92 = 2`). Nie można jednak na podstawie różnicy pomiędzy liczbą chunków i embeddingów stwierdzić, ilu aktywnym chunkom brakuje wektorów aktualnego modelu. Na te liczniki wpływają także historyczne rewizje i różne klucze modeli.

### 7.2. Przestrzenie nazw i wersje

```sql
SELECT source, version,
       COUNT(*) AS all_revisions,
       SUM(active) AS active_documents,
       COUNT(*) - SUM(active) AS inactive_revisions
FROM documents
GROUP BY source, version
ORDER BY source, version;
```

Zapytanie pokazuje także kombinacje `source` i `version`, w których nie pozostał żaden aktywny dokument. Standardowe `mdocs sources` oraz narzędzie MCP `list_sources` pokazują grupy aktywnych dokumentów.

### 7.3. Historia konkretnego dokumentu

```sql
SELECT id, revision, active, fetched_at
FROM documents
WHERE source = 'homelab'
  AND version = '1.0'
  AND uri = 'file:///docs/storage.txt'
ORDER BY revision DESC;
```

Przykładowy wynik identyfikatorów z testu:

```text
id  revision  active
--  --------  ------
91  2         1
1   1         0
```

Kolumnę `fetched_at` pominięto w powyższym skrócie wyniku. Konkretna data zależy od momentu indeksowania lub odświeżenia rekordu.

### 7.4. Liczba i rozmiar chunków dokumentu

```sql
SELECT d.id AS doc_id, d.title, d.revision,
       COUNT(c.id) AS chunk_count,
       SUM(LENGTH(c.text)) AS text_chars,
       MAX(LENGTH(c.text)) AS largest_chunk_chars
FROM documents d
JOIN chunks c ON c.doc_id = d.id
WHERE d.active = 1
  AND d.source = 'homelab'
GROUP BY d.id, d.title, d.revision
ORDER BY d.id;
```

Wartość `text_chars` opisuje zapisane fragmenty, nie rozmiar oryginalnego pliku ani liczbę tokenów modelu.

Odczyt kolejności i treści chunków konkretnej rewizji:

```sql
SELECT id AS chunk_id, ordinal, heading, text
FROM chunks
WHERE doc_id = 91
ORDER BY ordinal;
```

Zastąp `91` identyfikatorem istniejącej rewizji.

### 7.5. Embeddingi według klucza modelu

```sql
SELECT e.model_key, e.dim,
       COUNT(*) AS vectors,
       SUM(d.active) AS active_vectors,
       SUM(LENGTH(e.vector)) AS vector_bytes
FROM embeddings e
JOIN chunks c ON c.id = e.chunk_id
JOIN documents d ON d.id = c.doc_id
GROUP BY e.model_key, e.dim
ORDER BY e.model_key, e.dim;
```

Zapytanie pozwala ustalić, ile wektorów poszczególnych kluczy i wymiarów znajduje się w bazie oraz ile z nich należy do aktywnych rewizji. Nie informuje, czy za danym kluczem nadal działa ten sam model.

### 7.6. Brakujące embeddingi aktualnego modelu

Najpierw oblicz klucz modelu na podstawie **rzeczywistej konfiguracji**. Można to zrobić za pomocą Pythona na hoście lub w kontenerze. Przykład, używający nazwy testowanego modelu oraz przykładowego adresu:

```bash
python3 - <<'PY'
import hashlib
url = "https://ai.example.org/v1/embeddings"
model = "Qwen3-Embedding-0.6b"
print(hashlib.sha256(f"{url}\0{model}".encode()).hexdigest())
PY
```

Zastąp przykładowy adres i nazwę wartościami `embedding_url` i `embedding_model` odczytanymi z `mdocs config show`. Wielkość liter i cała ścieżka URL mają znaczenie.

Następnie wstaw uzyskany klucz w miejsce `TWOJ_KLUCZ_MODELU`:

```sql
SELECT COUNT(*) AS missing_embeddings
FROM chunks c
JOIN documents d ON d.id = c.doc_id
LEFT JOIN embeddings e ON e.chunk_id = c.id
    AND e.model_key = 'TWOJ_KLUCZ_MODELU'
WHERE d.active = 1 AND e.chunk_id IS NULL;
```

Wynik `0` oznacza, że każdy aktywny chunk ma zapisany rekord embeddingu dla danego klucza. Nie gwarantuje prawidłowego wymiaru, zgodności wag modelu ani dostępności endpointu.

Jeśli brakuje rekordów, uruchom `mdocs embed` z poprawną konfiguracją endpointu, klucza API i ewentualnego CA; szczegóły w [Konfiguracji](CONFIGURATION_pl.md#5-usługi-opcjonalne-tls-i-klucz-api).

## 8. Kopia zapasowa i odtwarzanie danych

### 8.1. Tworzenie kopii

`mdocs db backup` wykorzystuje mechanizm SQLite Backup API. Tworzy spójną kopię bazy, uwzględniając dane zatwierdzone w WAL.

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" \
  db backup /data/mdocs-backup-test.sqlite3
```

Plik docelowy nie może istnieć. Polecenie celowo nie nadpisuje wcześniejszych kopii.

```mermaid
flowchart LR
    A[("Działająca baza<br/>SQLite + WAL")] --> B["mdocs db backup<br/>SQLite Backup API"]
    B --> C[("Nowy plik kopii")]
    C --> D["Sprawdzenie spójności<br/>i wyszukiwania"]
    D --> E["Przeniesienie kopii<br/>na niezależny nośnik"]
    F["Konfiguracja TOML<br/>i dane środowiska"] --> E
```

Backup zawiera tabele, indeksy pełnotekstowe, embeddingi, metadane dokumentów i historię rewizji zapisaną w SQLite. Nie obejmuje pliku `config.toml`, zmiennych środowiskowych, certyfikatów CA, oryginalnych dokumentów ani konfiguracji zewnętrznych usług. Zabezpiecz potrzebne elementy osobno; klucze API przechowuj zgodnie z przyjętą polityką ochrony sekretów.

Kopia znajdująca się w tym samym katalogu i na tym samym nośniku co oryginał ułatwia diagnostykę, ale nie zabezpiecza przed awarią tego nośnika.

### 8.2. Sprawdzenie kopii

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" db stats
```

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" search \
  --source homelab --version 1.0 --mode keyword -- "RAIDZ2"
```

`MDOCS_DB_PATH` wskazuje plik kopii wewnątrz kontenera. Dzięki temu oryginalna baza pozostaje niezmieniona.

Przy braku równoczesnych aktualizacji liczniki powinny być jednakowe. W przeprowadzonym teście kopia zawierała 92 aktywne dokumenty, 94 rewizje, 363 chunki i 362 embeddingi. Wyszukiwanie `RAIDZ2` zwróciło oczekiwany fragment.

**Uwaga:** polecenia `db stats` oraz `search` mogą zainicjalizować nową bazę, jeżeli wskazany plik nie istnieje. Zawsze najpierw sprawdź istnienie pliku kopii, np. w kontenerze diagnostycznym. Sam poprawny JSON z licznikami nie jest dowodem, że otwarto właściwy backup.

### 8.3. Odtwarzanie bazy

W `mdocs 0.1.0` nie ma osobnego polecenia `db restore`. Najprościej przywrócić dane przez utworzenie nowej roboczej kopii ze zweryfikowanego backupu i wskazanie jej jako pliku bazy. Oryginał oraz sam backup pozostają wtedy zachowane.

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" db backup /data/mdocs-restored.sqlite3
```

Po sprawdzeniu nowego pliku za pomocą `db stats` i `search` (analogicznie do poprzedniego przykładu) można uruchomić oddzielny serwer MCP na odtworzonej bazie:

```bash
podman run --rm -i --network none \
  -v "$DATA_DIR:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-restored.sqlite3 \
  "$MDOCS_IMAGE" serve --transport stdio
```

Przykład uruchamia transport STDIO przeznaczony do obsługi przez klienta MCP, a nie interaktywną powłokę SQL. Wyszukiwanie tekstowe nie wymaga sieci. Wyszukiwanie hybrydowe i reranking wymagają odpowiedniej konfiguracji usług oraz łączności.

Przed przełączeniem wdrożenia na odtworzoną bazę zatrzymaj poprzednie procesy korzystające z oryginału, zaktualizuj ich konfigurację tak, aby wszystkie używały tego samego pliku, i sprawdź działanie serwera. Nie zastępuj głównego pliku działającej bazy innym plikiem.

Kopiowanie z innego nośnika powinno odbywać się na zamkniętym, samodzielnym pliku kopii, bez współbieżnych zapisów do niego. Odtwarzana baza musi mieć prawidłowe uprawnienia dla użytkownika kontenera.

## 9. Odbudowa indeksu i sprawdzanie spójności

### 9.1. Odbudowa FTS5

`mdocs db rebuild` ponownie buduje indeks FTS5 na podstawie zawartości tabeli `chunks`. Zgodnie z kodem `mdocs 0.1.0` wykonuje polecenie specjalne FTS5:

```sql
INSERT INTO chunks_fts(chunks_fts) VALUES('rebuild');
```

Do wykonania operacji używaj CLI programu, nie ręcznej modyfikacji tabel. Przykład na kopii bazy:

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" db rebuild
```

Oczekiwany komunikat:

```text
FTS5 rebuilt
```

| Kiedy stosować | Kiedy nie jest potrzebna |
| --- | --- |
| Zdiagnozowana niespójność FTS5 względem tabeli `chunks`. | Poprawne indeksowanie dokumentów. |
| Naprawa lub migracja wymagająca odtworzenia indeksu. | Poprawna synchronizacja `--sync`. |
| Kontrolowana diagnostyka na kopii bazy. | Generowanie embeddingów lub zmiana ich modelu. |
| | Poprawnie wykonany backup lub odtworzenie spójnej kopii. |

Odbudowa FTS5 nie pobiera ponownie dokumentów, nie zmienia podziału na chunki, nie generuje embeddingów, nie usuwa nieaktywnych rewizji i nie naprawia dowolnego uszkodzenia całego pliku SQLite.

W lokalnym teście wykonaliśmy wyszukiwanie `RAIDZ2` na kopii przed i po `db rebuild`. Wyniki były identyczne, co jest oczekiwane dla poprawnie działającego indeksu.

### 9.2. Kontrola struktury i relacji

W sesji `sqlite3 -readonly`, najlepiej na kopii:

```sql
PRAGMA integrity_check;
PRAGMA foreign_key_check;
```

- `integrity_check` powinien zwrócić `ok`, jeśli SQLite nie stwierdza problemów sprawdzanych przez tę operację.
- `foreign_key_check` powinien zwrócić pusty wynik, jeśli nie ma naruszeń zdefiniowanych kluczy obcych.

Kontrole te nie gwarantują, że cała dokumentacja została poprawnie zaindeksowana, że embeddingi odpowiadają bieżącemu modelowi ani że zewnętrzny indeks FTS5 odpowiada treści tabeli `chunks`.

FTS5 posiada dodatkowe polecenie sprawdzające zgodność indeksu z zewnętrzną tabelą treści. Jest to polecenie specjalne SQLite wymagające połączenia umożliwiającego zapis, dlatego wykonuj je **wyłącznie na przeznaczonej do diagnostyki kopii**, nie w powłoce `-readonly`:

```sql
INSERT INTO chunks_fts(chunks_fts, rank)
VALUES('integrity-check', 1);
```

Brak błędu oznacza pozytywny wynik tej kontroli. Jeżeli kontrola zgłosi problem, zachowaj kopię oryginału i ustal zakres niespójności przed ewentualną odbudową FTS5.

## 10. Współbieżność i rozmiar bazy

### 10.1. Dostęp równoczesny

Serwer MCP oraz oddzielny proces indeksowania mogą korzystać z jednej bazy SQLite. Tryb WAL pozwala czytelnikom odczytywać zatwierdzony stan w trakcie zapisywania kolejnego dokumentu.

```mermaid
sequenceDiagram
    participant I as Indeksator
    participant D as SQLite
    participant M as Serwer MCP
    I->>D: Zapis rozpoczęty
    M->>D: Zapytanie o dokument
    D-->>M: Ostatnia zatwierdzona rewizja
    I->>D: COMMIT
    M->>D: Kolejne zapytanie
    D-->>M: Nowa aktywna rewizja
```

SQLite dopuszcza jednego zapisującego naraz. `mdocs` używa `PRAGMA busy_timeout=30000` i czasu oczekiwania na połączeniu SQLite wynoszącego 30 sekund. Nie oznacza to gwarancji zakończenia każdej operacji w ciągu 30 sekund.

Uruchamiaj zadania administracyjne kolejno, szczególnie zadania synchronizacji tej samej przestrzeni nazw i wersji. Nie umieszczaj działającej bazy WAL na współdzielonym przez różne hosty systemie plików sieciowych; procesy powinny korzystać z lokalnego systemu plików zapewniającego mechanizmy blokad wymagane przez SQLite.

### 10.2. Dlaczego plik bazy rośnie?

- Kolejne dokumenty tworzą nowe chunki oraz rekordy indeksu FTS5.
- Kolejne rewizje pozostawiają poprzednie w bazie.
- Każdy nowy klucz modelu embeddingowego może dodać kolejny wektor do każdego aktywnego chunka.
- Automatyczna dezaktywacja dokumentów nie zwalnia pamięci zajmowanej przez ich rekordy ani indeks.

```sql
PRAGMA page_size;
PRAGMA page_count;
PRAGMA freelist_count;
```

Rozmiar strony i liczba stron pozwalają oszacować rozmiar logiczny głównej bazy. `freelist_count` informuje o liczbie stron dostępnych do ponownego użycia. Nie uwzględnia automatycznie wszystkich danych w plikach pomocniczych WAL i SHM.

SQLite posiada polecenie `VACUUM`, które może skompaktować bazę po fizycznym usunięciu danych. Nie usuwa jednak rewizji tylko dlatego, że są oznaczone jako nieaktywne. W `mdocs 0.1.0` nie ma dedykowanego polecenia CLI do kompaktowania; takie czynności konserwacyjne wymagają odrębnego planu, kopii zapasowej i miejsca na dysku.

## 11. Zakres operacji administracyjnych w wersji 0.1.0

| Polecenie | Zmiana dokonywana w bazie |
| --- | --- |
| `mdocs db init` | Inicjalizacja schematu lub sprawdzenie jego wersji. |
| `mdocs db stats` | Odczyt liczników; inicjalizuje bazę, jeśli nie istnieje. |
| `mdocs db backup` | Tworzenie nowego pliku kopii. |
| `mdocs db rebuild` | Odbudowa FTS5 z zapisanych chunków. |
| `mdocs index` | Dodawanie, aktualizowanie lub odświeżanie rewizji. |
| `mdocs index --sync` | Dodatkowo dezaktywacja brakujących dokumentów po kompletnym skanowaniu lokalnym. |
| `mdocs embed` | Uzupełnianie brakujących embeddingów aktywnych chunków dla bieżącego klucza modelu. |

Nie ma jeszcze dedykowanych poleceń do fizycznego usuwania przestrzeni nazw, usuwania nieaktywnych rewizji ani wymuszonej wymiany wszystkich embeddingów danego klucza modelu.

Nie traktuj ręcznego kasowania rekordów SQL jako standardowego sposobu zarządzania indeksem. Może ono naruszyć historię rewizji, unieważnić zapisane identyfikatory dokumentów lub pozostawić osierocone rekordy, jeśli klucze obce nie są włączone. Obsługa takich operacji jest przedmiotem przyszłego rozwoju.

Więcej informacji: [Dokumentacja CLI](CLI-REFERENCE_pl.md), [Rozwiązywanie problemów](TROUBLESHOOTING_pl.md), [Mapa rozwoju](ROADMAP_pl.md).

---

[Powrót do README](../README_pl.md)
