[Powrót do README](../README_pl.md)

# Tutorial — pierwsze uruchomienie i testowanie mdocs 0.1.1

Ten tutorial prowadzi od pustej bazy SQLite do działającego serwera MCP. Każdy etap zawiera polecenia, objaśnienia parametrów oraz kryteria pozwalające samodzielnie ocenić wynik. Możesz poprzestać na wyszukiwaniu lokalnym albo rozszerzyć konfigurację o Apache Tika, embeddingi i reranking.

Przykłady opracowano na podstawie rzeczywistych testów mdocs 0.1.1 przeprowadzonych 26 grudnia 2026 r. na Linux z rootless Podmanem. Wykonuj etapy w podanej kolejności na nowej bazie. Wyniki dotyczą pierwszego wykonania; powtórzenie importu albo kontynuacja na wcześniej używanej bazie zmieni liczniki. Zrzuty MCP Inspectora pochodzą z tych testów. W tutorialu używamy osobnej bazy i odtwarzalnych danych, więc wyświetlane identyfikatory, punktacja, liczba chunków z dokumentacji zewnętrznej i czasy odpowiedzi mogą się różnić od wyników na zrzutach.

## Spis treści

- [1. Przygotowanie środowiska](#1-przygotowanie-środowiska)
- [2. Pierwsze indeksowanie i wyszukiwanie](#2-pierwsze-indeksowanie-i-wyszukiwanie)
- [3. Podgląd bazy SQLite](#3-podgląd-bazy-sqlite)
- [4. Indeksowanie pojedynczej strony WWW](#4-indeksowanie-pojedynczej-strony-www)
- [5. Dokumentacja Sphinx](#5-dokumentacja-sphinx)
- [6. Indeksowanie archiwów](#6-indeksowanie-archiwów)
- [7. PDF i Office przez Apache Tika](#7-pdf-i-office-przez-apache-tika)
- [8. Rewizje, synchronizacja i wersje](#8-rewizje-synchronizacja-i-wersje)
- [9. Wyszukiwanie semantyczne i reranking](#9-wyszukiwanie-semantyczne-i-reranking)
- [10. Kopia zapasowa i przebudowa FTS5](#10-kopia-zapasowa-i-przebudowa-fts5)
- [11. Testy MCP Inspector — STDIO](#11-testy-mcp-inspector--stdio)
- [12. Testy MCP Inspector — Streamable HTTP](#12-testy-mcp-inspector--streamable-http)
- [13. Podsumowanie](#13-podsumowanie)

```mermaid
flowchart LR
    A["1–3<br/>Lokalna baza<br/>i BM25"] --> B["4–8<br/>WWW · archiwa · Tika<br/>Rewizje i synchronizacja"]
    B --> C["9<br/>Embeddingi<br/>i reranking (opc.)"]
    C --> D["10–12<br/>Backup · MCP Inspector<br/>STDIO / HTTP"]
    B -->|Bez modeli| D
```

## 1. Przygotowanie środowiska

### 1.1. Wymagania

- Linux, Bash i działający rootless Podman.
- Kod projektu mdocs 0.1.1 z plikiem `Containerfile` lub już zbudowany obraz w lokalnym magazynie. Opcjonalny obraz diagnostyczny buduje się na podstawie dostarczonego `Containerfile-tools`.
- `tar`, `zip` lub odpowiednie narzędzie do tworzenia archiwów; `curl` i `jq` do diagnostyki HTTP.
- Opcjonalnie: Apache Tika, endpoint embeddingowy zgodny z OpenAI API i endpoint rerankingowy zgodny z Cohere API.
- Do testów w MCP Inspector: Node.js, npm/npx i przeglądarka, najlepiej uruchamiana lokalnie na tym samym hoście.

Podstawowe testy nie wymagają internetu (po zbudowaniu obrazu) ani usług AI. W przypadku WWW, Sphinx, Tika i usług modelowych potrzebna jest łączność z odpowiednimi hostami. Instalację Inspectora wykonuje się osobno.

### 1.2. Zbudowanie obrazu i sprawdzenie wersji

W katalogu repozytorium:

```bash
podman build -f Containerfile -t localhost/mdocs:0.1.1 .
podman images | grep mdocs
podman run --rm --network none localhost/mdocs:0.1.1 --version
podman run --rm --network none localhost/mdocs:0.1.1 --help
```

Jeżeli obraz jest już zbudowany, pomiń pierwsze polecenie. Oczekiwana wersja: `0.1.1`.

`--version` użyte bezpośrednio po nazwie obrazu wyświetla wersję programu. Ten sam przełącznik użyty **po poleceniu** `index` lub `search` ma inne znaczenie — etykiety wersji dokumentacji.

### 1.3. Katalogi testowe

Pracuj na świeżym katalogu, nie na bazie produkcyjnej. Wszystkie polecenia w tutorialu wykonuj jako ten sam użytkownik rootless Podman. Jeżeli katalog już zawiera dane, wybierz nową ścieżkę przed kontynuowaniem.

```bash
export MDOCS_IMAGE=localhost/mdocs:0.1.1
export TEST_DIR="$HOME/mdocs-tutorial"

mkdir -p "$TEST_DIR"/{data,docs,archives,binary}
chmod 755 "$TEST_DIR"/{docs,archives,binary}
podman unshare chown 10001:10001 "$TEST_DIR/data"
```

| Katalog na hoście | Ścieżka w kontenerze | Zawartość |
| --- | --- | --- |
| `$TEST_DIR/data` | `/data` | Trwała baza SQLite i konfiguracja |
| `$TEST_DIR/docs` | `/docs` | Lokalne dokumenty tekstowe |
| `$TEST_DIR/archives` | `/archives` | Archiwa ZIP i TAR.GZ |
| `$TEST_DIR/binary` | `/binary` | PDF, DOCX, XLSX, PPTX |

Obraz uruchamia mdocs jako użytkownik o UID/GID 10001 wewnątrz kontenera. `podman unshare chown` przypisuje prawa katalogu danych zgodnie z mapowaniem identyfikatorów rootless Podman. Na hoście mogą być widoczne inne numery właściciela. Nie zmieniaj praw całego katalogu domowego i nie uruchamiaj kontenera jako root tylko w celu obejścia problemu z uprawnieniami.

### 1.4. Inicjalizacja

```bash
podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" "$MDOCS_IMAGE" config init

podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" "$MDOCS_IMAGE" db init

podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" "$MDOCS_IMAGE" db stats
```

Oczekiwane ścieżki: `/data/config.toml`, `/data/mdocs.sqlite3`.

```json
{
  "active_documents": 0,
  "revisions": 0,
  "chunks": 0,
  "embeddings": 0
}
```

- `config init` — tworzy przykładowy TOML. Nie nadpisuje istniejącego pliku.
- `db init` — tworzy schemat bazy i włącza tryb WAL.
- `db stats` — pokazuje liczniki danych; aktywne dokumenty to tylko bieżące rewizje, natomiast pozostałe liczniki obejmują również zachowaną historię.

W opcjach Podmana `--rm` usuwa kontener po zakończeniu polecenia, a nie dane bind mount. `--network none` izoluje kontener od sieci. `:ro` oznacza montowanie tylko do odczytu, `:z` ustawia współdzieloną etykietę SELinux. Baza musi pozostawać zapisywalna, także podczas pracy serwera. Kilka kontenerów korzysta z tej samej bazy, dlatego przy aktywnym SELinux używamy wspólnej etykiety `:z`, a nie prywatnej `:Z`.

**Uwaga dotycząca SELinux:** mechanizm ten jest typowy m.in. dla Fedory i RHEL, ale jego dostępność nie jest ograniczona do tej rodziny dystrybucji. Jeżeli na Twoim hoście SELinux nie jest aktywny, możesz pominąć `:z` we wszystkich przykładach. Zmień wtedy np. `/data:z` na `/data`, a `/docs:ro,z` na `/docs:ro`. Nie usuwaj `:ro` z montowań przeznaczonych tylko do odczytu. Jeżeli polecenie `getenforce` jest dostępne, pozwala sprawdzić tryb SELinux. Więcej: [dokumentacja opcji montowania Podmana](https://docs.podman.io/en/latest/markdown/podman-run.1.html).

### 1.5. Skróty poleceń używane w tutorialu

Zdefiniuj poniższe funkcje w aktywnym terminalu Bash. Nie są częścią mdocs — pozwalają uniknąć powtarzania poleceń Podmana.

```bash
NET_ARGS=()
CA_ARGS=()

mdocs_local() {
  podman run --rm --network none \
    -v "$TEST_DIR/data:/data:z" \
    -v "$TEST_DIR/docs:/docs:ro,z" \
    -v "$TEST_DIR/archives:/archives:ro,z" \
    -v "$TEST_DIR/binary:/binary:ro,z" \
    -e MDOCS_TIKA_URL \
    "$MDOCS_IMAGE" "$@"
}

mdocs_net() {
  podman run --rm "${NET_ARGS[@]}" \
    -v "$TEST_DIR/data:/data:z" \
    -v "$TEST_DIR/docs:/docs:ro,z" \
    -v "$TEST_DIR/archives:/archives:ro,z" \
    -v "$TEST_DIR/binary:/binary:ro,z" \
    -e MDOCS_TIKA_URL "${CA_ARGS[@]}" \
    "$MDOCS_IMAGE" "$@"
}
```

Pierwsza funkcja blokuje sieć, druga domyślnie korzysta ze standardowej sieci kontenera. Puste tablice `NET_ARGS` i `CA_ARGS` pozwolą później opcjonalnie wskazać osobną sieć Podmana oraz zamontować certyfikaty CA. Opcja `-e MDOCS_TIKA_URL` przekazuje wartość tej zmiennej z powłoki hosta, jeśli została ustawiona; wykorzystamy ją w rozdziale 7. Wszystkie argumenty po nazwie funkcji trafiają do mdocs w niezmienionej postaci. W nowej sesji terminala trzeba odtworzyć zmienne i funkcje, jeśli będą potrzebne.

```bash
mdocs_local config show
mdocs_local index --help
mdocs_local search --help
```

`config show` pokazuje efektywną konfigurację, maskując niepusty klucz API. W mdocs 0.1.1 plik przykładowy zawiera konkretne domyślne adresy usług z pierwotnego środowiska developerskiego; dostosuj je do własnej infrastruktury przed użyciem. Samo ich istnienie nie włącza wyszukiwania semantycznego ani rerankingu.

## 2. Pierwsze indeksowanie i wyszukiwanie

### 2.1. Dwa lokalne dokumenty

```bash
cat > "$TEST_DIR/docs/storage.txt" <<'TXT'
TrueNAS SCALE manages persistent storage.

The HDD pool uses RAIDZ2 redundancy.
The NVMe pool provides storage for applications.
TXT

cat > "$TEST_DIR/docs/vyos.md" <<'MD'
# VyOS Firewall

## Backend network

The example backend network uses subnet 192.0.2.0/24.
The firewall zone is named ai-backend.

## MCP access

LiteLLM connects to MCP servers over the backend network.
MD

chmod 644 "$TEST_DIR/docs/"{storage.txt,vyos.md}
```

Pliki zawierają fikcyjne dane demonstracyjne, oparte na strukturze dokumentów z testów. Nie są instrukcją konfiguracji rzeczywistej sieci.

### 2.2. Indeksowanie katalogu

```bash
mdocs_local index /docs --source homelab --version 1.0
```

| Element mdocs | Znaczenie |
| --- | --- |
| `index /docs` | Zaindeksuj pliki w katalogu widocznym wewnątrz kontenera. |
| `--source homelab` | Przypisz je do logicznej przestrzeni nazw `homelab` w SQLite. |
| `--version 1.0` | Nadaj im dodatkową etykietę tekstową, używaną także jako filtr. |
| `--kind auto` | Domyślny tryb: dla ścieżki lokalnej wybiera odczyt plików, dla URL — tryb web. Nie trzeba podawać go jawnie. |

```json
{
  "source": "homelab",
  "version": "1.0",
  "added": 2,
  "updated": 0,
  "unchanged": 0,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

| Pole | Interpretacja |
| --- | --- |
| `added` | Nowe dokumenty lub ponownie aktywowane ostatnie identyczne rewizje |
| `updated` | Dokumenty, dla których zapisano kolejną rewizję |
| `unchanged` | Dokumenty z identycznym hashem indeksowanej treści |
| `removed` | Dokumenty zdezaktywowane przez synchronizację |
| `errors` | Zarejestrowane błędy odczytu, pobierania lub ekstrakcji |
| `complete` | Czy skan zakończył się bez błędów i bez niewykorzystanej kolejki WWW spowodowanej limitem stron |

`complete: true` oznacza pomyślne zakończenie indeksowania w zadanym zakresie źródła. Nie potwierdza pobrania treści znajdujących się poza tym zakresem. `complete: false` może oznaczać użyteczny, ale niepełny indeks; zapisane wcześniej dokumenty nie są automatycznie wycofywane.

```bash
mdocs_local db stats
```

```json
{
  "active_documents": 2,
  "revisions": 2,
  "chunks": 4,
  "embeddings": 0
}
```

### 2.3. Czym są przestrzeń nazw, version i chunk?

- `source` to logiczna przestrzeń nazw, pozwalająca grupować spokrewnione dokumenty. Nie tworzy osobnej bazy i nie ogranicza uprawnień użytkowników.
- `version` jest dodatkową dowolną etykietą tekstową do 128 znaków. Może oznaczać wersję oprogramowania, np. `3.13`, albo nazwę snapshota, np. `stable` lub `snapshot-2026-01`. mdocs nie interpretuje jej jako liczby i nie wybiera automatycznie najnowszej wersji.
  - Jeśli pominiesz `--version` podczas indeksowania jawnie wskazanego pliku, katalogu lub URL, mdocs zapisze pusty ciąg znaków (`""`). Dokument nie będzie miał przypisanej etykiety wersji.
  - Jeśli pominiesz `--version` podczas wyszukiwania, mdocs nie zastosuje filtra wersji i przeszuka aktywne dokumenty ze wszystkimi wartościami `version`, w tym dokumenty bez etykiety.
  - Jeśli podasz `--version` podczas wyszukiwania, mdocs ograniczy wyniki do dokumentów z dokładnie taką wartością. Jawne `--version ""` wyszuka tylko dokumenty bez etykiety.
  - Dla źródła zdefiniowanego w konfiguracji i indeksowanego bez jawnej lokalizacji używana jest jego skonfigurowana wartość `version`.
- `chunk` to przygotowany **przed wyszukiwaniem** fragment dokumentu. `snippet` to skrócony wycinek chunka zwracany w wynikach wyszukiwania. To nie jest to samo.

```mermaid
flowchart LR
    A["Dokument Markdown"]
    B["# VyOS Firewall<br/>ordinal 0"]
    C["## Backend network<br/>ordinal 1"]
    D["## MCP access<br/>ordinal 2"]
    E["Zapytanie: firewall"]
    F["Ranking chunków<br/>i krótkie snippety"]
    A --> B
    A --> C
    A --> D
    B --> F
    C --> F
    D --> F
    E --> F
```

`ordinal` to numer kolejnego chunka w dokumencie, liczony od zera.

mdocs 0.1.1 dzieli dokumenty Markdown przy każdym rozpoznanym nagłówku ATX od `#` do `######`, także gdy sekcja jest krótka. Nagłówek zostaje w treści, a metadane `heading` zawierają pełną ścieżkę nazw nadrzędnych, np. `VyOS Firewall / Backend network`. Nagłówki w rozpoznanych blokach kodu są pomijane jako granice sekcji.

Dłuższe sekcje i zwykły tekst są dzielone dalej do maksymalnego rozmiaru `chunk_chars` (domyślnie 3600 znaków), preferując granice wierszy lub słów. Nie ma overlapu, minimalnego rozmiaru ani konfigurowalnego maksymalnego poziomu nagłówka. Dlatego sam nagłówek bez treści może stać się osobnym chunkiem.

### 2.4. Wyszukiwanie pełnotekstowe

```bash
mdocs_local search --source homelab --version 1.0 \
  --mode keyword --limit 3 -- "RAIDZ2"
```

- `--source`, `--version` — ograniczają obszar wyszukiwania. Pominięcie filtra obejmuje wszystkie jego wartości.
- `--mode keyword` — używa SQLite FTS5 i rankingu BM25, bez zapytań do modelu.
- `--limit 3` — zwróć maksymalnie trzy wyniki, nie trzy dokumenty; mogą pochodzić z jednego dokumentu.
- `--` — kończy interpretowanie argumentów jako przełączników CLI. W mdocs 0.1.1 zalecamy umieszczanie frazy na końcu po tym separatorze.

W nowo utworzonej bazie znajdują się dwa dokumenty, ale tylko `storage.txt` zawiera szukaną frazę. Oczekujemy zatem jednego trafienia (identyfikatory i punktacja zależą od zawartości bazy):

```json
{
  "results": [
    {
      "chunk_id": 1,
      "doc_id": 1,
      "ordinal": 0,
      "title": "storage.txt",
      "heading": "",
      "source": "homelab",
      "uri": "file:///docs/storage.txt",
      "version": "1.0",
      "revision": 1,
      "snippet": "TrueNAS SCALE manages persistent storage.\n\nThe HDD pool uses [RAIDZ2] redundancy.\nThe NVMe pool provides storage for applications.",
      "score": 0.795422481,
      "method": "bm25"
    }
  ],
  "truncated": false,
  "returned": 1
}
```

| Pole | Znaczenie |
| --- | --- |
| `chunk_id` | Globalny identyfikator fragmentu |
| `doc_id` | Identyfikator konkretnej rewizji dokumentu, używany przez `get` |
| `ordinal` | Pozycja chunka w rewizji, od zera |
| `title`, `heading` | Tytuł dokumentu i kontekst sekcji |
| `uri` | Adres źródłowy, w przypadku pliku — ścieżka wewnątrz kontenera |
| `revision` | Automatyczny numer zmiany dokumentu |
| `snippet` | Krótki wycinek; nawiasy kwadratowe wyróżniają słowa dopasowane przez FTS5 |
| `score` | Punktacja zależna od metody i indeksu, nie prawdopodobieństwo |
| `method` | Metoda rankingu użyta do wyniku |
| `returned` | Liczba zwróconych wyników |
| `truncated` | Czy ograniczono odpowiedź ze względu na budżet rozmiaru; nie informuje o wszystkich trafieniach w bazie |

BM25 uwzględnia tytuł, nagłówek i tekst. Dlatego zapytanie o `firewall` odnajdzie także sekcję, w której sam tekst nie zawiera tego słowa, ale występuje ono w tytule albo ścieżce nagłówka.

### 2.5. Pobranie dokumentu

Zapisz identyfikator zwrócony przez wyszukiwanie:

```bash
STORAGE_ID=$(mdocs_local search --source homelab --version 1.0 \
  --mode keyword --limit 1 -- "RAIDZ2" | jq -r '.results[0].doc_id')

mdocs_local get "$STORAGE_ID" --offset 0 --max-chunks 1
```

`get` zwraca metadane dokumentu i pełną treść wybranego chunka, a nie tylko snippet. `--offset 0` rozpoczyna od pierwszego chunka, `--max-chunks 1` ogranicza wynik do jednego; `--char-offset` pozwala wznowić odczyt wewnątrz chunka. W kolejnych wywołaniach używaj wartości `next_offset` i `next_char_offset` zwróconych przez program.

Jeżeli dla `get` wynik ma `truncated: false` i `next_offset: null`, nie ma dalszych chunków do odczytania od wskazanej pozycji. Nie oznacza to automatycznie, że każdy dokument z wyniku `search` zawiera tylko jeden chunk.

```bash
mdocs_local sources
```

`sources` pokazuje istniejące aktywne kombinacje przestrzeni nazw i wersji oraz liczbę dokumentów w każdej z nich.

## 3. Podgląd bazy SQLite

### 3.1. Obraz diagnostyczny

Jeżeli dysponujesz wariantem `localhost/mdocs-tools:0.1.1` z doinstalowanymi `sqlite3`, `curl`, `jq` i `strace`, możesz użyć go do diagnostyki. Ma ten sam entrypoint co zwykły obraz. W standardowym obrazie bazowym `python:3.12-slim` dostępna jest powłoka `/bin/sh`; nie zakładaj obecności wszystkich narzędzi diagnostycznych.

Repozytorium dostarcza plik `Containerfile-tools` obok głównego `Containerfile`. Zawiera on konfigurację potrzebną do zbudowania wariantu diagnostycznego. Nie musisz samodzielnie przygotowywać dodatkowego Containerfile.

```bash
podman run --rm -it --network none \
  -v "$TEST_DIR/data:/data:z" \
  --entrypoint /bin/sh localhost/mdocs-tools:0.1.1
```

Wewnątrz kontenera:

```bash
ls -la /data
sqlite3 -readonly /data/mdocs.sqlite3
```

W interfejsie SQLite wykonaj:

```sql
.databases
.tables
.schema documents
.schema chunks
.headers on
.mode column
SELECT id, source, version, revision, active, title FROM documents;
SELECT id, doc_id, ordinal, heading, length(text) AS chars FROM chunks;
.quit
```

Polecenia rozpoczynające się kropką to polecenia powłoki SQLite, bez średnika. Zapytania SQL kończą się średnikiem. Jeżeli `.tables` niczego nie pokazuje, sprawdź wynik `.databases`, rzeczywistą ścieżkę do pliku, jego rozmiar i czy `db init` wykonano dla tej samej bazy. Upewnij się, że plik `-wal` i `-shm`, jeśli istnieją, są dostępne w tym samym katalogu.

Alternatywnie otwórz bazę bezpośrednio na hoście poleceniem `sqlite3 -readonly "$TEST_DIR/data/mdocs.sqlite3"`, o ile masz odpowiednie uprawnienia. Bezpieczniej diagnozować ją wewnątrz kontenera z takim samym mapowaniem UID jak mdocs.

### 3.2. Tabele

| Tabela | Zawartość |
| --- | --- |
| `schema_version` | Wersja schematu SQLite (nie wersja aplikacji ani dokumentacji) |
| `documents` | Metadane każdej rewizji, URI, source, version, hash, status active i czas przetworzenia |
| `chunks` | Treść fragmentów, ich kolejność, tytuł i ścieżka nagłówków |
| `chunks_fts` | Wirtualna tabela FTS5 udostępniająca wyszukiwanie i ranking BM25 |
| `chunks_fts_data` | Wewnętrzne dane indeksu FTS5 |
| `chunks_fts_idx` | Wewnętrzny indeks segmentów FTS5 |
| `chunks_fts_docsize` | Informacje o liczbie tokenów w kolumnach dokumentów FTS5 |
| `chunks_fts_config` | Wewnętrzne ustawienia FTS5 |
| `embeddings` | Wektory BLOB, ich wymiary, identyfikator chunka i klucz modelu |

Nie modyfikuj tych tabel ręcznie podczas tutorialu. FTS5 jest synchronizowany automatycznie przez triggery SQLite.

```mermaid
erDiagram
    documents ||--o{ chunks : contains
    chunks ||--o{ embeddings : has
    chunks ||--|| chunks_fts : indexes
    documents {
        int id PK
        string source
        string uri
        string version
        int revision
        int active
    }
    chunks {
        int id PK
        int doc_id FK
        int ordinal
        string heading
        string text
    }
    embeddings {
        int chunk_id FK
        string model_key
        int dim
        blob vector
    }
```

Diagram pokazuje zależności logiczne, nie wszystkie kolumny schematu. `chunks_fts` jest indeksem powiązanym z tabelą chunków, a nie osobną kopią nadrzędnych dokumentów.

SQLite w tym projekcie działa w trybie Write-Ahead Logging (WAL). Plik `mdocs.sqlite3-wal` przechowuje zapisy przed przeniesieniem ich do pliku głównego, a `mdocs.sqlite3-shm` służy do koordynacji procesów. Ich obecność — w tym WAL o rozmiarze zero — nie jest błędem. Nie usuwaj ich podczas pracy bazy. Na potrzeby backupu użyj `db backup`.

## 4. Indeksowanie pojedynczej strony WWW

### 4.1. Pobranie jednej strony

Zaczynamy od dokumentacji biblioteki `pathlib` w Pythonie 3.13. Wymagana jest łączność kontenera z `docs.python.org`. Zgodnie z założeniem testu ograniczamy crawler do konkretnej strony; nie uruchamiamy nieograniczonego skanowania serwisu.

```bash
mdocs_net index https://docs.python.org/3.13/library/pathlib.html \
  --source python --version 3.13 --kind web \
  --max-depth 0 --max-pages 1 \
  --allowed-path /3.13/library/pathlib.html
```

| Przełącznik | Znaczenie |
| --- | --- |
| `--kind web` | Ekstrakcja ze strony WWW, bez użycia Sphinx Inventory. |
| `--max-depth 0` | Pobierz stronę startową, nie podążaj za linkami do następnych stron. |
| `--max-pages 1` | Maksymalnie jeden odwiedzony URL strony w kolejce. |
| `--allowed-path /3.13/library/pathlib.html` | Ogranicz do wskazanej ścieżki URL w ramach tego samego schematu, hosta i portu. |

Oczekiwany raport: `added: 1`, `errors: []`, `complete: true` przy pierwszym wykonaniu. W rzeczywistym teście uzyskano dokładnie taki wynik.

### 4.2. Wyszukiwanie i stronnicowanie

```bash
mdocs_local search --source python --version 3.13 \
  --mode keyword --limit 3 -- "PurePath"

PYTHON_ID=$(mdocs_local search --source python --version 3.13 \
  --mode keyword --limit 1 -- "PurePath" | jq -r '.results[0].doc_id')

mdocs_local get "$PYTHON_ID" --offset 10 --max-chunks 1
```

W przeprowadzonym teście wyszukiwarka zwróciła chunki o ordinalach 3, 9 i 10 ze strony pathlib; ostatni zawierał opis metod, w tym `PurePath.joinpath`. Odczyt od pozycji 10 zwrócił jeden fragment oraz `truncated: true`, `next_offset: 11`, `next_char_offset: 0`.

Aktualna treść strony może być inna. Jeśli dokument ma mniej chunków lub interesujący fragment jest w innym miejscu, użyj `ordinal` ze swojego wyniku. Możesz powtórzyć odczyt z `--offset 11 --char-offset 0` albo użyć wartości faktycznie zwróconych przez program.

Opcja `--max-output-tokens` dodatkowo ogranicza rozmiar odpowiedzi. Jest to konserwatywny budżet zapisanej w JSON liczby bajtów UTF-8, nie dokładny tokenizer modelu; nie może przekroczyć globalnego limitu konfiguracji.

## 5. Dokumentacja Sphinx

### 5.1. Czym jest inventory?

Sphinx generuje m.in. strony HTML dokumentacji technicznej i plik `objects.inv`. Inventory w wersji 2 zawiera nagłówek i skompresowaną listę obiektów: ich nazwy, role, adresy względne, kotwice i nazwy wyświetlane. Przeglądarka może pobierać go jako plik. Nie jest to archiwum całej dokumentacji.

```mermaid
flowchart LR
    A["objects.inv<br/>lista symboli i URI"]
    B["mdocs<br/>parser inventory"]
    C["Strony HTML<br/>np. pathlib.html"]
    D["Sekcje z kotwicami<br/>np. PurePath.joinpath"]
    E[("SQLite<br/>strony i obiekty")]
    A --> B
    B --> C --> D --> E
    C --> E
    B -->|Metadane obiektu| E
```

W trybie Sphinx mdocs pobiera inventory, wybiera mieszczące się w zakresie adresy stron, wydobywa treść i tworzy również dokumenty dla obiektów identyfikowanych przez kotwice. Jeżeli danej strony nie pobrano lub nie znaleziono kotwicy, wpis obiektu może zawierać tylko metadane i komunikat o potrzebie odczytu źródła.

### 5.2. Jak znaleźć objects.inv i określić zakres?

Najpierw znajdź katalog główny właściwej wersji dokumentacji. W typowej publikacji Sphinx jest to np. `https://docs.python.org/3.13/`. Spróbuj sprawdzić `objects.inv` właśnie w tym katalogu:

```bash
curl -fsS --max-time 30 \
  https://docs.python.org/3.13/objects.inv \
  -o "$TEST_DIR/objects.inv"
head -n 4 "$TEST_DIR/objects.inv"
```

Oczekujemy nagłówka rozpoczynającego się od `# Sphinx inventory version 2`. Nie każda strona dokumentacji jest oparta o Sphinx i nie każdy projekt publikuje inventory w standardowym miejscu.

Jeżeli nie znasz zakresu, sprawdź adresy interesujących stron i wybierz ich wspólną część ścieżki URL. W przypadku Pythona może to być `/3.13/library/` dla biblioteki standardowej albo dokładniejsze `/3.13/library/pathlib.html` dla pojedynczej strony. Nie trzeba ręcznie otwierać każdej sekcji: można obejrzeć adresy w inventory (przykład inspekcji poniżej). mdocs 0.1.1 nie podpowiada automatycznie prefiksów.

Opcjonalna inspekcja na hoście z Pythonem 3; wykonuj ją na zaufanym, pobranym pliku inventory:

```bash
python3 - "$TEST_DIR/objects.inv" <<'PY'
import re
import sys
import zlib
from collections import Counter
from urllib.parse import urljoin, urlsplit

base = "https://docs.python.org/3.13/"
with open(sys.argv[1], "rb") as f:
    for _ in range(4):
        print(f.readline().decode().strip())
    decoder = zlib.decompressobj()
    limit = 16 * 1024 * 1024
    compressed = f.read(limit + 1)
    if len(compressed) > limit:
        raise SystemExit("Compressed inventory exceeds inspection limit")
    raw = decoder.decompress(compressed, limit + 1)
    if len(raw) > limit or not decoder.eof:
        raise SystemExit("Inventory invalid or larger than inspection limit")

paths = Counter()
for line in raw.decode().splitlines():
    match = re.fullmatch(r"(.+?)\s+(\S+:\S+)\s+(-?\d+)\s+(\S+)\s+(.*)", line)
    if match:
        name, _, _, target, _ = match.groups()
        if target.endswith("$"):
            target = target[:-1] + name
        url = urljoin(base, target)
        if urlsplit(url).netloc == urlsplit(base).netloc:
            paths[urlsplit(url).path] += 1
for path, count in paths.most_common(15):
    print(f"{count:5d}  {path}")
PY
```

To narzędzie pomocnicze, niezależne od mdocs: pokazuje częstotliwość ścieżek z inventory (kotwice i zapytania URL nie są tu liczone jako osobne ścieżki). Zakłada format Sphinx Inventory v2 i ogranicza wielkość przetwarzanych danych. Jeżeli projekt publikuje inventory w innym miejscu, dopasuj nazwę pliku oraz bazowy URL.

### 5.3. Indeksowanie w wąskim zakresie

```bash
mdocs_net index https://docs.python.org/3.13/objects.inv \
  --source python-sphinx-test --version 3.13 --kind sphinx \
  --allowed-path /3.13/objects.inv \
  --allowed-path /3.13/library/pathlib.html \
  --max-pages 1 --max-depth 0
```

**Jak działa `--allowed-path`:** lista dozwolonych ścieżek jest sprawdzana względem adresów pobieranych plików, stron, obiektów, linków i przekierowań. Nie jest doklejana do URL podanego po `index`. Dopasowanie jest do dokładnej ścieżki lub prefiksu całego segmentu ścieżki, w ramach tego samego origin. Możesz podać przełącznik wielokrotnie. Tutaj zezwalamy zarówno na pobranie samego inventory, jak i na konkretną stronę pathlib. Jeśli nie podano allowlisty, domyślny zakres to katalog wynikający z początkowego URL.

W trybie Sphinx `--max-pages 1` ogranicza liczbę odwiedzonych URL stron, **nie liczbę obiektów z inventory**. Wiele osobnych dokumentów może wskazywać różne kotwice tego samego HTML.

W teście z 26 grudnia 2026 r. uzyskano 77 dodanych dokumentów, bez błędów, z `complete: true`. Nie wymagaj dokładnie tej liczby dla nowszej zawartości dokumentacji.

### 5.4. Wyszukiwanie konkretnego symbolu

```bash
mdocs_local search --source python-sphinx-test --version 3.13 \
  --mode keyword --limit 3 -- "PurePath.joinpath"
```

Przykładowe trafienia z rzeczywistego testu:

| Kolejność | Tytuł | URI (końcowa część) |
| --- | --- | --- |
| 1 | pathlib.PurePath.joinpath | `pathlib.html#pathlib.PurePath.joinpath` |
| 2 | pathlib — Object-oriented filesystem paths | `pathlib.html` |
| 3 | pathlib | `pathlib.html#module-pathlib` |

```bash
JOIN_ID=$(mdocs_local search --source python-sphinx-test --version 3.13 \
  --mode keyword --limit 10 -- "PurePath.joinpath" \
  | jq -r '.results[] | select(.title=="pathlib.PurePath.joinpath") | .doc_id' \
  | head -n 1)
mdocs_local get "$JOIN_ID" --max-chunks 1
```

Jeśli nie ma wyniku z takim tytułem, wybierz odpowiedni `doc_id` z własnych wyników i sprawdź zakres indeksowania. W teście pełny dokument metody miał jeden chunk, `ordinal: 0`, `truncated: false` i `next_offset: null`. Wyszukiwanie Sphinx potrafi wskazać symbol precyzyjniej niż wyszukiwanie wyłącznie w treści całej strony. Ta sama informacja może jednak wystąpić w kilku dokumentach — mdocs 0.1.1 nie deduplikuje takich wyników.

## 6. Indeksowanie archiwów

Oba testy wykorzystują tę samą zawartość plików `storage.txt` i `vyos.md`, ale archiwa przypisujemy do osobnych przestrzeni nazw: `homelab-archive` (ZIP) i `homelab-tar` (TAR.GZ). Dlatego w obu raportach oczekujemy `added: 2`, mimo że dokumenty o tej samej treści znajdują się już w przestrzeni `homelab`.

mdocs 0.1.1 nie deduplikuje dokumentów globalnie na podstawie ich treści między różnymi przestrzeniami nazw ani różnymi URI. Wyszukiwanie bez `--source` obejmuje wszystkie przestrzenie nazw, więc ta sama informacja może pojawić się w wynikach wielokrotnie. Użyj filtra `--source`, aby ograniczyć wyniki do wybranej przestrzeni nazw.

### 6.1. ZIP

```bash
(cd "$TEST_DIR/docs" && zip "$TEST_DIR/archives/homelab.zip" storage.txt vyos.md)
mdocs_local index /archives/homelab.zip --source homelab-archive --version 1.0
mdocs_local search --source homelab-archive --version 1.0 \
  --mode keyword --limit 3 -- "RAIDZ2"
```

Oczekiwane `added: 2`. Trafienie w storage.txt ma URI `file:///archives/homelab.zip!/storage.txt`. mdocs odczytuje wspierane elementy z archiwum, tworząc osobny dokument dla każdego z nich; nie wypakowuje ich do katalogu.

### 6.2. TAR.GZ

```bash
tar -czf "$TEST_DIR/archives/homelab.tar.gz" \
  -C "$TEST_DIR/docs" storage.txt vyos.md

mdocs_local index /archives/homelab.tar.gz --source homelab-tar --version 1.0
mdocs_local search --source homelab-tar --version 1.0 --mode keyword -- "RAIDZ2"
```

Oczekiwane `added: 2`, `errors: []`. Dla archiwów ZIP i TAR.GZ obowiązują te same konfigurowalne limity:

| Parametr | Wartość domyślna | Znaczenie |
| --- | ---: | --- |
| `max_download_bytes` | 32 MiB | Maksymalny rozmiar pojedynczego odczytywanego lub pobieranego pliku, w tym samego archiwum, oraz pojedynczego elementu po dekompresji. |
| `max_archive_bytes` | 128 MiB | Maksymalny łączny deklarowany rozmiar zawartości archiwum po dekompresji. |
| `max_archive_members` | 2000 | Maksymalna liczba elementów archiwum, w tym wpisów katalogów. |

Wszystkie trzy limity można zmienić w pliku TOML lub przez odpowiednie zmienne środowiskowe `MDOCS_MAX_DOWNLOAD_BYTES`, `MDOCS_MAX_ARCHIVE_BYTES` i `MDOCS_MAX_ARCHIVE_MEMBERS`. Parametry rozmiaru podaje się w bajtach.

Porównaj wyszukiwanie bez filtra przestrzeni nazw:

```bash
mdocs_local search --version 1.0 --mode keyword --limit 10 -- "RAIDZ2"
```

Oczekujemy trzech trafień zawierających tę samą informację: z pliku lokalnego w `homelab`, z ZIP w `homelab-archive` oraz z TAR.GZ w `homelab-tar`. Kolejność zależy od rankingu. Jawny filtr `--source homelab` pozostawi tylko wersję z lokalnego źródła.

Ścieżka lokalizacji (URI) stanowi część tożsamości dokumentu. Indeksowanie tej samej treści z archiwum o innej nazwie lub pod inną ścieżką może utworzyć kolejny dokument, nawet wewnątrz tej samej przestrzeni nazw. W jednym z testów powtórzony import dał ponownie `added: 2`; sprawdź w takiej sytuacji URI, source, version i status poprzednich rewizji, ponieważ identyczny aktywny dokument pod tym samym URI i z tymi samymi etykietami powinien zostać rozpoznany jako unchanged. Nie istnieje dedykowane polecenie usunięcia całej przestrzeni nazw w mdocs 0.1.1. Do eksperymentów używaj oddzielnych przestrzeni nazw lub nowej bazy.

Szczegóły ustawiania limitów i dopuszczalne zakresy wartości: [Konfiguracja](CONFIGURATION_pl.md).

## 7. PDF i Office przez Apache Tika

### 7.1. Wymagania i dostępność usługi

mdocs nie odczytuje samodzielnie wewnętrznej struktury plików binarnych. Przesyła zawartość pliku żądaniem HTTP PUT do usługi Tika i otrzymuje tekst, który następnie dzieli na chunki oraz indeksuje.

```mermaid
flowchart LR
    A["PDF · DOCX<br/>XLSX · PPTX"] --> B["mdocs index"]
    B -->|HTTP PUT: plik| C["Apache Tika<br/>/tika"]
    C -->|text/plain| D["Chunking"]
    D --> E[("SQLite / FTS5")]
```

Do podstawowej ekstrakcji treści przez Apache Tika nie potrzebujesz LLM ani usług embeddingowych. Tika może działać lokalnie jako niezależny kontener, również w środowisku bez dostępu do internetu po pobraniu obrazu.

- [Apache Tika](https://tika.apache.org/) — strona projektu.
- [Oficjalne repozytorium obrazów kontenerowych](https://github.com/apache/tika-docker).
- [Obraz `apache/tika` i dostępne tagi w Docker Hub](https://hub.docker.com/r/apache/tika/tags). Wariant `-full` zawiera dodatkowe zależności, w tym narzędzia OCR.

W środowisku testowym używano Apache Tika Server 3.4.0. Jeżeli masz już działającą usługę, wprowadź **jej pełny URL** (poniższy host jest przykładowy):

```bash
export MDOCS_TIKA_URL="http://tika.example.internal:9998/tika"
```

**Opcjonalnie: lokalny kontener Tika.** Gdy nie masz działającej usługi, możesz uruchomić ją w osobnej sieci Podmana. Przykład wykorzystuje opublikowany tag obrazu `3.4.0.0`, zawierający Apache Tika Server 3.4.0:

```bash
podman network create mdocs-tika-net
podman run -d --name mdocs-tika --network mdocs-tika-net \
  docker.io/apache/tika:3.4.0.0

NET_ARGS=(--network mdocs-tika-net)
export MDOCS_TIKA_URL="http://mdocs-tika:9998/tika"
```

Kontener mdocs i narzędzie diagnostyczne będą korzystać z tej samej sieci i nazwy kontenera Tika. Nie publikujemy portu Tika na hoście; serwis nie wymaga LLM, ale również nie zapewnia wbudowanego uwierzytelniania klientów, więc udostępniaj go tylko w zaufanej sieci. Poczekaj na uruchomienie usługi przed testem.

Przy użyciu dowolnego z tych wariantów sprawdź dostępność endpointu z sieci kontenera:

```bash
podman run --rm "${NET_ARGS[@]}" --entrypoint curl localhost/mdocs-tools:0.1.1 \
  -fsS --max-time 10 "$MDOCS_TIKA_URL"
```

Podczas testów zwrócono komunikat `This is Tika Server (Apache Tika 3.4.0). Please PUT`. Potwierdzał osiągalność endpointu z sieci kontenera; samo połączenie TCP, a nawet odpowiedź HTTP 400, nie potwierdza jeszcze poprawnej ekstrakcji.

Jeżeli usługa wymaga własnego CA, dostosuj konfigurację zaufania TLS tak jak w [sekcji 9.2](#92-ustawienie-endpointów-i-uwierzytelniania). Dla testu wykonywanego przez curl przekaż również `"${CA_ARGS[@]}"` w opcjach Podmana oraz `--cacert "$MDOCS_CA_BUNDLE"` w opcjach curl. Konfiguracja własnego urzędu certyfikacji i generowanie certyfikatów wykraczają poza zakres tego tutorialu. Nie wyłączaj weryfikacji certyfikatów. Wysyłaj dokumenty tylko do kontrolowanej, zaufanej usługi.

### 7.2. PDF

Umieść własny niewielki PDF z warstwą tekstową w `$TEST_DIR/binary/sample.pdf` (np. eksport dokumentu zawierającego tekst `Podman prune removes unused images.`). Nadaj plikowi prawo odczytu dla kontenera. W rzeczywistych testach wykorzystywano techniczne dokumenty PDF; skan bez tekstu może wymagać OCR skonfigurowanego w Tika.

```bash
chmod 644 "$TEST_DIR/binary/sample.pdf"

mdocs_net index /binary/sample.pdf --source pdf-test --kind auto

mdocs_local search --source pdf-test --mode keyword --limit 3 -- "prune"
```

Funkcja `mdocs_net` przekazuje ustawioną wcześniej zmienną `MDOCS_TIKA_URL` do kontenera. Jeśli chcesz jednorazowo użyć innego endpointu ekstrakcji, możesz nadpisać ją przełącznikiem `--extract-endpoint URL` polecenia `index`. Nie jest to konieczne w tym przykładzie. `--kind auto` wybiera sposób pobrania lokalnego źródła; rozpoznanie rozszerzenia pliku decyduje o wywołaniu Tika. Oczekujemy `added: 1`, a następnie wyniku z tytułem sample.pdf. Pomimo że ekstrakcja wymaga sieci, późniejsze wyszukiwanie keyword korzysta z zapisanej treści i działa bez Tika.

#### Zapytania rozpoczynające się od znaków minus

W teście pytanie o opcje Podmana zapisane jako `search "--prune --all"` zwracało `NoSuchOption`. Cudzysłowy nie powstrzymują parsera opcji mdocs przed odczytaniem argumentu rozpoczynającego się od `--`.

Bezpieczna postać polecenia:

```bash
mdocs_local search --source pdf-test --mode keyword -- "--prune --all"
```

Separator `--` rozwiązuje problem składni CLI, **nie wymusza dosłownego dopasowania**. W mdocs 0.1.1 wyrazy są tokenizowane, łączone alternatywą OR i oceniane przez BM25. Znaki interpunkcyjne nie są zachowywane w zapytaniu jako warunek identyczności; nie ma osobnego trybu EXACT. Możesz otrzymać wynik zawierający tylko jedno ze słów `prune` lub `all`.

### 7.3. DOCX, XLSX, PPTX

Przygotuj trzy małe dokumenty w swoim edytorze, bez danych prywatnych. Przykładowa treść:

| Plik | Przykładowy tekst / dane | Zapytanie testowe |
| --- | --- | --- |
| `sample.docx` | Opis procedury resetowania hasła konta: "Reset a test account password." | `reset` |
| `sample.xlsx` | Arkusz: kolumny Project, Task, Progress; wiersz Product Development, Prototype Development, 100% | `Prototype Development` |
| `sample.pptx` | Slajd zawierający tekst "Linux administration and automation" | `linux` |

Zapisz je w `$TEST_DIR/binary`, a następnie:

```bash
chmod 644 "$TEST_DIR/binary/"{sample.docx,sample.xlsx,sample.pptx}

mdocs_net index /binary/sample.docx --source office-test
mdocs_local search --source office-test --mode keyword -- "reset"

mdocs_net index /binary/sample.xlsx --source office-test
mdocs_local search --source office-test --mode keyword -- "Prototype Development"

mdocs_net index /binary/sample.pptx --source office-test
mdocs_local search --source office-test --mode keyword -- "linux"
```

W każdym przypadku oczekujemy `added: 1` i znalezienia tekstu z odpowiedniego dokumentu. W testach potwierdzono poprawne zwracanie fraz w tych trzech formatach.

```bash
XLSX_ID=$(mdocs_local search --source office-test --mode keyword \
  -- "Prototype Development" | jq -r '.results[] | select(.title=="sample.xlsx") | .doc_id' \
  | head -n 1)
mdocs_local get "$XLSX_ID" --offset 0 --max-chunks 1
```

W testowym XLSX pierwszy chunk zawierał nagłówki i wiersze z wartościami rozdzielanymi tabulatorami. Nie oznacza to jednak gwarancji, że każdy arkusz zostanie tak przetworzony, że pierwszy chunk zawsze będzie zawierał nagłówki albo że w kolejnych chunkach zostaną one powtórzone. Tika wydobywa tekst, a mdocs stosuje ogólne dzielenie tekstu; mdocs 0.1.1 nie jest parserem relacyjnych tabel ani formuł Excela. Analogicznie nie zachowuje gwarantowanych granic slajdów i stron PDF.

### 7.4. Test niedostępności Tika

```bash
mdocs_local index /binary/sample.pdf --source tika-unavailable-test
```

Celowo wykorzystujemy `mdocs_local` z odłączoną siecią. Oczekiwana odpowiedź: `added: 0`, `errors` zawierające błąd połączenia i `complete: false`. Kod wyjścia CLI wynosi 4. W rzeczywistym teście był to `ConnectError: [Errno 101] Network is unreachable`.

Test potwierdza obsługę błędu bez niszczenia istniejących danych. Poprzednio zaindeksowane dokumenty PDF i Office pozostają dostępne.

Jeżeli uruchomiłeś dedykowany lokalny kontener Tika wyłącznie na potrzeby tutorialu, po zakończeniu testów ekstrakcji możesz go zatrzymać i przywrócić domyślną sieć funkcji `mdocs_net`:

```bash
podman stop mdocs-tika
NET_ARGS=()
```

## 8. Rewizje, synchronizacja i wersje

W tej części pracujemy wyłącznie na lokalnej przestrzeni nazw `homelab` i wartości `version` (etykieta) `1.0`. Przypominamy: `version` to dowolny ciąg znaków, który pozwala dodatkowo ograniczyć zakres wyszukiwania. Archiwa oraz pozostałe przestrzenie nazw pozostają niezależne.

### 8.1. Ponowne indeksowanie bez zmian

```bash
mdocs_local index /docs --source homelab --version 1.0
```

Oczekujemy `added: 0`, `updated: 0`, `unchanged: 2`. mdocs porównuje hash tytułu, treści i wyników podziału na chunki, a nie sam czas modyfikacji pliku. Zmiana samego czasu modyfikacji nie tworzy nowej rewizji, choć metadane pobrania są aktualizowane.

### 8.2. Zmiana treści

```bash
sed -i 's/storage for applications/storage for isolated workloads/' \
  "$TEST_DIR/docs/storage.txt"

mdocs_local index /docs --source homelab --version 1.0
```

```json
{
  "source": "homelab",
  "version": "1.0",
  "added": 0,
  "updated": 1,
  "unchanged": 1,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

```mermaid
flowchart LR
    A["storage.txt<br/>revision 1<br/>active = 1"] -->|Zmiana treści| B["revision 2<br/>active = 1"]
    A --> C["revision 1<br/>active = 0"]
    B --> D["search"]
    C --> E["get / document_history"]
```

Poprzednia rewizja, jej chunki i ewentualne embeddingi nadal znajdują się w bazie. Została oznaczona jako nieaktywna (nie jest zwracana przez zwykłe wyszukiwanie), ale **możliwe jest pobranie jej po identyfikatorze** za pomocą polecenia CLI `get` lub narzędzia MCP `get_document`, np. do porównania historycznego. Narzędzie MCP `document_history` pozwala wcześniej odczytać identyfikatory zachowanych rewizji.

```bash
mdocs_local search --source homelab --version 1.0 --mode keyword -- "applications"
mdocs_local search --source homelab --version 1.0 --mode keyword -- "workloads"
```

Pierwszy wynik ma być pusty (`returned: 0`), drugi ma odnaleźć `storage.txt` z `revision: 2`. Puste wyszukiwanie w CLI zwraca prawidłowy JSON i kod wyjścia 3; jest to sygnał braku trafień, nie awarii indeksu.

Zapisz ID aktywnej rewizji, przyda się w Inspectorze:

```bash
NEW_STORAGE_ID=$(mdocs_local search --source homelab --version 1.0 \
  --mode keyword --limit 1 -- "workloads" | jq -r '.results[0].doc_id')

mdocs_local get "$STORAGE_ID" --max-chunks 1
mdocs_local get "$NEW_STORAGE_ID" --max-chunks 1
```

Porównaj pola `active`, `revision` i treść. W mdocs 0.1.1 nie ma automatycznego usuwania starych rewizji (prune). Nie próbuj na podstawie tutorialu ręcznie usuwać historii przez SQL.

### 8.3. Usunięcie dokumentu ze źródła i synchronizacja

Zamiast usuwać plik nieodwracalnie, przenieś go chwilowo poza skanowany katalog:

```bash
mv "$TEST_DIR/docs/vyos.md" "$TEST_DIR/vyos.md.saved"
mdocs_local index /docs --source homelab --version 1.0 --sync
mdocs_local search --source homelab --version 1.0 --mode keyword -- "firewall"
```

`--sync` dodatkowo oznacza jako nieaktywne dokumenty, których brakuje w pełnym skanie źródła lokalnego. Oczekujemy `removed: 1`, `unchanged: 1` i braku trafień dla firewall.

**Uwaga:**

- Zakres dezaktywacji to cała kombinacja `source` i `version`, nie tylko podkatalog wskazany w poleceniu.
- Stosuj `--sync` przy skanowaniu pełnego, dedykowanego źródła.
- Nie indeksuj pojedynczego pliku z `--sync` w przestrzeni nazw zawierającej także inne dokumenty, których nie zamierzasz dezaktywować.
- W razie błędu skanu synchronizacja nie dezaktywuje brakujących dokumentów.
- W mdocs 0.1.1 zdalne źródła WWW i Sphinx nie są synchronizowane przez usuwanie brakujących wpisów.

Przywrócenie pliku:

```bash
mv "$TEST_DIR/vyos.md.saved" "$TEST_DIR/docs/vyos.md"
mdocs_local index /docs --source homelab --version 1.0 --sync
mdocs_local search --source homelab --version 1.0 --mode keyword -- "firewall"
```

Oczekujemy `added: 1`, `unchanged: 1`, `removed: 0`. Jeżeli plik ma identyczną treść jak jego ostatnia rewizja, zostanie ona ponownie aktywowana z tym samym identyfikatorem i numerem rewizji — bez dodawania nowej kopii chunka. Takie zachowanie zaobserwowano podczas testu pliku vyos.md.

### 8.4. Dwie wartości version obok siebie

```bash
mdocs_local index /docs/storage.txt --source homelab --version 2.0

mdocs_local search --source homelab --mode keyword -- "workloads"
mdocs_local search --source homelab --version 1.0 --mode keyword -- "workloads"
mdocs_local search --source homelab --version 2.0 --mode keyword -- "workloads"
```

Pierwsze wyszukiwanie ma zwrócić dwa wyniki (1.0 i 2.0), pozostałe po jednym. Dokument z `version: "1.0"` pozostaje aktywny z rewizją 2; dokument z `version: "2.0"` ma własną historię zaczynającą się od rewizji 1.

Tożsamość logiczna dokumentu to kombinacja `source + uri + version`. Wersje są od siebie niezależne. Jeżeli administrator chce wybrać konkretny snapshot, musi użyć odpowiedniej wartości `version`. Samo indeksowanie następnej wersji nie usuwa poprzedniej i nie tworzy atomowego snapshota całej przestrzeni nazw.

## 9. Wyszukiwanie semantyczne i reranking

Ten etap jest opcjonalny. Jeśli nie masz usług modelowych, [przejdź do punktu 10](#10-kopia-zapasowa-i-przebudowa-fts5).

### 9.1. Co wnoszą embeddingi i reranking?

BM25 ocenia dopasowanie słów, podczas gdy embedding przedstawia tekst jako wektor liczbowy. Wyszukiwanie semantyczne porównuje wektor zapytania z wektorami wcześniej zapisanych chunków. Pozwala wyszukać teksty opisujące podobne pojęcia nawet bez dosłownego dopasowania wyrazów.

W mdocs 0.1.1 model embeddingowy otrzymuje tytuł, nagłówek i treść fragmentu. Wektory są normalizowane oraz przechowywane jako liczby 32-bitowe w SQLite. Podczas wyszukiwania program generuje wektor dla samego zapytania i liczy podobieństwo cosinusowe do wektorów aktywnych chunków powiązanych z tym samym modelem. RRF (Reciprocal Rank Fusion) łączy rankingi BM25 i wektorowy na podstawie pozycji kandydatów. Opcjonalny reranker ponownie ocenia wybraną grupę kandydatów względem zapytania.

```mermaid
flowchart LR
    Q["Zapytanie"] --> K["BM25<br/>FTS5"]
    Q --> E["Model embeddingowy<br/>wektor zapytania"]
    DB[("SQLite<br/>wektory chunków")] --> V["Podobieństwo<br/>cosinusowe"]
    E --> V
    K --> R["RRF<br/>połączenie rankingów"]
    V --> R
    R --> T["Reranker<br/>(opcjonalny)"]
    T --> O["Wyniki"]
    R -->|Bez rerankera| O
```

Ważne: zapisane wektory nie wystarczą do wyszukiwania semantycznego bez dostępnego modelu. Najpierw należy obliczyć wektor nowego zapytania. Usługi nie muszą mieć dostępu do internetu — mogą działać w sieci lokalnej albo na tym samym hoście dostępnym z kontenera.

### 9.2. Ustawienie endpointów i uwierzytelniania

W naszych testach modele były dostępne przez LiteLLM:

| Funkcja | Protokół | Testowany model |
| --- | --- | --- |
| Embedding | OpenAI-compatible `/v1/embeddings` | `Qwen3-Embedding-0.6b` (1024 wymiary) |
| Rerank | Cohere-compatible reranking | `Qwen3-Reranker-4b` |

Poniżej podstaw przykładową nazwę hosta rzeczywistym adresem swoich usług. Nazwy modeli muszą być zgodne z aliasami wystawionymi przez gateway, nawet jeśli różnią się wielkością liter od wartości w przykładowym TOML.

```bash
export API_BASE="https://models.example.internal"
export MDOCS_EMBEDDING_URL="$API_BASE/v1/embeddings"
export MDOCS_EMBEDDING_MODEL="Qwen3-Embedding-0.6b"
export MDOCS_RERANK_URL="$API_BASE/rerank"
export MDOCS_RERANK_MODEL="Qwen3-Reranker-4b"
export MDOCS_SEMANTIC=true
export MDOCS_RERANK=false

read -rsp 'Klucz API usług modelowych: ' MDOCS_API_KEY
printf '\n'
export MDOCS_API_KEY
```

Polecenie `read -rsp` wczytuje klucz bez wyświetlania wpisywanych znaków i bez zapisywania wartości klucza w historii poleceń powłoki. W historii pozostaje samo polecenie `read`, a nie jego dane wejściowe. Pusty klucz jest dopuszczalny tylko wtedy, gdy własna zaufana usługa tego nie wymaga. Nie umieszczaj rzeczywistego klucza w plikach repozytorium, logach ani zrzutach ekranu. Nie korzystaj z `set -x` w trakcie tej procedury.

Jeśli endpoint używa prywatnego CA, przygotuj katalog z zaufanymi certyfikatami w formacie PEM, dostępny do odczytu dla użytkownika kontenera. Zamontuj cały dedykowany katalog pod `/certs` w trybie tylko do odczytu. Zmienna `MDOCS_CA_BUNDLE` wskazuje konkretny plik wewnątrz tego katalogu.

```bash
# Dla infrastruktury wykorzystującej wewnętrzne CA:
export MDOCS_CA_BUNDLE=/certs/ca-bundle.crt
CA_ARGS=(-v "$HOME/certs:/certs:ro,z" -e MDOCS_CA_BUNDLE)
```

Ścieżka `$HOME/certs` oraz nazwa pliku `ca-bundle.crt` są przykładami. Możesz użyć dowolnego katalogu i nazwy pliku, np. `/certs/company-ca.pem`, pod warunkiem odpowiedniej konfiguracji zmiennej `MDOCS_CA_BUNDLE`. Plik musi zawierać certyfikaty zaufanych CA w formacie PEM, nie prywatne klucze. Nie montuj katalogu zawierającego niepotrzebne sekrety.

**Jak mdocs wykorzystuje własny bundle:** mdocs 0.1.1 przekazuje wskazany plik do `ssl.create_default_context(cafile=...)`. Oznacza to, że zaufanie w tym kontekście TLS opiera się na certyfikatach z tego pliku, zamiast automatycznie dołączać je do domyślnego zestawu. mdocs nie nadpisuje jednak systemowego pliku CA wewnątrz kontenera.

- Jeżeli wszystkie używane endpointy HTTPS korzystają wyłącznie z Twojego zaufanego wewnętrznego CA i przedstawiają prawidłowy łańcuch certyfikatów, plik z samym certyfikatem tego CA może wystarczyć.
- Jeżeli mdocs ma korzystać również z publicznych serwisów HTTPS, np. dokumentacji online, przygotuj bundle obejmujący potrzebne publiczne CA oraz własny wewnętrzny CA. To samo ustawienie dotyczy klienta HTTP używanego do pobierania stron, Tika, embeddingów i rerankingu.
- Jeżeli domyślny zestaw zaufanych certyfikatów wystarcza, zamiast powyższych poleceń wykonaj `CA_ARGS=()` oraz `unset MDOCS_CA_BUNDLE`.

W razie błędu certyfikatu nie korzystaj z `curl -k` ani z wyłączenia weryfikacji TLS. Szczegóły: [dokumentacja ssl.create_default_context w Pythonie 3.12](https://docs.python.org/3.12/library/ssl.html#ssl.create_default_context).

Wartości środowiskowe ustawione na hoście trzeba jawnie przekazać do kontenera. Zdefiniuj kolejną funkcję Bash:

```bash
mdocs_model() {
  podman run --rm \
    -v "$TEST_DIR/data:/data:z" \
    -v "$TEST_DIR/docs:/docs:ro,z" \
    -e MDOCS_API_KEY \
    -e MDOCS_EMBEDDING_URL -e MDOCS_EMBEDDING_MODEL \
    -e MDOCS_RERANK_URL -e MDOCS_RERANK_MODEL \
    -e MDOCS_SEMANTIC -e MDOCS_RERANK \
    "${CA_ARGS[@]}" \
    "$MDOCS_IMAGE" "$@"
}

mdocs_model config show
```

Sprawdź, czy `semantic` jest true, `rerank` false, nazwy modeli i adresy są zgodne z konfiguracją, a niepusty `api_key` został zamaskowany. Własny bundle powinien mieć ustawioną ścieżkę widoczną **wewnątrz** kontenera. Ustawienia te obowiązują dla wywołań funkcji, nie nadpisują pliku TOML. Zmiana środowiska hosta nie zmienia automatycznie środowiska już działającego kontenera.

### 9.3. Diagnostyka TLS i API przed uruchomieniem mdocs

Dla typowej bramy LiteLLM sprawdź z tego samego środowiska kontenerowego endpoint listy modeli oraz pojedynczy embedding. Przykład używa obrazu `mdocs-tools`, który zawiera curl i jq. Wykonaj tylko wtedy, gdy Twój gateway udostępnia te endpointy. Dostosuj opcje CA do wcześniejszego wyboru.

```bash
podman run --rm -e API_BASE -e MDOCS_API_KEY -e MDOCS_EMBEDDING_MODEL \
  "${CA_ARGS[@]}" --entrypoint /bin/bash localhost/mdocs-tools:0.1.1 \
  -c 'set -e -o pipefail
      ca=()
      if [ -n "${MDOCS_CA_BUNDLE:-}" ]; then
        ca=(--cacert "$MDOCS_CA_BUNDLE")
      fi
      curl -fsS --max-time 30 "${ca[@]}" \
        -H "Authorization: Bearer $MDOCS_API_KEY" \
        "$API_BASE/v1/models" | jq -r ".data[].id"
      jq -nc --arg model "$MDOCS_EMBEDDING_MODEL" \
        "{model:\$model,input:[\"test embedding\"]}" | \
        curl -fsS --max-time 60 "${ca[@]}" \
        -H "Authorization: Bearer $MDOCS_API_KEY" \
        -H "Content-Type: application/json" -d @- \
        "$API_BASE/v1/embeddings" | \
        jq "{model,count:(.data|length),dimensions:(.data[0].embedding|length)}"'
```

W naszych testach brak zaufania do certyfikatu powodował najpierw błąd SSL. Po zamontowaniu bundle CA otrzymano HTTP 401 bez klucza; oznaczało to, że TLS przechodzi i serwis HTTP jest osiągalny, ale brak autoryzacji. Po przekazaniu prawidłowego klucza lista modeli zawierała oba aliasy, a odpowiedź embeddingowa:

```json
{
  "model": "Qwen3-Embedding-0.6b",
  "count": 1,
  "dimensions": 1024
}
```

W przypadku innego modelu rozmiar wektora może być inny. Liczba wyników powinna odpowiadać liczbie przekazanych tekstów.

### 9.4. Generowanie embeddingów — backfill

```bash
mdocs_model embed
mdocs_model db stats
mdocs_model embed
```

Polecenie `embed` wyszukuje aktywne chunki, dla których nie ma jeszcze wektorów powiązanych ze skonfigurowanym endpointem i modelem. Przetwarza je w partiach `embedding_batch` (domyślnie 16). Oczekujemy dodatniej wartości `embeddings_created` przy pierwszym wykonaniu, a przy drugim, jeśli baza i model się nie zmieniły, wartości zero.

W rzeczywistym teście utworzono 360 embeddingów, a kolejne wywołanie zwróciło 0. Liczba ta nie jest wymogiem tutorialu — zależy od liczby aktywnych chunków.

Samo ustawienie `MDOCS_EMBEDDING_MODEL` ani `MDOCS_SEMANTIC=true` nie uruchamia automatycznej generacji wektorów podczas zwykłego `index`. Użyj `embed` po indeksowaniu albo dodaj przełącznik `--embed` do polecenia indeksowania.

### 9.5. Porównanie wyszukiwania keyword i hybrid

```bash
mdocs_local search --source homelab --version 1.0 --mode keyword \
  --limit 3 -- "resilience against simultaneous drive failures"

mdocs_model search --source homelab --version 1.0 --mode hybrid \
  --limit 3 -- "resilience against simultaneous drive failures"
```

Zapytanie dotyczy odporności na awarie kilku dysków. W tekście storage.txt występuje techniczny termin RAIDZ2, ale nie występują słowa zapytania. W teście BM25 zwrócił pustą listę, natomiast hybrid znalazł odpowiedni dokument i nadał mu najwyższą pozycję z `method: "rrf"`.

`--mode hybrid` wymusza próbę wyszukiwania hybrydowego, niezależnie od ustawienia `semantic`. `--mode auto` korzysta z konfiguracji serwera. `--mode keyword` pomija zarówno obliczanie wektora zapytania, jak i reranking.

Wynik semantyczny może zawierać również słabo powiązane fragmenty, zwłaszcza w małej bazie. W mdocs 0.1.1 nie ma minimalnego progu trafności; sam fakt zwrócenia wyniku nie dowodzi, że dokument zawiera odpowiedź.

### 9.6. Reranking

Opcjonalnie sprawdź sam endpoint przed testem mdocs. W niektórych środowiskach model embeddingowy działa poprawnie, ale endpoint rerankingu ma inną ścieżkę, wymaga innego aliasu lub nie jest udostępniony przez gateway.

```bash
podman run --rm -e MDOCS_API_KEY -e MDOCS_RERANK_URL -e MDOCS_RERANK_MODEL \
  "${CA_ARGS[@]}" --entrypoint /bin/bash localhost/mdocs-tools:0.1.1 \
  -c 'set -e -o pipefail
      ca=()
      if [ -n "${MDOCS_CA_BUNDLE:-}" ]; then
        ca=(--cacert "$MDOCS_CA_BUNDLE")
      fi
      jq -nc --arg model "$MDOCS_RERANK_MODEL" \
        "{model:\$model,query:\"disk failure resilience\",documents:[\"Network firewall rules\",\"RAIDZ2 redundancy protects against disk failures\",\"Linux presentation\"],top_n:3}" | \
        curl -fsS --max-time 60 "${ca[@]}" \
        -H "Authorization: Bearer $MDOCS_API_KEY" \
        -H "Content-Type: application/json" -d @- "$MDOCS_RERANK_URL" | \
        jq ".results"'
```

Oczekujemy listy elementów z `index` (pozycją dokumentu w wysłanej tablicy, od 0) i `relevance_score`. Najtrafniejszy powinien być tekst o RAIDZ2, czyli indeks 1. W przeprowadzonym niezależnym teście endpointu rerankingu model umieścił dokument o indeksie 1 na pierwszym miejscu, z wynikiem około 0,471; pozostałe miały dużo niższe wartości. Konkretna punktacja zależy od treści i modelu.

Włącz reranking w aktywnej sesji i wykonaj wcześniejsze zapytanie mdocs:

```bash
export MDOCS_RERANK=true

mdocs_model search --source homelab --version 1.0 --mode hybrid \
  --limit 3 -- "resilience against simultaneous drive failures"
```

Oczekuj `method: "rrf+rerank"`. W rzeczywistym teście na pierwszym miejscu pozostał storage.txt, a pozycje i punktacja pozostałych kandydatów się zmieniły.

Reranker ocenia kandydatów wybranych na wcześniejszym etapie, nie przeszukuje całej bazy. `candidate_k` steruje rozmiarem listy kandydatów, domyślnie 40 (co najmniej tyle, ile wynosi limit wyników). Po rerankingu zwracane wyniki mają punktację `relevance_score` modelu, a nie pierwotne wartości RRF. Nie porównuj liczbowo punktacji między BM25, RRF i rerankiem jako tej samej miary.

Reranking nie wymaga ponownego generowania embeddingów. Może również porządkować kandydatów BM25, jeżeli semantyka jest niedostępna i konfiguracja zezwala na reranking.

### 9.7. Mechanizmy awaryjne

Nie zatrzymuj współdzielonych usług modelowych. Zasymuluj awarię poszczególnych endpointów tylko dla wywołania testowego, wskazując zamknięty port pętli zwrotnej **wewnątrz nowego kontenera**.

```bash
# Awaria embeddingu i rerankingu jednocześnie.
mdocs_model search --source homelab --version 1.0 --mode hybrid \
  --embedding-endpoint http://127.0.0.1:1/embeddings \
  --rerank-endpoint http://127.0.0.1:1/rerank -- "RAIDZ2"

# Działający embedding, niedostępny reranker.
mdocs_model search --source homelab --version 1.0 --mode hybrid \
  --rerank-endpoint http://127.0.0.1:1/rerank \
  -- "resilience against simultaneous drive failures"

# Niedostępny embedding, działający reranker i trafienie BM25.
mdocs_model search --source homelab --version 1.0 --mode hybrid \
  --embedding-endpoint http://127.0.0.1:1/embeddings -- "RAIDZ2"
```

Przełączniki `--embedding-endpoint` i `--rerank-endpoint` nadpisują adresy usług dla konkretnego wywołania CLI. Nie zapisują zmian w konfiguracji. Narzędzia MCP mają dodatkową kontrolę dopuszczonych override'ów (sekcja 11).

| Warunki | Oczekiwana metoda |
| --- | --- |
| Wektorowe trafienia, obie usługi działają | `rrf+rerank` |
| Wektorowe trafienia, reranker niedostępny | `rrf` |
| Embedding niedostępny, BM25 ma trafienia, reranker działa | `bm25+rerank` |
| Obie usługi niedostępne, BM25 ma trafienia | `bm25` |

Potwierdzone w testach komunikaty obejmowały `Semantic retrieval unavailable (ConnectError); using BM25` oraz `Reranking unavailable (ConnectError); preserving rrf order`. Przy awarii embeddingu wybierz do testu słowo faktycznie występujące w indeksie. W przeciwnym razie po fallbacku możemy prawidłowo otrzymać pustą listę.

### 9.8. Przyrostowe embeddingi dla nowej rewizji

```bash
printf 'ZFS snapshots provide point-in-time filesystem recovery.\n' \
  > "$TEST_DIR/docs/snapshot.txt"
chmod 644 "$TEST_DIR/docs/snapshot.txt"

mdocs_model index /docs/snapshot.txt --source embedding-index-test \
  --version 1.0 --embed

printf '\nZFS replication transfers snapshots to another storage system.\n' \
  >> "$TEST_DIR/docs/snapshot.txt"

mdocs_model index /docs/snapshot.txt --source embedding-index-test \
  --version 1.0 --embed
```

`--embed` uruchamia backfill po indeksowaniu. Otrzymasz dwa obiekty JSON: raport indeksowania, a następnie raport `embeddings_created`. Backfill obejmuje **wszystkie brakujące aktywne chunki w bieżącej bazie dla tego modelu**, nie tylko właśnie indeksowane źródło.

Przy założeniu, że wcześniejszy backfill był kompletny, pierwsze wywołanie utworzy jeden dokument i jeden embedding, a drugie jedną nową rewizję i jeden embedding. Stara rewizja oraz jej wektor pozostaną zachowane. Takie wyniki potwierdzono w rzeczywistych testach.

### 9.9. Co zrobić po zmianie modelu embeddingowego?

mdocs 0.1.1 identyfikuje model na podstawie pary `embedding_url` i `embedding_model`. Jeśli zmienisz model lub endpoint, wygeneruj wektory dla aktywnych chunków przy użyciu `mdocs_model embed` w nowej konfiguracji. **Nie musisz od nowa pobierać i indeksować dokumentacji.**

Nie podmieniaj wag modelu pod identycznym aliasem i adresem, ponieważ mdocs nie rozpozna tej zmiany i może nadal używać starych wektorów. Zastosuj odrębną nazwę modelu lub URL, a potem wykonaj backfill. Równa liczba wymiarów nie gwarantuje zgodności przestrzeni wektorowych. Poprzednie embeddingi pozostają w bazie. Przy zmianie jedynie rerankera nie trzeba ponownie wyliczać wektorów.

## 10. Kopia zapasowa i przebudowa FTS5

### 10.1. Backup bazy SQLite

```bash
mdocs_local db backup /data/mdocs-backup-test.sqlite3
mdocs_local db stats

podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" db stats
```

`db backup` wykonuje spójną kopię przy pomocy mechanizmu SQLite backup. Może działać podczas pracy serwera. Ścieżka docelowa musi być nowa; polecenie nie nadpisuje istniejącego backupu. Nie kopiuj wyłącznie pliku głównego działającej bazy w trybie WAL.

`MDOCS_DB_PATH` wybiera alternatywną bazę dla konkretnego kontenera. Przy braku równoczesnych aktualizacji liczniki obu baz powinny być jednakowe. W oryginalnym teście były to:

```json
{
  "active_documents": 92,
  "revisions": 94,
  "chunks": 363,
  "embeddings": 362
}
```

Powyższe liczby odzwierciedlają oryginalną bazę, nie wymagany rezultat tutorialu. Liczba rewizji obejmuje aktywne i nieaktywne, liczba embeddingów zależy również od modelu i historii.

### 10.2. Sprawdzenie kopii i rebuild

```bash
podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" search --source homelab --version 1.0 --mode keyword -- "RAIDZ2"

podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" db rebuild

podman run --rm --network none \
  -v "$TEST_DIR/data:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  "$MDOCS_IMAGE" search --source homelab --version 1.0 --mode keyword -- "RAIDZ2"
```

Oczekiwany komunikat: `FTS5 rebuilt`. Wyniki wyszukiwania przed i po rebuild powinny być równoważne dla spójnej kopii. W teście były identyczne.

Kiedy stosować `db rebuild`?

- przy potwierdzonym problemie niespójności indeksu pełnotekstowego z zawartością tabeli chunks;
- gdy konkretna migracja lub naprawa danych wymaga ponownego zbudowania indeksu;
- diagnostycznie na kopii bazy, kiedy wykluczono np. zły plik bazy, błędny filtr i nieaktywne rewizje.

Nie stosuj go rutynowo po `index`, `--sync`, `embed`, zmianie modelu embeddingowego ani poprawnie wykonanym backupie. Triggery SQLite aktualizują FTS5 przy zmianach w tabeli chunks. Rebuild nie usuwa starych rewizji i nie przelicza embeddingów. Najpierw zabezpiecz dane; przywracanie pełnej kopii opisuje [Administracja bazą danych](DATABASE_pl.md).

## 11. Testy MCP Inspector — STDIO

Do tej pory wszystkie operacje realizował CLI. Uruchomimy teraz mdocs jako serwer MCP, którego narzędzia będzie wywoływał Inspector. Działamy na tej samej bazie; dodatkowe indeksowanie nie jest potrzebne.

### 11.1. Uruchomienie Inspectora

Użyj zwykłej sesji użytkownika, który zbudował obraz rootless. Jeśli jesteś zalogowany jako root, najpierw przejdź do sesji odpowiedniego użytkownika (np. `sudo -iu mcp`, jeżeli właśnie tak nazywa się Twoje konto Podmana). Nie wykonuj polecenia z katalogu /root poprzez samo `sudo -u` — proces może nie mieć dostępu do katalogu roboczego, a `$HOME` może zostać rozwinięte do /root przed zmianą użytkownika.

```bash
cd "$HOME"
export TEST_DIR="$HOME/mdocs-tutorial"
export MDOCS_IMAGE=localhost/mdocs:0.1.1

npx -y @modelcontextprotocol/inspector@latest \
  podman run --rm -i --name mdocs-inspector \
  --network none -v "$TEST_DIR/data:/data:z" \
  "$MDOCS_IMAGE" serve --transport stdio
```

To polecenie wymaga Node.js i dostępu npm do pakietu Inspectora, jeśli nie jest przechowywany lokalnie. Podczas testów użyto wydania dostępnego jako `@latest`; jego UI może się zmieniać. W środowisku wymagającym powtarzalności przypnij sprawdzoną wersję pakietu.

- `serve` — uruchamia serwer MCP.
- `--transport stdio` — protokół MCP przez standardowe wejście i wyjście procesu.
- Podman `-i` — utrzymuje otwarte stdin; nie dodawaj `-t` przy STDIO, ponieważ pseudo-TTY może zakłócać komunikację JSON-RPC.
- `--name mdocs-inspector` — nadaje kontenerowi nazwę ułatwiającą diagnostykę.
- `--network none` — keyword nie potrzebuje sieci.

Otwórz adres Inspectora podany przez npx w przeglądarce lokalnej. Jeżeli host jest zdalny, możesz użyć sesji pulpitu zdalnego/VNC na nim. Nie publikuj portów ani tokena dostępowego Inspectora w internecie. Połącz się z serwerem (Connect), przejdź do zakładki Tools i wyświetl listę narzędzi.

W mdocs 0.1.1 dostępne są narzędzia: `list_sources`, `search_docs`, `get_document`, `document_history`. W protokole powinny być widoczne udane initialize, notifications/initialized i tools/list. Nie ma narzędzia do zmiany bazy przez MCP.

### 11.2. list_sources — lista przestrzeni nazw

Przykładowe argumenty:

```json
{"offset": 0, "limit": 30}
```

`offset` oznacza liczbę pozycji od początku listy, `limit` maksymalną liczbę zwróconych wpisów. Oczekuj listy `sources` z nazwą, wersją i liczbą aktywnych dokumentów, w tym homelab 1.0 oraz homelab 2.0. `next_offset: null` oznacza brak dalszej strony.

### 11.3. search_docs — wyszukiwanie

Jeżeli wykonano etap Sphinx:

```json
{
  "query": "PurePath.joinpath",
  "source": "python-sphinx-test",
  "version": "3.13",
  "mode": "keyword",
  "limit": 3
}
```

Możesz również użyć zapytania `RAIDZ2` z source homelab, version 1.0. W Inspectorze ustaw pozostałe parametry opcjonalne jako puste/null. Najtrafniejsze wyniki zawierają URI umożliwiające odwołanie się do źródła.

CLI i MCP korzystają z tej samej biblioteki wyszukiwania. Różne wartości BM25 w różnym momencie testu są możliwe ze względu na zmiany całego korpusu FTS5. W protokole JSON-RPC odpowiedź narzędzia może zawierać zarówno `content` (reprezentacja tekstowa), jak i `structuredContent` (struktura JSON). Nie są to dwa odrębne wyniki.

### 11.4. get_document — odczyt dokumentu

Z poprzedniego wyniku wybierz `doc_id` dokumentu. Wpisz go w formularzu Inspektora (nie `chunk_id`):

```json
{"doc_id": 58, "offset": 0, "char_offset": 0, "max_chunks": 1}
```

ID 58 jest przykładem z oryginalnej bazy i odpowiadało metodzie PurePath.joinpath. Zastąp go identyfikatorem ze swojej bazy. Odczyt ma zwrócić metadane i treść wybranego chunka oraz `isError: false`. Przypominamy: przy stronnicowaniu używaj `next_offset` i `next_char_offset` z odpowiedzi.

### 11.5. document_history — historia

Użyj ID aktualnej rewizji storage.txt z punktu 8.2. W teście był to doc_id 91:

```json
{"doc_id": 91, "limit": 20, "offset": 0}
```

![MCP Inspector: document_history](images/tutorial/mcp-document-history.webp)

*Rzeczywisty test STDIO: rewizja 2 jest aktywna, rewizja 1 nieaktywna. Obie są zapisane w bazie.*

Z listy historii wybierz ID nieaktywnej rewizji i wywołaj `get_document`. To potwierdza, że nieaktywna treść nadal jest dostępna poprzez identyfikator, choć nie pojawia się w zwykłym wyszukiwaniu.

![MCP Inspector: get_document dla nieaktywnej rewizji](images/tutorial/mcp-inactive-revision.webp)

*Rzeczywisty test STDIO: odczyt rewizji 1 (active: 0) po jej identyfikatorze.*

### 11.6. Kontrolowane błędy

**Nieistniejący dokument.** Wybierz `get_document` i wpisz duży, nieistniejący identyfikator, np. 9999999. Oczekujemy `isError: true` i komunikatu `document 9999999 not found`. Sesja MCP nadal powinna działać.

**Niezatwierdzony endpoint.** W `search_docs` spróbuj:

```json
{
  "query": "RAIDZ2",
  "source": "homelab",
  "version": "1.0",
  "mode": "hybrid",
  "limit": 3,
  "embedding_endpoint": "http://127.0.0.1:1/embeddings"
}
```

Przy domyślnej pustej allowliście i adresie różnym od skonfigurowanego endpointu oczekiwany rezultat to:

```json
{
  "content": [
    {
      "type": "text",
      "text": "Error executing tool search_docs: endpoint override is not approved by the administrator"
    }
  ],
  "isError": true
}
```

Serwer odrzuca override przed wysłaniem zapytania. Nie jest to fallback sieciowy. Administrator może zdefiniować dopuszczone dodatkowe adresy przez `allowed_embedding_urls` i `allowed_rerank_urls`. Nie dodawaj przypadkowych hostów do allowlisty tylko po to, aby test błędu przestał działać.

### 11.7. Opcjonalny test STDIO z embeddingami i rerankingiem

Odłącz serwer offline w Inspectorze i zakończ poprzednią instancję npx, żeby nie uruchamiać dwóch kontenerów o tej samej nazwie. W terminalu, w którym wykonano punkt 9, sprawdź, czy wszystkie zmienne są wyeksportowane i `CA_ARGS` zostało zdefiniowane. Włącz reranking:

```bash
export MDOCS_SEMANTIC=true
export MDOCS_RERANK=true

npx -y @modelcontextprotocol/inspector@latest \
  podman run --rm -i --name mdocs-inspector \
  -v "$TEST_DIR/data:/data:z" \
  -e MDOCS_API_KEY \
  -e MDOCS_EMBEDDING_URL -e MDOCS_EMBEDDING_MODEL \
  -e MDOCS_RERANK_URL -e MDOCS_RERANK_MODEL \
  -e MDOCS_SEMANTIC -e MDOCS_RERANK \
  "${CA_ARGS[@]}" \
  "$MDOCS_IMAGE" serve --transport stdio
```

Nie ma tutaj `--network none`. Proces serwera musi mieć łączność z usługą modelową. Nie umieszczaj tokena bezpośrednio w argumentach lub zrzutach ekranu z Inspectora. Jeżeli Inspector uruchamia proces potomny bez niezbędnych zmiennych, sprawdź jego ustawienia przekazywania środowiska: pusta zmienna może przesłonić wartość z powłoki. W razie potrzeby ustaw wartości w środowisku uruchamianego procesu Inspektora, korzystając z jego formularza środowiska lub mechanizmu uruchamiania. Nie publikuj sekretów.

Po połączeniu z aktualnym kontenerem możesz zweryfikować konfigurację z drugiej sesji:

```bash
podman exec mdocs-inspector mdocs config show
```

Sprawdź zamaskowany klucz, poprawne aliasy modeli, `ca_bundle`, `semantic: true`, `rerank: true`. `podman exec` nie zmienia konfiguracji istniejącego serwera. Jeżeli wartości są nieprawidłowe, rozłącz się, popraw parametry uruchomienia i uruchom nowy proces.

```json
{
  "query": "resilience against simultaneous drive failures",
  "source": "homelab",
  "version": "1.0",
  "mode": "hybrid",
  "limit": 10
}
```

![MCP Inspector: wyszukiwanie hybrydowe z rerankingiem](images/tutorial/mcp-hybrid-rerank.webp)

*Rzeczywisty test STDIO: wynik z method rrf+rerank oraz storage.txt na pierwszym miejscu.*

Jeżeli przy samym `query` (pozostałe pola domyślne) uzyskujesz `rrf+rerank`, konfiguracja `auto` działa. Bez source i version przeszukiwana jest cała baza, dlatego inny dokument może znaleźć się na pierwszym miejscu. Pusta odpowiedź na zapytanie semantyczne nie musi oznaczać błędu MCP — sprawdź konfigurację usługi, dostępność embeddingów, komunikaty fallback i filtry.

## 12. Testy MCP Inspector — Streamable HTTP

W tym trybie Inspector łączy się z działającym endpointem HTTP. Najpierw wykonamy bezpośredni test lokalny, niezależnie od ToolHive i LiteLLM jako bramy MCP.

### 12.1. Start serwera

W terminalu uruchom:

```bash
podman run --rm --name mdocs-http-test \
  -p 127.0.0.1:18087:8080 \
  -v "$TEST_DIR/data:/data:z" \
  -e MDOCS_SEMANTIC=false -e MDOCS_RERANK=false \
  "$MDOCS_IMAGE" serve --transport streamable-http \
  --host 0.0.0.0 --port 8080
```

| Przełącznik | Znaczenie |
| --- | --- |
| `--transport streamable-http` | Serwer MCP przez HTTP, z endpointem `/mcp`. |
| `--host 0.0.0.0` | Nasłuchiwanie na interfejsach kontenera. |
| `--port 8080` | Port procesu serwera wewnątrz kontenera. |
| `-p 127.0.0.1:18087:8080` (Podman) | Publikacja portu tylko na localhost hosta; klient używa portu 18087. |

Serwer powinien zgłosić start Uvicorn na porcie 8080. Nie publikujemy go na wszystkich interfejsach hosta, ponieważ bezpośredni endpoint mdocs 0.1.1 nie zapewnia wbudowanego uwierzytelniania. Dostęp z innych hostów wymaga odrębnie zaprojektowanej kontroli dostępu. Domyślna ochrona DNS rebinding zezwala na lokalne nazwy i adresy; niestandardowe hosty i origin wymagają odpowiedniej konfiguracji, a nie wyłączenia ochrony.

### 12.2. Połączenie i wyszukiwanie

Pozostaw serwer w pierwszym terminalu. Uruchom Inspector niezależnie w drugim:

```bash
npx -y @modelcontextprotocol/inspector@latest
```

W ustawieniach połączenia Inspectora wybierz transport Streamable HTTP i adres:

```text
http://127.0.0.1:18087/mcp
```

Połącz się i wyświetl Tools. Jeśli nie widzisz możliwości dodania nowego serwera przy istniejącym połączeniu STDIO, rozłącz poprzednie połączenie albo uruchom nową instancję Inspectora bez komendy startowej STDIO.

W `search_docs` podaj:

```json
{
  "query": "raidz2",
  "source": "homelab",
  "version": "1.0",
  "mode": "keyword",
  "limit": 3
}
```

![MCP Inspector: wyszukiwanie przez Streamable HTTP](images/tutorial/mcp-http-keyword.webp)

*Rzeczywisty test HTTP: poprawne trafienie storage.txt, revision 2, method bm25.*

W logach kontenera dla poprawnego wywołania widać `POST /mcp HTTP/1.1` i kod 200. Powiadomienia mogą zwracać 202. Sam HTTP 200 oznacza powodzenie wymiany HTTP; sprawdź także zawartość odpowiedzi JSON-RPC, w tym `isError`.

### 12.3. Prosty test bez przeglądarki

mdocs 0.1.1 udostępnia bezstanowy Streamable HTTP z odpowiedziami JSON. Poniższe wywołanie sprawdza samo narzędzie, nie zastępuje pełnego klienta MCP z negocjacją protokołu:

```bash
curl -fsS -X POST http://127.0.0.1:18087/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_docs","arguments":{"query":"RAIDZ2","source":"homelab","version":"1.0","mode":"keyword","limit":1}}}' \
  | jq '.result.structuredContent'
```

Serwer ma zwrócić fragment storage.txt. Możesz również przetestować działający endpoint podczas indeksowania nowego dokumentu w osobnej sesji (zobacz Quick Start w [README](../README_pl.md)). Nie trzeba restartować serwera po aktualizacji dokumentacji we wspólnej bazie.

### 12.4. Zakończenie

Po testach rozłącz Inspector, zakończ jego proces oraz serwer HTTP (Ctrl+C w odpowiednich terminalach lub `podman stop mdocs-http-test` z drugiej sesji). Dane pozostaną w katalogu testowym. W terminalu z testów modeli możesz usunąć zmienną zawierającą klucz poleceniem `unset MDOCS_API_KEY`; nie usuwa to sekretu z innych działających procesów.

Testy bezpośredniego HTTP potwierdziły inicjalizację, listę narzędzi i działanie keyword. Semantykę i reranking zweryfikowano przez CLI i STDIO. Pozytywny wynik lokalny nie jest jeszcze potwierdzeniem integracji za pośrednictwem ToolHive lub LiteLLM ani konfiguracji produkcyjnej.

## 13. Podsumowanie

Lista kontrolna do odznaczania po własnych testach:

- [ ] Obraz i wersja 0.1.1, konfiguracja i pusta baza działają.
- [ ] TXT/Markdown: dwa dokumenty, cztery chunki, wyszukiwanie i odczyt bez sieci.
- [ ] SQLite: tabele i metadane można odczytać z kontenera.
- [ ] WWW: pojedyncza strona, odczyt wybranego chunka.
- [ ] Sphinx Inventory: indeks strony i symboli w dozwolonym zakresie.
- [ ] Archiwa: ZIP oraz TAR.GZ indeksują po dwa dokumenty.
- [ ] Tika (opcjonalnie): PDF, DOCX, XLSX i PPTX oraz kontrolowany błąd połączenia.
- [ ] Rewizje: powtórne indeksowanie bez zmian, aktualizacja, historia, synchronizacja i przywrócenie.
- [ ] Version: równoległe wartości `1.0` i `2.0` oraz filtrowanie.
- [ ] Embeddingi (opcjonalnie): pierwszy backfill, ponowny backfill 0, hybrid i przyrostowy embedding.
- [ ] Reranking (opcjonalnie): rrf+rerank i fallback.
- [ ] Backup: zgodne statystyki, wyszukiwanie na kopii i przebudowa FTS5.
- [ ] MCP Inspector STDIO: wszystkie cztery narzędzia oraz kontrolowane błędy.
- [ ] MCP Inspector Streamable HTTP: połączenie i zapytanie keyword.

Szczegóły działania i dalsze kroki:

- [Dokumentacja CLI](CLI-REFERENCE_pl.md) — komplet poleceń i przełączników.
- [Konfiguracja](CONFIGURATION_pl.md) — parametry TOML i zmienne środowiskowe.
- [Architektura](ARCHITECTURE_pl.md) i [Baza danych](DATABASE_pl.md) — szczegóły mechanizmów.
- [Dokumentacja MCP](MCP-REFERENCE_pl.md) — parametry narzędzi, format odpowiedzi i transporty.
- [Wdrożenie](DEPLOYMENT_pl.md) — etap uruchamiania poza lokalnym testem.
- [Rozwiązywanie problemów](TROUBLESHOOTING_pl.md) — diagnostyka.
- [Dokumentacja testów](VALIDATION_pl.md) — rzeczywisty zakres weryfikacji wersji 0.1.1.
- [Mapa rozwoju](ROADMAP_pl.md) — ograniczenia i planowane rozszerzenia.
