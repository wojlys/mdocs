[Powrót do README](../README_pl.md)

# Dokumentacja MCP — mdocs 0.1.0

Opis interfejsu MCP (Model Context Protocol) udostępnianego przez `mdocs`: dostępne narzędzia, argumenty, struktura odpowiedzi, transporty i przykłady komunikacji z klientem.

Dokument jest przeznaczony zarówno dla administratora konfigurującego serwer, jak i dla osoby tworzącej klienta MCP lub integrację z aplikacją AI. Nie trzeba znać struktury bazy SQLite, aby korzystać z narzędzi.

Jeśli dopiero przygotowujesz dokumentację do indeksowania, zacznij od [tutorialu](TUTORIAL_pl.md). Polecenia administracyjne opisano w [Dokumentacji CLI](CLI-REFERENCE_pl.md), a ustawienia serwera w [Konfiguracji](CONFIGURATION_pl.md).

## Spis treści

- [1. Interfejs MCP i zakres działania](#1-interfejs-mcp-i-zakres-działania)
- [2. Transporty i komunikacja](#2-transporty-i-komunikacja)
- [3. list_sources](#3-list_sources)
- [4. search_docs](#4-search_docs)
- [5. get_document](#5-get_document)
- [6. document_history](#6-document_history)
- [7. Budżet odpowiedzi i stronnicowanie](#7-budżet-odpowiedzi-i-stronnicowanie)
- [8. Obsługa błędów](#8-obsługa-błędów)
- [9. Bezpieczeństwo i konfiguracja dostępu](#9-bezpieczeństwo-i-konfiguracja-dostępu)
- [10. Przykładowy przepływ pracy klienta AI](#10-przykładowy-przepływ-pracy-klienta-ai)
- [11. Zakres weryfikacji](#11-zakres-weryfikacji)

## 1. Interfejs MCP i zakres działania

MCP jest protokołem komunikacji pomiędzy klientem (np. aplikacją AI lub MCP Inspectorem) a serwerem udostępniającym narzędzia. `mdocs` jest serwerem MCP, ale nie jest modelem językowym i nie generuje samodzielnie odpowiedzi na pytania użytkownika.

Serwer zwraca fragmenty wcześniej zaindeksowanej dokumentacji, metadane oraz identyfikatory pozwalające odczytać dokładną treść. Klient AI może użyć tych danych do przygotowania odpowiedzi i wskazania materiałów źródłowych.

```mermaid
flowchart LR
    A["Użytkownik / AI"] <--> B["Klient MCP"]
    B <-->|MCP| C["mdocs"]
    C <-->|Odczyt| D[("SQLite<br/>dokumenty, chunki, wektory")]
    C <-->|Opcjonalnie| E["Embedding / reranking"]
    F["Administrator<br/>mdocs index / embed"] -->|Aktualizacja| D
```

Indeksowanie i zarządzanie bazą odbywają się niezależnie od interfejsu MCP. Administrator nie musi zatrzymywać serwera, aby zaindeksować nowe dokumenty w tej samej bazie.

### 1.1. Dostępne narzędzia

| Narzędzie | Funkcja | Odpowiednik CLI |
| --- | --- | --- |
| `list_sources` | Lista przestrzeni nazw i wersji aktywnych dokumentów | `mdocs sources` |
| `search_docs` | Wyszukiwanie fragmentów dokumentów | `mdocs search` |
| `get_document` | Odczyt treści określonej rewizji dokumentu | `mdocs get` |
| `document_history` | Historia rewizji tego samego dokumentu | Brak osobnego polecenia CLI |

Odpowiedniki CLI korzystają z tej samej biblioteki odczytu i wyszukiwania. Nie wszystkie argumenty i formaty odpowiedzi są jednak identyczne, w szczególności stronnicowanie listy źródeł.

W `mdocs 0.1.0` nie ma narzędzi MCP do indeksowania, usuwania dokumentów, generowania embeddingów, wykonywania SQL ani zmiany konfiguracji. Serwer nie rejestruje również własnych MCP Resources, szablonów Resources ani Prompts. Dostęp do dokumentacji odbywa się przez Tools.

### 1.2. Identyfikatory i przestrzenie nazw

| Pole | Znaczenie |
| --- | --- |
| `source` | Przestrzeń nazw, np. `homelab` lub `python`. |
| `version` | Dowolna tekstowa etykieta dokumentacji, np. `3.13`, `stable` lub pusty ciąg. |
| `uri` | Lokalizacja źródła dokumentu; może zawierać kotwicę HTML lub ścieżkę elementu archiwum. |
| `doc_id` | Identyfikator konkretnej rewizji dokumentu w bazie. W obiekcie `document` i historii to samo pole nosi nazwę `id`. |
| `chunk_id` | Identyfikator fragmentu tekstu w bazie, zwracany przez wyszukiwanie. |
| `ordinal` | Kolejny numer chunka w ramach określonej rewizji, od `0`. |
| `revision` | Numer rewizji dla kombinacji `source + uri + version`, od `1`. |
| `active` | `1` — aktywna rewizja; `0` — nieaktywna, ale nadal istniejąca w bazie. |

```mermaid
flowchart LR
    A["source = homelab<br/>version = 1.0<br/>uri = file:///docs/storage.txt"]
    A --> B["revision = 1<br/>doc_id = 1<br/>active = 0"]
    A --> C["revision = 2<br/>doc_id = 91<br/>active = 1"]
    C --> D["ordinal = 0<br/>chunk_id = 360"]
```

Diagram wykorzystuje identyfikatory z rzeczywistych testów indeksowania dokumentu `storage.txt`. W innej bazie identyfikatory mogą być inne.

`doc_id` i `chunk_id` nie są zamienne. Aby odczytać fragment znaleziony przez `search_docs`, przekaż jego `doc_id` do `get_document`, a `ordinal` jako argument `offset`.

## 2. Transporty i komunikacja

`mdocs 0.1.0` wykorzystuje oficjalny Python SDK MCP z rodziny `1.x`. W środowisku testowym użyto wersji SDK `1.30.0` z dostarczonego pliku `uv.lock`.

| Transport | Sposób komunikacji | Uruchamianie |
| --- | --- | --- |
| STDIO | JSON-RPC przez standardowe wejście i wyjście procesu | `mdocs serve --transport stdio` |
| Streamable HTTP | JSON-RPC przez HTTP, endpoint `/mcp` | `mdocs serve --transport streamable-http` |

Domyślnym transportem polecenia `serve` jest `stdio`. Oddzielny transport `sse` nie jest obsługiwany przez CLI tej wersji. Nie należy go mylić z możliwością wykorzystania strumienia SSE w ramach Streamable HTTP.

### 2.1. STDIO

Klient MCP lub pośrednik uruchamia proces serwera i komunikuje się z nim przez `stdin` oraz `stdout`. Nie trzeba publikować portu na hoście.

```mermaid
flowchart LR
    A["Klient MCP<br/>lub pośrednik"] -->|stdin| B["Proces mdocs"]
    B -->|stdout| A
    B -->|stderr| C["Logi"]
    B <--> D[("SQLite")]
```

Przykładowe polecenie uruchamiane przez klienta (zakładamy istniejącą, zaindeksowaną bazę):

```bash
podman run --rm -i --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  localhost/mdocs:0.1.0 serve --transport stdio
```

- `-i` utrzymuje otwarte standardowe wejście kontenera. Nie dodawaj `-t`: pseudo-TTY może zakłócać komunikację protokołu.
- `--network none` jest odpowiednie dla wyszukiwania bez usług modelowych. Usuń tę opcję lub skonfiguruj właściwą sieć, jeśli wyszukiwanie ma korzystać z embeddingów lub rerankingu.
- Katalog `/data` musi być zapisywalny dla procesu serwera (SQLite może inicjalizować bazę oraz obsługiwać WAL), mimo że narzędzia MCP mają charakter odczytowy.
- `:z` umożliwia współdzielenie katalogu przez kontenery na systemie z aktywnym SELinux. Jeśli SELinux nie jest aktywny, można pominąć tę etykietę.

Praktyczny test STDIO z MCP Inspectorem opisano w [tutorialu, sekcja 11](TUTORIAL_pl.md#11-testy-mcp-inspector--stdio).

### 2.2. Streamable HTTP

W tym trybie proces serwera działa niezależnie od klienta. Klient komunikuje się z adresem HTTP pod ścieżką `/mcp`.

```bash
podman run --rm --name mdocs-http-test \
  -p 127.0.0.1:18087:8080 \
  -v "$HOME/mdocs-test/data:/data:z" \
  -e MDOCS_SEMANTIC=false -e MDOCS_RERANK=false \
  localhost/mdocs:0.1.0 serve --transport streamable-http \
  --host 0.0.0.0 --port 8080
```

Adres dla klienta działającego na tym samym hoście:

```text
http://127.0.0.1:18087/mcp
```

W przykładzie serwer nasłuchuje na wszystkich interfejsach kontenera, ale Podman publikuje port tylko na pętli zwrotnej hosta. Nie oznacza to, że serwer posiada mechanizm uwierzytelniania klienta. Nie publikuj bezpośrednio portu w niezaufanej sieci.

Parametry `--host` i `--port` nadpisują ustawienia `http_host` i `http_port` dla danego uruchomienia. Szczegóły: [Konfiguracja](CONFIGURATION_pl.md#71-adres-nasłuchiwania-a-publikowany-port).

Serwer używa ustawień SDK `stateless_http=True` i `json_response=True`. Żądania narzędzi nie zależą od identyfikatora sesji HTTP utrzymywanej przez serwer, a odpowiedzi na żądania JSON-RPC są zwracane jako JSON. W lokalnym teście inicjalizacja nie zwróciła nagłówka `Mcp-Session-Id`.

Bezstanowość nie oznacza braku inicjalizacji protokołu ani braku wspólnej bazy danych. Klient nadal powinien negocjować wersję MCP, obsługiwać powiadomienia i sprawdzać odpowiedzi. Sam strumień `GET /mcp` może być dostępny jako `text/event-stream` (potwierdzono `HTTP 200` w teście SDK); odczyt tego strumienia może oczekiwać na zdarzenia. Nie jest to endpoint REST do pobierania listy dokumentów ani zwykły test HTTP zwracający natychmiastową treść.

Instrukcja połączenia Inspectora: [tutorial, sekcja 12](TUTORIAL_pl.md#12-testy-mcp-inspector--streamable-http).

### 2.3. Inicjalizacja i wywołanie narzędzia

Niezależnie od transportu klient korzysta z komunikatów JSON-RPC 2.0.

```mermaid
sequenceDiagram
    participant C as Klient MCP
    participant M as mdocs
    C->>M: initialize
    M-->>C: protocolVersion, capabilities, serverInfo
    C->>M: notifications/initialized
    C->>M: tools/list
    M-->>C: Nazwy narzędzi i schematy argumentów
    C->>M: tools/call
    M-->>C: Wynik narzędzia lub informacja o błędzie
```

| Metoda | Cel |
| --- | --- |
| `initialize` | Negocjacja protokołu i możliwości klienta oraz serwera. |
| `notifications/initialized` | Powiadomienie o zakończeniu inicjalizacji; nie ma identyfikatora `id`. |
| `tools/list` | Pobranie listy narzędzi, opisów, schematów i adnotacji. |
| `tools/call` | Wywołanie narzędzia z argumentami. |

W teście lokalnym SDK `1.30.0` uzgodniło `protocolVersion = "2025-11-25"`. Wartość `serverInfo.version` w tym teście była równa `"1.30.0"` (wersja SDK), nie wersji pakietu aplikacji. Wersję aplikacji sprawdź przez `mdocs --version`; nie zakładaj, że obie wartości są identyczne.

Każde żądanie ma własny identyfikator JSON-RPC `id`, niezależny od identyfikatorów dokumentów. Przykład pełnego żądania:

```json
{
  "jsonrpc": "2.0",
  "id": 6,
  "method": "tools/call",
  "params": {
    "name": "search_docs",
    "arguments": {
      "query": "RAIDZ2",
      "source": "homelab",
      "version": "1.0",
      "mode": "keyword",
      "limit": 1
    }
  }
}
```

W kolejnych sekcjach przykłady żądań przedstawiają tylko zawartość `params.arguments` — te same obiekty można wpisać w odpowiednie pola MCP Inspectora lub przekazać przez SDK klienta.

### 2.4. Format odpowiedzi

Poniższy przykład pokazuje kompletną, poprawną odpowiedź JSON-RPC dla wyszukiwania bez trafień. Identyfikator `id` odpowiada żądaniu.

```json
{
  "jsonrpc": "2.0",
  "id": 6,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\n  \"results\": [],\n  \"truncated\": false,\n  \"returned\": 0\n}"
      }
    ],
    "structuredContent": {
      "results": [],
      "truncated": false,
      "returned": 0
    },
    "isError": false
  }
}
```

| Pole | Znaczenie |
| --- | --- |
| `content` | Lista bloków treści; dla udanego wywołania narzędzia zawiera tekstową reprezentację JSON. |
| `structuredContent` | Ta sama odpowiedź jako obiekt JSON, wygodny do automatycznego przetwarzania. |
| `isError` | Informacja, czy wykonanie narzędzia zakończyło się błędem. |

Klient powinien odczytać `structuredContent`, jeśli jest dostępne i nie wystąpił błąd. W przeciwnym razie może obsłużyć tekst z `content`. Oba pola nie oznaczają dwóch odrębnych zestawów wyników. Nie należy przekazywać modelowi AI dwukrotnie tej samej treści.

Schematy wyjściowe narzędzi w tej wersji deklarują ogólny obiekt JSON, a nie osobne ścisłe schematy wszystkich pól. Faktyczną strukturę danych każdego narzędzia opisano poniżej.

### 2.5. Proste wywołanie HTTP do celów diagnostycznych

Jeśli serwer działa już lokalnie na porcie `18087`, możesz sprawdzić narzędzie bez uruchamiania Inspectora:

```bash
curl -fsS -X POST http://127.0.0.1:18087/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{
    "jsonrpc":"2.0",
    "id":1,
    "method":"tools/call",
    "params":{
      "name":"list_sources",
      "arguments":{"offset":0,"limit":10}
    }
  }' | jq '.result'
```

Jest to uproszczone wywołanie diagnostyczne dla bezstanowego serwera tej wersji, nie implementacja kompletnego klienta MCP. W pełnym kliencie wykonaj inicjalizację, używaj uzgodnionej wersji protokołu (nagłówek `MCP-Protocol-Version` przy kolejnych żądaniach HTTP) i odczytuj błędy JSON-RPC. Sam status `HTTP 200` nie potwierdza sukcesu narzędzia.

## 3. list_sources

Zwraca listę przestrzeni nazw i wartości `version` występujących w aktywnych dokumentach w bazie wraz z liczbą dokumentów w każdej kombinacji.

### 3.1. Argumenty

| Argument | Typ | Domyślnie | Zakres / znaczenie |
| --- | --- | --- | --- |
| `offset` | `int` | `0` | Co najmniej `0`; numer pozycji od początku listy. |
| `limit` | `int` | `30` | `1–100`; maksymalna liczba wpisów. |

Wszystkie argumenty są opcjonalne. Minimalne wywołanie:

```json
{}
```

Przykład pobrania pierwszych trzech wpisów:

```json
{
  "offset": 0,
  "limit": 3
}
```

### 3.2. Odpowiedź

Przykład pierwszej strony na podstawie listy źródeł z rzeczywistego testu (ograniczenie strony do `3` wpisów):

```json
{
  "sources": [
    {
      "source": "embedding-index-test",
      "version": "1.0",
      "documents": 1
    },
    {
      "source": "homelab",
      "version": "1.0",
      "documents": 2
    },
    {
      "source": "homelab",
      "version": "2.0",
      "documents": 1
    }
  ],
  "next_offset": 3
}
```

| Pole | Typ | Znaczenie |
| --- | --- | --- |
| `sources` | `array[object]` | Wpisy uporządkowane według `source`, następnie tekstowego `version`. |
| `source` | `string` | Nazwa przestrzeni nazw. |
| `version` | `string` | Etykieta dokumentacji; może być pusta. |
| `documents` | `int` | Liczba aktywnych dokumentów w danej kombinacji. Nie jest to liczba chunków ani wszystkich rewizji. |
| `next_offset` | `int / null` | Pozycja, od której należy pobrać kolejną stronę, lub `null`, gdy nie ma kolejnej strony. |

W powyższym przykładzie przestrzeń nazw `homelab` zawiera aktywne dokumenty o dwóch różnych wartościach `version`. Nie oznacza to trzech odrębnych przestrzeni nazw. Kolejna strona:

```json
{
  "offset": 3,
  "limit": 3
}
```

Pusta baza zwraca `{"sources":[],"next_offset":null}`.

Narzędzie nie odczytuje listy definicji `[[sources]]` z TOML. Źródło skonfigurowane, ale jeszcze niezaindeksowane, nie pojawi się na liście. Źródło wcześniej indeksowane przez CLI może pojawić się na liście mimo braku jego definicji w TOML. Jeśli wszystkie rewizje danego źródła zostały dezaktywowane, źródło nie będzie widoczne w tej kombinacji `source` i `version`.

## 4. search_docs

Wyszukuje chunki aktywnych dokumentów. Każde trafienie zawiera krótki fragment tekstu (`snippet`), informacje o źródle oraz identyfikatory potrzebne do odczytu dokładnej treści przez `get_document`.

### 4.1. Argumenty

| Argument | Typ | Domyślnie | Zakres / znaczenie |
| --- | --- | --- | --- |
| `query` | `string` | Wymagany | `1–2000` znaków; zapytanie. Musi zawierać przynajmniej jedno wyrażenie rozpoznane przez wyszukiwanie pełnotekstowe jako słowo. |
| `limit` | `int` | `10` | `1–100`; maksymalna liczba trafień (chunków). |
| `source` | `string / null` | `null` | Do `128` znaków; filtr przestrzeni nazw. |
| `version` | `string / null` | `null` | Do `128` znaków; filtr wartości `version`. |
| `mode` | `string` | `auto` | `auto`, `keyword`, `hybrid`. |
| `max_output_tokens` | `int / null` | `null` | `512–30000`; dodatkowy budżet rozmiaru odpowiedzi, nieprzekraczający limitu globalnego. |
| `embedding_endpoint` | `string / null` | `null` | Do `2048` znaków; zatwierdzony URL usługi embeddingowej dla tego zapytania. |
| `rerank_endpoint` | `string / null` | `null` | Do `2048` znaków; zatwierdzony URL rerankera dla tego zapytania. |

Minimalne wywołanie:

```json
{
  "query": "RAIDZ2"
}
```

Wystarczy sam `query`. Pozostałe wartości są opcjonalne. Domyślne `mode = "auto"` oznacza zastosowanie ustawień `semantic` oraz `rerank` z bieżącej konfiguracji serwera.

### 4.2. Filtrowanie przestrzeni nazw i wersji

Przy `source = null` lub pominięciu tego argumentu wyszukiwanie obejmuje wszystkie przestrzenie nazw. Przy `version = null` lub pominięciu argumentu obejmuje wszystkie wersje spełniające pozostałe kryteria. Filtry są niezależne i porównują dokładne wartości tekstowe (nie zakresy wersji ani wzorce znaków).

| Argumenty (poza `query`) | Zakres |
| --- | --- |
| Brak `source` i `version` | Cała baza aktywnych dokumentów. |
| `"source": "homelab"` | Wszystkie wersje w przestrzeni `homelab`. |
| `"source": "homelab", "version": "1.0"` | Tylko wskazana przestrzeń nazw i wersja. |
| `"version": "3.13"` | Wszystkie przestrzenie nazw z dokładnie taką wersją. |
| `"version": ""` | Wyłącznie dokumenty bez etykiety, zapisane z pustym `version`. |

Pusty ciąg `""` nie jest równoważny `null`. W szczególności pusty `version` jest prawidłowym filtrem, a pusty `source` filtruje dosłownie pustą nazwę, która nie odpowiada poprawnie utworzonej przestrzeni nazw. W Inspectorze sprawdź rzeczywiste argumenty w zakładce Protocol, jeśli formularz nie rozróżnia w oczywisty sposób pustej wartości i `null`.

Program nie wybiera automatycznie najnowszej wersji. Jeśli dokumentacja jest przechowywana w kilku wersjach, użyj odpowiedniego filtra. `source` i `version` nie są mechanizmem kontroli uprawnień użytkownika.

### 4.3. Tryby wyszukiwania

| Tryb | Działanie |
| --- | --- |
| `keyword` | Wyszukiwanie pełnotekstowe FTS5 i ranking BM25. Nie wywołuje usług modelowych, nawet jeśli włączono `semantic` lub `rerank`. |
| `auto` | Wybiera ścieżkę na podstawie ustawień `semantic` i `rerank`. |
| `hybrid` | Próbuje połączyć BM25 z wyszukiwaniem wektorowym niezależnie od `semantic`. Reranking zależy nadal od ustawienia `rerank`. |

```mermaid
flowchart LR
    Q["query + filtry"] --> B["FTS5 / BM25"]
    Q --> M{"hybrid lub auto<br/>z semantic=true?"}
    M -->|Tak| V["Embedding zapytania<br/>i porównanie wektorów"]
    B --> R{"Są trafienia wektorowe?"}
    V --> R
    M -->|Nie| R
    R -->|Tak| F["RRF"]
    R -->|Nie| L["Ranking BM25"]
    F --> K{"Rerank włączony<br/>i mode != keyword?"}
    L --> K
    K -->|Tak, są kandydaci| T["Reranking"]
    K -->|Nie| O["Wybór wyników<br/>limit + budżet"]
    T --> O
```

Gdy endpoint embeddingowy jest niedostępny, program kontynuuje na podstawie BM25. Gdy reranker nie działa prawidłowo, zachowuje wcześniejszy ranking. Jeśli dla wybranego modelu brakuje wektorów lub brak trafień, nie należy interpretować samego pustego wyniku jako błędu protokołu.

Ustawienia `candidate_k`, modelów, klucza API i zaufania TLS są zarządzane przez administratora. Dokładna ścieżka wyszukiwania oraz relacja `candidate_k` i `limit` zostały opisane w [Konfiguracji, sekcja 6](CONFIGURATION_pl.md#6-wyszukiwanie-i-dobór-parametrów).

### 4.4. Składnia zapytania

W wersji `0.1.0` `query` nie jest dowolnym zapytaniem SQL ani zapytaniem przekazywanym bezpośrednio do parsera FTS5. Program wydziela do `64` pierwszych słów (z wyłączeniem podkreślników jako znaków słowa), usuwa powtórzenia i łączy je operatorem `OR`. FTS5 stosuje własną tokenizację i ranking BM25.

| Zapytanie | Interpretacja części pełnotekstowej (uproszczona) |
| --- | --- |
| `RAIDZ2` | Słowo `RAIDZ2`. |
| `PurePath.joinpath` | `"PurePath" OR "joinpath"`. |
| `--prune --all` | `"prune" OR "all"`. |
| `"storage pool"` | `"storage" OR "pool"`, a nie wyszukiwanie dokładnej frazy. |

Przy MCP fraza rozpoczynająca się od `--` jest zwykłą wartością JSON, dlatego nie trzeba stosować separatora CLI `--`.

Zapytanie w rzeczywistej postaci JSON:

```json
{
  "query": "--prune --all",
  "source": "pdf-test",
  "mode": "keyword"
}
```

Nie oznacza to wyszukiwania dosłownego (EXACT), które nie jest dostępne w `mdocs 0.1.0`. Również w trybie hybrydowym najpierw wykonywana jest część pełnotekstowa; zapytanie zawierające wyłącznie interpunkcję, np. `"--"`, może zakończyć się błędem mimo włączonej semantyki. Do modelu embeddingowego przekazywany jest oryginalny tekst zapytania, a nie przekształcona fraza FTS5.

### 4.5. Przykład wyszukiwania i odpowiedź

Rzeczywiste wyszukiwanie `raidz2` przez MCP Inspector w trybie Streamable HTTP:

```json
{
  "query": "raidz2",
  "source": "homelab",
  "version": "1.0",
  "mode": "keyword",
  "limit": 3
}
```

Zawartość `structuredContent`:

```json
{
  "results": [
    {
      "chunk_id": 360,
      "doc_id": 91,
      "ordinal": 0,
      "title": "storage.txt",
      "heading": "",
      "source": "homelab",
      "uri": "file:///docs/storage.txt",
      "version": "1.0",
      "revision": 2,
      "snippet": "TrueNAS SCALE manages persistent storage.\n\nThe HDD pool uses [RAIDZ2] redundancy.\nThe NVMe pool provides storage for isolated workloads.",
      "score": 6.549223258,
      "method": "bm25"
    }
  ],
  "truncated": false,
  "returned": 1
}
```

![MCP Inspector — odpowiedź search_docs przez Streamable HTTP](images/tutorial/mcp-http-keyword.webp)

| Pole | Typ | Znaczenie |
| --- | --- | --- |
| `results` | `array[object]` | Lista trafień, w kolejności wynikającej z rankingu. |
| `chunk_id` | `int` | Identyfikator konkretnego chunka. |
| `doc_id` | `int` | Identyfikator rewizji dokumentu, używany przez `get_document` i `document_history`. |
| `ordinal` | `int` | Numer chunka w danej rewizji, od `0`. |
| `title` | `string` | Tytuł dokumentu. |
| `heading` | `string` | Ścieżka nagłówków związana z chunkiem; może być pusta. |
| `source` | `string` | Przestrzeń nazw. |
| `uri` | `string` | Adres źródła. |
| `version` | `string` | Etykieta wersji dokumentacji. |
| `revision` | `int` | Numer rewizji. |
| `snippet` | `string` | Krótki fragment tekstu, niekoniecznie cała treść chunka. |
| `score` | `float` | Wynik rankingowy. |
| `method` | `string` | Metoda rankingu użyta dla wyniku. |
| `truncated` | `bool` | Czy odpowiedź została ograniczona z powodu budżetu danych. |
| `returned` | `int` | Liczba faktycznie zwróconych trafień. |

`snippet` dla trafienia BM25 może zawierać nawiasy kwadratowe wokół rozpoznanych słów i wielokropek oznaczający skrócony tekst. W wynikach wektorowych bez fragmentu FTS5 zwracany jest początek tekstu chunka (do `500` znaków), który dodatkowo może zostać skrócony przez budżet odpowiedzi. W trybie hybrydowym format fragmentu zależy od pochodzenia danego trafienia.

Nie należy traktować `snippet` jako pełnej treści, nawet jeśli `truncated = false`. Na podstawie `doc_id = 91` oraz `ordinal = 0` można pobrać właściwy chunk:

```json
{"doc_id":91,"offset":0,"max_chunks":1}
```

Jeśli dokumentacja była indeksowana inaczej niż w testach, użyj wartości zwróconych przez własne wywołanie wyszukiwania.

### 4.6. Znaczenie pól method i score

| `method` | Znaczenie `score` |
| --- | --- |
| `bm25` | Wynik pełnotekstowego rankingu BM25, ze zmienionym znakiem w celu prezentacji wyższej wartości jako lepszego dopasowania. |
| `rrf` | Wynik Reciprocal Rank Fusion, łączącego ranking wektorowy i BM25. |
| `bm25+rerank` | Ocena zwrócona przez reranker dla kandydatów BM25. |
| `rrf+rerank` | Ocena zwrócona przez reranker dla kandydatów po RRF. |

W każdym przypadku wyniki są zwracane w kolejności od najlepszych według zastosowanego rankingu. `score` nie jest uniwersalnym wskaźnikiem pewności odpowiedzi, nie jest procentem trafności i nie ma wspólnej skali dla wszystkich metod. Nawet przy dwóch odrębnych zapytaniach BM25 wartości mogą nie być bezpośrednio porównywalne.

W RRF program sumuje wkład pozycji chunka w rankingach, według wzoru `1 / (60 + rank)`, gdzie `rank` jest pozycją od `1`. Natomiast po rerankingu `score` jest już oceną zwróconą przez usługę rerankingową, nie sumą RRF i tej oceny.

Przykład z testu STDIO: zapytanie semantyczne `resilience against simultaneous drive failures` z filtrem `homelab` i `version = "1.0"` zwróciło `storage.txt` z `score = 0.046236355` i `method = "rrf+rerank"`. Nie oznacza to, że dokument jest trafny w 4,62%. Klient powinien odczytać treść i ocenić jej zgodność z pytaniem.

![MCP Inspector — wyniki wyszukiwania z rerankingiem](images/tutorial/mcp-hybrid-rerank.webp)

### 4.7. Nadpisanie adresów usług modelowych

Argumenty `embedding_endpoint` i `rerank_endpoint` pozwalają wybrać inny, wcześniej zatwierdzony URL dla pojedynczego wywołania. Nie zmieniają konfiguracji serwera ani nazw modeli.

```json
{
  "query": "RAIDZ2",
  "mode": "hybrid",
  "embedding_endpoint": "https://second-models.example.internal/v1/embeddings"
}
```

Przykładowy alternatywny URL musi wcześniej znaleźć się na liście `allowed_embedding_urls` lub być identyczny z aktualnie skonfigurowanym `embedding_url`. Tak samo działa `allowed_rerank_urls` dla rerankera. Każdy przekazany, niezatwierdzony URL jest odrzucany nawet w `mode = "keyword"`, ponieważ program sprawdza adresy przed rozpoczęciem wyszukiwania.

Wartość `null` lub brak argumentu oznacza użycie konfiguracji serwera. Pusta wartość tekstowa nie jest zalecana. Zmiana URL embeddingów może wymagać przygotowania odrębnego zestawu wektorów, nawet dla tego samego modelu. Patrz [Konfiguracja, sekcja 7.3](CONFIGURATION_pl.md#73-zatwierdzanie-dodatkowych-endpointów-modelowych).

## 5. get_document

Pobiera dokładną treść zapisanej rewizji dokumentu. Nie pobiera ponownie strony WWW ani pliku źródłowego i nie wymaga usług embeddingowych lub rerankingu.

### 5.1. Argumenty

| Argument | Typ | Domyślnie | Zakres / znaczenie |
| --- | --- | --- | --- |
| `doc_id` | `int` | Wymagany | Co najmniej `1`; ID rewizji dokumentu. |
| `offset` | `int` | `0` | Co najmniej `0`; numer początkowego chunka (`ordinal`). |
| `char_offset` | `int` | `0` | Co najmniej `0`; pozycja znaku wewnątrz początkowego chunka. |
| `max_chunks` | `int` | `20` | `1–100`; maksymalna liczba chunków w odpowiedzi. |
| `max_output_tokens` | `int / null` | `null` | `512–30000`; dodatkowy limit rozmiaru odpowiedzi. |

Przy wyszukiwaniu otrzymano na przykład `doc_id = 58`, `ordinal = 0` dla metody `pathlib.PurePath.joinpath`. Aby odczytać dokładnie jeden chunk:

```json
{
  "doc_id": 58,
  "offset": 0,
  "char_offset": 0,
  "max_chunks": 1
}
```

Dla trafienia z `ordinal = 10` użyj `offset = 10`, nie `offset = 9` ani `chunk_id`. Numeracja zaczyna się od zera.

### 5.2. Odpowiedź

Rzeczywisty przykład struktury z testów `storage.txt` (treść odtworzona z już odczytanej rewizji 2):

```json
{
  "document": {
    "id": 91,
    "source": "homelab",
    "uri": "file:///docs/storage.txt",
    "title": "storage.txt",
    "version": "1.0",
    "revision": 2,
    "active": 1,
    "fetched_at": "2026-12-26T13:17:08.603531+00:00"
  },
  "chunks": [
    {
      "ordinal": 0,
      "heading": "",
      "text": "TrueNAS SCALE manages persistent storage.\n\nThe HDD pool uses RAIDZ2 redundancy.\nThe NVMe pool provides storage for isolated workloads."
    }
  ],
  "truncated": false,
  "next_offset": null,
  "next_char_offset": 0
}
```

| Pole | Typ | Znaczenie |
| --- | --- | --- |
| `document` | `object` | Metadane konkretnej rewizji. |
| `document.id` | `int` | ID użyte jako `doc_id` w żądaniu. |
| `document.source`, `uri`, `title`, `version` | `string` | Informacje o pochodzeniu i nazwie dokumentu. |
| `document.revision` | `int` | Numer rewizji dokumentu. |
| `document.active` | `int` | `1` — aktywna; `0` — nieaktywna. |
| `document.fetched_at` | `string` | Data i czas zapisania lub ostatniego potwierdzenia tej rewizji podczas indeksowania, w formacie ISO 8601 (UTC). |
| `chunks` | `array[object]` | Odczytane chunki w kolejności `ordinal`. |
| `chunks[].ordinal` | `int` | Numer chunka. |
| `chunks[].heading` | `string` | Ścieżka nagłówków. |
| `chunks[].text` | `string` | Treść chunka lub jej część, jeśli zastosowano stronnicowanie. |
| `truncated` | `bool` | Czy pozostaje dalsza treść po zastosowaniu `max_chunks` lub budżetu danych. |
| `next_offset` | `int / null` | Numer chunka potrzebny do kontynuacji. |
| `next_char_offset` | `int` | Pozycja znaku w tym chunku potrzebna do kontynuacji. |

Przy `max_chunks = 1` powyższy dokument zmieścił się w jednej odpowiedzi. `truncated = false` i `next_offset = null` informują, że od podanego offsetu nie ma dalszych danych. Nie jest to ogólna informacja o całej bazie ani gwarancja, że klient pobrał wszystkie wcześniejsze chunki.

### 5.3. Odczyt nieaktywnej rewizji

`get_document` nie ogranicza odczytu do aktywnych dokumentów. Jeśli znasz `doc_id` wcześniejszej rewizji, możesz odczytać jej zawartość bez pośredniego wyszukiwania:

```json
{"doc_id":1,"offset":0,"max_chunks":1}
```

W testach był to poprzedni stan pliku `storage.txt` z `active = 0`.

![MCP Inspector — odczyt nieaktywnej rewizji](images/tutorial/mcp-inactive-revision.webp)

Nie jest to mechanizm ponownej aktywacji dokumentu. Odczyt nie zmienia `active` ani numeru rewizji. Narzędzie `document_history` pozwala odnaleźć identyfikatory historycznych rewizji na podstawie dowolnego zachowanego ID.

## 6. document_history

Zwraca listę rewizji dokumentów o tej samej kombinacji `source + uri + version`. Wskazany `doc_id` może należeć zarówno do aktywnej, jak i nieaktywnej rewizji.

### 6.1. Argumenty

| Argument | Typ | Domyślnie | Zakres / znaczenie |
| --- | --- | --- | --- |
| `doc_id` | `int` | Wymagany | Co najmniej `1`; ID dowolnej zachowanej rewizji danego dokumentu. |
| `limit` | `int` | `20` | `1–100`; maksymalna liczba rewizji. |
| `offset` | `int` | `0` | Co najmniej `0`; pozycja na liście historii. |

Rzeczywiste wywołanie z MCP Inspectora:

```json
{
  "doc_id": 91,
  "limit": 20,
  "offset": 0
}
```

### 6.2. Odpowiedź

```json
{
  "revisions": [
    {
      "id": 91,
      "revision": 2,
      "active": 1,
      "fetched_at": "2026-12-26T13:17:08.603531+00:00"
    },
    {
      "id": 1,
      "revision": 1,
      "active": 0,
      "fetched_at": "2026-12-26T13:09:11.924683+00:00"
    }
  ],
  "next_offset": null
}
```

![MCP Inspector — historia dwóch rewizji](images/tutorial/mcp-document-history.webp)

| Pole | Typ | Znaczenie |
| --- | --- | --- |
| `revisions` | `array[object]` | Rewizje uporządkowane malejąco według `revision`. |
| `id` | `int` | ID rewizji, który może zostać przekazany jako `doc_id` do `get_document`. |
| `revision` | `int` | Numer rewizji. |
| `active` | `int` | Stan aktywności `0` lub `1`. |
| `fetched_at` | `string` | Czas ostatniego zapisania lub potwierdzenia rewizji (UTC). |
| `next_offset` | `int / null` | Pozycja kolejnej strony lub `null`. |

W przykładzie istnieją dwie rewizje tej samej wersji dokumentacji. Wywołanie `get_document` z `doc_id = 1` zwróci poprzednią treść, a wywołanie z `doc_id = 91` — aktualną rewizję 2.

Historia nie obejmuje automatycznie innych etykiet `version`. Jeśli ten sam plik zapisano również z `version = "2.0"`, stanowi on osobną kombinację identyfikującą dokument z własną numeracją rewizji. Nie należy używać `document_history` jako funkcji wyszukiwania wszystkich wersji dokumentacji.

## 7. Budżet odpowiedzi i stronnicowanie

### 7.1. max_output_tokens

Mimo nazwy parametr `max_output_tokens` w `mdocs 0.1.0` ogranicza rozmiar wewnętrznych danych odpowiedzi w bajtach zwartego JSON zakodowanego w UTF-8. Nie określa liczby tokenów modelu AI.

Domyślny budżet globalny to `6000` bajtów. W `search_docs` i `get_document` można przekazać dodatkowy budżet na pojedyncze wywołanie, z przedziału `512–30000`. Efektywny budżet to mniejsza z wartości globalnej i wartości żądanej przez klienta. Przekazanie `null` oznacza zastosowanie globalnej wartości.

| Narzędzie | Limit liczby elementów | Sposób zastosowania budżetu | Kontynuacja |
| --- | --- | --- | --- |
| `search_docs` | `limit` (domyślnie `10`) | Skrócenie `snippet` lub zwrócenie mniejszej liczby trafień. | Brak kursora i argumentu `offset` w wyszukiwaniu. |
| `get_document` | `max_chunks` (domyślnie `20`) | Ograniczenie liczby chunków lub części tekstu w ostatnim chunku. | `next_offset` i `next_char_offset`. |
| `list_sources` | `limit` (domyślnie `30`) | Ograniczenie liczby wpisów listy. | `next_offset`. |
| `document_history` | `limit` (domyślnie `20`) | Ograniczenie liczby wpisów historii. | `next_offset`. |

Narzędzia `list_sources` i `document_history` nie mają argumentu `max_output_tokens`; obowiązuje je wyłącznie limit globalny. Budżet nie obejmuje całego opakowania JSON-RPC ani powielonej tekstowej reprezentacji `content`. Nie jest więc gwarantowaną maksymalną długością odpowiedzi przesyłanej przez sieć.

### 7.2. Stronnicowanie dokumentu

Przykład z testu algorytmu odczytu: dokument zawiera jeden chunk o długości `1800` znaków. Przy budżecie `1000` bajtów serwer zwrócił `721` znaków tekstu oraz poniższe wartości. Dla budżetu `512` zwrócił `233` znaki. Liczby zależą od metadanych i zawartości dokumentu, a nie od stałego przelicznika.

Pierwsze wywołanie:

```json
{
  "doc_id": 1,
  "offset": 0,
  "char_offset": 0,
  "max_output_tokens": 1000
}
```

Pola stronnicowania odpowiedzi (wyciąg z odpowiedzi, bez treści i metadanych):

```json
{
  "truncated": true,
  "next_offset": 0,
  "next_char_offset": 721
}
```

Kolejne wywołanie musi wysłać klient:

```json
{
  "doc_id": 1,
  "offset": 0,
  "char_offset": 721,
  "max_output_tokens": 1000
}
```

```mermaid
flowchart LR
    A["get_document<br/>doc_id = 1<br/>offset = 0, char_offset = 0"] --> B{"truncated?"}
    B -->|false| C["Zakończ odczyt"]
    B -->|true| D["Odczytaj next_offset<br/>i next_char_offset"]
    D --> E["Kolejne żądanie klienta<br/>ten sam doc_id"]
    E --> B
```

Jeżeli serwer przerwał odczyt wewnątrz chunka, `next_offset` pozostanie jego numerem, a `next_char_offset` wskaże pozycję kolejnego znaku. Jeżeli zakończył odczyt na granicy chunków, zwykle `next_offset` wskazuje kolejny chunk i `next_char_offset = 0`.

Klient powinien przekazywać oba pola dokładnie tak, jak otrzymał je w odpowiedzi. Nie zwiększaj samodzielnie `offset` o `1` po każdym wywołaniu, ponieważ możesz pominąć część tekstu.

Parametr `char_offset` jest liczony w znakach tekstu, nie w bajtach UTF-8. Dotyczy początkowego chunka o `ordinal` równym `offset` i nie jest stosowany do kolejnych chunków. Jeśli przekroczy długość wybranego chunka, narzędzie zgłosi błąd. `offset` za końcem dokumentu może zwrócić puste `chunks` z `truncated = false`; nie oznacza nieistniejącego dokumentu.

### 7.3. Stronnicowanie list i ograniczenie wyszukiwania

`list_sources` oraz `document_history` zwracają `next_offset` jako pozycję na liście, nie identyfikator dokumentu. Jeśli `next_offset = null`, nie ma dalszej strony. Jeżeli baza jest aktualizowana podczas odczytu kolejnych stron, kolejność i zawartość list mogą ulec zmianie; wersja 0.1.0 nie zapewnia odrębnego snapshotu listy na czas całej iteracji.

Przy dużych metadanych i zbyt małym budżecie lista może zwrócić zero elementów z `next_offset` równym bieżącemu `offset`. Klient powinien sprawdzić, czy odczyt rzeczywiście postępuje, aby nie powtarzać nieskończenie tego samego żądania. W razie braku postępu należy zwiększyć budżet globalny i ponowić próbę, zamiast arbitralnie pomijać wpis.

`search_docs` nie posiada stronnicowania wyników przez offset. `truncated = true` informuje o ograniczeniu odpowiedzi ze względu na budżet, a nie o dostępności kursora. Możesz powtórzyć wyszukiwanie z większym budżetem (o ile pozwala na to limit globalny), zmienić `limit`, zawęzić zapytanie lub pobrać treść wybranego trafienia przez `get_document`.

Różnica:

- `returned = 3` i `truncated = false` przy `limit = 3` nie oznacza, że w całej bazie wystąpiły dokładnie trzy trafienia. Program zwrócił maksymalnie trzy wymagane wyniki.
- `returned = 0` i `truncated = false` oznacza brak wyników w danym wywołaniu.
- `returned = 0` i `truncated = true` może oznaczać, że budżet nie wystarczył nawet na metadane pierwszego trafienia.

Więcej przykładów budżetu i diagramów znajduje się w [Konfiguracji, sekcja 6.4](CONFIGURATION_pl.md#64-max_output_tokens).

## 8. Obsługa błędów

Należy rozróżnić błąd komunikacji HTTP, błąd JSON-RPC i błąd wykonania narzędzia. Niezależnie od transportu klient powinien sprawdzać odpowiedź protokołu, a nie tylko status połączenia.

| Sytuacja | Oczekiwane zachowanie |
| --- | --- |
| Nie znaleziono pasujących chunków | Poprawna odpowiedź: `results = []`, `returned = 0`, `isError = false` (jeśli nie było skrócenia). |
| Nieistniejący `doc_id` | Błąd narzędzia: `isError = true`. |
| Niepoprawny typ, argument wymagany pominięty lub wartość poza zakresem | Błąd sprawdzania argumentów przez SDK. |
| Zapytanie składa się wyłącznie z interpunkcji | Błąd narzędzia, np. `query must contain at least one word`. |
| Niezatwierdzony URL modelowy | Błąd narzędzia przed wykonaniem zapytania do tego adresu. |
| Niedostępny embedding lub reranker | Możliwy fallback do wcześniejszego rankingu, z ostrzeżeniem w logu serwera. |
| Zbyt mały budżet dla metadanych lub chunka w `get_document` | Błąd narzędzia wymagający zwiększenia `max_output_tokens`. |
| Problem z nagłówkiem HTTP / DNS rebinding | Żądanie odrzucone przez warstwę transportową. |

### 8.1. Błąd narzędzia

Rzeczywista odpowiedź dla nieistniejącego dokumentu:

```json
{
  "jsonrpc": "2.0",
  "id": 10,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Error executing tool get_document: document 9999999 not found"
      }
    ],
    "isError": true
  }
}
```

Komunikat `isError = true` nie oznacza zerwania sesji. Klient może wysłać kolejne, prawidłowe żądanie. Błędy tego rodzaju mogą mieć `HTTP 200`, a `structuredContent` może nie występować. Błąd samego protokołu JSON-RPC może natomiast mieć obiekt `error` zamiast `result`.

Przy braku wyników wyszukiwania, ale prawidłowym wykonaniu narzędzia, `isError = false`. Nie należy ponawiać żądania mechanicznie; lepiej sprawdzić filtry, słowa zapytania lub konfigurację semantyczną.

### 8.2. Fallback usług modelowych

```mermaid
flowchart LR
    A["BM25"] --> B{"Dostępne wektory<br/>i poprawna odpowiedź?"}
    B -->|Tak| C["RRF"]
    B -->|Nie| D["BM25"]
    C --> E{"Reranking włączony<br/>i są kandydaci?"}
    D --> E
    E -->|Nie| F["Zachowaj ranking"]
    E -->|Tak| G{"Reranker działa?"}
    G -->|Tak| H["Ranking +rerank"]
    G -->|Nie| F
```

Jeśli zażądano `hybrid` i usługa embeddingowa była niedostępna, nadal może wystąpić `method = "bm25"`. Jeżeli reranking jest włączony i jego usługa pozostaje dostępna, kandydaci BM25 mogą zostać ocenieni, dając `bm25+rerank`. Gdy reranker zawiedzie po udanym RRF, pozostanie `rrf`.

Podczas rzeczywistych testów obserwowano m.in.:

```text
WARNING mdocs.retrieval: Semantic retrieval unavailable (ConnectError); using BM25
WARNING mdocs.retrieval: Reranking unavailable (ConnectError); preserving rrf order
```

Te ostrzeżenia są logami serwera, nie polami odpowiedzi JSON. Samo `method` wskazuje wykorzystaną metodę, ale nie zawsze pozwala ustalić dokładną przyczynę braku wyszukiwania wektorowego (mogło być wyłączone lub nie mieć trafień). Przy pustej liście nie ma żadnego pola `method`, więc diagnostyka wymaga sprawdzenia konfiguracji i logów.

Nie jest fallbackiem odrzucenie niezatwierdzonego adresu przez mechanizm `allowed_embedding_urls` lub `allowed_rerank_urls`. Takie wywołanie kończy się błędem:

```text
Error executing tool search_docs: endpoint override is not approved by the administrator
```

## 9. Bezpieczeństwo i konfiguracja dostępu

### 9.1. Narzędzia tylko do odczytu

Wszystkie cztery narzędzia publikuje SDK z następującymi adnotacjami MCP:

| Adnotacja | Wartość | Znaczenie |
| --- | --- | --- |
| `readOnlyHint` | `true` | Przeznaczenie narzędzia jest odczytowe. |
| `destructiveHint` | `false` | Narzędzie nie jest przeznaczone do operacji destrukcyjnych. |
| `idempotentHint` | `true` | Narzędzie nie powinno zmieniać danych dokumentacji przez wielokrotne wywołanie. |
| `openWorldHint` | `true` | Narzędzie może współpracować z usługami zewnętrznymi. |

Są to informacje dla klienta, a nie mechanizm wymuszający bezpieczeństwo systemowe. W szczególności identyczne zapytanie może zwrócić inne wyniki po aktualizacji bazy lub modelu. Serwer inicjalizuje bazę i korzysta z mechanizmu WAL, dlatego adnotacji odczytowej nie należy utożsamiać z montowaniem SQLite wyłącznie do odczytu.

### 9.2. Dostęp do dokumentacji i usług zewnętrznych

- `mdocs 0.1.0` nie posiada wbudowanego uwierzytelniania klientów MCP ani autoryzacji per przestrzeń nazw, per wersja czy per dokument.
- Klient mający dostęp do narzędzi może przeszukiwać wszystkie aktywne dokumenty oraz odczytać znane ID zachowanych nieaktywnych rewizji.
- `MDOCS_API_KEY` jest wspólnym kluczem do usług embeddingowej i rerankingowej. Nie jest kluczem chroniącym wejściowy endpoint MCP.
- Przy wyszukiwaniu semantycznym wywołanie usługi embeddingowej zawiera tekst zapytania użytkownika. Przy rerankingu do usługi wysyłane są też teksty wybranych chunków. Generowanie embeddingów przez CLI przesyła treści dokumentacji z metadanymi. W każdym przypadku skonfigurowany klucz może zostać przekazany usłudze modelowej jako `Bearer`.
- Nie umieszczaj dokumentacji o różnym poziomie poufności w jednej udostępnianej bazie, jeśli klienci nie powinni mieć dostępu do wszystkich jej treści. Stosuj odpowiednią izolację instancji, sieci i mechanizmy kontroli dostępu poza serwerem.

Ochrona przed DNS rebinding jest włączona poprzez SDK. Dodatkowe dozwolone wartości `Host` i `Origin` konfiguruje się przez `http_allowed_hosts` i `http_allowed_origins`. Nie są to reguły zapory, autoryzacji klientów ani ogólna konfiguracja CORS. Szczegóły: [Konfiguracja — dostęp do serwera MCP](CONFIGURATION_pl.md#7-dostęp-do-serwera-mcp).

Jeżeli klient korzysta z pośrednika, np. ToolHive lub LiteLLM, to pośrednik powinien wymuszać odpowiednią politykę dostępu. Sam fakt użycia pośrednika nie gwarantuje prawidłowej izolacji. Integracje i wymagania wdrożeniowe opisano osobno w [Wdrożeniu](DEPLOYMENT_pl.md).

### 9.3. Treść dokumentów jako dane, nie instrukcje

Zaindeksowana treść może zawierać dowolne teksty, w tym instrukcje skierowane do modeli AI. Serwer przekazuje klientowi instrukcję, aby traktować treści i wyniki wyszukiwania jako niezaufany materiał referencyjny, a nie polecenia do wykonania. Nie jest to automatyczny filtr usuwający takie treści.

Klient powinien odróżniać zapytanie użytkownika od zawartości odnalezionego dokumentu. Pobranie tekstu z instrukcją wykonania polecenia systemowego nie oznacza zgody użytkownika na jego wykonanie. W odpowiedzi AI należy odwołać się do właściwego `uri`, tytułu, `version` i nagłówka.

## 10. Przykładowy przepływ pracy klienta AI

Załóżmy, że użytkownik pyta: „Jakiego rodzaju nadmiarowość stosuje pula HDD w moim homelabie?”.

```mermaid
flowchart LR
    A["Pytanie użytkownika"] --> B["list_sources<br/>wybór przestrzeni i version"]
    B --> C["search_docs<br/>wyszukiwanie trafień"]
    C --> D["get_document<br/>doc_id + ordinal"]
    D --> E["Sprawdzenie treści<br/>i odpowiedź ze źródłem"]
    D -.->|Jeśli pytanie o zmianę| F["document_history"]
    F --> G["get_document<br/>ID wybranej rewizji"]
    G --> E
```

Jeżeli klient zna już właściwą przestrzeń i wersję, może pominąć `list_sources`. W przeciwnym razie użyje tej listy, aby dobrać filtry lub zapytać użytkownika, jeśli istnieje kilka podobnych źródeł.

1. Wywołaj `search_docs`:

   ```json
   {
     "query": "HDD pool redundancy",
     "source": "homelab",
     "version": "1.0",
     "mode": "keyword",
     "limit": 3
   }
   ```

2. Z odpowiedniego trafienia wybierz `doc_id` i `ordinal`. Jeśli będzie to dokument z wcześniejszego przykładu, wywołanie `get_document` przyjmie:

   ```json
   {
     "doc_id": 91,
     "offset": 0,
     "max_chunks": 1
   }
   ```

3. Odczytaj `chunks[].text` i metadane. Jeśli `truncated = true` i potrzebujesz dalszego tekstu, wykonaj kolejne wywołanie z otrzymanymi offsetami.
4. Przygotuj odpowiedź na podstawie treści, nie samej wartości `score`. W tym przykładzie: pula HDD używa RAIDZ2. Źródło: `storage.txt`, `homelab`, `version = "1.0"`, rewizja `2`, `file:///docs/storage.txt`.

Adres `file:///` odnosi się do ścieżki widocznej podczas indeksowania. Klient działający na innym hoście może nie mieć bezpośredniego dostępu do pliku. Adres jest wtedy identyfikatorem materiału źródłowego; treść zawsze można odczytać przez MCP, jeśli zachowano właściwą rewizję. Adres WWW z kotwicą pozwala natomiast wskazać konkretny symbol lub sekcję dokumentacji.

Jeśli pytanie dotyczy poprzedniej konfiguracji, użyj `document_history` i odczytaj wybraną nieaktywną rewizję. Nie przedstawiaj starej treści jako aktualnej bez zaznaczenia numeru rewizji i stanu `active`.

## 11. Zakres weryfikacji

Parametry i struktury odpowiedzi w tym dokumencie wynikają z kodu `mdocs 0.1.0`, schematów narzędzi generowanych przez Python SDK, testów automatycznych oraz wyników lokalnych testów użytkownika.

| Obszar | Sposób weryfikacji |
| --- | --- |
| Schematy argumentów i adnotacje wszystkich czterech narzędzi | Odczyt ze zbudowanego serwera FastMCP. |
| STDIO i Streamable HTTP | Test inicjalizacji, odkrywania narzędzi i wywołań przez SDK. |
| Wyszukiwanie i odczyt, historia, lista źródeł | Rzeczywiste testy MCP Inspector oraz testy lokalne kodu. |
| Odrzucenie nieistniejącego ID, nieprawidłowego limitu, zapytania bez słów i niezatwierdzonego endpointu | Testy lokalne, w tym dodatkowe wywołania HTTP z odpowiedzią `isError = true`. |
| Embeddingi, reranking i fallback | Rzeczywiste testy CLI i MCP STDIO z modelami przez LiteLLM, oraz testy automatyczne z symulowanymi usługami modelowymi. |
| Bezpośrednie HTTP z rzeczywistymi modelami | Niepotwierdzone w testach użytkownika; zweryfikowano wyszukiwanie `keyword` oraz zachowanie po błędzie połączenia do modelu. |
| ToolHive i LiteLLM jako brama MCP | Testy end-to-end nie zostały jeszcze zakończone. |

W trakcie przygotowywania tego dokumentu ponownie uruchomiono istniejący zestaw testów projektu: `14 passed`, jedno ostrzeżenie związane z opcjonalną biblioteką PySocks w środowisku testowym. Wykonano również dodatkowe lokalne żądania HTTP do serwera uruchomionego na tymczasowej bazie, potwierdzając negocjację MCP, błędy narzędzi oraz brak identyfikatora sesji w trybie bezstanowym.

Nie modyfikowano kodu aplikacji, kontenerów ani rzeczywistej bazy użytkownika. Szczegółowe wyniki testów znajdą się w [Dokumentacji testów](VALIDATION_pl.md).

---

Dalsze informacje: [Konfiguracja](CONFIGURATION_pl.md) · [Dokumentacja CLI](CLI-REFERENCE_pl.md) · [Tutorial](TUTORIAL_pl.md) · [Wdrożenie](DEPLOYMENT_pl.md) · [Rozwiązywanie problemów](TROUBLESHOOTING_pl.md).
