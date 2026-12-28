[Powrót do README](../README_pl.md)

# Konfiguracja — mdocs 0.1.0

Opis ustawień `mdocs`, pliku TOML, zmiennych środowiskowych i ich współdziałania. Dokument obejmuje wszystkie parametry konfiguracyjne dostępne w wersji 0.1.0, ich wartości domyślne, dopuszczalne zakresy oraz przykłady konfiguracji.

Instrukcję pierwszego uruchomienia znajdziesz w [tutorialu](TUTORIAL_pl.md), a składnię wszystkich poleceń i przełączników w [Dokumentacji CLI](CLI-REFERENCE_pl.md).

## Przykładowy kompletny plik konfiguracji

Do zwykłego użytkowania zalecamy plik TOML: w jednym miejscu przechowuje ustawienia aplikacji i definicje wszystkich źródeł. Zmienne środowiskowe są szczególnie przydatne w zautomatyzowanych wdrożeniach, izolowanych kontenerach i mechanizmach zarządzania sekretami. Można z nich korzystać również bez pliku TOML. Wyjątkiem od zalecenia korzystania z TOML są rzeczywiste klucze API — przechowuj je poza plikiem, np. w zmiennej środowiskowej.

Nie ustawiaj tej samej opcji jednocześnie w TOML i środowisku bez świadomego powodu. Nawet pusta zmienna środowiskowa może zastąpić poprawną wartość z pliku i spowodować błąd lub nieoczekiwane zachowanie. Szczegóły dla każdego parametru podano w dalszych tabelach. Przed indeksowaniem sprawdź konfigurację za pomocą `mdocs config show` ([szczegóły](#2-priorytet-konfiguracji-i-format-wartości)).

W środowisku testowym używano LiteLLM jako bramy AI, która centralizuje dostęp do modeli, ujednolica obsługiwane interfejsy API, umożliwia zarządzanie wspólnymi kluczami i udostępnia serwery MCP przez jeden punkt integracji. LiteLLM nie jest wymagany przez `mdocs`: adresy usług embeddingowej i rerankingowej mogą wskazywać bezpośrednio na odpowiednie API zgodne z wymaganym protokołem. W swoim środowisku wpisz własne adresy i aliasy modeli. Wskazanie adresów nie włącza automatycznie żadnego z modeli; `semantic` oraz `rerank` są niezależnymi przełącznikami. Włącz je świadomie, jeżeli usługi są dostępne i chcesz ich używać.

Poniższy plik `/data/config.toml` obejmuje wszystkie klucze TOML dostępne w `mdocs 0.1.0`, pogrupowane według zastosowania. Adresy z domeną `example.internal` są przykładowe. Zanim wykonasz indeksowanie wszystkich źródeł, dopasuj lokalizacje, zamontuj pliki i zapewnij dostęp do serwisów. Usuń niepotrzebne definicje. Klucz `ca_bundle` pozostaje zakomentowany, ponieważ TOML nie obsługuje wartości `null`, a własny plik CA jest opcjonalny.

```toml
# Database and text processing
db_path = "/data/mdocs.sqlite3"
chunk_chars = 3600
max_download_bytes = 33554432
max_archive_bytes = 134217728
max_archive_members = 2000
timeout = 30.0

# Binary document extraction (Apache Tika)
tika_url = "http://tika.example.internal:9998/tika"

# Semantic retrieval and reranking
semantic = false
embedding_url = "https://models.example.internal/v1/embeddings"
embedding_model = "Qwen3-Embedding-0.6b"
embedding_batch = 16

rerank = false
rerank_url = "https://models.example.internal/rerank"
rerank_model = "Qwen3-Reranker-4b"
candidate_k = 40
max_output_tokens = 6000

# Authentication and TLS
# Leave the real secret in MDOCS_API_KEY, not in this file.
api_key = ""
# ca_bundle = "/certs/ca-bundle.crt"

# Server HTTP
http_host = "127.0.0.1"
http_port = 8080
http_allowed_hosts = []
http_allowed_origins = []

# Administrator-approved endpoint overrides for MCP clients
allowed_embedding_urls = []
allowed_rerank_urls = []

# Sources: all global keys must appear before the first [[sources]].

# Single HTTPS page (no following links)
[[sources]]
name = "python-pathlib"
location = "https://docs.python.org/3.13/library/pathlib.html"
kind = "web"
version = "3.13"
allowed_paths = ["/3.13/library/pathlib.html"]
max_depth = 0
max_pages = 1
crawl_delay = 0.1

# Sphinx inventory restricted to pathlib
[[sources]]
name = "python-symbols"
location = "https://docs.python.org/3.13/objects.inv"
kind = "sphinx"
version = "3.13"
allowed_paths = ["/3.13/objects.inv", "/3.13/library/pathlib.html"]
max_depth = 0
max_pages = 1
crawl_delay = 0.2

# Local text and Markdown documents
[[sources]]
name = "homelab"
location = "/docs"
kind = "local"
version = "1.0"
allowed_paths = []
max_depth = 2
max_pages = 100
crawl_delay = 0.1

# Local binary document extracted by Tika
[[sources]]
name = "office"
location = "/binary/sample.pdf"
kind = "local"
version = ""
allowed_paths = []
max_depth = 2
max_pages = 100
crawl_delay = 0.1

# Automatic recognition (here: local)
[[sources]]
name = "auto-test"
location = "/auto/example.txt"
kind = "auto"
version = "stable"
allowed_paths = []
max_depth = 2
max_pages = 100
crawl_delay = 0.1
```

Dostępne wartości `kind` to `auto`, `local`, `web` i `sphinx`. HTTPS jest protokołem używanym w adresie źródła, a format binarny jest rozpoznawany na podstawie dokumentu — ani `https`, ani `binary` nie są wartościami `kind`. Dlatego w przykładzie są dwie definicje `local`: jedna dla plików tekstowych i Markdown, druga dla PDF. Parametry zakresu WWW umieszczono również w definicjach lokalnych dla kompletności; nie wpływają na skanowanie plików lokalnych.

Po przygotowaniu źródeł oraz sprawdzeniu konfiguracji wystarczy uruchomić:

```bash
mdocs config show
mdocs index
```

`mdocs index` bez argumentów przetwarza kolejno wszystkie definicje `[[sources]]`, a następnie zwraca osobny raport JSON dla każdej z nich. Nie generuje automatycznie embeddingów (użyj `mdocs index --embed` lub osobno `mdocs embed`). Nie oznacza to automatycznego cyklicznego indeksowania ani usuwania brakujących plików. W kontenerze należy dodatkowo zamontować odpowiednie katalogi i zapewnić sieć; przykład uruchomienia znajduje się w [sekcji 4.2](#42-uruchamianie-wielu-źródeł).

Działanie bezargumentowego `mdocs index` sprawdzono na kodzie 0.1.0 z pięcioma definicjami: `web`, `sphinx`, lokalnym Markdown, lokalnym PDF i `auto`. Test korzystał z lokalnych plików i symulowanych usług HTTP/Tika; pierwsze wykonanie dodało dokumenty wszystkich pięciu źródeł, drugie zwróciło je jako niezmienione. Nie był to test połączenia z przykładowymi adresami z powyższego TOML.

W dalszych sekcjach opisujemy poszczególne grupy tego pliku. Znak 🟥 oznacza, że klucz nie ma odpowiadającego mu przełącznika CLI. W tabelach „Pusta zmienna” oznacza zmienną rzeczywiście istniejącą, ale o wartości `""`, a nie zmienną nieustawioną.

## Spis treści
- [Przykładowy kompletny plik konfiguracji](#przykładowy-kompletny-plik-konfiguracji)


- [1. Lokalizacja konfiguracji i bazy](#1-lokalizacja-konfiguracji-i-bazy)
- [2. Priorytet konfiguracji i format wartości](#2-priorytet-konfiguracji-i-format-wartości)
- [3. Parametry globalne](#3-parametry-globalne)
- [4. Definicje źródeł](#4-definicje-źródeł)
- [5. Usługi opcjonalne, TLS i klucz API](#5-usługi-opcjonalne-tls-i-klucz-api)
- [6. Wyszukiwanie i dobór parametrów](#6-wyszukiwanie-i-dobór-parametrów)
- [7. Dostęp do serwera MCP](#7-dostęp-do-serwera-mcp)
- [8. Przykładowe konfiguracje](#8-przykładowe-konfiguracje)
- [9. Stosowanie zmian i diagnostyka](#9-stosowanie-zmian-i-diagnostyka)

## 1. Lokalizacja konfiguracji i bazy

### 1.1. Ścieżki domyślne

| Zasób | W kontenerze projektu | Poza kontenerem, bez jawnych ustawień |
| --- | --- | --- |
| Plik TOML | `/data/config.toml` | `$XDG_CONFIG_HOME/mdocs/config.toml` lub `$HOME/.config/mdocs/config.toml` |
| Baza SQLite | `/data/mdocs.sqlite3` | `$XDG_DATA_HOME/mdocs/mdocs.sqlite3` lub `$HOME/.local/share/mdocs/mdocs.sqlite3` |

Zmienne XDG obowiązują, jeżeli zostały ustawione i nie wybrano innej lokalizacji. Dostarczony `Containerfile` ustawia zmienne `MDOCS_CONFIG=/data/config.toml` i `MDOCS_DB_PATH=/data/mdocs.sqlite3`, dlatego wewnątrz standardowego obrazu domyślne ścieżki XDG nie są używane.

| Zmienna środowiskowa | Typ | Znaczenie |
| --- | --- | --- |
| `MDOCS_CONFIG` | `string` (ścieżka) | Pełna ścieżka do wybranego pliku TOML. Pusta wartość oznacza `.`, nie ścieżkę domyślną; odczyt pliku może zakończyć się błędem. |
| `MDOCS_DB_PATH` | `string` (ścieżka) | Pełna ścieżka do używanej bazy SQLite. |
| `XDG_CONFIG_HOME` | `string` (ścieżka) | Katalog bazowy konfiguracji, jeśli nie określono `MDOCS_CONFIG` lub `--config`. |
| `XDG_DATA_HOME` | `string` (ścieżka) | Katalog bazowy danych, jeżeli nie wskazano `db_path` w TOML ani przez `MDOCS_DB_PATH`. |

`MDOCS_CONFIG`, `XDG_CONFIG_HOME` i `XDG_DATA_HOME` są zmiennymi służącymi do wyznaczania ścieżek, a nie kluczami globalnymi pliku TOML. `MDOCS_DB_PATH` ma odpowiadający mu klucz `db_path`.

Opcja globalna `--config PATH` pozwala wybrać inny plik TOML niezależnie od `MDOCS_CONFIG`. Podaje się ją przed nazwą polecenia:

```bash
mdocs --config /data/alternative.toml config show
```

Wybranie innego pliku TOML nie oznacza automatycznie przełączenia bazy. Aby w kontenerze użyć innej bazy, jawnie zmień `MDOCS_DB_PATH`:

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup-test.sqlite3 \
  localhost/mdocs:0.1.0 db stats
```

### 1.2. Inicjalizacja

Do poniższych przykładów używamy trwałego katalogu danych przygotowanego zgodnie z [tutorialem](TUTORIAL_pl.md#13-katalogi-testowe).

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  localhost/mdocs:0.1.0 config init

podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  localhost/mdocs:0.1.0 db init
```

`config init` tworzy przykładową konfigurację i nigdy nie nadpisuje istniejącego pliku. Zawiera ona domyślne adresy usług z pierwotnego środowiska developerskiego i zakomentowaną definicję źródła. Nie są to wymagane serwery zewnętrzne projektu — jeżeli będziesz korzystać z usług opcjonalnych, dopasuj ich adresy i nazwy modeli do swojego środowiska.

`db init` inicjalizuje bazę SQLite. Jeżeli plik TOML nie istnieje, `mdocs` może pracować na ustawieniach domyślnych i zmiennych środowiskowych; utworzenie TOML przez `config init` nie jest warunkiem uruchomienia programu. Błędna lokalizacja pliku konfiguracyjnego może przez to pozostać niezauważona.

### 1.3. Konfiguracja wewnątrz kontenera

Ścieżki zapisane w TOML lub przekazane do `mdocs` odnoszą się do systemu plików widocznego przez proces programu. Nie używaj ścieżki na hoście w parametrze, jeśli ten katalog w kontenerze jest zamontowany w innym miejscu.

```mermaid
flowchart LR
    subgraph H["Host"]
        D["$HOME/mdocs-test/data"]
        DOC["$HOME/mdocs-test/docs"]
        CERT["$HOME/certs"]
    end
    subgraph C["Kontener"]
        A["/data<br/>TOML + SQLite"]
        B["/docs<br/>Dokumentacja"]
        E["/certs<br/>Certyfikaty CA"]
    end
    D -->|rw| A
    DOC -->|ro| B
    CERT -->|ro| E
```

- Katalog danych zawierający bazę SQLite musi być zapisywalny także podczas pracy serwera. Kontener działa jako użytkownik o UID/GID `10001`, z mapowaniem identyfikatorów rootless Podman.
- Katalogi źródłowe i katalog certyfikatów montuj tylko do odczytu, jeżeli `mdocs` nie musi ich modyfikować.
- W przykładach używamy wspólnej etykiety SELinux `:z`, ponieważ z bazy mogą korzystać równocześnie kontenery administracyjne i serwer. Jeśli SELinux nie jest aktywny na hoście, pomiń `:z`, pozostawiając `:ro` przy montowaniach tylko do odczytu.
- W standardowym obrazie katalogiem roboczym jest `/data`. Ścieżki względne nie są automatycznie odnoszone do katalogu zawierającego wybrany TOML. Dla wdrożeń kontenerowych preferuj ścieżki bezwzględne.
- Nie zakładaj, że zapis `$HOME` wewnątrz wartości TOML zostanie podstawiony przez powłokę. TOML nie jest skryptem shell.

## 2. Priorytet konfiguracji i format wartości

### 2.1. Kolejność priorytetów

Dla parametrów, które można nadpisać na kilka sposobów, obowiązuje następująca kolejność, od najwyższego do najniższego priorytetu:

```mermaid
flowchart LR
    A["Opcja danego polecenia CLI"] -->|Brak| B["Zmienna środowiskowa<br/>MDOCS_*"]
    B -->|Brak| C["Wartość w TOML"]
    C -->|Brak| D["Wartość domyślna"]
```

Nie wszystkie ustawienia mają odpowiadający im przełącznik CLI. Dla takich ustawień pierwszeństwo ma zmienna środowiskowa, a następnie TOML. Program pomija klucz z TOML już na podstawie obecności odpowiadającej mu zmiennej środowiskowej, nawet gdy jest pusta. Dla pól typu tekstowego może zatem obowiązywać pusty tekst; dla liczb, wartości logicznych i list pusta zmienna może zakończyć uruchomienie błędem.

Jeżeli podano opcję `--config`, wybiera ona plik, a nie nadpisuje poszczególnych ustawień zapisanych w tym pliku. W szczególności domyślna zmienna `MDOCS_DB_PATH` dostarczona przez obraz kontenera nadal ma pierwszeństwo przed `db_path` w TOML.

Przykład: wybór portu HTTP:

| Warstwa | Przykładowa wartość |
| --- | --- |
| Domyślna wartość programu | `8080` |
| TOML: `http_port = 8081` | `8081` |
| Środowisko: `MDOCS_HTTP_PORT=8082` | `8082` |
| CLI: `serve --port 8083` | **`8083`** |

Przy pominięciu opcji `--port` obowiązywałaby wartość `8082`. Odrębne wywołanie `config show` pokazałoby `8082`, nie `8083`, ponieważ opcja CLI dotyczy tylko uruchomienia serwera, w którym ją podano. Opcje CLI nie nadpisują pliku TOML.

### 2.2. Parametry nadpisywane przez CLI

| `/data/config.toml` | Opcja CLI | Polecenia |
| --- | --- | --- |
| `tika_url` | `--extract-endpoint URL` | `index` |
| `embedding_url` | `--embedding-endpoint URL` | `index`, `search`, `embed` |
| `rerank_url` | `--rerank-endpoint URL` | `search` |
| `http_host` | `--host HOST` | `serve` |
| `http_port` | `--port N` | `serve` |
| `max_output_tokens` | `--max-output-tokens N` | `search`, `get`; limit na jedno wywołanie |

W przypadku `max_output_tokens` opcja CLI może jedynie ograniczyć efektywny budżet do wartości nieprzekraczającej globalnego limitu. Nie może go zwiększyć powyżej konfiguracji.

`--source`, `--version`, `--kind`, `--allowed-path`, `--max-pages` i `--max-depth` mają oddzielną semantykę dla jawnej lokalizacji i źródeł zdefiniowanych w TOML. Szczegóły opisano w [sekcji 4](#4-definicje-źródeł).

### 2.3. Typy wartości

| Typ | Przykład TOML | Przykład przypisania w Bash |
| --- | --- | --- |
| `string` | `embedding_model = "Qwen3-Embedding-0.6b"` | `export MDOCS_EMBEDDING_MODEL="Qwen3-Embedding-0.6b"` |
| `bool` | `semantic = true` | `export MDOCS_SEMANTIC=true` |
| `int` | `chunk_chars = 3600` | `export MDOCS_CHUNK_CHARS=3600` |
| `float` | `timeout = 30.0` | `export MDOCS_TIMEOUT=30.0` |
| `array[string]` | `http_allowed_hosts = ["mdocs.example.internal:18087"]` | `export MDOCS_HTTP_ALLOWED_HOSTS='["mdocs.example.internal:18087"]'` |
| `array[object]` | Tablica tabel `[[sources]]` | `export MDOCS_SOURCES='[{"name":"local","location":"/docs"}]'` |

Typy w tabelach oznaczają wartości interpretowane przez `mdocs`; wszystkie zmienne środowiskowe są w praktyce przekazywane procesowi jako tekst.

Dla wartości logicznych używaj `true` i `false`, a dla liczb zwykłej reprezentacji liczbowej. W TOML liczby dziesiętne zapisuje się z kropką, nie przecinkiem. Dla list i obiektów przekazywanych przez zmienne środowiskowe używaj poprawnego JSON — lista nazw rozdzielonych przecinkiem bez nawiasów nie jest poprawną reprezentacją tablicy.

Ścieżki, adresy URL i nazwy modeli to wartości tekstowe (`string`). Pole `ca_bundle` może być nieustawione, a `config show` pokazuje wtedy `null`. TOML nie posiada wartości `null`; aby korzystać z domyślnych ustawień CA, pomiń klucz `ca_bundle` i nie przekazuj odpowiadającej mu zmiennej środowiskowej.

### 2.4. Przekazywanie zmiennych do kontenera

```bash
export MDOCS_CHUNK_CHARS=4096
export MDOCS_SEMANTIC=false

podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  -e MDOCS_CHUNK_CHARS \
  -e MDOCS_SEMANTIC \
  localhost/mdocs:0.1.0 config show
```

Wartości wyeksportowane w powłoce hosta nie są automatycznie przekazywane do kontenera. Opcja Podmana `-e NAME` przekazuje wartość tej zmiennej z powłoki, natomiast `-e NAME=VALUE` ustawia wartość bezpośrednio dla tego kontenera. Używaj wielkich liter w nazwach `MDOCS_*` — mechanizm pomijania wartości z TOML sprawdza dokładnie nazwy zapisane wielkimi literami.

Możesz również przygotować plik środowiskowy:

```dotenv
MDOCS_SEMANTIC=false
MDOCS_RERANK=false
MDOCS_CHUNK_CHARS=4096
MDOCS_MAX_OUTPUT_TOKENS=6000
```

i przekazać go opcją Podmana `--env-file /ścieżka/do/mdocs.env`. `mdocs 0.1.0` nie wczytuje automatycznie pliku `.env` z katalogu roboczego.

**Uwaga dotycząca pustych wartości:**

- Zmienna `MDOCS_API_KEY=""` jest jawną pustą wartością — może nadpisać poprawny klucz z TOML. Zdarzyło się to w testach z MCP Inspector.
- Pusta zmienna liczbowa, logiczna lub lista zapisana jako pusty tekst nie jest równoważna brakowi zmiennej. Może spowodować błąd sprawdzania parametrów.
- `MDOCS_CA_BUNDLE=""` nie oznacza wyłączenia własnego CA. W testach została zinterpretowana jako ścieżka `.`; próba użycia jej jako pliku CA będzie niepoprawna. Usuń zmienną oraz ewentualne ustawienie `ca_bundle` w TOML, aby wrócić do domyślnej weryfikacji TLS.
- `MDOCS_SOURCES=""` powoduje błąd odczytu konfiguracji (`SettingsError`); nie jest pustą listą.
- `MDOCS_SOURCES='[]'` oznacza jawną pustą listę źródeł, zastępującą listę z TOML.

`unset NAME` w terminalu hosta usuwa zmienną z bieżącej powłoki, ale nie zmienia konfiguracji istniejących kontenerów i procesów. Gdy nie ma nadpisania środowiskowego, `mdocs` wróci do wartości z TOML albo wartości domyślnej. Zmienne zdefiniowane w samym obrazie kontenera nadal obowiązują, jeśli nie zostaną nadpisane.

### 2.5. Mechanizm sprawdzający parametry podczas uruchamiania

Ustawienia globalne są sprawdzane podczas ładowania konfiguracji (również przez `config show`). Nieznane klucze globalne w TOML powodują błąd `Extra inputs are not permitted`. Dla parametrów liczbowych podane dalej zakresy są sprawdzane przez program. Niepoprawny JSON przekazany w zmiennej listowej powoduje błąd odczytu ustawień.

Nieznane pola wewnątrz pojedynczej definicji źródła mogą zostać pominięte bez błędu w `mdocs 0.1.0`. Dlatego sprawdzaj wynik `config show` także po zmianach w `[[sources]]`. Sprawdzenie adresu endpointu jako `string` nie potwierdza jego dostępności ani zgodności z wymaganym protokołem.

## 3. Parametry globalne

W tabelach podano klucze z przykładowego pliku TOML, odpowiadające im zmienne środowiskowe oraz wartości domyślne programu (niekoniecznie wartości z przykładu). Wszystkie wartości globalne obowiązują dla jednej konfiguracji procesu `mdocs`, chyba że podano nadpisanie dla konkretnego wywołania CLI lub narzędzia MCP.

### 3.1. Baza danych, chunking i limity wejściowe

| Klucz TOML | Zmienna środowiskowa | Typ | Domyślnie | Zakres / znaczenie | Pusta zmienna środowiskowa / CLI |
| --- | --- | --- | --- | --- | --- |
| `db_path` | `MDOCS_DB_PATH` | `string` (ścieżka) | Ścieżka XDG; w obrazie `/data/mdocs.sqlite3` | Ścieżka pliku bazy SQLite. | Przyjmuje `.` (katalog zamiast pliku bazy). 🟥 Brak przełącznika CLI. |
| `chunk_chars` | `MDOCS_CHUNK_CHARS` | `int` | `3600` | `256–24000`; maksymalna długość tekstu chunka w znakach. | Błąd sprawdzania parametrów (`ValidationError`). 🟥 Brak przełącznika CLI. |
| `max_download_bytes` | `MDOCS_MAX_DOWNLOAD_BYTES` | `int` | `33554432` (32 MiB) | `1024–268435456` (256 MiB); limit rozmiaru pojedynczego odczytu / pobrania. | Błąd sprawdzania parametrów (`ValidationError`). 🟥 Brak przełącznika CLI. |
| `max_archive_bytes` | `MDOCS_MAX_ARCHIVE_BYTES` | `int` | `134217728` (128 MiB) | Co najmniej `1024`; brak górnego limitu sprawdzanego przez program. Łączny limit rozmiaru rozpakowywanej zawartości archiwum. | Błąd sprawdzania parametrów (`ValidationError`). 🟥 Brak przełącznika CLI. |
| `max_archive_members` | `MDOCS_MAX_ARCHIVE_MEMBERS` | `int` | `2000` | `1–100000`; maksymalna liczba elementów archiwum. | Błąd sprawdzania parametrów (`ValidationError`). 🟥 Brak przełącznika CLI. |
| `timeout` | `MDOCS_TIMEOUT` | `float` | `30.0` | Więcej niż `0`, maksymalnie `300`; `timeout` operacji klienta HTTP w sekundach. | Błąd sprawdzania parametrów (`ValidationError`). 🟥 Brak przełącznika CLI. |

#### chunk_chars

Domyślnie: `3600` znaków. Dopuszczalny zakres: `256–24000`.

Parametr określa maksymalną długość tekstu pojedynczego chunka tworzonego podczas indeksowania. Nie oznacza, że każdy chunk musi mieć dokładnie tyle znaków. Do długości wliczają się znaki tekstu, w tym spacje i znaki końca wiersza, ale nie metadane zapisane obok tekstu (np. tytuł dokumentu i ścieżka nagłówków). Nie jest to limit bajtów ani tokenów modelu.

Przykładowy dokument Markdown `network.md`:

```markdown
# Sieć
Adres routera: 192.0.2.1.

## DNS
Serwer nazw: 192.0.2.53.

# Kopie zapasowe
Wykonuj kopie codziennie.
```

Przy `chunk_chars = 256` algorytm najpierw tworzy trzy sekcje według nagłówków. Każda mieści się w limicie, więc powstaną trzy chunki. Pole `ordinal` to kolejny numer chunka w danej rewizji dokumentu, liczony od `0`.

| `ordinal` | `heading` | Zawartość `text` (znak `\n` oznacza nowy wiersz) |
| ---: | --- | --- |
| `0` | `Sieć` | `# Sieć\nAdres routera: 192.0.2.1.` |
| `1` | `Sieć / DNS` | `## DNS\nSerwer nazw: 192.0.2.53.` |
| `2` | `Kopie zapasowe` | `# Kopie zapasowe\nWykonuj kopie codziennie.` |

Wynik został sprawdzony na rzeczywistym algorytmie wersji 0.1.0. Dla dłuższego dokumentu program nie tnie tekstu mechanicznie co ustaloną liczbę znaków:

1. W Markdown najpierw rozdziela dokument według nagłówków ATX (`#`, `##`, …, `######`) poza rozpoznanymi blokami kodu. Każda sekcja ma oddzielną ścieżkę nagłówków.
2. Jeśli tekst sekcji przekracza limit, program preferuje koniec wiersza w drugiej połowie dopuszczalnej długości, a następnie spację.
3. Jeżeli nie znajdzie odpowiedniego miejsca, dzieli tekst dokładnie na granicy limitu, nawet w środku słowa lub wiersza kodu. Usuwa zbędne białe znaki na brzegach fragmentów. Nie tworzy celowo nakładających się chunków.

| Ustawienie | Możliwy efekt |
| --- | --- |
| Mniejsza wartość | Więcej małych chunków i potencjalnie bardziej precyzyjne trafienia. Ryzyko rozdzielenia powiązanych informacji, więcej rekordów i embeddingów do utworzenia. |
| Większa wartość | Mniej chunków i więcej kontekstu w jednym fragmencie. Ryzyko mieszania kilku tematów, mniej precyzyjne trafienia i większe wejścia dla modeli embeddingowego i rerankingowego. |

Przy doborze wartości uwzględnij też limity kontekstu modeli: `mdocs` ogranicza liczbę znaków, ale usługi modelowe mogą ograniczać liczbę tokenów. Tytuł i ścieżka nagłówków dołączane przez `mdocs` do wejścia embeddingowego również zajmują kontekst.

Zmiana `chunk_chars` dla istniejącej bazy wymaga ponownego indeksowania wszystkich dokumentów, których podział chcesz dostosować do nowej wartości. Jeśli zmiana ma objąć całą bazę, ponownie przetwórz wszystkie źródła, również te wcześniej indeksowane poza TOML. Gdy wynik podziału się zmieni, program utworzy nową aktywną rewizję dokumentu (poprzednia rewizja wraz z jej chunkami pozostaje w bazie, ale dokument otrzymuje `active = 0`; same chunki nie mają osobnego pola `active`). Gdy podział i treść pozostają identyczne, nowa rewizja nie powstaje. Jeśli korzystasz z wyszukiwania semantycznego, uzupełnij embeddingi dla nowych aktywnych chunków przez `mdocs embed`.

Wersja `0.1.0` nie oferuje konfigurowalnego nakładania fragmentów, minimalnego rozmiaru chunka ani maksymalnego poziomu nagłówka Markdown.

🟥 Brak przełącznika CLI dla `chunk_chars`. Pusta `MDOCS_CHUNK_CHARS` powoduje błąd sprawdzania parametrów.

#### Limity wejściowe

| Limit | Co jest sprawdzane |
| --- | --- |
| `max_download_bytes` | Pojedynczy plik lokalny, pobierany plik lub strona HTTP, sam plik archiwum, rozpakowany pojedynczy element archiwum, odpowiedź Tika oraz odpowiedź usługi embeddingowej lub rerankingowej. |
| `max_archive_bytes` | Łączny deklarowany rozmiar elementów archiwum po dekompresji. Limit ten ogranicza także rozmiar zdekompresowanego Sphinx Inventory. |
| `max_archive_members` | Liczba wpisów ZIP lub TAR, w tym wpisów katalogów i wpisów, których format nie jest indeksowany. |

```mermaid
flowchart LR
    A["Plik ZIP / TAR"] --> B["max_download_bytes<br/>rozmiar pliku"]
    B --> C["max_archive_bytes<br/>max_archive_members<br/>suma rozmiarów i liczba wpisów"]
    C --> D["max_download_bytes<br/>rozmiar pojedynczego wpisu"]
    D --> E["Ekstrakcja<br/>i indeksowanie"]
```

Diagram przedstawia trzy kontrole wykonywane przez `mdocs`: najpierw `max_download_bytes` ogranicza rozmiar samego pliku ZIP/TAR. Podczas rozpakowywania `max_archive_bytes` ogranicza łączny deklarowany rozmiar wpisów, a `max_archive_members` ich liczbę. Dla każdego pojedynczego wpisu ponownie obowiązuje `max_download_bytes`, zarówno przy sprawdzaniu deklarowanego rozmiaru, jak i odczycie zawartości. Kontrole wpisów są wykonywane w trakcie rozpakowywania, nie w trzech osobnych przebiegach całego archiwum.

Zwiększenie `max_archive_bytes` nie zmienia pozostałych limitów. Żaden z nich nie jest limitem wielkości bazy ani całkowitego zużycia pamięci. Przekroczenie limitu kończy przetwarzanie danego archiwum błędem, ale wcześniej zapisane dokumenty mogą pozostać w bazie.

Wartości rozmiarów podaje się w **bajtach**. 1 MiB = 1048576 bajtów. Przykładowe zwiększenie limitów, gdy jest to potrzebne dla zaufanego zbioru dokumentów:

```toml
max_download_bytes = 67108864
max_archive_bytes = 268435456
max_archive_members = 4000
```

Pamiętaj o wpływie podwyższonych limitów na zużycie pamięci i czas przetwarzania. Brak górnego ograniczenia sprawdzanego przez program dla `max_archive_bytes` nie oznacza, że dowolny rozmiar archiwum można bezpiecznie przetworzyć na danej maszynie.

🟥 Brak przełączników CLI dla `max_download_bytes`, `max_archive_bytes` i `max_archive_members`.

#### timeout

Parametr `timeout` określa, jak długo `mdocs` czeka na poszczególne operacje HTTP (np. połączenie lub odczyt danych) podczas pobierania dokumentacji przez `--kind web` lub `--kind sphinx`. Obowiązuje również przy komunikacji z Tika, usługą embeddingową i rerankerem. Nie jest to limit czasu całego indeksowania ani limit długości sesji ustalany przez zdalny serwer HTTP/HTTPS.

🟥 Brak przełącznika CLI dla `timeout`. Pusta `MDOCS_TIMEOUT` powoduje błąd sprawdzania parametrów.

### 3.2. Endpointy usług i uwierzytelnianie

| Klucz TOML | Zmienna środowiskowa | Typ | Domyślnie | Znaczenie | Pusta zmienna środowiskowa / CLI |
| --- | --- | --- | --- | --- | --- |
| `tika_url` | `MDOCS_TIKA_URL` | `string` | Adres środowiska developerskiego¹ | Pełny URL ekstrakcji zgodnej z Apache Tika `HTTP PUT`. | Pusty URL; ekstrakcja binarna nie zadziała. |
| `embedding_url` | `MDOCS_EMBEDDING_URL` | `string` | Adres środowiska developerskiego¹ | Pełny URL endpointu zgodnego z OpenAI Embeddings API. | Pusty URL; zapytanie do usługi nie zadziała. |
| `embedding_model` | `MDOCS_EMBEDDING_MODEL` | `string` | `qwen3-embedding-0.6b` | Nazwa / alias modelu embeddingowego. | Pusta nazwa modelu; usługa może odrzucić żądanie. 🟥 Brak przełącznika CLI. |
| `rerank_url` | `MDOCS_RERANK_URL` | `string` | Adres środowiska developerskiego¹ | Pełny URL rerankingu zgodnego z Cohere API. | Pusty URL; zapytanie do usługi nie zadziała. |
| `rerank_model` | `MDOCS_RERANK_MODEL` | `string` | `qwen3-reranker-4b` | Nazwa / alias modelu rerankingowego. | Pusta nazwa modelu; usługa może odrzucić żądanie. 🟥 Brak przełącznika CLI. |
| `api_key` | `MDOCS_API_KEY` | `string` (sekret) | **Pusty ciąg znaków** | Wspólny klucz `Bearer` do usług modelowych. | Zastępuje wartość z TOML pustym tekstem; brak nagłówka autoryzacji. 🟥 Brak przełącznika CLI. |
| `ca_bundle` | `MDOCS_CA_BUNDLE` | `string` (ścieżka) / nieustawiony | Nieustawiony (`null` w `config show`) | Ścieżka do pliku z zaufanymi certyfikatami CA w formacie PEM. | Przyjmuje `.`; niepoprawny plik CA. 🟥 Brak przełącznika CLI. |

¹ W kodzie i szablonie konfiguracji wersji `0.1.0` zapisane są adresy pierwotnego środowiska developerskiego. Pominięto je tutaj ze względu na prywatność. Przed włączeniem usług opcjonalnych ustaw własne adresy w TOML lub zmiennych środowiskowych. Nazwy modeli w tabeli odpowiadają wartościom domyślnym tej wersji. Nie należy traktować ich jako ogólnodostępnych usług dostarczanych wraz z projektem. `mdocs` nie pobiera modeli samodzielnie i nie wymaga tych usług do podstawowego wyszukiwania `keyword`. Więcej: [sekcja 5](#5-usługi-opcjonalne-tls-i-klucz-api).

### 3.3. Wyszukiwanie i embeddingi

| Klucz TOML | Zmienna środowiskowa | Typ | Domyślnie | Zakres / znaczenie | Pusta zmienna środowiskowa / CLI |
| --- | --- | --- | --- | --- | --- |
| `semantic` | `MDOCS_SEMANTIC` | `bool` | `false` | Włącza wyszukiwanie semantyczne w trybie `auto`. | Błąd sprawdzania parametrów (`ValidationError`). 🟥 Brak przełącznika CLI. |
| `rerank` | `MDOCS_RERANK` | `bool` | `false` | Włącza reranking w trybach `auto` i `hybrid`, jeśli są kandydaci. | Błąd sprawdzania parametrów (`ValidationError`). 🟥 Brak przełącznika CLI. |
| `candidate_k` | `MDOCS_CANDIDATE_K` | `int` | `40` | `5–200`; bazowy limit kandydatów BM25, wyszukiwania wektorowego i rankingu przekazywanego do rerankera ([szczegóły](#63-candidate_k-i-limit-wyników)). | Błąd sprawdzania parametrów (`ValidationError`). 🟥 Brak przełącznika CLI. |
| `embedding_batch` | `MDOCS_EMBEDDING_BATCH` | `int` | `16` | `1–128`; liczba tekstów wysyłanych w jednej partii generowania embeddingów. | Błąd sprawdzania parametrów (`ValidationError`). 🟥 Brak przełącznika CLI. |
| `max_output_tokens` | `MDOCS_MAX_OUTPUT_TOKENS` | `int` | `6000` | `512–30000`; wewnętrzny limit rozmiaru danych odpowiedzi w bajtach UTF-8, nie w tokenach modelu ([szczegóły](#64-max_output_tokens)). | Błąd sprawdzania parametrów (`ValidationError`). |

Parametry te nie konfigurują samego modelu językowego. `mdocs` nie ustawia jego okna kontekstowego, temperatury czy maksymalnej długości generowanego tekstu. Zobacz [sekcję 6](#6-wyszukiwanie-i-dobór-parametrów).

### 3.4. Lista źródeł

| Klucz TOML | Zmienna środowiskowa | Typ | Domyślnie | Znaczenie | Pusta zmienna środowiskowa / CLI |
| --- | --- | --- | --- | --- | --- |
| `sources` | `MDOCS_SOURCES` | `array[object]` | `[]` | Definicje źródeł wielokrotnego indeksowania. W TOML zapis jako `[[sources]]`. | Błąd odczytu listy (`SettingsError`). 🟥 Brak przełącznika CLI. |

Opis wszystkich pól pojedynczego źródła znajduje się w [sekcji 4](#4-definicje-źródeł).

### 3.5. Serwer HTTP i dopuszczone endpointy

| Klucz TOML | Zmienna środowiskowa | Typ | Domyślnie | Zakres / znaczenie | Pusta zmienna środowiskowa / CLI |
| --- | --- | --- | --- | --- | --- |
| `http_host` | `MDOCS_HTTP_HOST` | `string` | `127.0.0.1` | Adres nasłuchiwania serwera HTTP. | Pusty adres; nie wraca do wartości domyślnej. Nie ustawiaj pustego adresu. |
| `http_port` | `MDOCS_HTTP_PORT` | `int` | `8080` | `1–65535`; port nasłuchiwania serwera HTTP. | Błąd sprawdzania parametrów (`ValidationError`). |
| `http_allowed_hosts` | `MDOCS_HTTP_ALLOWED_HOSTS` | `array[string]` | `[]` | Pozwala użyć dodatkowych adresów lub nazw hosta, pod którymi klient łączy się z serwerem HTTP ([szczegóły](#72-dozwolone-host-i-origin)). | Błąd odczytu listy (`SettingsError`). 🟥 Brak przełącznika CLI. |
| `http_allowed_origins` | `MDOCS_HTTP_ALLOWED_ORIGINS` | `array[string]` | `[]` | Pozwala na dodatkowe adresy stron WWW, z których przeglądarka nawiązuje połączenie ([szczegóły](#72-dozwolone-host-i-origin)). | Błąd odczytu listy (`SettingsError`). 🟥 Brak przełącznika CLI. |
| `allowed_embedding_urls` | `MDOCS_ALLOWED_EMBEDDING_URLS` | `array[string]` | `[]` | Pozwala klientowi MCP wskazać inny zatwierdzony serwer embeddingowy ([szczegóły](#73-zatwierdzanie-dodatkowych-endpointów-modelowych)). | Błąd odczytu listy (`SettingsError`). 🟥 Brak przełącznika CLI. |
| `allowed_rerank_urls` | `MDOCS_ALLOWED_RERANK_URLS` | `array[string]` | `[]` | Pozwala klientowi MCP wskazać inny zatwierdzony serwer rerankera ([szczegóły](#73-zatwierdzanie-dodatkowych-endpointów-modelowych)). | Błąd odczytu listy (`SettingsError`). 🟥 Brak przełącznika CLI. |

## 4. Definicje źródeł

### 4.1. Pola pojedynczego źródła

Plik TOML może zawierać dowolną liczbę definicji `[[sources]]`, które pozwalają ponownie indeksować dokumentację bez podawania wszystkich parametrów w CLI.

| Pole w `[[sources]]` | Typ | Domyślnie | Zakres / znaczenie |
| --- | --- | --- | --- |
| `name` | `string` | Wymagane | `1–128` znaków; nazwa przestrzeni nazw (`source`). |
| `location` | `string` | Wymagane | Ścieżka do pliku lub katalogu albo URL HTTP(S). |
| `kind` | `string` | `auto` | `auto`, `local`, `web`, `sphinx`. |
| `version` | `string` | **Pusty ciąg znaków** | `0–128` znaków; dowolna etykieta tekstowa dokumentacji. |
| `allowed_paths` | `array[string]` | `[]` | Dozwolone ścieżki URL w trybach `web` i `sphinx`; pusta lista oznacza domyślny zakres wynikający z URL źródła. |
| `max_depth` | `int` | `2` | `0–20`; maksymalna głębokość podążania za linkami HTML. |
| `max_pages` | `int` | `100` | `1–10000`; limit odwiedzanych URL stron. |
| `crawl_delay` | `float` | `0.1` | `0–60` s; przerwa przed kolejnymi pobraniami stron. |

Pole `location` odpowiada argumentowi pozycyjnemu polecenia `index`, nie przełącznikowi `--location`. Pozostałe odpowiedniki dla jawnej lokalizacji to `name` → `--source`, `kind` → `--kind`, `version` → `--version`, `allowed_paths` → `--allowed-path`, `max_depth` → `--max-depth`, `max_pages` → `--max-pages`. 🟥 Brak przełącznika CLI dla `location` (jest argumentem pozycyjnym) oraz `crawl_delay` (konfigurowalny w definicji źródła).

Dla pól należących do pojedynczej definicji źródła nie istnieją oddzielne zmienne globalne `MDOCS_KIND`, `MDOCS_VERSION`, `MDOCS_MAX_PAGES` itd. Ustawia się je w konkretnej tabeli `[[sources]]` albo zastępując całą listę przez `MDOCS_SOURCES`. Część pól można też podać w CLI przy indeksowaniu jawnej lokalizacji.

`name` to logiczna przestrzeń nazw, a `version` to dodatkowy filtr tekstowy, np. `3.13`, `stable` lub `snapshot-2026-01`. Nie są to mechanizmy separacji baz lub kontroli uprawnień. Program nie interpretuje `version` jako liczby ani nie wybiera automatycznie najnowszej wersji. Identyczność dokumentu określa kombinacja `source`, `uri` i `version`.

### 4.2. Uruchamianie wielu źródeł

Posłuż się definicjami z [przykładowego kompletnego pliku](#przykładowy-kompletny-plik-konfiguracji). Wszystkie klucze globalne TOML muszą znaleźć się przed pierwszą tabelą `[[sources]]`. Klucz wpisany po jej nagłówku staje się polem tej tabeli, a nie ustawieniem globalnym, i może zostać zignorowany.

Aby przetworzyć wyłącznie definicję o nazwie `homelab`:

```bash
mdocs index --source homelab
```

Aby przetworzyć wszystkie pięć definicji, korzystając z pliku konfiguracyjnego na hoście i obrazu kontenera:

```bash
podman run --rm \
  -v "$HOME/mdocs-test/data:/data:z" \
  -v "$HOME/mdocs-test/docs:/docs:ro,z" \
  -v "$HOME/mdocs-test/binary:/binary:ro,z" \
  -v "$HOME/mdocs-test/auto:/auto:ro,z" \
  localhost/mdocs:0.1.0 index
```

Wymaga przygotowania przykładowych katalogów i plików, działającej usługi Tika oraz łączności z serwisami WWW; w razie potrzeby zamontuj także własny zestaw CA. Jeżeli ustawisz rzeczywisty klucz API, przekazuj go tylko do procesów, które go potrzebują. Bez `--embed` indeksowanie nie korzysta z modeli embeddingowych ani rerankera.

Program odczytuje wszystkie definicje w kolejności z pliku i próbuje zaindeksować każdą z nich. Jeżeli żadna definicja nie pasuje lub lista jest pusta, polecenie zakończy się błędem. Jeżeli przetwarzanie zgłosi błędy w raportach poszczególnych źródeł, program zwróci kod wyjścia `4` po zakończeniu pętli. Nie jest to automatyczna synchronizacja harmonogramu ani usuwanie dokumentów; to jednorazowa operacja administracyjna.

### 4.3. Typ i zakres źródła zdalnego

| `kind` | Zachowanie |
| --- | --- |
| `auto` | Rozpoznaje lokalizację HTTP(S) jako `web`; w pozostałych przypadkach wybiera `local`. Nie wykrywa automatycznie Sphinx Inventory. |
| `local` | Odczytuje wskazany plik lub skanuje katalog. |
| `web` | Pobiera adres początkowy i może odwiedzać kolejne URL w dozwolonym zakresie. |
| `sphinx` | Odczytuje Sphinx Inventory v2, następnie pozyskuje strony i informacje o symbolach z inventory. |

**Prefiks ścieżki** to początkowa część ścieżki URL, określająca zakres, w którym program może pobierać dokumentację. Nie jest to osobny parametr konfiguracyjny w sekcji `[[sources]]`. Przy pustej liście `allowed_paths` program `mdocs` wyznacza prefiks automatycznie na podstawie adresu początkowego `location`:

- Jeżeli ścieżka URL kończy się znakiem `/`, zostaje zachowana w całości.
- W przeciwnym razie program odrzuca ostatni segment ścieżki, pozostawiając ścieżkę katalogu nadrzędnego (odpowiednik operacji `dirname` na ścieżce URL, z zachowaniem końcowego ukośnika). Nie sprawdza rozszerzenia pliku ani nie szuka wspólnego prefiksu w odnalezionych linkach.

| `location` | Automatyczny prefiks |
| --- | --- |
| `https://docs.python.org/3.13/library/pathlib.html` | `/3.13/library/` |
| `https://docs.python.org/3.13/objects.inv` | `/3.13/` |
| `https://docs.example.internal/manual/` | `/manual/` |
| `https://docs.example.internal/manual` | `/` |

Końcowy ukośnik ma zatem znaczenie także w adresach bez rozszerzenia pliku. Niepusta lista `allowed_paths` zastępuje automatyczny prefiks. Dopasowanie obejmuje dokładną ścieżkę lub prefiks na granicy segmentu i nie pozwala wychodzić poza ten sam schemat, host i port. Kontrola jest stosowana także do przekierowań. W trybie `sphinx` dozwolony zakres musi obejmować również pobierany plik inventory.

Mechanizm ten dotyczy źródeł zdalnych (`web`, `sphinx` oraz `auto` rozpoznanego jako `web`). Dla źródeł lokalnych program nie wyznacza takiego prefiksu.

Przykłady pustej listy `allowed_paths = []` (pozostałe pola jak w głównym pliku):

```toml
# web: default prefix /3.13/library/
[[sources]]
name = "python-web"
kind = "web"
location = "https://docs.python.org/3.13/library/pathlib.html"
allowed_paths = []

# sphinx: default prefix /3.13/
[[sources]]
name = "python-sphinx"
kind = "sphinx"
location = "https://docs.python.org/3.13/objects.inv"
allowed_paths = []

# local: allowed_paths has no effect
[[sources]]
name = "homelab"
kind = "local"
location = "/docs"
allowed_paths = []

# auto + URL: same as web; prefix /manual/
[[sources]]
name = "auto-web"
kind = "auto"
location = "https://docs.example.internal/manual/"
allowed_paths = []

# auto + file: same as local
[[sources]]
name = "auto-local"
kind = "auto"
location = "/auto/example.txt"
allowed_paths = []
```

- `web`: linki do innych stron w `/3.13/library/` mogą być odwiedzane, ale nie linki do `/3.13/tutorial/` ani do innej domeny. Przy `max_depth = 0` zostanie pobrana tylko strona początkowa.
- `sphinx`: program pobiera inventory z `/3.13/objects.inv`, a następnie uwzględnia adresy symboli z tego katalogu i jego podkatalogów, z ograniczeniami `max_pages` i `max_depth`. Pusta lista może więc poszerzyć zakres znacznie poza moduł `pathlib`.
- `local`: lista `allowed_paths` jest ignorowana. Jeżeli `location` wskazuje katalog (np. `/docs`), program skanuje obsługiwane pliki w tym katalogu i jego podkatalogach. Jeżeli wskazuje plik (np. `/docs/example.md`), indeksowany jest tylko ten plik, a nie cały katalog nadrzędny. Dotyczy to również lokalnego PDF, który jest przekazywany do Tika.
- `auto`: adres z prefiksem `http://` lub `https://` działa jak `web`, lokalizacja plikowa jak `local`. Nie rozpoznaje automatycznie inventory jako `sphinx`.

Sphinx może utworzyć osobne dokumenty dla symboli wskazujących różne kotwice na tej samej stronie. Dlatego `max_pages=1` nie oznacza maksymalnie jednego rekordu dokumentu; ogranicza odwiedzane URL stron, z wyłączeniem osobnego pobrania inventory. `max_depth=0` blokuje podążanie za kolejnymi linkami HTML, ale nie wyklucza pobierania stron wskazanych przez inventory.

Wartość `crawl_delay` dotyczy kolejnych pobrań stron, nie czasu przetwarzania pojedynczego dokumentu, nie limitu zapytań do Tika i nie przerw między partiami embeddingów. Dla jawnej lokalizacji podanej bezpośrednio w CLI stosowana jest domyślna wartość `0.1` s; wersja 0.1.0 nie ma przełącznika `--crawl-delay`.

### 4.4. Zastępowanie definicji przez środowisko

`MDOCS_SOURCES` zastępuje całą listę `[[sources]]`, nie pojedynczą definicję.

- `MDOCS_SOURCES=""` — ustawiona, ale pusta zmienna powoduje pominięcie listy TOML i błąd odczytu ustawień (`SettingsError`).
- `MDOCS_SOURCES='[]'` — poprawny JSON, lecz pusta lista definicji; `mdocs index` bez jawnej lokalizacji zakończy się błędem braku skonfigurowanego źródła. Nie usuwa dokumentów z bazy.
- Nieustawiona zmienna — lista z TOML pozostaje dostępna.

Przed uruchomieniem sprawdź środowisko, szczególnie gdy podczas testów łączysz zmienne z TOML. `mdocs config show` przedstawia efektywne ustawienia, natomiast `mdocs sources` pokazuje źródła już zaindeksowanych aktywnych dokumentów.

🟥 Brak przełącznika CLI zastępującego całą listę `sources`.

### 4.5. Indeksowanie jawnej lokalizacji a źródła z konfiguracji

```bash
# Jawna lokalizacja i parametry CLI.
mdocs index /docs --source homelab --version 1.0

# Lokalizacja i pola z definicji homelab w TOML.
mdocs index --source homelab
```

W drugim przypadku opcje `--kind`, `--version`, `--allowed-path`, `--max-pages` oraz `--max-depth` nie nadpisują pól skonfigurowanego źródła w `mdocs 0.1.0`. Aby zmienić te pola, edytuj konkretną definicję albo przekaż jawną lokalizację z odpowiednimi opcjami.

Opcje `--sync` i `--embed` nadal są jednorazowymi opcjami CLI dla całego wywołania. Nie definiuje się ich jako pól źródła w TOML. Administrator decyduje, kiedy synchronizować stan dokumentacji i kiedy generować brakujące embeddingi.

> Przed użyciem `--sync` upewnij się, że źródło jest kompletne i dedykowane danej kombinacji `source` i `version`. Jeżeli kilka definicji dzieli tę samą przestrzeń i `version`, synchronizacja każdej z nich oddzielnie może dezaktywować dokumenty drugiej. `--sync` działa na całej kombinacji `source` i `version`, a nie tylko na wskazanym katalogu. Zobacz [Dokumentację CLI](CLI-REFERENCE_pl.md#26-synchronizacja).

## 5. Usługi opcjonalne, TLS i klucz API

### 5.1. Apache Tika

Apache Tika jest opcjonalną usługą ekstrakcji treści dokumentów binarnych, m.in. PDF, DOCX, XLSX i PPTX. `mdocs` wysyła zawartość dokumentu przez `HTTP PUT` i oczekuje odpowiedzi tekstowej. Nie jest potrzebny LLM ani model embeddingowy do wykonania samej ekstrakcji.

Przykładowa konfiguracja:

```toml
tika_url = "http://tika.example.internal:9998/tika"
```

albo:

```bash
export MDOCS_TIKA_URL="http://tika.example.internal:9998/tika"
```

Podaj pełny adres endpointu ekstrakcji, nie tylko adres hosta; `mdocs` nie dopisuje automatycznie `/tika`. Dostosuj port i nazwę hosta do swojej instancji. W warstwie aplikacji `mdocs 0.1.0` nie ma ustawienia uwierzytelniania ani klucza API dla Tika. Klucz `MDOCS_API_KEY` służy wyłącznie wychodzącym zapytaniom do usług modelowych.

Podczas indeksowania plików binarnych potrzebna jest łączność z Tika. Po zapisaniu wyekstrahowanego tekstu zwykłe wyszukiwanie `keyword` i odczyt dokumentu nie wymagają tej usługi. Instrukcja lokalnego uruchomienia Tika i testy formatów: [tutorial](TUTORIAL_pl.md#7-pdf-i-office-przez-apache-tika).

### 5.2. Endpointy modelowe

`mdocs` obsługuje odpowiednie protokoły HTTP, a nie konkretnego dostawcę usług. LiteLLM może pełnić rolę bramy do własnych modeli, lecz nie jest wymagany, jeżeli właściwe endpointy są dostępne bezpośrednio.

| Usługa | Interfejs | Przykładowa ścieżka | Modele wykorzystane w testach |
| --- | --- | --- | --- |
| Embedding | OpenAI-compatible Embeddings API | `/v1/embeddings` | `Qwen3-Embedding-0.6b` (`1024` wymiary) |
| Rerank | Cohere-compatible reranking | `/rerank` | `Qwen3-Reranker-4b` |

```toml
embedding_url = "https://models.example.internal/v1/embeddings"
embedding_model = "Qwen3-Embedding-0.6b"

rerank_url = "https://models.example.internal/rerank"
rerank_model = "Qwen3-Reranker-4b"
```

Adresy są przykładowe. Do `mdocs` podawaj pełny URL obsługujący dany rodzaj zapytania. Nie podawaj samego API base ani endpointu chat completions. Nazwy modeli muszą odpowiadać rzeczywistym aliasom dostępnym na wybranym endpoincie, także pod względem wielkości liter. Program nie negocjuje automatycznie modelu ani nie wybiera go na podstawie listy modeli z gateway.

Podanie adresów i nazw modeli nie włącza automatycznie wyszukiwania semantycznego, rerankingu ani generowania wektorów. Za to odpowiadają ustawienia `semantic`, `rerank` oraz polecenie `embed` lub przełącznik `index --embed`.

🟥 Brak przełączników CLI dla `embedding_model` i `rerank_model`.

### 5.3. Klucz API

`MDOCS_API_KEY` jest jednym wspólnym kluczem dla zapytań do endpointu embeddingowego i rerankingowego. Jeśli ma niepustą wartość, `mdocs` przekazuje ją w nagłówku HTTP `Authorization` w formie `Bearer`. W wersji 0.1.0 nie ma osobnych kluczy dla obu endpointów. Wysyłaj dokumenty i klucz jedynie do zaufanych usług.

Zamiast zapisywać klucz w `config.toml` lub w treści polecenia, wczytaj go do aktywnej sesji Bash:

```bash
read -rsp 'Model services API key: ' MDOCS_API_KEY
printf '\n'
export MDOCS_API_KEY
```

`read -rsp` nie wyświetla wpisywanych znaków ani nie zapisuje ich w historii poleceń powłoki; w historii pozostaje samo polecenie `read`. Następnie przekaż klucz do kontenera przez `-e MDOCS_API_KEY` lub odpowiedni mechanizm zarządzania sekretami. Nie wprowadzaj rzeczywistej wartości klucza bezpośrednio do argumentów polecenia. Nie używaj `set -x` w trakcie tej procedury.

> Klucz może być nadal dostępny dla administratora lub procesów mających dostęp do środowiska uruchomionego kontenera. Maskowanie przez `config show` nie jest mechanizmem szyfrowania ani ochrony dostępu do środowiska procesów. Nie umieszczaj kluczy w repozytorium i nie pokazuj ich na zrzutach ekranu.

🟥 Brak przełącznika CLI dla `api_key`.

### 5.4. Własny urząd certyfikacji (CA)

Domyślnie `mdocs` korzysta z mechanizmu weryfikacji TLS klienta HTTP. Jeśli Twój endpoint HTTPS używa własnego zaufanego CA, możesz wskazać plik zawierający certyfikaty CA w formacie PEM.

#### Utworzenie własnego zestawu CA w Fedora 45

Fedora wskazuje właściwy plik zestawu zaufanych certyfikatów PEM jako `/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem`. Dawne ścieżki pod `/etc/pki/tls/certs/` lub `/etc/ssl/` mogą być dowiązaniami albo być nieobecne po zmianach w dystrybucji. Źródła: [zmiana w Fedora Project](https://fedoraproject.org/wiki/Changes/droppingOfCertPemFile), [test pakietu ca-certificates](https://fedoraproject.org/wiki/QA:Testcase_ca_certificate), [lista plików pakietu Fedora 45](https://packages.fedoraproject.org/pkgs/ca-certificates/ca-certificates/fedora-45-updates.html).

Najpierw potwierdź lokalizację na swoim hoście Fedora 45, a następnie utwórz kopię pliku dla `mdocs`. Zakładamy, że `myCA.crt` jest zweryfikowanym publicznym certyfikatem Twojego CA w formacie PEM, nie kluczem prywatnym.

```bash
sudo dnf install ca-certificates
system_bundle=/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem
test -f "$system_bundle" && test ! -L "$system_bundle" || { echo "Invalid CA bundle path" >&2; exit 1; }
stat -c '%F %n' "$system_bundle"
openssl x509 -in myCA.crt -noout -subject -issuer -fingerprint -sha256 || exit 1

mkdir -p "$HOME/certs"
cp "$system_bundle" "$HOME/certs/ca-bundle.crt"
printf '\n' >> "$HOME/certs/ca-bundle.crt"
cat myCA.crt >> "$HOME/certs/ca-bundle.crt"
```

W ten sposób zestaw zawiera certyfikaty z systemu oraz własne CA. Nie dopisuj certyfikatu bezpośrednio do systemowego pliku generowanego przez Fedora: aktualizacja pakietu lub `update-ca-trust` może go odtworzyć, a zmiana wpłynęłaby na inne aplikacje. W razie aktualizacji publicznych certyfikatów ponownie utwórz kopię i dołącz własny certyfikat. Podana procedura nie instaluje własnego CA w magazynie zaufania hosta.

Przygotuj dedykowany katalog na hoście, np. `$HOME/certs`, zawierający odpowiedni plik z certyfikatami. Nazwa `ca-bundle.crt` jest tylko przykładem. Odkomentuj `ca_bundle = "/certs/ca-bundle.crt"` w przykładowym TOML, a następnie przekaż katalog do kontenera w trybie tylko do odczytu:

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  -v "$HOME/certs:/certs:ro,z" \
  localhost/mdocs:0.1.0 config show
```

Ten przykład sprawdza widoczną konfigurację. Nie wykonuje połączenia TLS. Przy faktycznym użyciu serwisu modelowego, Tika lub źródła WWW kontener musi mieć łączność z tym serwisem.

Alternatywnie ustaw `MDOCS_CA_BUNDLE=/certs/ca-bundle.crt` i przekaż tę zmienną opcją `-e MDOCS_CA_BUNDLE`. W obu przypadkach pozostaw zamontowany katalog.

`mdocs 0.1.0` tworzy kontekst TLS za pomocą `ssl.create_default_context(cafile=...)`, gdy podano własny plik CA. Wskazany plik określa zaufane certyfikaty w tym kontekście zamiast automatycznego dołączania ich do domyślnego zestawu. Nie modyfikuje systemowego pliku CA.

```mermaid
flowchart LR
    A{"Ustawiono ca_bundle?"}
    A -->|Nie| B["Domyślna weryfikacja TLS<br/>klienta HTTP"]
    A -->|Tak| C["Zaufanie na podstawie<br/>wskazanego pliku PEM"]
    B --> D["Połączenie HTTPS"]
    C --> D
```

Ustawienie dotyczy wszystkich klientów HTTP tworzonych przez `mdocs`: pobierania dokumentacji, Tika, embeddingów i rerankingu. Jeśli wszystkie używane usługi mają poprawne łańcuchy certyfikatów podpisane przez Twoje zaufane wewnętrzne CA, sam certyfikat tego CA może wystarczyć. Jeżeli `mdocs` ma korzystać także z publicznych serwisów HTTPS, przygotuj bundle obejmujący potrzebne publiczne CA oraz własny wewnętrzny CA.

Nazwa pliku jest dowolna, ale musi zawierać właściwe certyfikaty w formacie PEM, nie prywatne klucze. Nie montuj całego katalogu z kluczami prywatnymi. Użytkownik kontenera musi mieć odpowiednie prawa odczytu.

Jeśli własny bundle przestaje być potrzebny, usuń opcję `ca_bundle` z TOML oraz przestań przekazywać `MDOCS_CA_BUNDLE`. Nie używaj pustej ścieżki jako wartości zastępczej. W `mdocs 0.1.0` nie ma opcji wyłączenia weryfikacji TLS. Konfiguracja urzędu certyfikacji i generowanie certyfikatów wykraczają poza ten dokument.

Przykłady diagnostyki z obrazu narzędziowego, także dla LiteLLM z własnym CA: [tutorial](TUTORIAL_pl.md#93-diagnostyka-tls-i-api-przed-uruchomieniem-mdocs).

🟥 Brak przełącznika CLI dla `ca_bundle`.

## 6. Wyszukiwanie i dobór parametrów

### 6.1. semantic i rerank

Ustawienia logiczne kontrolują automatyczny dobór ścieżki wyszukiwania. Klient MCP lub administrator CLI nadal może wskazać konkretny tryb wyszukiwania.

| `semantic` | `rerank` | Oczekiwane zachowanie trybu `auto` |
| --- | --- | --- |
| `false` | `false` | BM25, bez usług modelowych. |
| `true` | `false` | BM25 + wyszukiwanie wektorowe, połączenie rankingów RRF, jeżeli dostępne są trafienia wektorowe. |
| `false` | `true` | BM25 + reranking jego kandydatów. |
| `true` | `true` | BM25 + wyszukiwanie wektorowe + RRF + opcjonalne ponowne uszeregowanie przez reranker. |

Tabela opisuje zamierzoną ścieżkę przy poprawnym działaniu usług i dostępnych kandydatach. W razie ich niedostępności program może przejść na wcześniejszy ranking.

`mode=keyword` zawsze pomija zapytania modelowe, niezależnie od powyższych ustawień. `mode=hybrid` próbuje wyszukiwania wektorowego niezależnie od `semantic`, natomiast reranking nadal zależy od `rerank`. Jeśli nie zgromadzono wektorów dla wybranego modelu albo endpoint embeddingowy jest niedostępny, program może zachować wyniki BM25. Jeśli awarii ulegnie reranker, zachowuje wcześniejszy ranking.

Nie włączaj trybu semantycznego z oczekiwaniem, że same ustawienia automatycznie utworzą embeddingi podczas każdego zwykłego indeksowania.

🟥 Brak bezpośrednich przełączników CLI dla `semantic` i `rerank`. Parametr `--mode` wybiera tryb danego zapytania, ale nie jest odpowiednikiem tych dwóch ustawień.

### 6.2. embedding_batch i identyfikacja modelu

`embedding_batch` określa liczbę tekstów przekazywanych w jednym żądaniu do usługi embeddingowej podczas uzupełniania brakujących embeddingów. Parametr nie jest rozmiarem chunka, liczbą wektorów zwracanych przez wyszukiwarkę ani równoległością zadań modelu.

Zwiększenie wartości może zmniejszyć liczbę wywołań HTTP, ale jednocześnie zwiększa rozmiar pojedynczego żądania i obciążenie endpointu. Jeżeli usługa ogranicza liczbę wejść w żądaniu, kontekst modelu lub całkowity rozmiar żądania, zmniejsz partię, np.:

```toml
embedding_batch = 8
```

Zmiana wielkości partii nie powoduje konieczności przeliczania istniejących embeddingów. Przy ponownym uruchomieniu uzupełniania embeddingów zapisywane są brakujące wektory.

W `mdocs 0.1.0` zestaw embeddingów identyfikowany jest przez kombinację `embedding_url + embedding_model`. Jeśli zmienisz URL lub model, uzupełnij embeddingi dla nowej konfiguracji (`mdocs embed`). Nie trzeba ponownie pobierać dokumentacji ani przebudowywać indeksu FTS5. Wektory dla starego modelu pozostają zapisane.

Nie należy podmieniać wag modelu pod identycznym aliasem i URL, ponieważ zmiana nie będzie wykryta przez `mdocs`. Równa liczba wymiarów nie gwarantuje zgodności przestrzeni wektorowych. Zmiana samego rerankera nie wymaga regeneracji embeddingów.

🟥 Brak przełącznika CLI dla `embedding_batch`.

### 6.3. candidate_k i limit wyników

Domyślnie: `40` kandydatów. Dopuszczalny zakres: `5–200`. Parametr globalny w `config.toml` lub zmienna środowiskowa `MDOCS_CANDIDATE_K`:

```toml
candidate_k = 25
```

Kandydat to pojedynczy chunk znaleziony podczas wyszukiwania, a nie cały dokument. Parametr `candidate_k` określa, ile najlepszych kandydatów `mdocs` zachowuje na etapach wyszukiwania przed wyborem wyników dla klienta. Jest szczególnie istotny przy włączonym rerankingu, ponieważ wpływa na liczbę fragmentów przekazywanych modelowi rerankingowemu do oceny.

**Przykład:** ustawiono `candidate_k = 25`, wyszukiwanie hybrydowe z rerankingiem, a klient żąda maksymalnie `3` wyników (`--limit 3` w CLI lub `limit: 3` w MCP).

```mermaid
flowchart LR
    Q["Zapytanie"] --> B["BM25<br/>maks. 25"]
    Q --> V["Wyszukiwanie wektorowe<br/>maks. 25"]
    B --> R["RRF<br/>połączenie i wybór<br/>maks. 25"]
    V --> R
    R --> T["Reranker<br/>ocena i sortowanie"]
    T --> O["Maks. 3 wyniki"]
```

1. BM25 zwraca maksymalnie `25` chunków pasujących do zapytania.
2. Model embeddingowy tworzy wektor zapytania. Następnie **`mdocs`**, a nie model, porównuje go z dostępnymi wektorami spełniającymi kryteria wyszukiwania w bazie SQLite i zachowuje maksymalnie `25` najlepszych dopasowań.
3. RRF (Reciprocal Rank Fusion) łączy oba rankingi. Na tym etapie może wystąpić do `50` różnych chunków. Jeśli `10` chunków występuje na obu listach, pozostaje `40` różnych kandydatów. Wspólne trafienia otrzymują łączny wynik rankingowy.
4. **Przed rerankingiem `mdocs` ogranicza połączoną listę do `25` najlepszych kandydatów według RRF.**
5. Reranker otrzymuje w jednym żądaniu HTTP teksty maksymalnie `25` chunków. Ocenia ich trafność względem zapytania; `mdocs` prosi o ocenę wszystkich przekazanych fragmentów i sortuje otrzymane wyniki.
6. `mdocs` wybiera maksymalnie `3` pierwsze wyniki z tego rankingu. Dodatkowy limit rozmiaru odpowiedzi ([`max_output_tokens`](#64-max_output_tokens)) może skrócić zwracane fragmenty lub ograniczyć liczbę zwróconych wyników.

Zatem reranker nie otrzymuje wszystkich `50` kandydatów, aby wybrać z nich `25`. Otrzymuje listę już ograniczoną przez `mdocs` po RRF. Jeśli w bazie jest mniej trafień, listy będą odpowiednio krótsze.

**Relacja między `candidate_k` i `limit`**

Efektywny limit kandydatów wynosi `max(candidate_k, limit)`, czyli większą z tych dwóch wartości. Dzięki temu liczba kandydatów nie jest z góry ograniczona poniżej liczby wyników żądanych przez klienta.

| `candidate_k` | `limit` zapytania | Maks. kandydatów w każdym rankingu i na wejściu rerankera | Maks. wyników dla klienta |
| ---: | ---: | ---: | ---: |
| `25` | `3` | `25` | `3` |
| `25` | `10` | `25` | `10` |
| `25` | `30` | `30` | `30` |
| `40` (domyślnie) | `3` | `40` | `3` |

```mermaid
flowchart LR
    A["candidate_k = 25<br/>limit = 3, 10 lub 30"] --> B{"limit > candidate_k?"}
    B -->|Nie: limit 3 lub 10| C["k = 25"]
    B -->|Tak: limit 30| D["k = 30"]
    E["Domyślnie candidate_k = 40<br/>limit = 3"] --> F["k = 40"]
    C --> G["BM25 i wektory: do k każdy<br/>RRF: do k po połączeniu"]
    D --> G
    F --> G
    G --> H{"Reranking włączony?"}
    H -->|Tak| I["Ocena maks. k<br/>kandydatów"]
    H -->|Nie| J["Zachowaj ranking"]
    I --> K["Zwróć do limit wyników"]
    J --> K
```

Diagram pokazuje decyzję `k = max(candidate_k, limit)` dla wszystkich czterech wierszy tabeli, a następnie ścieżkę hybrydową. Dla `keyword` etap wektorów, RRF i rerankingu jest pomijany. Niezależnie od ścieżki dodatkowy budżet `max_output_tokens` może ograniczyć odpowiedź.

Parametr obowiązuje również bez rerankera. W trybie `keyword` `mdocs` zachowuje odpowiednią liczbę trafień BM25, wybiera z nich wyniki i nie wywołuje żadnego modelu. Jeśli reranking jest włączony, ale wyszukiwanie semantyczne w trybie `auto` jest wyłączone, reranker ocenia kandydatów pochodzących wyłącznie z BM25.

**Dobór liczby kandydatów**

| Wartość | Konsekwencje |
| --- | --- |
| Zbyt mała | Trafny chunk może nie znaleźć się na liście przekazanej do rerankera. Nawet najlepszy reranker nie przywróci wcześniej odrzuconego fragmentu. |
| Zbyt duża | Więcej tekstu przesyłanego i ocenianego przez reranker, potencjalnie większe opóźnienie, obciążenie CPU/GPU, zużycie pamięci i koszt usługi. Ryzyko przekroczenia ograniczeń endpointu lub timeoutu. Większa lista nie gwarantuje lepszych wyników. |

Warto zacząć od wartości domyślnej `40` i zmieniać ją, porównując trafność i czas odpowiedzi na reprezentatywnych zapytaniach. W `mdocs 0.1.0` nie ma minimalnego progu trafności, dlatego zwrócenie wyniku nie gwarantuje, że zawiera on odpowiedź.

**Gdzie znajduje się rzeczywisty limit?**

- W `mdocs` maksymalna wartość `candidate_k` wynosi `200`, natomiast `limit` pojedynczego zapytania może wynosić od `1` do `100`. Wartość `200` jest limitem programu, a nie gwarantowaną pojemnością rerankera.
- Usługa rerankingowa może mieć własne ograniczenia: maksymalną liczbę fragmentów w żądaniu, maksymalną liczbę zwracanych ocen, długość pojedynczego wejścia, rozmiar całej partii lub żądania HTTP. Znaczenie mają także zasoby sprzętowe i limity czasowe po stronie serwera oraz bramy pośredniczącej, np. LiteLLM.
- Nie istnieje jedna uniwersalna liczba kandydatów obsługiwana przez wszystkie rerankery. Sprawdź limity konkretnego modelu, serwera i API. Dłuższy chunk może oznaczać więcej pracy dla rerankera, nawet przy tej samej liczbie kandydatów.

Przykładowo, jeśli endpoint akceptuje maksymalnie `20` fragmentów w jednym żądaniu, ustaw `candidate_k` na wartość nie większą niż `20` i nie przekraczaj `20` w parametrze `limit` zapytania. W przeciwnym razie `mdocs` może wysłać więcej fragmentów, niż endpoint obsługuje.

`mdocs 0.1.0` nie wykrywa automatycznie tych ograniczeń, nie dzieli żądania rerankingu na mniejsze partie i nie ponawia go automatycznie z mniejszą liczbą kandydatów po odrzuceniu. Jeśli endpoint zwróci błąd lub niepoprawną odpowiedź, `mdocs` zachowa wcześniejszy ranking (RRF albo BM25) i zapisze ostrzeżenie w logu. Jeżeli endpoint zwróci mniej poprawnych ocen niż zażądano, lista końcowa może być krótsza. Inne zachowania, np. obcinanie tekstu wejściowego, zależą od konkretnej usługi.

`candidate_k` nie ogranicza liczby wszystkich wektorów porównywanych w SQLite podczas wyszukiwania semantycznego. Nie jest też limitem liczby dokumentów zapisanych w bazie ani parametrem `top-k` generowania tekstu przez LLM.

🟥 Brak przełącznika CLI dla `candidate_k`.

### 6.4. max_output_tokens

Domyślnie: `6000`. Dopuszczalny zakres: `512–30000`. Parametr globalny w `config.toml` lub zmienna środowiskowa `MDOCS_MAX_OUTPUT_TOKENS`:

```toml
max_output_tokens = 6000
```

Pomimo nazwy **w `mdocs 0.1.0` jest to limit rozmiaru danych zwracanych przez `mdocs`, a nie liczby tokenów modelu językowego.** Program nie używa tokenizera żadnego LLM. Liczy bajty wewnętrznej odpowiedzi zapisanej jako zwarty JSON w kodowaniu UTF-8. Wartość domyślna oznacza zatem budżet `6000` bajtów (około 6 kB).

Dla porównania, tekst `aaaa` i tekst `ąąąą` mają po cztery znaki, ale pierwszy zajmuje 4 bajty, a drugi 8 bajtów w UTF-8, jeszcze przed dodaniem składni JSON. Liczba tokenów modelu zależy natomiast od jego tokenizera. Są to trzy różne miary.

| Parametr | Co ogranicza? | Na którym etapie? |
| --- | --- | --- |
| `chunk_chars` | Długość tekstu jednego chunka w znakach | Indeksowanie |
| `candidate_k` | Liczbę kandydatów przed wyborem wyników (m.in. na wejściu rerankera) | Wyszukiwanie |
| `limit` | Maksymalną liczbę wyników wyszukiwania | Po zakończeniu rankingu |
| `max_output_tokens` | Rozmiar wewnętrznych danych odpowiedzi (bajty JSON UTF-8) | Przygotowanie odpowiedzi dla klienta |

Przykład z lokalnego testu kodu `mdocs 0.1.0`: jeden dokument TXT z 1800 znakami `a` zapisany jako jeden chunk. Dla tego samego dokumentu funkcja odczytu używana przez polecenie `get` zwróciła:

| `max_output_tokens` | Zwrócony tekst chunka (znaki) | `truncated` | `next_char_offset` |
| ---: | ---: | --- | ---: |
| `6000` | `1800` | `false` | `0` |
| `1000` | `721` | `true` | `721` |
| `512` | `233` | `true` | `233` |

```mermaid
flowchart LR
    A["get_document<br/>doc_id = 1, offset = 0<br/>char_offset = 0"] --> B{"Budżet JSON"}
    B -->|6000| C["1800 znaków<br/>truncated = false"]
    B -->|1000| D["721 znaków<br/>truncated = true<br/>next_offset = 0<br/>next_char_offset = 721"]
    B -->|512| E["233 znaki<br/>truncated = true<br/>next_offset = 0<br/>next_char_offset = 233"]
    D --> F["Klient wysyła kolejne żądanie<br/>doc_id = 1, offset = 0<br/>char_offset = 721"]
    E --> G["Klient wysyła kolejne żądanie<br/>doc_id = 1, offset = 0<br/>char_offset = 233"]
```

To klient MCP lub użytkownik CLI musi wysłać kolejne żądanie. W przypadku przerwania odczytu wewnątrz tego samego chunka przekazuje ten sam `doc_id`, jako `offset` numer chunka z `next_offset` (w tym przykładzie `0`), a jako `char_offset` wartość `next_char_offset` z poprzedniej odpowiedzi. Jeśli serwer przerwał odczyt na granicy chunków, `next_offset` może już wskazywać inny `ordinal`, dlatego nie należy zawsze wymuszać tego samego numeru chunka.

Przykład kolejnego wywołania w CLI dla odpowiedzi z budżetem `1000`:

```bash
mdocs get 1 --offset 0 --char-offset 721 --max-output-tokens 1000
```

Wartości `721` i `233` nie są stałymi programu: zależą od rozmiaru metadanych dokumentu, znaków użytych w tekście i struktury odpowiedzi. Dokument i jego chunk nadal zawierają 1800 znaków w bazie. Przy mniejszym budżecie `mdocs` nie usuwa tekstu z bazy, tylko zwraca jego część. Kolejne wywołanie z otrzymanymi `next_offset` i `next_char_offset` pozwala kontynuować odczyt.

Podobnie limit działa przy `search`: po zakończeniu rankingu program może skrócić `snippet` lub zwrócić mniej wyników. Gdy budżet jest zbyt mały nawet na metadane wyniku, dany wynik może zostać pominięty; `get` może zgłosić błąd zbyt małego budżetu.

Limit obejmuje całe wewnętrzne dane odpowiedzi wraz z metadanymi. Nie jest to dokładny limit rozmiaru opakowania JSON-RPC, dodatkowej reprezentacji tekstowej MCP ani sformatowanego wyjścia `stdout`. Przy długich URI i nagłówkach więcej budżetu zajmują metadane.

Na potrzeby jednego zapytania `search` lub `get` możesz podać `--max-output-tokens`. W MCP analogiczny argument `max_output_tokens` mają `search_docs` i `get_document`. W obu przypadkach efektywna wartość nie przekracza globalnego limitu.

Dla `list_sources` i `document_history` narzędzia MCP stosują globalny limit bez dodatkowego argumentu `max_output_tokens`. Używaj zwracanych parametrów stronnicowania. Polecenia CLI `sources`, `config show` oraz raporty `index` i `embed` nie korzystają z tego budżetu.

Zwiększenie `max_output_tokens` nie zwiększa okna kontekstowego LLM, nie poprawia rankingu i nie zwiększa liczby kandydatów ocenianych przez reranker. Pozwala jedynie zwrócić więcej danych z `mdocs` do klienta. Większe odpowiedzi mogą z kolei zużywać więcej kontekstu klienta AI.

## 7. Dostęp do serwera MCP

### 7.1. Adres nasłuchiwania a publikowany port

Ustawienia `http_host` oraz `http_port` odnoszą się do serwera w trybie `streamable-http`. Domyślne wartości to `127.0.0.1` i `8080`. Nie wybierają transportu — do uruchomienia HTTP należy przekazać `serve --transport streamable-http`.

Przykładowa konfiguracja w kontenerze:

```toml
http_host = "0.0.0.0"
http_port = 8080
```

```bash
podman run --rm --name mdocs-http-test \
  -v "$HOME/mdocs-test/data:/data:z" \
  -p 127.0.0.1:18087:8080 \
  localhost/mdocs:0.1.0 serve --transport streamable-http
```

W tym przykładzie serwer nasłuchuje na interfejsach kontenera, lecz port jest dostępny wyłącznie przez pętlę zwrotną hosta. Klient łączy się z `http://127.0.0.1:18087/mcp`. Jeżeli parametr `http_port` w kontenerze jest inny, dopasuj wewnętrzny port mapowania Podmana.

> Zmiana `http_host` na `0.0.0.0` nie wprowadza uwierzytelniania. Wersja 0.1.0 nie ma wbudowanej autoryzacji klientów MCP. Nie publikuj portu na niezaufanej sieci. Dla zdalnego dostępu wymagane są odrębne mechanizmy kontroli dostępu. Wszystkie aktywne dokumenty i zachowane rewizje w bazie są potencjalnie dostępne dla klienta mającego dostęp do narzędzi.

### 7.2. Dozwolone Host i Origin

Ochrona przed DNS rebinding jest włączona. Program dodaje następujące wartości do list SDK:

| Nagłówek | Wartości zawsze dozwolone przez domyślne reguły |
| --- | --- |
| `Host` | `127.0.0.1:*`, `localhost:*`, `[::1]:*` |
| `Origin` | `http://127.0.0.1:*`, `http://localhost:*` |

- `http_allowed_hosts` określa dodatkowe dopuszczone wartości nagłówka HTTP `Host`, czyli adres/nazwę serwera widoczną dla klienta, a nie adres IP klienta. Pusta lista pozostawia wyłącznie domyślne wartości tabeli.
- `http_allowed_origins` określa dodatkowe dozwolone wartości `Origin`, czyli pochodzenie aplikacji przeglądarkowej (schemat, host i port). Pusta lista pozostawia domyślne wartości tabeli; jeśli nagłówka `Origin` nie ma, ta kontrola nie jest wykonywana.

Postać z `:*` oznacza dopasowanie dowolnego portu dla określonej nazwy lub adresu; nie pozwala na dowolny host. Jeżeli klient wysyła inny nagłówek `Host`, należy skonfigurować dodatkową wartość. Analogicznie, jeżeli klient przeglądarkowy wysyła `Origin`, jego wartość musi pasować do listy dozwolonych origin. Nagłówek `Origin` może być nieobecny.

Przykład dodatkowych wartości dla zaufanego lokalnego środowiska:

```toml
http_allowed_hosts = ["mdocs.example.internal:18087"]
http_allowed_origins = ["https://client.example.internal"]
```

Odpowiednie zmienne środowiskowe:

```bash
export MDOCS_HTTP_ALLOWED_HOSTS='["mdocs.example.internal:18087"]'
export MDOCS_HTTP_ALLOWED_ORIGINS='["https://client.example.internal"]'
```

W `Host` wpisuj wartość rzeczywistego nagłówka (nazwa lub adres, wraz z portem gdy jest obecny), bez schematu i ścieżki `/mcp`. W `Origin` wpisuj rzeczywistą wartość zawierającą schemat, host oraz ewentualny port, bez ścieżki URL. Przykłady nie są regułami DNS, nie konfigurują reverse proxy, nie otwierają portów i nie stanowią listy uprawnień klientów. Nie należy utożsamiać tej kontroli nagłówków z uwierzytelnianiem, regułą zapory ani konfiguracją CORS.

🟥 Brak przełączników CLI dla `http_allowed_hosts` i `http_allowed_origins`.

Więcej informacji dotyczących wystawiania MCP: [Dokumentacja MCP](MCP-REFERENCE_pl.md) i [Wdrożenie](DEPLOYMENT_pl.md).

### 7.3. Zatwierdzanie dodatkowych endpointów modelowych

Narzędzie MCP `search_docs` umożliwia klientowi podanie argumentów `embedding_endpoint` i `rerank_endpoint`. Domyślnie dozwolone są wyłącznie aktualnie skonfigurowane adresy `embedding_url` i `rerank_url`. Dodatkowe adresy trzeba świadomie dopuścić:

- `allowed_embedding_urls`: dodatkowe adresy usługi embeddingowej, które klient może wskazać przez `embedding_endpoint`. Pusta lista dopuszcza jedynie skonfigurowany `embedding_url`.
- `allowed_rerank_urls`: dodatkowe adresy rerankera, które klient może wskazać przez `rerank_endpoint`. Pusta lista dopuszcza jedynie skonfigurowany `rerank_url`.

Nie są to listy modeli ani mechanizm wyboru modelu — zmieniają wyłącznie URL.

```toml
allowed_embedding_urls = [
    "https://second-models.example.internal/v1/embeddings",
]
allowed_rerank_urls = [
    "https://second-models.example.internal/rerank",
]
```

```mermaid
flowchart LR
    A["Żądanie search_docs"] --> B{"Nadpisanie URL?"}
    B -->|Nie| C["Skonfigurowany URL"]
    B -->|Tak| D{"Dokładnie dozwolony URL?"}
    D -->|Tak| E["Użyj podanego URL"]
    D -->|Nie| F["Odrzuć wywołanie"]
```

Dopasowanie nadpisania jest dokładne; allowlisty nie są wzorcami URL ani listami prefiksów. W razie niezatwierdzonego adresu narzędzie zwraca błąd `endpoint override is not approved by the administrator`, przed próbą zapytania do tego adresu. Jeżeli oba ustawienia allowlist pozostają puste, MCP nadal pozwala korzystać z normalnej konfiguracji.

Allowlisty dotyczą wyłącznie nadpisywania endpointów modelowych przez MCP. Nie ograniczają CLI administratora ani wszystkich połączeń wychodzących z kontenera. Nie konfigurują zakresu crawlera WWW (za to odpowiadają m.in. `allowed_paths` i ograniczenie origin źródła).

> Zezwolenie na dodatkowy endpoint oznacza, że serwer może przesyłać do niego dane zapytania, a w przypadku rerankingu również tekst kandydatów, oraz skonfigurowany klucz API. Dopuszczaj wyłącznie zaufane, kontrolowane usługi. Sama allowlista nie zapewnia zgodności modeli embeddingowych — inna para URL i nazwy modelu wymaga przygotowania odpowiednich wektorów.

#### Zgodność modeli przy nadpisywaniu adresu

`search_docs` zmienia tylko URL, a nazwy `embedding_model` i `rerank_model` pozostają takie, jak w konfiguracji serwera. Alternatywny endpoint musi obsługiwać odpowiedni protokół i skonfigurowany alias modelu.

W przypadku embeddingów model o innych wagach lub innej technologii może tworzyć nieporównywalną przestrzeń wektorową nawet przy identycznej liczbie wymiarów. Co więcej, `mdocs 0.1.0` identyfikuje zestaw zapisanych embeddingów przez parę `embedding_url + embedding_model`. Inny URL wymaga więc przygotowania embeddingów dla tej pary także wtedy, gdy pod obydwoma adresami działa identyczny model. Przed wykorzystaniem alternatywnego URL administrator powinien wygenerować brakujące embeddingi, np.:

```bash
mdocs embed --embedding-endpoint https://second-models.example.internal/v1/embeddings
```

Polecenie używa modelu z bieżącej konfiguracji. Jeżeli alternatywny model wymaga innego aliasu, przygotuj odrębną konfigurację (w tym nazwę modelu); argument MCP nie umożliwia zmiany aliasu. Nie podmieniaj wag pod tym samym URL i aliasem — program nie rozpoznaje takiej zmiany, więc może użyć starych, niezgodnych wektorów. Gdy brak pasujących wektorów dla alternatywnego URL, standardowe wyszukiwanie może zachować ranking BM25. Sama allowlista nie generuje embeddingów.

Reranker działa inaczej: ocenia treść tekstową kandydatów podczas każdego zapytania. Zmiana jego modelu lub URL nie wymaga ponownego przeliczania zapisanych embeddingów. Nadal trzeba zapewnić zgodność protokołu, aliasu modelu i ograniczeń usługi.

🟥 Brak przełączników CLI dla list `allowed_embedding_urls` i `allowed_rerank_urls`. Opcje administratora CLI do wskazania konkretnego URL nie zastępują tych list.

## 8. Przykładowe konfiguracje

Poniższe przykłady to uproszczone warianty kompletnej konfiguracji z początku dokumentu, dla trzech typowych scenariuszy. Wybierz jeden z nich i dostosuj ścieżki, adresy oraz zakresy źródeł. Nie wklejaj wszystkich wariantów do tego samego pliku, ponieważ zawierają powtarzające się klucze globalne.

### 8.1. Lokalna dokumentacja bez usług dodatkowych

Najprostsza konfiguracja: pliki tekstowe i Markdown, wyszukiwanie `keyword`, źródło lokalne oraz serwer MCP. Bez korzystania z WWW, Tika i usług modelowych.

```toml
semantic = false
rerank = false

chunk_chars = 3600
max_output_tokens = 6000

[[sources]]
name = "homelab"
kind = "local"
location = "/docs"
version = "1.0"
```

Do indeksowania:

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  -v "$HOME/mdocs-test/docs:/docs:ro,z" \
  localhost/mdocs:0.1.0 index --source homelab
```

Późniejsze wyszukiwanie lub serwer MCP w trybie `STDIO` nie wymagają dostępu do katalogu oryginalnej dokumentacji, ponieważ przetworzony tekst jest już zapisany w bazie. Można je uruchomić przy `--network none`. W przypadku serwera HTTP klient musi mieć oczywiście łączność z endpointem MCP, ale nie są potrzebne zewnętrzne usługi modelowe.

### 8.2. Ekstrakcja PDF i Office przez Tika

```toml
semantic = false
rerank = false

tika_url = "http://tika.example.internal:9998/tika"
timeout = 60.0
max_download_bytes = 33554432

[[sources]]
name = "office"
kind = "local"
location = "/binary"
```

Wartość `timeout` jest przykładowym zwiększeniem limitu na potrzeby ekstrakcji. Dostosuj ją do wydajności własnej usługi Tika. Zamontuj odpowiedni katalog w `/binary` i zapewnij łączność z Tika:

```bash
podman run --rm \
  -v "$HOME/mdocs-test/data:/data:z" \
  -v "$HOME/mdocs-test/binary:/binary:ro,z" \
  localhost/mdocs:0.1.0 index --source office
```

Tika może działać w tej samej dedykowanej sieci Podmana, bez publikowania portu na hoście. Jeżeli tak skonfigurujesz środowisko, do polecenia dołącz odpowiednią opcję Podmana `--network`, a URL dopasuj do nazwy kontenera, zgodnie z [tutorialem](TUTORIAL_pl.md#71-wymagania-i-dostępność-usługi).

### 8.3. Wyszukiwanie hybrydowe z rerankingiem

Przykład konfiguracji z opcjonalnymi modelami udostępnianymi przez LiteLLM. Zastosowano aliasy modeli z rzeczywistych testów; host jest przykładowy.

```toml
semantic = true
rerank = true

embedding_url = "https://models.example.internal/v1/embeddings"
embedding_model = "Qwen3-Embedding-0.6b"
rerank_url = "https://models.example.internal/rerank"
rerank_model = "Qwen3-Reranker-4b"

candidate_k = 40
embedding_batch = 16
chunk_chars = 3600
max_output_tokens = 6000

# Uncomment if a custom CA bundle is required.
# ca_bundle = "/certs/ca-bundle.crt"

[[sources]]
name = "homelab"
kind = "local"
location = "/docs"
version = "1.0"
```

Najpierw przygotuj klucz API, jeśli usługa go wymaga, oraz (opcjonalnie) własny bundle CA zgodnie z [sekcją 5](#5-usługi-opcjonalne-tls-i-klucz-api). Poniższe wywołanie zakłada, że wcześniej zaindeksowano dokumenty i że domyślne zaufanie TLS jest wystarczające:

```bash
podman run --rm \
  -v "$HOME/mdocs-test/data:/data:z" \
  -e MDOCS_API_KEY \
  localhost/mdocs:0.1.0 embed
```

Jeśli odkomentowano `ca_bundle`, dodaj montowanie certyfikatów pod wskazaną ścieżkę do wszystkich kontenerów, które korzystają z usług HTTPS. Uzupełnianie embeddingów nie modyfikuje pliku konfiguracyjnego.

Następnie sprawdź wyszukiwanie:

```bash
podman run --rm \
  -v "$HOME/mdocs-test/data:/data:z" \
  -e MDOCS_API_KEY \
  localhost/mdocs:0.1.0 \
  search --source homelab --version 1.0 --mode auto --limit 3 \
    -- "resilience against simultaneous drive failures"
```

Przy prawidłowej konfiguracji i dostępnych kandydatach semantycznych spodziewamy się `method` `rrf+rerank`. Aby wyłączyć sam reranking, ustaw `rerank = false`. Wyszukiwanie hybrydowe pozostanie dostępne, a ponowne generowanie embeddingów nie będzie konieczne.

## 9. Stosowanie zmian i diagnostyka

### 9.1. Kiedy zastosować zmiany?

Nowe wywołanie CLI wczytuje konfigurację od początku. Serwer MCP wczytuje ją przy uruchomieniu, a następnie korzysta z tej konfiguracji podczas obsługi zapytań. Wersja 0.1.0 nie posiada mechanizmu automatycznego przeładowywania pliku TOML działającego serwera.

| Zmiana | Potrzebne działanie |
| --- | --- |
| Adres, port HTTP lub listy `Host/Origin` | Uruchom ponownie serwer z nową konfiguracją i, jeśli potrzeba, zmień mapowanie portów lub konfigurację bramy. |
| `semantic`, `rerank`, `candidate_k`, `max_output_tokens` | Dla działającego serwera: uruchom ponownie z nową konfiguracją. Bez ponownego indeksowania dokumentów. |
| Model lub endpoint embeddingowy | Uzupełnij wektory dla nowej pary URL i model. Przełącz konfigurację serwera. |
| Model lub endpoint rerankingu | Przełącz konfigurację serwera. Nie regeneruj embeddingów wyłącznie z tego powodu. |
| `embedding_batch` | Nowe wywołanie `embed` lub `index --embed` użyje nowej wartości. Nie trzeba przeliczać poprzednich wektorów. |
| API key, CA bundle lub `timeout` | Użyj nowych ustawień w kolejnych wywołaniach; uruchom ponownie serwer, jeśli z nich korzysta. |
| Definicje źródeł, limity pozyskiwania treści, `tika_url` | Uruchom kolejne indeksowanie odpowiednich źródeł. Nie zmieniają automatycznie treści zapisanej w bazie. |
| `chunk_chars` | Ponownie zaindeksuj wszystkie dokumenty, które mają używać nowej długości; w razie potrzeby wykonaj `embed`. |
| `db_path` | Użyj innego pliku bazy dla kolejnych procesów lub uruchom ponownie serwer z wybraną ścieżką. Nie przenosi to automatycznie danych. |
| Aktualizacja dokumentacji w tej samej bazie (`index`, `--sync`, `embed`) | Nie wymaga restartu serwera korzystającego z tej bazy. |

Podczas zmiany konfiguracji działającego serwera użyj procedury restartu właściwej dla swojego sposobu wdrożenia (`STDIO`, Podman, ToolHive). Podawanie nowych zmiennych w innym terminalu nie modyfikuje środowiska już działającego procesu.

### 9.2. Sprawdzenie efektywnej konfiguracji

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  localhost/mdocs:0.1.0 config show
```

Jeżeli w normalnych operacjach przekazujesz do kontenera dodatkowe zmienne lub montujesz inne pliki TOML i certyfikaty, uwzględnij te same opcje w wywołaniu diagnostycznym. Sam `config show` nie pobiera dokumentacji, nie generuje wektorów i nie potwierdza dostępności usług.

Możesz również odczytać wybrane parametry w działającym kontenerze:

```bash
podman exec mdocs-http-test mdocs config show | jq '{
  db_path,
  semantic,
  rerank,
  embedding_url,
  embedding_model,
  rerank_url,
  rerank_model,
  ca_bundle
}'
```

Proces wywołany przez `podman exec` korzysta z konfiguracji kontenera, ale nie dziedziczy jednorazowych przełączników CLI użytych przy uruchamianiu serwera. Jeżeli chcesz potwierdzić np. port przekazany serwerowi przez `--port`, sprawdź także jego parametry uruchomienia i logi. Nie wyświetlaj całego środowiska procesu w celu diagnozowania klucza API; `config show` maskuje to pole.

### 9.3. Najczęstsze problemy

| Objaw | Co sprawdzić |
| --- | --- |
| Zmiana w TOML nie jest widoczna | Wybrany plik `MDOCS_CONFIG` / `--config`, montowanie `/data` oraz zmienne o wyższym priorytecie. |
| Odczyt pustej bazy po zmianie konfiguracji | Efektywny `db_path` i montowanie istniejącego katalogu. `mdocs` może utworzyć nową bazę pod błędnie wskazaną ścieżką. |
| Brak oczekiwanych źródeł w `config show` | Pozycję tabel `[[sources]]`, `MDOCS_SOURCES`, nazwy pól i poprawność JSON. |
| `config show` zwraca `ValidationError` lub `SettingsError` | Literówki w kluczach globalnych, typy i zakresy liczb, format list JSON. |
| Pusty klucz API lub `HTTP 401` | Czy zmienną rzeczywiście przekazano do kontenera / procesu potomnego oraz czy pusta wartość nie zastąpiła konfiguracji. |
| Błąd certyfikatu SSL | Poprawny łańcuch CA, ścieżkę wewnątrz kontenera, montowanie i uprawnienia; nie wyłączaj weryfikacji TLS. |
| Brak wyników wektorowych w trybie `auto` | Wartość `semantic`, zgodność URL i aliasu modelu z zapisanymi embeddingami, dostępność usługi oraz rezultat `embed`. |
| Wyniki bez rerankingu | Wartość `rerank`, tryb wyszukiwania, dostępność endpointu i komunikaty fallback. |
| Odpowiedź HTTP `Invalid Host header` / `Invalid Origin header` | Wartości rzeczywistych nagłówków i odpowiednie listy `http_allowed_hosts` oraz `http_allowed_origins`. |
| `Endpoint override is not approved by the administrator` | Wartości endpointów podane przez klienta MCP i odpowiednie allowlisty. Nie dodawaj przypadkowych adresów do list. |

Dalsza diagnostyka znajduje się w [Rozwiązywaniu problemów](TROUBLESHOOTING_pl.md). Polecenia i ich parametry opisano w [Dokumentacji CLI](CLI-REFERENCE_pl.md).

---

Dokument opracowano na podstawie konfiguracji, kodu źródłowego i testów `mdocs 0.1.0`. Wartości domyślne, limity, format odpowiedzi i zachowania konfiguracji odnoszą się do tej wersji.
