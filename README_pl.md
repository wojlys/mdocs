![mdocs — serwer MCP do obsługi dokumentacji](docs/images/mdocs-banner.png)

**Polski** | [English](README.md)

# Uniwersalny serwer MCP do obsługi dokumentacji

**mdocs** to samodzielny, hostowany lokalnie serwer Model Context Protocol (MCP), przeznaczony do indeksowania, przeszukiwania i udostępniania dokumentacji agentom AI oraz innym klientom MCP.

## O projekcie

Dokumentacja techniczna często jest rozproszona pomiędzy stronami WWW, plikami, archiwami i różnymi wersjami oprogramowania. mdocs umożliwia zebranie jej w jednym indeksie SQLite oraz uporządkowanie w logicznych przestrzeniach nazw. Klient MCP może odnaleźć odpowiedni fragment, odczytać dokument lub zapoznać się z jego historią, bez konieczności przetwarzania całej dokumentacji podczas każdego zapytania.

mdocs nie jest modelem językowym i sam nie generuje odpowiedzi na pytania. Dostarcza uporządkowane materiały źródłowe, na podstawie których agent AI może przygotować odpowiedź. Program może być również używany niezależnie od MCP, przez interfejs wiersza poleceń (CLI).

## Najważniejsze funkcje

### Przetwarzanie dokumentacji

- Indeksowanie plików lokalnych, katalogów, stron WWW, archiwów oraz dokumentacji Sphinx.
- Opcjonalna integracja z Apache Tika w celu ekstrakcji treści dokumentów PDF, Office i innych formatów binarnych.
- Automatyczny podział dokumentów na fragmenty (chunki), z zachowaniem rozpoznanych nagłówków i kontekstu sekcji.
- Organizacja dokumentacji w przestrzeniach nazw oraz filtrowanie według dowolnych etykiet wersji.
- Historia rewizji, wykrywanie zmian treści i aktualizacje przyrostowe bez ponownego przetwarzania całej bazy.
- Synchronizacja lokalnych źródeł z indeksem, z zachowaniem historii dokumentów.
- Aktualizowanie indeksu podczas pracy serwera MCP, bez jego restartowania.

### Wyszukiwanie i integracja

- Pełnotekstowe wyszukiwanie SQLite FTS5 z rankingiem BM25.
- Opcjonalne wyszukiwanie semantyczne, hybrydowe i ponowna ocena trafności wyników (reranking).
- Automatyczne uzupełnianie brakujących embeddingów przy indeksowaniu z opcją `--embed` lub osobno poleceniem `embed`.
- Mechanizmy awaryjnego przejścia na dostępne metody wyszukiwania w przypadku awarii usług przetwarzania zapytań.
- Udostępnianie dokumentacji przez MCP z obsługą transportów STDIO oraz Streamable HTTP.
- Wyniki zawierające identyfikatory dokumentów, adresy źródłowe, wersje, rewizje i informacje o zastosowanej metodzie wyszukiwania.
- SQLite jako wspólny magazyn dokumentów, metadanych, indeksu FTS5 i embeddingów — bez konieczności utrzymywania oddzielnej bazy wektorowej.

### Bezpieczeństwo i prywatność

- Instalacja self-hosted; podstawowe indeksowanie lokalnych plików tekstowych i wyszukiwanie działają bez dostępu do internetu, zewnętrznego konta i modelu AI.
- Narzędzia MCP udostępniają operacje odczytu. Indeksowanie, aktualizowanie i administracja bazą pozostają w CLI.
- Administrator zatwierdza dodatkowe adresy endpointów embeddingowych i rerankingowych, które może wskazać klient MCP.
- Obsługa uwierzytelniania do usług modelowych i prywatnych urzędów certyfikacji (CA), bez wyłączania weryfikacji TLS.
- Limity pobierania danych, rozmiaru rozpakowywanej zawartości archiwów oraz ich liczby elementów; kontrola ścieżek wewnątrz archiwów.
- Ograniczony crawler WWW, działający w dopuszczonym zakresie hosta i ścieżek URL.
- Tworzenie spójnych kopii zapasowych SQLite podczas pracy serwera.

**Granice bezpieczeństwa:** przestrzeń nazw (`source`) jest filtrem organizacyjnym, a nie mechanizmem kontroli dostępu. Nieaktywna rewizja pozostaje dostępna przez swój identyfikator, dopóki znajduje się w bazie. Bezpośredni endpoint HTTP mdocs 0.1.1 nie zapewnia uwierzytelniania użytkowników: nie należy wystawiać go publicznie bez odpowiedniej warstwy dostępu. Opcjonalne usługi embeddingowe otrzymują tekst przeznaczony do obliczenia wektorów (w tym zapytania), a usługa rerankingowa — zapytanie i treść ocenianych chunków. Apache Tika otrzymuje zawartość dokumentów wymagających ekstrakcji. Usługi te powinny znajdować się w zaufanym środowisku.

## Architektura

```mermaid
flowchart LR
    A["Źródła<br/>Pliki · katalogi<br/>WWW · Sphinx<br/>Archiwa"]
    B["mdocs index (CLI)<br/>Tekst · HTML · Tika"]
    C[("SQLite<br/>Dokumenty · rewizje<br/>Chunki · FTS5<br/>Embeddingi (opc.)")]
    D["Wyszukiwanie<br/>BM25 · Wektory<br/>RRF · Reranking"]
    E["CLI<br/>mdocs search"]
    F["MCP: mdocs serve<br/>STDIO / Streamable HTTP<br/>Klienci MCP / AI"]
    A --> B --> C --> D
    D --> E
    D --> F
```

Warstwa indeksowania i serwer MCP korzystają z tej samej biblioteki i bazy SQLite. Pozwala to niezależnie aktualizować dokumentację przez CLI oraz udostępniać jej aktualny stan agentom AI.

Embeddingi są przechowywane w SQLite jako wektory typu BLOB. Obliczanie wektorów i opcjonalny reranking mogą być realizowane przez osobne usługi, niezależnie od modelu językowego używanego przez agenta.

Więcej: [Architektura programu](docs/ARCHITECTURE_pl.md) i [Baza danych](docs/DATABASE_pl.md).

## Obsługiwane źródła dokumentacji

| Kategoria | Przykładowe formaty lub źródła | Mechanizm | Weryfikacja 0.1.1 |
| --- | --- | --- | --- |
| Dokumenty tekstowe | TXT, Markdown, RST, AsciiDoc | Natywny odczyt tekstu | TXT, Markdown |
| Dane tekstowe i kod źródłowy | CSV, TSV, JSON, YAML, XML, TOML, kod Python, Shell, Terraform i inne | Natywny odczyt tekstu | Obsługiwane przez implementację; nie wszystkie formaty przetestowano osobno |
| Dokumentacja HTML | Pliki HTML/XHTML, strony i podstrony WWW | Trafilatura i lxml | Pojedyncza strona WWW |
| Dokumentacja Sphinx | `objects.inv` (inventory v2), strony i sekcje z kotwicami | Parser inventory oraz ekstrakcja HTML | Dokumentacja Python 3.13 |
| Archiwa | ZIP, TAR, TAR.GZ, TAR.BZ2, TAR.XZ | Natywne przetwarzanie bez rozpakowywania na dysk | ZIP, TAR.GZ |
| Dokumenty Office | DOC/DOCX, XLS/XLSX, PPT/PPTX, ODF | Endpoint kompatybilny z Apache Tika | DOCX, XLSX, PPTX |
| Pozostałe dokumenty | PDF, RTF, EPUB, EML, MSG, CHM | Endpoint kompatybilny z Apache Tika | PDF |

W przypadku plików tekstowych mdocs indeksuje ich treść. Nie interpretuje automatycznie struktury każdego formatu, np. schematów JSON czy formuł arkuszy kalkulacyjnych.

Obsługa dokumentów binarnych zależy od parserów dostępnych na serwerze Tika. Skanowane dokumenty mogą wymagać dodatkowo skonfigurowanego OCR. Crawler nie wykonuje JavaScriptu i nie omija zabezpieczeń dostępu do stron. Wpisy Sphinx Inventory nie są pełną kopią dokumentacji — zawierają informacje o obiektach i adresach, które mdocs wykorzystuje do pobierania treści w ramach ustalonych limitów.

## Model danych i przestrzenie nazw

W mdocs pojedyncza instancja może przechowywać dokumentację wielu projektów, systemów lub organizacji w jednej bazie SQLite. Do logicznego grupowania służą przestrzenie nazw.

| Pojęcie | Znaczenie |
| --- | --- |
| **Source (namespace)** | Przestrzeń nazw dokumentacji. Wartość `--source` przypisuje dokument do określonej grupy, np. `python`, `networking` lub `internal-manuals`. |
| **Version** | Dodatkowa, opcjonalna etykieta tekstowa (`--version`). Może to być dowolny ciąg znaków, do 128 znaków, np. `3.13`, `stable`, `snapshot-2026-01` lub `production`. Pozwala filtrować podzbiory dokumentacji oznaczone przez administratora. |
| **Document** | Zaindeksowana treść z identyfikatorem `doc_id`, adresem źródłowym URI i metadanymi. |
| **Revision** | Automatyczny numer rewizji dokumentu, zwiększany w przypadku zmiany jego zaindeksowanej treści. |
| **Chunk** | Fragment dokumentu, wykorzystywany jako jednostka wyszukiwania. Może zawierać nagłówek, akapity lub część dłuższej sekcji. |
| **Embedding** | Opcjonalna reprezentacja wektorowa chunka, wykorzystywana do wyszukiwania według podobieństwa semantycznego. |
| **Active** | Status rewizji: `1` oznacza aktywną, a `0` nieaktywną. |

Etykieta `version` nie podlega interpretacji jako liczba ani regułom Semantic Versioning. Jest porównywana tekstowo i nie określa automatycznie najnowszej wersji. Może wskazywać wybrany snapshot dokumentacji, jeżeli administrator w ten sposób organizuje źródło; mdocs sam nie tworzy atomowych snapshotów całego źródła na podstawie tej etykiety.

Historia rewizji jest prowadzona osobno dla każdej kombinacji `source`, `uri` i `version`. Zwykłe wyszukiwanie zwraca jedynie aktywne rewizje, natomiast historia pozostaje dostępna za pośrednictwem narzędzi MCP.

## Wyszukiwanie dokumentacji

### Wyszukiwanie pełnotekstowe (keyword)

SQLite FTS5 indeksuje treść chunków, ich tytuły i nagłówki. Algorytm BM25 szereguje trafienia na podstawie dopasowania słów zapytania. Nie wymaga usług AI ani sieci. Jest to domyślna metoda wyszukiwania w podstawowej konfiguracji mdocs.

### Wyszukiwanie semantyczne

Model embeddingowy przekształca tekst w wektory. mdocs generuje embeddingi dokumentacji podczas backfillu i zapisuje je w SQLite. W czasie zapytania ten sam model generuje wektor zapytania, który jest porównywany z zapisanymi wektorami aktywnych chunków przy użyciu podobieństwa cosinusowego.

Umożliwia to znalezienie fragmentów o zbliżonym znaczeniu, nawet jeśli nie zawierają dokładnie tych samych słów. Ta funkcja wymaga dostępu do skonfigurowanego endpointu embeddingowego zgodnego z API OpenAI. Może znajdować się on w sieci lokalnej.

### Wyszukiwanie hybrydowe (hybrid)

Wyszukiwanie hybrydowe łączy ranking BM25 z rankingiem semantycznym za pomocą Reciprocal Rank Fusion (RRF). Jeżeli jedna z metod nie zwróci kandydatów, dostępny ranking nadal może zostać wykorzystany.

### Reranking

Reranker ponownie ocenia trafność kandydackich chunków względem zapytania i porządkuje wyniki. Jest opcjonalny i wymaga endpointu rerankingowego zgodnego z API Cohere.

| Tryb zapytania | Działanie |
| --- | --- |
| `keyword` | Wyłącznie lokalny BM25, bez zapytań do modelowych endpointów. |
| `hybrid` | Wymusza próbę wyszukiwania hybrydowego, z opcjonalnym rerankingiem zależnym od konfiguracji. |
| `auto` | Wykorzystuje konfigurację `MDOCS_SEMANTIC` i `MDOCS_RERANK`. |

### Mechanizmy awaryjne (fallback)

| Dostępność usług przy włączonym trybie hybrydowym i rerankingu | Metoda wyniku |
| --- | --- |
| Obie usługi działają, dostępne są trafienia wektorowe | `rrf+rerank` |
| Embedding działa, reranker jest niedostępny | `rrf` |
| Embedding jest niedostępny, reranker działa i BM25 zwraca kandydatów | `bm25+rerank` |
| Obie usługi są niedostępne | `bm25` |

Brak łączności z modelem nie oznacza utraty dostępu do indeksu lokalnego, ale zapytanie wyłącznie semantyczne może nie zwrócić trafień po przejściu na BM25. Wyniki `score` zależą od zastosowanej metody i nie są prawdopodobieństwem poprawności odpowiedzi.

**Zmiana modelu embeddingowego:** mdocs identyfikuje embeddingi na podstawie adresu endpointu oraz nazwy modelu. Po zmianie rzeczywistego modelu należy użyć nowego aliasu i uruchomić `mdocs embed`, aby wygenerować nowe wektory dla aktywnych chunków. Nie ma potrzeby ponownego indeksowania dokumentacji. Podmiana wag modelu pod niezmienionym aliasem nie zostanie automatycznie wykryta; wektory różnych modeli mogą być niekompatybilne nawet przy jednakowej liczbie wymiarów. Zmiana samego rerankera nie wymaga przebudowy bazy.

## Wymagania i instalacja

### Wymagania podstawowe

- Podman lub Docker do zbudowania i uruchomienia obrazu kontenera.
- Trwały katalog lub wolumen na bazę danych i konfigurację.
- Do przykładu Quick Start: powłoka Bash, `curl` i `jq` (klient HTTP i formatowanie odpowiedzi JSON).

Dostarczony `Containerfile` wykorzystuje Python 3.12 oraz SQLite z FTS5. Wymaganie projektu dla Pythona to 3.11 lub nowszy.

### Wymagania opcjonalne

| Komponent | Zastosowanie |
| --- | --- |
| Apache Tika | Ekstrakcja dokumentów binarnych, np. PDF i Office |
| Endpoint embeddingowy zgodny z OpenAI API ₁ | Wyszukiwanie semantyczne |
| Endpoint rerankingowy zgodny z Cohere API ₂ | Ponowna ocena trafności wyników |
| LiteLLM | Opcjonalna brama do modeli oraz integracji MCP |
| ToolHive | Opcjonalne zarządzanie i udostępnianie serwera MCP |

₁ Testy embeddingów wykonano z modelem `Qwen3-Embedding-0.6b` (1024 wymiary), udostępnionym przez LiteLLM.

₂ Testy rerankingu wykonano z modelem `Qwen3-Reranker-4b`, udostępnionym przez LiteLLM.

Są to nazwy modeli użytych podczas testów, a nie obowiązkowe wymagania programu.

### Instalacja

Podstawową metodą instalacji jest samodzielne zbudowanie obrazu z dostarczonego `Containerfile`. Polecenie budowania obrazu oraz przykład uruchomienia znajdują się w sekcji Quick Start. Dostępny jest również wariant diagnostyczny `mdocs-tools` (container-tools), rozszerzony o narzędzia `sqlite3`, `curl`, `jq` oraz `strace`. Zachowuje ten sam entrypoint `mdocs` i służy do diagnostyki, nie zmieniając funkcjonalności serwera.

Projekt dostarcza konfigurację `uv` oraz plik blokady zależności `uv.lock`; do przygotowania środowiska deweloperskiego wystarczy `uv sync`, a do użytkowania kontenerowego — zbudowanie własnego obrazu.

## Quick Start

```bash
# Terminal 1 — uruchom polecenia z katalogu repozytorium (rootless Podman na Linux).
# Użyj nowego katalogu testowego; config init nie nadpisuje istniejącego pliku.

# Zbuduj obraz.
podman build -f Containerfile -t localhost/mdocs:0.1.1 .

# Przygotuj trwały wolumen danych w katalogu domowym (bind mount).
mkdir -p "$HOME/mdocs-demo/data" "$HOME/mdocs-demo/docs"
podman unshare chown 10001:10001 "$HOME/mdocs-demo/data"
chmod 755 "$HOME/mdocs-demo/docs"

# Utwórz konfigurację i bazę SQLite.
podman run --rm --network none \
  -v "$HOME/mdocs-demo/data:/data:z" \
  localhost/mdocs:0.1.1 config init
podman run --rm --network none \
  -v "$HOME/mdocs-demo/data:/data:z" \
  localhost/mdocs:0.1.1 db init

# Utwórz przykładowy dokument i zaindeksuj go w przestrzeni nazw demo.
printf 'Demo API listens on port 8080.\n' > "$HOME/mdocs-demo/docs/service.txt"
chmod 644 "$HOME/mdocs-demo/docs/service.txt"
podman run --rm --network none \
  -v "$HOME/mdocs-demo/data:/data:z" \
  -v "$HOME/mdocs-demo/docs:/docs:ro,z" \
  localhost/mdocs:0.1.1 index /docs/service.txt --source demo --version stable

# Uruchom serwer MCP wyłącznie na lokalnym porcie hosta.
# Pozostaw działający kontener i otwórz drugi terminal.
podman run --rm --name mdocs-demo \
  -p 127.0.0.1:18087:8080 \
  -v "$HOME/mdocs-demo/data:/data:z" \
  localhost/mdocs:0.1.1 serve --transport streamable-http --host 0.0.0.0 --port 8080
```

```bash
# Terminal 2 — zaktualizuj dokument bez zatrzymywania serwera MCP.
printf 'Demo API listens on port 8443.\n' > "$HOME/mdocs-demo/docs/service.txt"
podman run --rm --network none \
  -v "$HOME/mdocs-demo/data:/data:z" \
  -v "$HOME/mdocs-demo/docs:/docs:ro,z" \
  localhost/mdocs:0.1.1 index /docs/service.txt --source demo --version stable

# Wyszukaj nową informację przez działający endpoint MCP.
# mdocs 0.1.1 używa bezstanowego transportu HTTP; poniższe wywołanie jest
# prostym testem narzędzia JSON-RPC, a nie pełnym klientem MCP.
curl -fsS -X POST http://127.0.0.1:18087/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_docs","arguments":{"query":"8443","source":"demo","version":"stable","mode":"keyword","limit":1}}}' \
  | jq '.result.structuredContent'
```

Przykładowa odpowiedź dla nowej bazy (identyfikatory i punktacja zależą od zawartości bazy):

```json
{
  "results": [
    {
      "chunk_id": 2,
      "doc_id": 2,
      "ordinal": 0,
      "title": "service.txt",
      "heading": "",
      "source": "demo",
      "uri": "file:///docs/service.txt",
      "version": "stable",
      "revision": 2,
      "snippet": "Demo API listens on port [8443].",
      "score": 0.000001,
      "method": "bm25"
    }
  ],
  "truncated": false,
  "returned": 1
}
```

## Interfejs CLI

| Polecenie | Przeznaczenie |
| --- | --- |
| `index` | Indeksowanie, aktualizacja i synchronizacja dokumentacji |
| `search` | Wyszukiwanie aktywnych fragmentów dokumentów |
| `get` | Odczyt konkretnej rewizji dokumentu |
| `sources` | Lista aktywnych przestrzeni nazw i ich wersji |
| `embed` | Uzupełnianie brakujących embeddingów aktywnych chunków |
| `serve` | Uruchamianie serwera MCP |
| `db` | Inicjalizacja, statystyki, backup i przebudowa FTS5 |
| `config` | Inicjalizacja i wyświetlanie efektywnej konfiguracji |

W zapytaniach CLI zaleca się stosowanie separatora `--` i umieszczanie frazy na końcu, np. `mdocs search --mode keyword -- "--prune --all"`. Separator zapobiega interpretowaniu początku zapytania jako opcji CLI; nie włącza wyszukiwania dosłownego.

Pełny opis poleceń: [Dokumentacja CLI](docs/CLI-REFERENCE_pl.md).

## Interfejs MCP

### Dostępne narzędzia

| Narzędzie | Funkcja |
| --- | --- |
| `search_docs` | Wyszukiwanie fragmentów dokumentacji z filtrami i rankingiem |
| `get_document` | Pobieranie zawartości wybranej rewizji z obsługą stronnicowania |
| `list_sources` | Lista aktywnych przestrzeni nazw i wersji wraz z liczbą dokumentów |
| `document_history` | Historia rewizji dokumentu w danej przestrzeni nazw i wersji |

Typowy przepływ obejmuje odnalezienie fragmentu przez `search_docs`, a następnie pobranie pełnej treści potrzebnej do odpowiedzi przez `get_document`. Dzięki adresom URI, wersjom i identyfikatorom agent może odwołać się do materiałów źródłowych. Przy dłuższych odpowiedziach narzędzia stosują limit wielkości danych i stronnicowanie; `max_output_tokens` jest konserwatywnym budżetem opartym na bajtach UTF-8, nie dokładnym pomiarem tokenizera modelu.

### Transporty

| Transport | Zastosowanie |
| --- | --- |
| STDIO | Bezpośrednie uruchamianie procesu przez klienta MCP lub pośrednika, np. ToolHive |
| Streamable HTTP | Komunikacja z serwerem przez endpoint `/mcp` |

Oba transporty zostały zweryfikowane lokalnie za pomocą MCP Inspectora. Integracje przez ToolHive, LiteLLM oraz klientów AI, takich jak Open WebUI i środowiska IDE, są przewidzianymi możliwościami wdrożenia; ich testy produkcyjne pozostają do wykonania.

Pełny opis: [Dokumentacja MCP](docs/MCP-REFERENCE_pl.md), [Wdrożenie](docs/DEPLOYMENT_pl.md).

## Konfiguracja

Konfiguracja mdocs jest dostarczana przez plik TOML, zmienne środowiskowe oraz opcjonalne argumenty CLI. W obrazie kontenera domyślną lokalizacją konfiguracji jest `/data/config.toml`, a bazy `/data/mdocs.sqlite3`.

Najważniejsze zmienne środowiskowe:

| Zmienna | Typ wartości | Przeznaczenie |
| --- | --- | --- |
| `MDOCS_CONFIG`, `MDOCS_DB_PATH` | `string` | Lokalizacja konfiguracji i bazy SQLite |
| `MDOCS_TIKA_URL` | `string` | Endpoint ekstrakcji dokumentów |
| `MDOCS_EMBEDDING_URL`, `MDOCS_EMBEDDING_MODEL` | `string` | Endpoint i nazwa modelu embeddingowego |
| `MDOCS_RERANK_URL`, `MDOCS_RERANK_MODEL` | `string` | Endpoint i nazwa rerankera |
| `MDOCS_SEMANTIC`, `MDOCS_RERANK` | `bool` | Domyślne wyszukiwanie semantyczne i opcjonalny reranking |
| `MDOCS_API_KEY`, `MDOCS_CA_BUNDLE` | `string` | Klucz API do usług modelowych i ścieżka do zaufanego bundle CA |
| `MDOCS_CHUNK_CHARS` | `int` | Maksymalny rozmiar chunka w znakach |
| `MDOCS_CANDIDATE_K` | `int` | Konfigurowana liczba kandydatów do rankingu (przed ograniczeniem liczby wyników) |
| `MDOCS_MAX_OUTPUT_TOKENS` | `int` | Budżet wielkości odpowiedzi (szacunkowy) |
| `MDOCS_HTTP_PORT` | `int` | Port nasłuchiwania w trybie Streamable HTTP |

### Priorytet konfiguracji

```mermaid
flowchart LR
    A["1. Parametr wywołania<br/>(CLI / dozwolony MCP)"]
    B["2. Zmienna środowiskowa<br/>MDOCS_*"]
    C["3. Plik TOML<br/>config.toml"]
    D["4. Wartość domyślna"]
    A -->|Brak| B
    B -->|Brak| C
    C -->|Brak| D
```

Pierwsza zdefiniowana wartość ma pierwszeństwo. Parametry MCP pozwalające zmienić endpoint podlegają zatwierdzeniu przez administratora; niedozwolone adresy są odrzucane.

Konfiguracja może definiować również źródła wielokrotnego indeksowania i zatwierdzone endpointy. Usługi opcjonalne wymagają dopasowania adresów i nazw modeli do rzeczywistego środowiska. Klucze API należy przekazywać bezpiecznym mechanizmem sekretów lub zmienną środowiskową, a nie zapisywać w repozytorium.

[Pełna dokumentacja konfiguracji](docs/CONFIGURATION_pl.md).

## Administracja bazą danych

| Operacja | Polecenie | Przeznaczenie |
| --- | --- | --- |
| Statystyki | `db stats` | Liczba aktywnych dokumentów, rewizji, chunków oraz embeddingów |
| Kopia zapasowa | `db backup <destination>` | Natywna kopia SQLite uwzględniająca zatwierdzone transakcje WAL |
| Przebudowa FTS5 | `db rebuild` | Odtworzenie indeksu pełnotekstowego z tabeli chunków |
| Uzupełnienie embeddingów | `embed` | Generowanie brakujących wektorów dla aktywnych chunków i skonfigurowanego modelu |

Indeks FTS5 jest automatycznie synchronizowany z tabelą chunków przez triggery SQLite. `db rebuild` nie jest wymagane po zwykłym indeksowaniu, synchronizacji, aktualizacji dokumentacji ani zmianie modelu embeddingowego. Jest narzędziem naprawczym na wypadek niespójności indeksu lub migracji, która wymaga jego odtworzenia. Nie usuwa rewizji ani nie przelicza embeddingów.

Więcej: [Baza danych](docs/DATABASE_pl.md) i [Rozwiązywanie problemów](docs/TROUBLESHOOTING_pl.md).

## Ograniczenia wersji 0.1.1

- Tryb keyword tokenizuje zapytania; nie ma odrębnego wyszukiwania dosłownego EXACT zachowującego składnię, np. znaków specjalnych w opcjach CLI.
- Brak indywidualnej polityki chunkingu dla każdej przestrzeni nazw, konfiguracji głębokości sekcji, overlapu oraz minimalnego rozmiaru chunka.
- Ekstrakcja tabel, arkuszy i prezentacji sprowadza treść do tekstu; nie gwarantuje zachowania pełnej struktury, nagłówków na każdej stronie ani formatowania kodu.
- Sphinx Inventory i crawler wymagają dobrania zakresu dokumentacji (np. `allowed-path`); automatyczne odkrywanie i sugerowanie prefiksów nie jest dostępne.
- Wyszukiwanie nie stosuje dedykowanej deduplikacji trafień dotyczących strony, modułu oraz zakotwiczonej sekcji i nie posiada minimalnego progu trafności.
- Historia nieaktywnych rewizji pozostaje w bazie; brak dedykowanych poleceń usuwania przestrzeni nazw i automatycznego czyszczenia historii.
- Wyszukiwanie wektorowe używa skanowania liniowego w partiach, nie specjalizowanego indeksu ANN.
- Brak wbudowanego uwierzytelniania klientów HTTP i kontroli dostępu na poziomie przestrzeni nazw.
- Crawler nie analizuje automatycznie `robots.txt`; administrator powinien sprawdzić warunki dostępu i pobierania dokumentacji. Zagnieżdżone archiwa nie są automatycznie rozwijane.

Planowane usprawnienia: [Mapa rozwoju](docs/ROADMAP_pl.md).

## Status projektu

**Aktualna wersja: 0.1.1.**

Lokalne testy wykonane z użyciem rzeczywistych dokumentów i usług potwierdziły indeksowanie TXT/Markdown, WWW, Sphinx Inventory, ZIP/TAR.GZ, ekstrakcję PDF/DOCX/XLSX/PPTX przez Tika, rewizje i synchronizację, pełnotekstowe oraz hybrydowe wyszukiwanie, reranking, fallback, przyrostowe embeddingi, kopię zapasową i przebudowę FTS5. Wszystkie cztery narzędzia MCP przetestowano przez STDIO; bezpośredni transport Streamable HTTP zweryfikowano przez inicjalizację oraz wyszukiwanie keyword.

Testy integracyjne potwierdziły działanie serwera zarządzanego przez ToolHive, wywołania wszystkich czterech narzędzi MCP przez LiteLLM (w tym wyszukiwanie hybrydowe z rerankingiem), aktualizowanie dokumentacji podczas pracy serwera oraz bezpośrednią integrację z Open WebUI przez Streamable HTTP. Przetestowano również przykładowego klienta Python.

Zestaw testów automatycznych zakończył się wynikiem `14 passed, 1 warning`, a sprawdzanie kodu przez `ruff` nie wykazało błędów. Zakres wykonanych testów, wyniki i obszary wymagające dalszego sprawdzenia opisuje [Dokumentacja testów](docs/VALIDATION_pl.md). Scenariusze wdrożeniowe opisano w [dokumencie Wdrożenie](docs/DEPLOYMENT_pl.md).

## Dokumentacja, rozwój i licencja

| Dokument | Zawartość |
| --- | --- |
| [Tutorial](docs/TUTORIAL_pl.md) | Praktyczne przykłady, konfiguracja i testy krok po kroku |
| [Dokumentacja CLI](docs/CLI-REFERENCE_pl.md) | Szczegółowy opis poleceń i przełączników |
| [Konfiguracja](docs/CONFIGURATION_pl.md) | Parametry TOML i zmienne środowiskowe |
| [Architektura](docs/ARCHITECTURE_pl.md) | Przepływ danych i działanie modułów |
| [Baza danych](docs/DATABASE_pl.md) | Struktura SQLite, rewizje i administracja |
| [Dokumentacja MCP](docs/MCP-REFERENCE_pl.md) | Narzędzia, parametry, transporty i formaty odpowiedzi |
| [Wdrożenie](docs/DEPLOYMENT_pl.md) | Uruchamianie i integracje z klientami MCP |
| [Rozwiązywanie problemów](docs/TROUBLESHOOTING_pl.md) | Typowe problemy i diagnostyka |
| [Dokumentacja testów](docs/VALIDATION_pl.md) | Zakres i wyniki weryfikacji |
| [Mapa rozwoju](docs/ROADMAP_pl.md) | Znane ograniczenia i planowane rozszerzenia |

Sugestie, raporty błędów oraz propozycje zmian mogą być zgłaszane w repozytorium projektu. W zgłoszeniach nie należy publikować kluczy API ani prywatnych treści dokumentacji.

**Licencja:** MIT — zob. [LICENSE](LICENSE).
