[Powrót do README](../README_pl.md)

# Dokumentacja CLI — mdocs 0.1.1

Kompletny opis interfejsu wiersza poleceń mdocs: składnia, typy argumentów, wartości domyślne, zakresy, formaty odpowiedzi i kody wyjścia. Dokument dotyczy wersji 0.1.1.

Jeżeli uruchamiasz mdocs po raz pierwszy, zacznij od [tutorialu](TUTORIAL_pl.md). Szczegółowy opis konfiguracji znajduje się w [Konfiguracji](CONFIGURATION_pl.md), a odpowiedniki operacji dostępnych przez MCP — w [Dokumentacji MCP](MCP-REFERENCE_pl.md).

## Spis treści

- [1. Składnia i opcje globalne](#1-składnia-i-opcje-globalne)
- [2. index — indeksowanie dokumentacji](#2-index--indeksowanie-dokumentacji)
- [3. search — wyszukiwanie](#3-search--wyszukiwanie)
- [4. get — odczyt rewizji dokumentu](#4-get--odczyt-rewizji-dokumentu)
- [5. sources — lista przestrzeni nazw](#5-sources--lista-przestrzeni-nazw)
- [6. embed — uzupełnianie embeddingów](#6-embed--uzupełnianie-embeddingów)
- [7. serve — uruchamianie serwera MCP](#7-serve--uruchamianie-serwera-mcp)
- [8. db — administracja bazą](#8-db--administracja-bazą)
- [9. config — konfiguracja](#9-config--konfiguracja)
- [10. Kody wyjścia i automatyzacja](#10-kody-wyjścia-i-automatyzacja)
- [11. Zakres interfejsu CLI w wersji 0.1.1](#11-zakres-interfejsu-cli-w-wersji-010)

## 1. Składnia i opcje globalne

### 1.1. Konwencje

```text
mdocs [OPTIONS] COMMAND [ARGS]...
```

- Elementy w nawiasach kwadratowych są opcjonalne.
- Argument pozycyjny, np. `location`, podaje się bez nazwy przełącznika.
- Opcja przyjmująca wartość, np. `--source NAME`, wymaga podania nazwy i wartości.
- Przełącznik typu `bool`, np. `--sync`, włącza funkcję przez samo wystąpienie. Tam, gdzie dostępna jest forma `--no-...`, można również jawnie ją wyłączyć.

W dalszej części polecenia zapisano w postaci `mdocs ...`, żeby oddzielić składnię programu od opcji Podmana. W dostarczonym obrazie kontenera entrypointem jest `mdocs`, więc argumenty programu umieszcza się **bezpośrednio po nazwie obrazu**. Przykład, zakładając katalog danych przygotowany zgodnie z [tutorialem](TUTORIAL_pl.md#13-katalogi-testowe):

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  localhost/mdocs:0.1.1 \
  search --source homelab --version 1.0 --mode keyword -- "RAIDZ2"
```

Nie dopisuj ponownie słowa `mdocs` po nazwie obrazu. Jeżeli źródłem jest lokalny plik, katalog lub archiwum, zamontuj również katalog zawierający dokumenty, najlepiej w trybie tylko do odczytu. Podaj ścieżkę widoczną **wewnątrz kontenera**, np. `/docs/storage.txt`. W trybie offline `--network none` jest opcją Podmana, nie mdocs. Pomiń ją dla operacji wymagających WWW, Tika lub usług modelowych. Jeżeli SELinux nie jest aktywny na hoście, możesz pominąć `:z`, pozostawiając `:ro` dla montowań tylko do odczytu.

### 1.2. Opcje globalne

Opcje globalne umieszcza się przed nazwą polecenia.

| Opcja | Typ | Domyślnie | Znaczenie |
| --- | --- | --- | --- |
| `--config PATH` | string (ścieżka) | `MDOCS_CONFIG` lub ścieżka XDG | Wybiera plik konfiguracyjny TOML. |
| `--verbose`, `-v` | bool | false | Włącza logowanie na poziomie DEBUG. |
| `--version` | bool | false | Wyświetla wersję programu i kończy działanie. |
| `--install-completion` | bool | false | Instaluje automatyczne uzupełnianie poleceń w bieżącej powłoce, przez bibliotekę Typer. |
| `--show-completion` | bool | false | Wyświetla skrypt automatycznego uzupełniania dla bieżącej powłoki. |
| `--help` | bool | false | Wyświetla pomoc i kończy działanie. Dostępna również dla wszystkich podpoleceń. |

```bash
mdocs --version
mdocs --help
mdocs index --help
mdocs db backup --help
mdocs --config /data/alternative.toml config show
mdocs -v search --mode keyword -- "RAIDZ2"
```

W obrazie projektowym domyślne wartości `MDOCS_CONFIG` i `MDOCS_DB_PATH` to odpowiednio `/data/config.toml` i `/data/mdocs.sqlite3`. Poza obrazem ścieżki domyślne są wyznaczane na podstawie `XDG_CONFIG_HOME` i `XDG_DATA_HOME`, z wartościami zastępczymi w katalogu domowym.

Opcja `--config` wybiera plik TOML, ale nie zmienia kolejności priorytetów konfiguracji. W szczególności ustawiona jawnie zmienna środowiskowa `MDOCS_DB_PATH` nadal ma pierwszeństwo przed `db_path` w wybranym pliku. Zobacz [Konfigurację](CONFIGURATION_pl.md).

**Rozróżnienie opcji `--version`:**

| Składnia | Znaczenie |
| --- | --- |
| `mdocs --version` | Wersja programu, np. 0.1.1. |
| `mdocs index /docs --version stable` | Etykieta dokumentacji ustawiana przy indeksowaniu jawnej lokalizacji. |
| `mdocs search --version stable -- "RAIDZ2"` | Filtr dokumentów o etykiecie dokładnie równej wartości stable. |

> Automatyczne uzupełnianie dotyczy powłoki, w której działa program. Uruchomienie instalatora uzupełniania w jednorazowym kontenerze nie konfiguruje automatycznie powłoki na hoście. W logach DEBUG mogą znajdować się szczegóły infrastruktury i operacji HTTP; zweryfikuj ich zawartość przed udostępnieniem.

### 1.3. Lista poleceń

| Polecenie | Funkcja | Wynik na stdout |
| --- | --- | --- |
| [`index`](#2-index--indeksowanie-dokumentacji) | Dodawanie, aktualizacja i synchronizacja dokumentacji | JSON, osobny obiekt dla każdego źródła |
| [`search`](#3-search--wyszukiwanie) | Wyszukiwanie aktywnych chunków | Obiekt JSON |
| [`get`](#4-get--odczyt-rewizji-dokumentu) | Pobranie konkretnej rewizji dokumentu | Obiekt JSON |
| [`sources`](#5-sources--lista-przestrzeni-nazw) | Lista aktywnych przestrzeni nazw i wersji | Tablica JSON |
| [`embed`](#6-embed--uzupełnianie-embeddingów) | Uzupełnianie brakujących wektorów | Obiekt JSON |
| [`serve`](#7-serve--uruchamianie-serwera-mcp) | Uruchomienie serwera MCP | Protokół MCP w STDIO; w HTTP odpowiedzi przez endpoint |
| [`db`](#8-db--administracja-bazą) | Operacje na bazie SQLite | Zależnie od podpolecenia |
| [`config`](#9-config--konfiguracja) | Operacje na konfiguracji | Zależnie od podpolecenia |

## 2. index — indeksowanie dokumentacji

### 2.1. Składnia

```text
mdocs index [OPTIONS] [location]
```

`location` (string, opcjonalny) — ścieżka do pliku, katalogu lub adres HTTP(S). Jeżeli nie podano lokalizacji, polecenie wybiera źródła zdefiniowane w konfiguracji.

| Opcja | Typ | Domyślnie | Znaczenie |
| --- | --- | --- | --- |
| `--source NAME`, `-s NAME` | string | Zależnie od trybu | Przestrzeń nazw dla jawnej lokalizacji albo nazwa źródła z TOML. |
| `--kind KIND` | string | `auto` | Typ źródła: auto, local, web lub sphinx. |
| `--version LABEL` | string | `""` | Dowolna etykieta tekstowa dokumentacji, do 128 znaków. |
| `--sync` / `--no-sync` | bool | false | Włącza / wyłącza dezaktywowanie brakujących dokumentów po kompletnym skanie lokalnym. |
| `--extract-endpoint URL` | string | `tika_url` z konfiguracji | Nadpisuje adres usługi ekstrakcji zgodnej z Tika HTTP PUT dla tego wywołania. |
| `--max-pages N` | int | 100 | Limit odwiedzanych URL stron, od 1 do 10000. |
| `--max-depth N` | int | 2 | Maksymalna głębokość podążania za linkami HTML, od 0 do 20. |
| `--allowed-path PATH` | string (lista, opcja powtarzalna) | Brak jawnej listy | Ogranicza zakres ścieżek URL dla trybów web i sphinx. |
| `--embed` / `--no-embed` | bool | false | Włącza / wyłącza backfill embeddingów po indeksowaniu. |
| `--embedding-endpoint URL` | string | `embedding_url` z konfiguracji | Nadpisuje adres endpointu embeddingowego dla tego wywołania. |

Wartości w tabeli dla `kind`, `version`, `max_pages`, `max_depth` i `allowed_paths` dotyczą jawnie podanej lokalizacji. Indeksowanie źródeł zdefiniowanych w TOML ma odrębną semantykę opisaną poniżej.

### 2.2. Wybór źródła

```mermaid
flowchart LR
    A["mdocs index"] --> B{"Podano location?"}
    B -->|Tak| C["Jawna lokalizacja<br/>Parametry CLI"]
    B -->|Nie| D{"Podano --source?"}
    D -->|Tak| E["Źródło o tej nazwie<br/>z konfiguracji"]
    D -->|Nie| F["Wszystkie źródła<br/>z konfiguracji"]
```

| Wywołanie | Interpretacja |
| --- | --- |
| `mdocs index /docs --source homelab` | Indeksuje katalog /docs w przestrzeni homelab. |
| `mdocs index /docs` | Indeksuje katalog /docs; nazwa przestrzeni to tekst podany jako location, czyli /docs. |
| `mdocs index --source homelab` | Indeksuje źródło lub źródła o nazwie homelab z konfiguracji. |
| `mdocs index` | Indeksuje wszystkie źródła z konfiguracji. |

Przy jawnej lokalizacji nazwa przestrzeni `source` musi mieć od 1 do 128 znaków. Jeśli nie podano nazwy (lub jest pusta), używana jest bezpośrednio wartość `location`, a nie nazwa pliku. Warto nadawać krótkie, jednoznaczne nazwy samodzielnie.

Jeżeli nie podano `location`, program używa zapisanych w konfiguracji obiektów `[[sources]]`, np.:

```toml
[[sources]]
name = "homelab"
location = "/docs"
kind = "local"
version = "1.0"

[[sources]]
name = "python-pathlib"
location = "https://docs.python.org/3.13/library/pathlib.html"
kind = "web"
version = "3.13"
max_depth = 0
max_pages = 1
allowed_paths = ["/3.13/library/pathlib.html"]
```

```bash
mdocs index --source homelab
mdocs index
```

W tym trybie opcje `--kind`, `--version`, `--allowed-path`, `--max-pages` i `--max-depth` **nie nadpisują ustawień poszczególnych źródeł z TOML** w wersji 0.1.1. Aby zmienić te ustawienia, edytuj konfigurację albo podaj jawną lokalizację wraz z odpowiednimi opcjami. Opcje `--sync`, `--embed`, `--extract-endpoint` i `--embedding-endpoint` nadal obowiązują dla całego wywołania.

Jeżeli żadne skonfigurowane źródło nie pasuje, polecenie kończy się błędem `no matching configured source; provide a location or edit config`.

### 2.3. Typ źródła

| `--kind` | Działanie |
| --- | --- |
| `auto` | Domyślnie wybiera web dla lokalizacji rozpoczynającej się od http:// lub https://, w innych przypadkach local. Nie wykrywa automatycznie Sphinx Inventory. |
| `local` | Odczytuje plik lub rekurencyjnie skanuje katalog. |
| `web` | Pobiera stronę WWW lub plik HTTP(S); może podążać za linkami HTML w dozwolonym zakresie. |
| `sphinx` | Pobiera Sphinx Inventory v2 (objects.inv) i indeksuje strony oraz obiekty dokumentacji. |

Typ źródła określa sposób pozyskania danych, a nie format dokumentu. Przykładowo `--kind local` z plikiem PDF nadal wymaga usługi Tika. Rozpoznanie formatu odbywa się na podstawie rozszerzenia i — dla HTTP — typu zawartości.

Pliki Markdown - `.md`, `.markdown` oraz `.mdx` (w tym MDX dla React) - są traktowane jak Markdown: pierwszy nagłówek poziomu H1 staje się tytułem dokumentu, a treść jest przechowywana jako Markdown.

```bash
mdocs index /docs/storage.txt --source homelab --version 1.0
mdocs index /docs --source homelab --version 1.0 --kind local
mdocs index /archives/homelab.zip --source homelab-archive --version 1.0
mdocs index /binary/sample.pdf --source pdf-test \
  --extract-endpoint http://tika.example.internal:9998/tika
```

Przy skanowaniu katalogu pomijane są ukryte pliki, ukryte podkatalogi, dowiązania symboliczne odnajdywane podczas skanowania i pliki o niewspieranych rozszerzeniach. Jawnie wskazany plik jest odczytywany bez filtrowania po liście rozszerzeń katalogu; dla nierozpoznanego formatu program może wywołać Tika. Archiwa nie są wypakowywane na dysk; wpisy zagnieżdżonych archiwów nie są rekurencyjnie indeksowane.

### 2.4. Ograniczanie indeksowania WWW i Sphinx

Pojedyncza strona:

```bash
mdocs index https://docs.python.org/3.13/library/pathlib.html \
  --source python --version 3.13 --kind web \
  --max-depth 0 --max-pages 1 \
  --allowed-path /3.13/library/pathlib.html
```

Dokumentacja Sphinx:

```bash
mdocs index https://docs.python.org/3.13/objects.inv \
  --source python-sphinx-test --version 3.13 --kind sphinx \
  --max-depth 0 --max-pages 1 \
  --allowed-path /3.13/objects.inv \
  --allowed-path /3.13/library/pathlib.html
```

- `--max-depth 0` nie pozwala podążać za linkami znalezionymi na stronach HTML. W trybie Sphinx program nadal wybiera adresy obiektów bezpośrednio z inventory.
- `--max-pages` ogranicza liczbę odwiedzonych URL stron, a nie liczbę zapisanych dokumentów, symboli Sphinx, plików archiwum lub chunków. Nie obejmuje osobnego pobrania inventory.
- `--allowed-path` można podać wielokrotnie. Każda wartość określa dokładną ścieżkę URL lub prefiks kończący się na granicy segmentu ścieżki. Dopasowanie obejmuje ten sam schemat, host i port; kontrolowane są również przekierowania. Nie są to wyrażenia regularne.
- Domyślny zakres to katalog wynikający z początkowej lokalizacji URL. Dla URL kończącego się ukośnikiem jest to ta ścieżka. Dla URL pliku — jego katalog nadrzędny.
- W trybie Sphinx jawna lista musi obejmować także ścieżkę do pobieranego inventory. Nie dokleja się jej do URL po `index`.
- Przerwa między kolejnymi pobraniami (`crawl_delay`, domyślnie 0,1 s) jest ustawiana w konfiguracji źródła, nie osobnym przełącznikiem CLI.

Limity rozmiarów plików, archiwów i liczby ich elementów konfiguruje się przez TOML lub zmienne środowiskowe, a nie przez opcje `index`. Zobacz [Konfigurację](CONFIGURATION_pl.md).

### 2.5. Przestrzeń nazw, version i rewizja

Tożsamość logiczną dokumentu określa kombinacja `source + uri + version`.

- `source` grupuje dokumenty w przestrzeni nazw. Nie jest mechanizmem kontroli dostępu.
- `version` to dowolny ciąg znaków do 128 znaków. Dla jawnej lokalizacji bez opcji `--version` zapisywana jest wartość `""`.
- `revision` to automatyczny licznik kolejnych zmian treści w ramach tej samej kombinacji source, URI i version. Nie ustawia się go opcją CLI.
- Hash uwzględnia tytuł, przetworzoną treść i wynik podziału na chunki, a nie wyłącznie zawartość bajtową pliku wejściowego lub jego mtime.

Ponowny import identycznej aktywnej rewizji skutkuje `unchanged`. Zmiana treści skutkuje utworzeniem nowej rewizji i dezaktywacją poprzedniej. Jeśli najnowsza rewizja była nieaktywna, a importowana treść jest identyczna, może zostać ponownie aktywowana bez dodawania nowej rewizji.

Ta sama treść pod innym URI, w innej przestrzeni lub z inną wartością version może zostać zapisana jako osobny dokument. mdocs 0.1.1 nie deduplikuje takich dokumentów globalnie.

### 2.6. Synchronizacja

```bash
mdocs index /docs --source homelab --version 1.0 --sync
```

Bez `--sync` program dodaje i aktualizuje przetworzone dokumenty, lecz nie dezaktywuje dokumentów tylko dlatego, że zniknęły z katalogu. Z `--sync` po **kompletnym, pozbawionym błędów skanie lokalnym** dokumenty nieodnalezione w źródle zostają oznaczone jako nieaktywne.

> **Ważne:** synchronizacja obejmuje całą kombinację source i version, nie wyłącznie wskazaną ścieżkę. Używaj jej do pełnego skanu dedykowanego źródła. Nie stosuj jej do przypadkowo wybranego pojedynczego pliku, podkatalogu lub pustego katalogu w przestrzeni zawierającej inne dokumenty, które mają pozostać aktywne.

```mermaid
flowchart LR
    A["Skan lokalny<br/>--sync"] --> B{"complete = true?"}
    B -->|Tak| C["Dezaktywuj brakujące URI<br/>w source + version"]
    B -->|Nie| D["Nie dezaktywuj<br/>brakujących dokumentów"]
```

`--sync` nie usuwa fizycznie starych rewizji, chunków ani embeddingów. W trybie web i sphinx aktualizacja pobranych dokumentów działa, ale dezaktywowanie brakujących dokumentów jest celowo wyłączone.

### 2.7. Embeddingi podczas indeksowania

```bash
mdocs index /docs --source homelab --version 1.0 --embed
```

Po indeksowaniu wykonywany jest backfill. Obejmuje wszystkie brakujące embeddingi aktywnych chunków w używanej bazie dla bieżącego endpointu i modelu, nie jedynie chunki właśnie indeksowanego źródła. Wymaga dostępnej usługi modelowej, jeżeli są brakujące wektory. Samo ustawienie `MDOCS_EMBEDDING_MODEL` lub włączenie `MDOCS_SEMANTIC` nie wymusza automatycznego backfillu bez `--embed`.

Backfill jest osobną operacją po zapisie dokumentów; awaria usługi modelowej nie wycofuje ukończonego indeksowania. Zobacz [embed](#6-embed--uzupełnianie-embeddingów).

### 2.8. Raport indeksowania

Przykładowa odpowiedź dla nowego dokumentu:

```json
{
  "source": "python",
  "version": "3.13",
  "added": 1,
  "updated": 0,
  "unchanged": 0,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

| Pole | Typ | Znaczenie |
| --- | --- | --- |
| `source` | string | Przestrzeń nazw indeksowanego źródła. |
| `version` | string | Etykieta dokumentacji. |
| `added` | int | Nowe dokumenty lub ponownie aktywowane ostatnie identyczne rewizje. |
| `updated` | int | Dokumenty, dla których zapisano kolejną rewizję. |
| `unchanged` | int | Dokumenty, których aktywna treść nie uległa zmianie. |
| `removed` | int | Dokumenty zdezaktywowane przez synchronizację. |
| `errors` | array[string] | Zarejestrowane błędy (do 100 komunikatów, do 1000 znaków każdy). |
| `complete` | bool | Czy skan zakończył się bez błędów i bez dalszych URL pozostających w dozwolonym zakresie po osiągnięciu limitu stron. |

`complete: false` nie musi oznaczać błędu krytycznego. Wyczerpanie limitu stron może pozostawić niepełny skan bez wpisów w `errors`, a kod wyjścia będzie wtedy 0. Gdy raport zawiera błędy, kod wyjścia `index` wynosi 4 (o ile operacja nie zakończy się wcześniej wyjątkiem). Prawidłowo zapisane dokumenty pozostają w bazie.

Dla kilku skonfigurowanych źródeł na stdout pojawia się kolejno osobny obiekt JSON dla każdego z nich. Jeżeli użyto `--embed`, dodatkowo na końcu pojawia się obiekt z polem `embeddings_created`. Nie jest to jedna tablica JSON. Zobacz [automatyzację](#10-kody-wyjścia-i-automatyzacja).

## 3. search — wyszukiwanie

### 3.1. Składnia

```text
mdocs search [OPTIONS] QUERY
```

`QUERY` (string, wymagany) — fraza wyszukiwania od 1 do 2000 znaków, zawierająca przynajmniej jeden wyraz możliwy do tokenizacji przez mdocs.

| Opcja | Typ | Domyślnie | Znaczenie |
| --- | --- | --- | --- |
| `--source NAME` | string | Brak filtra | Ogranicza wyszukiwanie do jednej przestrzeni nazw. |
| `--version LABEL` | string | Brak filtra | Ogranicza wyszukiwanie do dokładnie wskazanej etykiety. |
| `--limit N` | int | 10 | Maksymalna liczba trafień (chunków), od 1 do 100. |
| `--mode MODE` | string | `auto` | Tryb wyszukiwania: auto, keyword lub hybrid. |
| `--max-output-tokens N` | int | `max_output_tokens` z konfiguracji | Ogranicza rozmiar odpowiedzi. Zakres podawanej wartości: 512–30000, z dodatkowym ograniczeniem globalnym. |
| `--embedding-endpoint URL` | string | `embedding_url` z konfiguracji | Nadpisuje pełny URL usługi embeddingowej dla bieżącego zapytania. |
| `--rerank-endpoint URL` | string | `rerank_url` z konfiguracji | Nadpisuje pełny URL usługi rerankingu dla bieżącego zapytania. |

### 3.2. Bezpieczna składnia frazy

W tutorialu ujawnił się istotny przypadek: jeżeli zapytanie rozpoczyna się od `--`, parser CLI może zinterpretować je jako opcję mdocs, nawet jeśli cały tekst jest w cudzysłowie.

Zalecana forma dla mdocs 0.1.1:

```bash
mdocs search --source pdf-test --mode keyword -- "--prune --all"
mdocs search --source python --version 3.13 --mode keyword -- "PurePath.joinpath"
```

Separator `--` kończy interpretowanie argumentów jako opcji. Wszystkie przełączniki mdocs muszą znajdować się przed nim, a zapytanie po nim powinno być pojedynczym argumentem.

Wyszukiwanie keyword nie traktuje frazy jako dokładnego ciągu znaków. Program wydobywa do 64 tokenów z zapytania (przed usunięciem powtórzeń), odrzucając m.in. interpunkcję i podkreślenia, a odrębne wyrazy łączy alternatywą OR. Do oceny dopasowania wykorzystywane są SQLite FTS5, tokenizer `porter unicode61` oraz ranking BM25. Nie można przekazywać surowej składni zapytań FTS5, np. operatora AND lub NEAR, z oczekiwaniem, że będą interpretowane jako operatory. Separator opcji i cudzysłowy powłoki nie włączają dopasowania EXACT.

### 3.3. Filtrowanie

```bash
# Wszystkie przestrzenie nazw i wszystkie wersje.
mdocs search --mode keyword -- "RAIDZ2"

# Wyłącznie wskazana przestrzeń nazw, wszystkie jej wersje.
mdocs search --source homelab --mode keyword -- "RAIDZ2"

# Wyłącznie wskazana przestrzeń i wersja.
mdocs search --source homelab --version 1.0 --mode keyword -- "RAIDZ2"

# Wszystkie przestrzenie nazw, ale tylko dokumenty bez etykiety version.
mdocs search --version "" --mode keyword -- "RAIDZ2"
```

Filtry `--source` i `--version` korzystają z dokładnego dopasowania wartości tekstowych (nie z wyszukiwania prefiksowego lub wzorców wildcard). Jeśli podano oba filtry, muszą być spełnione jednocześnie. Pominięcie opcji `--version` nie oznacza wyboru automatycznie najnowszej wersji — przeszukiwane są wszystkie aktywne dokumenty w danym zakresie, bez względu na wartość version. Jawne `--version ""` oznacza wyłącznie dokumenty bez etykiety.

Wyszukiwanie obejmuje tylko aktywne rewizje. Poprzednie rewizje są dostępne przez `get`, lecz nie są zwracane w zwykłych wynikach.

### 3.4. Tryby wyszukiwania

| Tryb | BM25 | Embedding zapytania | Reranking |
| --- | --- | --- | --- |
| `keyword` | Tak | Nie | Nie |
| `hybrid` | Tak | Próba niezależnie od ustawienia semantic | Jeśli rerank jest true i są kandydaci |
| `auto` | Tak | Jeśli semantic jest true | Jeśli rerank jest true i są kandydaci |

BM25 jest wykonywany we wszystkich trybach. W hybrid i odpowiednio skonfigurowanym auto program dodatkowo porównuje wektor zapytania z zapisanymi wektorami aktywnych chunków. RRF łączy listy kandydatów na podstawie ich pozycji w rankingach. Opcjonalny reranker ponownie porządkuje wybrane fragmenty na podstawie treści zapytania.

```mermaid
flowchart LR
    Q["Zapytanie"] --> K["BM25"]
    Q --> V["Embedding<br/>i porównanie wektorów"]
    K --> R["RRF"]
    V --> R
    R --> T["Rerank (opc.)"]
    T --> O["Wyniki"]
    K -->|keyword| O
    R -->|Bez rerankera| O
```

Diagram pokazuje ścieżkę logiczną udanego wyszukiwania; w razie awarii usług modelowych program zachowuje dostępne wyniki.

`candidate_k` (domyślnie 40) określa liczbę kandydatów dla rankingów: program używa większej z wartości candidate_k i limit. W trybie hybrydowym lista po połączeniu rankingów jest ograniczana do tej liczby przed ewentualnym rerankingiem. `--limit` ogranicza wynik końcowy, a nie liczbę wektorów porównywanych w bazie.

```bash
mdocs search --source homelab --version 1.0 --mode hybrid --limit 3 \
  -- "resilience against simultaneous drive failures"
```

Wymaga przygotowanych embeddingów dla właściwego modelu oraz dostępnego endpointu generującego wektor zapytania. Przy awarii embeddingu program zachowuje wyniki BM25; gdy reranker jest niedostępny, zachowuje wcześniejszy ranking.

| Wartość `method` | Interpretacja |
| --- | --- |
| `bm25` | Ranking pełnotekstowy. Może być również wynikiem fallbacku po niedostępności wyszukiwania semantycznego lub braku pasujących wektorów. |
| `rrf` | Ranking łączący dostępne trafienia wektorowe i pełnotekstowe. Może obejmować wyłącznie kandydatów wektorowych, gdy BM25 nie znalazł trafień. |
| `bm25+rerank` | Kandydaci BM25 zostali ocenieni przez reranker. |
| `rrf+rerank` | Kandydaci po RRF zostali ocenieni przez reranker. |

Jeżeli embedding jest niedostępny, a BM25 nie znajduje pasujących słów, prawidłowym wynikiem fallbacku może być pusta lista. Tryb hybrid nie gwarantuje uzyskania trafień wektorowych.

Opcje endpointów nie zmieniają aliasów modeli. Ich nadpisanie wpływa również na identyfikację zapisanych embeddingów: wektory utworzone dla innej pary URL i nazwy modelu nie zostaną wykorzystane. Ponadto samo podanie `--rerank-endpoint` nie włącza rerankingu. Włącz go przez `MDOCS_RERANK=true` lub odpowiednie ustawienie TOML.

> Administrator CLI może nadpisywać adresy endpointów dla pojedynczego wywołania. Allowlisty `allowed_embedding_urls` i `allowed_rerank_urls` dotyczą nadpisywania endpointów przez narzędzie MCP, nie ograniczają przełączników CLI. Wskazuj tylko zaufane usługi — zapytania, fragmenty dokumentów i skonfigurowany klucz API mogą być przekazywane do endpointów modelowych.

### 3.5. Odpowiedź

Przykład z testów lokalnych (identyfikatory i punktacja zależą od zawartości bazy):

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
      "snippet": "TrueNAS SCALE manages persistent storage.\n\nThe HDD pool uses [RAIDZ2] redundancy.",
      "score": 6.549223258,
      "method": "bm25"
    }
  ],
  "truncated": false,
  "returned": 1
}
```

Treść snippet została skrócona w przykładzie dla czytelności.

| Pole | Typ | Znaczenie |
| --- | --- | --- |
| `results` | array[object] | Lista trafień. |
| `returned` | int | Liczba rzeczywiście zwróconych trafień. |
| `truncated` | bool | Czy budżet rozmiaru ograniczył listę wyników lub długość snippetu. |

Pola pojedynczego wyniku:

| Pole | Typ | Znaczenie |
| --- | --- | --- |
| `chunk_id` | int | Globalny identyfikator chunka. |
| `doc_id` | int | Identyfikator konkretnej rewizji dokumentu, używany przez get. |
| `ordinal` | int | Numer chunka w rewizji, od zera; używany jako offset dla get. |
| `title` | string | Tytuł dokumentu. |
| `heading` | string | Ścieżka nagłówków danego fragmentu; może być pusta. |
| `source` | string | Przestrzeń nazw. |
| `uri` | string | Adres źródłowy, np. URL strony, URI pliku lub elementu archiwum. |
| `version` | string | Etykieta dokumentacji. |
| `revision` | int | Numer rewizji dokumentu. |
| `snippet` | string | Skrócony wycinek treści; w BM25 słowa dopasowane w treści są wyróżniane nawiasami kwadratowymi. |
| `score` | float | Punktacja użytej metody rankingu. |
| `method` | string | Metoda rankingu zastosowana w wyszukiwaniu. |

BM25 uwzględnia tytuł, nagłówek i treść z wagami odpowiednio 3, 2 i 1. Trafienie może więc pochodzić z chunka, którego treść nie zawiera szukanego słowa, ale występuje ono np. w tytule. Snippet nie stanowi dowodu, że zwrócony fragment jest kompletny. Aby otrzymać pełną treść konkretnego chunka, użyj `get`.

Nie porównuj liczbowo punktacji BM25, RRF i rerankingu jako tej samej miary. Wersja 0.1.1 nie oferuje przełącznika minimalnego progu trafności.

### 3.6. Budżet wyjściowy i brak trafień

Opcja `--max-output-tokens` nie korzysta z tokenizera konkretnego modelu. Jest to konserwatywny limit rozmiaru danych wyrażony w bajtach UTF-8 zwartej reprezentacji JSON (bez dodatkowego wcięcia używanego na stdout). Efektywny budżet to mniejsza z podanej wartości i skonfigurowanego `max_output_tokens` (domyślnie 6000).

```bash
mdocs search --mode keyword --limit 10 --max-output-tokens 1500 -- "firewall"
```

Jeżeli wynik nie mieści się w budżecie, program może skrócić snippet lub zwrócić mniej trafień. `truncated: false` nie oznacza, że w bazie nie ma dalszych dopasowań — lista może być ograniczona przez `--limit`. Search nie ma osobnych przełączników stronnicowania.

Przy braku trafień odpowiedź:

```json
{
  "results": [],
  "truncated": false,
  "returned": 0
}
```

jest prawidłowym JSON, a kod wyjścia wynosi 3. Kod ten odnosi się do listy trafień przed zastosowaniem budżetu; jeżeli wyszukiwarka znalazła kandydatów, ale bardzo mały budżet nie pozwolił zwrócić żadnego, `returned` może wynosić 0 mimo kodu wyjścia 0. Odpowiedź z ograniczeniem będzie oznaczona przez `truncated: true`.

## 4. get — odczyt rewizji dokumentu

### 4.1. Składnia

```text
mdocs get [OPTIONS] DOC_ID
```

`DOC_ID` (int, wymagany, co najmniej 1) — identyfikator rekordu dokumentu zwracany przez search jako `doc_id`, a nie identyfikator chunka ani numer rewizji.

| Opcja | Typ | Domyślnie | Znaczenie |
| --- | --- | --- | --- |
| `--offset N` | int | 0 | Numer pierwszego chunka (ordinal), od 0. |
| `--char-offset N` | int | 0 | Przesunięcie znakowe wewnątrz chunka wskazanego przez offset, od 0. |
| `--max-chunks N` | int | 20 | Maksymalna liczba zwróconych chunków, od 1 do 100. |
| `--max-output-tokens N` | int | `max_output_tokens` z konfiguracji | Budżet odpowiedzi od 512 do 30000, ograniczony globalną konfiguracją, tak samo jak dla search. |

Polecenie odczytuje konkretną rewizję dokumentu niezależnie od tego, czy jest aktywna. Nie przyjmuje dodatkowych filtrów source lub version, ponieważ identyfikator dokumentu jest jednoznaczny w wybranej bazie. Bez istniejącego DOC_ID zwraca błąd.

### 4.2. Odczyt chunka znalezionego przez search

Jeżeli search zwrócił `doc_id: 3` i `ordinal: 10`, to odczyt danego fragmentu wygląda następująco:

```bash
mdocs get 3 --offset 10 --max-chunks 1
```

Podaj wartości z własnych wyników; identyfikatory zależą od używanej bazy.

Przykład krótkiego dokumentu z testów (ID 91):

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
| `document` | object | Metadane rewizji: id, source, URI, title, version, revision, active, fetched_at. |
| `document.active` | int | 1 — rewizja aktywna; 0 — nieaktywna. |
| `document.fetched_at` | string | Czas ostatniego zapisu lub ponownego przetworzenia rewizji, ISO 8601 w UTC. |
| `chunks` | array[object] | Fragmenty treści wraz z numerem ordinal, nagłówkiem i tekstem. |
| `chunks[].ordinal` | int | Numer chunka w rewizji. |
| `chunks[].heading` | string | Ścieżka nagłówków. |
| `chunks[].text` | string | Pełna treść chunka lub jej część, jeśli została ograniczona budżetem albo char-offset. |
| `truncated` | bool | Czy pozostała treść do odczytania. |
| `next_offset` | int / null | Numer chunka, od którego należy kontynuować; null oznacza brak dalszej strony. |
| `next_char_offset` | int | Pozycja wewnątrz chunka, od której należy wznowić odczyt. |

### 4.3. Stronnicowanie

Duże dokumenty można pobierać fragmentami na dwa sposoby:

- Ograniczenie liczby chunków przez `--max-chunks`.
- Ograniczenie rozmiaru odpowiedzi przez `--max-output-tokens`.

Używaj obu wartości zwróconych przez poprzednie wywołanie: `next_offset` i `next_char_offset`. Offset oznacza ordinal, a char-offset liczbę znaków, nie bajtów i nie tokenów modelu.

Przykład: jeśli odpowiedź dla DOC_ID 3 kończy się `truncated: true`, `next_offset: 11`, `next_char_offset: 0`, wykonaj:

```bash
mdocs get 3 --offset 11 --char-offset 0 --max-chunks 1
```

Jeżeli ostatni chunk został zwrócony częściowo, `next_offset` może wskazywać ten sam chunk, a `next_char_offset` konkretną pozycję wewnątrz niego. Dla przykładowego wyniku z next_offset równym 11 i next_char_offset równym 1200:

```bash
mdocs get 3 --offset 11 --char-offset 1200 --max-output-tokens 2000
```

`truncated: false` i `next_offset: null` kończą odczyt od podanej pozycji. Nie oznaczają, że odczytano wcześniejsze chunki, które pominięto opcją offset. Gdy offset przekracza zakres dokumentu, poprawną odpowiedzią może być dokument z pustą listą chunków. Zbyt duży char-offset w istniejącym wskazanym chunku lub budżet niewystarczający na metadane powodują błąd.

### 4.4. Odczyt nieaktywnej rewizji

Jeżeli znasz jej `doc_id`, użyj `get` tak samo jak w przypadku bieżącej rewizji. Polecenie nie zmienia statusu active. mdocs 0.1.1 udostępnia listę historii przez narzędzie MCP `document_history`; w CLI nie ma osobnego polecenia history. Zobacz [tutorial](TUTORIAL_pl.md#115-document_history--historia) oraz [Dokumentację MCP](MCP-REFERENCE_pl.md).

## 5. sources — lista przestrzeni nazw

```text
mdocs sources
```

Nie ma dodatkowych argumentów ani opcji specyficznych dla tego polecenia.

```json
[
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
]
```

Każdy wpis dotyczy jednej kombinacji `source + version`. Wartość `documents` to liczba aktywnych dokumentów w tej kombinacji — nie liczba rewizji ani liczba chunków. Lista jest sortowana według source i version. Przestrzenie bez aktywnych dokumentów nie są zwracane.

`sources` pokazuje stan zapisany w SQLite, a nie listę definicji `[[sources]]` z pliku konfiguracyjnego. Definicje źródeł odczytasz przez `config show`. Możesz mieć zdefiniowane źródło, którego jeszcze nie zaindeksowano, albo aktywne dokumenty dodane bez definiowania źródła w TOML.

W odróżnieniu od narzędzia MCP `list_sources` polecenie CLI zwraca bezpośrednio całą tablicę JSON, bez limitu wyników i parametrów `offset` oraz `limit`. Pusta tablica jest poprawnym wynikiem (kod 0).

## 6. embed — uzupełnianie embeddingów

### 6.1. Składnia

```text
mdocs embed [OPTIONS]
```

| Opcja | Typ | Domyślnie | Znaczenie |
| --- | --- | --- | --- |
| `--embedding-endpoint URL` | string | `embedding_url` z konfiguracji | Nadpisuje pełny URL endpointu embeddingowego dla bieżącego wywołania. |

Polecenie nie przyjmuje filtrów `--source` ani `--version`. W trybie backfill obejmuje wszystkie aktywne chunki w bieżącej bazie, dla których nie zapisano wektora dla danego modelu (klucz wyznaczany z pary embedding_url i embedding_model). Przetwarza je w partiach `embedding_batch` (domyślnie 16). Nie wymaga ustawienia semantic na true, ale wymaga poprawnie skonfigurowanego i dostępnego endpointu, jeśli są brakujące wektory.

```bash
mdocs embed

mdocs embed --embedding-endpoint https://models.example.internal/v1/embeddings
```

Drugi przykład jest przeznaczony dla sytuacji, w której ten endpoint ma być również używany do późniejszego wyszukiwania z danym modelem. Zmiana URL wpływa na klucz modelu.

### 6.2. Odpowiedź

W rzeczywistym teście mdocs utworzył 360 embeddingów:

```json
{
  "embeddings_created": 360
}
```

Ponowne wywołanie bez zmian w bazie i konfiguracji modelu:

```json
{
  "embeddings_created": 0
}
```

Wartość zero jest poprawnym wynikiem, a nie błędem usługi. Jeśli nie ma brakujących embeddingów, nie jest wykonywane zapytanie do modelu.

Dane są przetwarzane partiami, więc błąd w kolejnej partii nie wycofuje zapisanych wcześniej wektorów. Po usunięciu przyczyny błędu możesz ponowić `embed`; program uzupełni brakujące wektory. Nie wykonuje się automatycznego fallbacku podczas backfillu — w przypadku wyjątku polecenie kończy się błędem.

### 6.3. Zmiana modelu lub endpointu

Nowa para embedding_url + embedding_model identyfikuje odrębny zestaw embeddingów. Zmień ustawienia na docelowe i ponownie uruchom `embed`. Nie trzeba ponownie pobierać dokumentacji ani przebudowywać FTS5.

Poprzednie wektory pozostają w bazie. Zastąpienie modelu innymi wagami pod identyczną nazwą i URL nie jest automatycznie wykrywane; używaj odrębnego aliasu lub URL, aby uniknąć mieszania przestrzeni wektorowych. Zmiana samego rerankera nie wymaga ponownego generowania embeddingów.

## 7. serve — uruchamianie serwera MCP

### 7.1. Składnia

```text
mdocs serve [OPTIONS]
```

| Opcja | Typ | Domyślnie | Znaczenie |
| --- | --- | --- | --- |
| `--transport TRANSPORT` | string | `stdio` | Dostępne transporty: stdio i streamable-http. |
| `--host HOST` | string | `http_host` z konfiguracji (127.0.0.1) | Adres nasłuchiwania w trybie HTTP. |
| `--port N` | int | `http_port` z konfiguracji (8080) | Port serwera HTTP, od 1 do 65535. |

Obraz kontenera domyślnie uruchamia `serve`. Serwer inicjalizuje bazę w razie potrzeby, lecz nie indeksuje automatycznie skonfigurowanych źródeł. Eksponuje cztery narzędzia odczytowe: search_docs, get_document, list_sources i document_history. Indeksowanie oraz administracja pozostają operacjami CLI.

### 7.2. STDIO

```bash
mdocs serve --transport stdio
```

Przeznaczony do uruchamiania programu przez klienta MCP, np. MCP Inspector lub ToolHive. Program odbiera komunikaty MCP na standardowym wejściu i zwraca je na standardowym wyjściu. Przy używaniu kontenera jako procesu potomnego należy pozostawić stdin otwarte (`podman run -i`) i nie przydzielać pseudoterminala (-t). Opcje host i port nie mają praktycznego zastosowania dla połączenia STDIO.

### 7.3. Streamable HTTP

```bash
podman run --rm --name mdocs-http-test \
  -v "$HOME/mdocs-test/data:/data:z" \
  -p 127.0.0.1:18087:8080 \
  localhost/mdocs:0.1.1 \
  serve --transport streamable-http --host 0.0.0.0 --port 8080
```

MCP jest dostępne lokalnie pod `http://127.0.0.1:18087/mcp`. Port 8080 to port wewnątrz kontenera, 18087 to port opublikowany na hoście. Serwer korzysta z bezstanowego transportu Streamable HTTP z odpowiedziami JSON.

> Endpoint MCP w mdocs 0.1.1 nie zapewnia wbudowanego uwierzytelniania klientów. Nie wystawiaj go bez kontroli dostępu. Domyślna ochrona DNS rebinding zezwala na lokalne nazwy i adresy; niestandardowe hosty i origin należy skonfigurować za pomocą odpowiednich list w konfiguracji. `MDOCS_API_KEY` jest kluczem dla wychodzących zapytań do usług modelowych, nie tokenem uwierzytelniającym klientów MCP.

Więcej informacji: [Dokumentacja MCP](MCP-REFERENCE_pl.md) i [Wdrożenie](DEPLOYMENT_pl.md).

## 8. db — administracja bazą

```text
mdocs db COMMAND [ARGS]...
```

Wszystkie podpolecenia operują na efektywnej wartości `db_path`. Można wskazać alternatywną bazę przez ustawienie `MDOCS_DB_PATH`; nie ma przełącznika `--db-path` w CLI 0.1.1. Operacje db inicjalizują schemat, jeśli plik bazy lub schemat nie istnieje. Tak samo robią polecenia index, search, get, sources, embed oraz serve. Nie są więc odpowiednią metodą samego sprawdzania, czy ścieżka prowadzi do wcześniej utworzonej bazy.

### 8.1. db init

```bash
mdocs db init
```

Tworzy katalog nadrzędny, jeżeli jest potrzebny, inicjalizuje schemat SQLite i włącza WAL. Przy istniejącej bazie sprawdza numer schematu. Nie usuwa istniejących danych, nie wykonuje migracji pomiędzy nieobsługiwanymi wersjami schematu.

Odpowiedź tekstowa:

```text
/data/mdocs.sqlite3
```

Nie ma dodatkowych opcji polecenia.

### 8.2. db stats

```bash
mdocs db stats
```

Przykładowa odpowiedź z rzeczywistej bazy testowej:

```json
{
  "active_documents": 92,
  "revisions": 94,
  "chunks": 363,
  "embeddings": 362
}
```

| Pole | Typ | Znaczenie |
| --- | --- | --- |
| `active_documents` | int | Liczba aktywnych rewizji, czyli bieżących dokumentów. |
| `revisions` | int | Łączna liczba aktywnych i nieaktywnych rewizji. |
| `chunks` | int | Liczba wszystkich zapisanych chunków, również nieaktywnych rewizji. |
| `embeddings` | int | Liczba wszystkich zapisanych wektorów, dla wszystkich modeli i rewizji. |

Liczba embeddingów może być mniejsza, równa lub większa od liczby chunków. Mogą istnieć chunki bez wektorów albo kilka wektorów dla jednego chunka z różnych modeli. Statystyki nie informują, czy wszystkie aktywne chunki mają embeddingi dla aktualnie wybranego modelu.

Nie ma dodatkowych opcji polecenia.

### 8.3. db backup

```text
mdocs db backup DESTINATION
```

`DESTINATION` (string/ścieżka, wymagany) — ścieżka nowego pliku kopii bazy SQLite.

```bash
mdocs db backup /data/mdocs-backup.sqlite3
```

Kopia tworzona jest za pomocą mechanizmu SQLite backup; operacja może działać przy aktywnym serwerze. Plik docelowy nie może już istnieć. Polecenie tworzy potrzebny katalog nadrzędny i po sukcesie wypisuje ścieżkę docelową.

Kopia obejmuje całą bazę (rewizje, chunki, FTS5 i embeddingi), nie obejmuje odrębnego pliku TOML, certyfikatów ani oryginalnych dokumentów. Zabezpiecz je osobno, jeśli są potrzebne do odtworzenia sposobu pozyskiwania danych i konfiguracji. W trybie kontenerowym zapisuj kopię w zamontowanym trwałym katalogu.

Przykład odczytu statystyk z kopii bez przełączania działającego serwera:

```bash
podman run --rm --network none \
  -v "$HOME/mdocs-test/data:/data:z" \
  -e MDOCS_DB_PATH=/data/mdocs-backup.sqlite3 \
  localhost/mdocs:0.1.1 db stats
```

### 8.4. db rebuild

```bash
mdocs db rebuild
```

Odbudowuje indeks pełnotekstowy SQLite FTS5 z zapisanej tabeli chunks. Zwraca komunikat:

```text
FTS5 rebuilt
```

Nie pobiera ponownie dokumentów, nie wykonuje chunkingu, nie regeneruje embeddingów i nie usuwa nieaktywnych rewizji. Nie ma dodatkowych opcji polecenia.

Używaj przy potwierdzonym problemie niespójności indeksu pełnotekstowego, wymagającej odbudowy naprawie lub migracji danych, a także diagnostycznie na kopii bazy. Nie jest wymagane rutynowe uruchamianie rebuild po indeksowaniu, synchronizacji, backfillu ani poprawnym backupie — triggery SQLite na bieżąco aktualizują FTS5.

Szczegóły schematu, WAL, kopii zapasowych i procedur odtwarzania: [Baza danych](DATABASE_pl.md).

## 9. config — konfiguracja

```text
mdocs config COMMAND
```

### 9.1. config init

```bash
mdocs config init
```

Tworzy przykładowy plik TOML w wybranej lokalizacji. Nie nadpisuje istniejącego pliku; powtórne wywołanie dla tej samej ścieżki kończy się błędem FileExistsError. Po powodzeniu wypisuje ścieżkę, np. `/data/config.toml`.

Aby utworzyć inny plik:

```bash
mdocs --config /data/alternative.toml config init
```

Polecenie nie inicjalizuje bazy danych. W przykładowym TOML są adresy z pierwotnego środowiska developerskiego i przykładowe, zakomentowane definicje źródeł. Dostosuj je do własnych usług. Nie zapisuj rzeczywistych kluczy API w repozytorium.

### 9.2. config show

```bash
mdocs config show
```

Zwraca JSON z efektywnymi ustawieniami wynikającymi z opcji konfiguracji, zmiennych środowiskowych i wartości domyślnych. Niepusty `api_key` jest zamaskowany jako `**********`. Jeśli nie został ustawiony, pole jest pustym ciągiem znaków. Inne wartości, w tym adresy usług, są jawne — sprawdź je przed udostępnieniem odpowiedzi.

Opcjonalne argumenty konkretnego polecenia, np. `index --extract-endpoint`, mogą jeszcze nadpisać wybrane wartości dla tego wywołania. Odrębne wywołanie `config show` nie pokazuje takich jednorazowych zmian z wcześniejszego procesu.

Podczas diagnozowania uruchomionego kontenera:

```bash
podman exec mdocs-http-test mdocs config show
```

To polecenie odczytuje ustawienia w nowym procesie w tym kontenerze; nie aktualizuje działającego serwera ani nie pokazuje osobno jego jednorazowych opcji startowych. Zmiany środowiska hosta po uruchomieniu kontenera nie są automatycznie przekazywane do już uruchomionego procesu.

Pełna lista parametrów, zmiennych środowiskowych i ograniczeń: [Konfiguracja](CONFIGURATION_pl.md).

## 10. Kody wyjścia i automatyzacja

### 10.1. Kody wyjścia

| Kod | Znaczenie |
| ---: | --- |
| 0 | Pomyślne wykonanie polecenia, w tym poprawny raport bez zmian. Również pomoc, wyświetlenie wersji, pusty wynik sources lub embed bez brakujących wektorów. |
| 1 | Wyjątek lub błąd wykonania, np. błędna opcja, nieprawidłowy tryb, brak pasującego źródła, nieistniejący DOC_ID, istniejący plik docelowy backupu, awaria usługi przy embed. |
| 3 | search nie znalazł trafień; zwraca poprawny JSON z pustą listą. |
| 4 | index zakończył przetwarzanie źródeł z błędami w raportach. Część dokumentów mogła zostać pomyślnie zapisana. |

Uruchomienie samego programu bez polecenia (np. `mdocs`) albo samej grupy poleceń (np. `mdocs db`) wyświetla pomoc, lecz w sprawdzonym środowisku kończy się kodem 1. Jawne `--help` kończy się kodem 0.

Wersja 0.1.1 przechwytuje także wyjątki typu ClickException i przekazuje ich kod wyjścia. Nie zakładaj, że wszystkie błędy składni są sygnalizowane kodem 2 (jak w niektórych innych programach opartych na Click). W sprawdzonym środowisku mdocs 0.1.1 nieprawidłowe opcje i wartości spoza zakresu dawały kod 1. Inne kody mogą pochodzić np. z Podmana, powłoki lub przerwania procesu.

Kod 0 z `index` oznacza zakończenie bez zarejestrowanych błędów; przy limicie stron raport nadal może mieć `complete: false`. Przeciwnie, kod wyjścia 4 nie oznacza wycofania już zapisanych dokumentów.

### 10.2. Standardowe wyjście i logi

Polecenia zwracające dane JSON wypisują je na stdout. Ostrzeżenia i logi programu są kierowane na stderr. Nie łącz stderr z stdout przed przekazaniem odpowiedzi do parsera JSON.

```bash
mdocs search --mode keyword -- "RAIDZ2" | jq '.results'
```

W tym przykładzie status całego potoku domyślnie może być statusem jq, a nie mdocs. W Bash możesz użyć `set -o pipefail` lub odczytać status polecenia oddzielnie. Pamiętaj, że kod 3 nie jest awarią wyszukiwarki.

Dla automatycznego wyszukiwania rozróżnij brak trafień od błędów:

```bash
if result=$(mdocs search --source homelab --mode keyword -- "RAIDZ2"); then
  printf '%s\n' "$result" | jq '.results'
else
  rc=$?
  case "$rc" in
    3) printf '%s\n' "No matches" ;;
    *) printf 'mdocs failed (exit %s)\n' "$rc" >&2; exit "$rc" ;;
  esac
fi
```

Przy automatyzacji indeksowania wielu źródeł lub użyciu `--embed` stdout może zawierać kilka kolejnych obiektów JSON. Do ich przetworzenia można użyć `jq -s`, które zbierze wszystkie obiekty w jedną tablicę. Przykład raportu pojedynczego wywołania — zapis odpowiedzi do pliku ułatwia zachowanie statusu mdocs:

```bash
rc=0
mdocs index /docs --source homelab --version 1.0 > index-report.json || rc=$?

if [ "$rc" -eq 0 ] || [ "$rc" -eq 4 ]; then
  jq -s '.' index-report.json
else
  printf 'mdocs failed (exit %s)\n' "$rc" >&2
fi
printf 'Index exit code: %s\n' "$rc" >&2
```

Przy kodzie 4 sprawdź każde pole errors i complete. Przy kodzie 0 sprawdzenie complete pozwala również odróżnić pełny skan od skanu ograniczonego przez max_pages. Własny skrypt powinien zdecydować, czy akceptuje częściowe wyniki; nie zakładaj transakcji obejmującej całe wywołanie index.

## 11. Zakres interfejsu CLI w wersji 0.1.1

| Operacja | Dostępność |
| --- | --- |
| Indeksowanie jawnego pliku, katalogu, URL lub źródła z konfiguracji | `index` |
| Filtrowanie aktywnych dokumentów | `search` |
| Odczyt konkretnej rewizji po ID, również nieaktywnej | `get` |
| Lista aktywnych przestrzeni nazw i wersji | `sources` |
| Lista całej historii rewizji po ID dokumentu | Narzędzie MCP document_history; brak odrębnego polecenia CLI |
| Fizyczne usunięcie całej przestrzeni nazw | Brak dedykowanego polecenia |
| Fizyczne usuwanie starych rewizji (prune) | Brak dedykowanego polecenia |
| Wyszukiwanie dosłowne (EXACT) | Brak dedykowanego trybu |
| Automatyczne proponowanie allowed-path | Brak dedykowanej funkcji CLI |
| Przywrócenie pełnej kopii zapasowej | Procedura administracyjna, brak `db restore` |
| Inicjalizacja, statystyki, backup i odbudowa FTS5 | `db init`, `db stats`, `db backup`, `db rebuild` |

Nie używaj nieistniejących poleceń lub ręcznego SQL w celu obejścia tych ograniczeń bez zapoznania się ze schematem, zasadami spójności indeksu oraz procedurą backupu. Planowane rozszerzenia opisane są w [Mapie rozwoju](ROADMAP_pl.md).

---

Dokument opracowano na podstawie kodu mdocs 0.1.1, pomocy CLI oraz testów lokalnych. Przykładowe identyfikatory, punktacje i liczniki zależą od bazy; nie stanowią stałych wartości oczekiwanych dla każdego uruchomienia.
