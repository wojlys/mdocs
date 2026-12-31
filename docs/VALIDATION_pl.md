[Powrót do README](../README_pl.md)

# Dokumentacja testów — mdocs 0.1.1

Dokument przedstawia zakres sprawdzania poprawności działania `mdocs 0.1.1`, wyniki testów wykonanych podczas tworzenia aplikacji i dokumentacji oraz procedury pozwalające odtworzyć najważniejsze z nich we własnym środowisku.

Zestaw testów automatycznych można wykonać bez dostępu do Apache Tika, modeli AI, ToolHive, LiteLLM i Open WebUI. Testy integracyjne z tymi usługami są osobnym etapem.

## Spis treści

- [1. Zakres weryfikacji](#1-zakres-weryfikacji)
- [2. Testy automatyczne](#2-testy-automatyczne)
- [3. Test kontrolny CLI](#3-test-kontrolny-cli)
- [4. Testy indeksowania i ekstrakcji](#4-testy-indeksowania-i-ekstrakcji)
- [5. Testy mechanizmów wyszukiwania](#5-testy-mechanizmów-wyszukiwania)
- [6. Testy MCP i integracji](#6-testy-mcp-i-integracji)
- [7. Testy aktualizacji dokumentacji na żywo](#7-testy-aktualizacji-dokumentacji-na-żywo)
- [8. Kopia zapasowa i spójność bazy](#8-kopia-zapasowa-i-spójność-bazy)
- [9. Sprawdzanie zabezpieczeń i obsługi błędów](#9-sprawdzanie-zabezpieczeń-i-obsługi-błędów)
- [10. Testy CI i wydania](#10-testy-ci-i-wydania)
- [11. Zakres jeszcze niezweryfikowany](#11-zakres-jeszcze-niezweryfikowany)

## 1. Zakres weryfikacji

Przygotowano trzy uzupełniające się sposoby sprawdzania działania aplikacji.

```mermaid
flowchart LR
    A["Kod źródłowy<br/>pytest + ruff"] --> B["Przypadki użytkowe<br/>CLI, SQLite, MCP"]
    B --> C["Integracja<br/>rzeczywiste usługi"]
    C --> D["Ocena działania<br/>w danym środowisku"]
```

| Poziom | Co jest sprawdzane | Wymagania |
| --- | --- | --- |
| Automatyczny | Funkcje aplikacji, współpraca modułów, kontrakty HTTP i MCP | Python, `uv`, zależności projektu |
| Lokalny kontrolny | Polecenia CLI, trwałość danych, podstawowe wyszukiwanie i serwer MCP | Python lub własny obraz kontenera |
| Integracyjny | Rzeczywista ekstrakcja binarna, modele, brama MCP, klienci AI | Działające usługi opcjonalne, zależnie od przypadku |

W dalszej części stosujemy określenia:

- **Automatyczny** — przypadek wykonany przez `pytest` na przygotowanych danych testowych.
- **Rzeczywisty** — przypadek wykonany z właściwą usługą lub klientem, a nie z jej symulacją.
- **Do wykonania** — proponowany test, którego wynik nie został jeszcze potwierdzony.

Przejście testu integracyjnego dla jednego modelu, klienta MCP lub wydania danej usługi nie oznacza potwierdzenia zgodności ze wszystkimi implementacjami. Wyniki dotyczą konkretnych testowanych konfiguracji.

### 1.1. Środowiska wykorzystane do testów

| Element | Wersja lub charakterystyka |
| --- | --- |
| Aplikacja | `mdocs 0.1.1` |
| Python | `3.12.16` w środowisku automatycznym; obraz bazowy `python:3.12-slim` |
| Zarządzanie zależnościami | `uv 0.13.15` |
| Pytest | `9.2.0` |
| MCP Python SDK | `1.30.0` w środowisku automatycznym |
| Runtime kontenerowy | Rootless Podman w środowisku Linux z aktywnym SELinux |
| Apache Tika Server | `3.4.0` |
| Model embeddingowy | `Qwen3-Embedding-0.6b`, odpowiedź zawierająca 1024 wymiary |
| Reranker | `Qwen3-Reranker-4b` |
| ToolHive | `0.80.0` |
| LiteLLM | `1.115.0` |
| Klienci MCP | MCP Inspector, klient Python z repozytorium i Open WebUI |

Wersje komponentów opcjonalnych informują, czego użyto podczas przygotowywania dokumentacji, nie stanowią listy minimalnych wymagań. Model językowy wykorzystywany przez klienta AI jest niezależny od modeli embeddingowego i rerankingowego.

W testach integracyjnych usługi działały na hostach w prywatnej sieci. Nie jest wymagane odtworzenie konkretnej topologii sieciowej. Przykładowe wdrożenia opisano w [instrukcji wdrożenia](DEPLOYMENT_pl.md).

## 2. Testy automatyczne

Plik `tests/test_mdocs.py` zawiera 14 przypadków testowych obejmujących zarówno funkcje wewnętrzne, jak i współpracę modułów oraz rzeczywiste połączenia MCP.

### 2.1. Uruchomienie

Z głównego katalogu repozytorium:

```bash
uv sync --locked --python 3.12
uv run --locked ruff check .
uv run --locked pytest -q
```

Przełącznik `--locked` wymaga zgodności pliku `uv.lock` z konfiguracją projektu; nie aktualizuje rozwiązanego zestawu zależności podczas testów. `uv sync` domyślnie instaluje również grupę zależności deweloperskich, zawierającą `pytest` i `ruff`.

Jeżeli środowisko projektu i pamięć podręczna zależności są już przygotowane, można użyć trybu offline:

```bash
uv sync --locked --offline
uv run --locked --offline pytest -q
```

W trybie offline brak wymaganej zależności w pamięci podręcznej oznacza błąd przygotowania środowiska, a nie niepowodzenie testu funkcjonalnego.

Testy uruchamiaj na odseparowanym środowisku, bez konfiguracji używanej przez rzeczywisty serwer produkcyjny. Typowe testy same tworzą bazy w katalogach tymczasowych, natomiast zbędne zmienne `MDOCS_*` mogą zmieniać ich parametry. Testy MCP i symulowanych usług HTTP wymagają możliwości otwierania lokalnych gniazd sieciowych na loopback.

### 2.2. Wynik

Pierwszy zestaw sprawdzeń automatycznych wykonano 24 grudnia 2026 r. podczas przygotowywania wersji `0.1.1`.

Testy powtórzono 28 grudnia 2026 r., podczas przygotowywania tego dokumentu, uzyskując:

```text
======================== 14 passed, 1 warning in 9.41s =========================
```

`ruff check .` zakończył się wynikiem:

```text
All checks passed!
```

Ostrzeżenie dotyczyło opcjonalnej zależności PySocks wykorzystywanej przez `urllib3`:

```text
DependencyWarning: SOCKS support in urllib3 requires the installation
of optional dependencies: specifically, PySocks.
```

Nie spowodowało niepowodzenia testów. Fixture HTTP używa połączeń lokalnych przez loopback. W projekcie dostępna jest obsługa SOCKS w HTTPX, ale ten zestaw testów nie weryfikuje pełnego działania połączeń przez zewnętrzne proxy SOCKS.

Czas wykonania zależy od systemu, uruchomionych procesów i wydajności środowiska. Nie jest to benchmark wyszukiwania ani gwarantowany czas wykonania zestawu testów.

### 2.3. Lista testów

| Nazwa w `tests/test_mdocs.py` | Sprawdzane zachowanie | Wynik |
| --- | --- | --- |
| `test_config` | Pierwszeństwo jawnego parametru przekazanego do funkcji konfiguracji, zmiennej środowiskowej i TOML | PASS |
| `test_chunking` | Maksymalny rozmiar chunka, hierarchia nagłówków Markdown, ignorowanie nagłówków wewnątrz bloków kodu | PASS |
| `test_lifecycle` | Pierwsza indeksacja, niezmieniony dokument, rewizja, dezaktywacja przez synchronizację, FTS5, odczyt starej rewizji, odbudowa indeksu i kopia zapasowa | PASS |
| `test_output_budget` | Limit rozmiaru odpowiedzi, brak trafień, niepoprawne zapytanie i nieistniejący dokument | PASS |
| `test_pagination` | Odczyt długiego dokumentu przy budżecie 512 bajtów i odtworzenie pełnej treści przez kolejne żądania | PASS |
| `test_archive` | Indeksowanie ZIP i odrzucenie elementu z próbą wyjścia poza katalog archiwum | PASS |
| `test_sync_failure_keeps_previous` | Zachowanie wcześniejszych aktywnych dokumentów przy błędzie skanu lokalnego `--sync` | PASS |
| `test_remote_ingestion` | Inventory Sphinx v2, indeksowanie strony i zakotwiczonego obiektu, zakres URL, kontrakt Tika PUT | PASS |
| `test_hybrid` | Uzupełnianie brakujących embeddingów, ponowne generowanie bez nowych danych, RRF, reranking i przejście na BM25 przy błędzie usług | PASS |
| `test_cli` | Wersja, inicjalizacja i odczyt konfiguracji, indeksowanie, kody wyjścia dla poprawnego, pustego i błędnego wyszukiwania | PASS |
| `test_stdio` | Rzeczywista sesja MCP SDK przez STDIO, wszystkie cztery narzędzia, schemat i obsługa błędów | PASS |
| `test_streamable_http` | Rzeczywista sesja MCP SDK przez Streamable HTTP na porcie lokalnym, analogiczne sprawdzenie narzędzi | PASS |
| `test_tar_archive_and_root` | Indeksacja TAR.GZ z wpisem katalogu głównego `.` i plikiem z prefiksem `./` | PASS |
| `test_sphinx_inventory_limits` | Odrzucenie nieprawidłowego inventory i przekroczenia limitu dekompresji | PASS |

W tabeli opisano 14 funkcji testowych. Jedna funkcja może zawierać wiele asercji. Nie podajemy procentowego pokrycia kodu, ponieważ nie wykonano pomiaru coverage.

### 2.4. Testowanie pojedynczego obszaru

```bash
uv run --locked pytest -v tests/test_mdocs.py::test_hybrid
uv run --locked pytest -v tests/test_mdocs.py::test_pagination
uv run --locked pytest -v tests/test_mdocs.py::test_stdio \
  tests/test_mdocs.py::test_streamable_http
```

Lista wykrytych testów bez ich wykonania:

```bash
uv run --locked pytest --collect-only -q
```

### 2.5. Jak testowane są zewnętrzne usługi

```mermaid
flowchart LR
    A["pytest"] --> B["mdocs<br/>rzeczywisty kod"]
    B --> C[("SQLite<br/>baza tymczasowa")]
    B <-->|"HTTP loopback"| D["Fixture HTTP<br/>kontrolowane odpowiedzi"]
    D --> E["WWW + Sphinx<br/>Tika PUT"]
    D --> F["Embeddings<br/>Rerank / HTTP 503"]
```

Serwer HTTP uruchamiany przez zestaw testów nasłuchuje na `127.0.0.1`, na automatycznie przydzielonym wolnym porcie. Zwraca przygotowane dokumenty HTML, skompresowane inventory Sphinx v2, tekst na żądanie PUT i przewidywalne odpowiedzi embeddingowe oraz rerankingowe.

W przypadku testu Tika lokalny serwer zwraca wcześniej przygotowany tekst. Nie dokonuje faktycznej ekstrakcji przesłanego PDF. W przypadku embeddingów zwraca wektory dwuwymiarowe dobrane do terminów testowych. Test rerankingu zwraca ustaloną kolejność i wartości `relevance_score`.

Taki mechanizm ma sprawdzać przepływ danych i kontrakt odpowiedzi, a nie jakość ekstrakcji, modelu AI lub rankingu komercyjnej usługi. Rzeczywiste testy opisano w sekcjach 4–7.

Dwa testy MCP używają rzeczywistego SDK i uruchamiają proces `mdocs serve` jako osobny proces, a nie jako symulowany serwer zwracający odpowiedzi JSON.

## 3. Test kontrolny CLI

Poniższy przykład działa niezależnie od wcześniej zaindeksowanej dokumentacji. Wykonano go dodatkowo 28 grudnia 2026 r. na świeżej bazie dla potrzeb niniejszego dokumentu.

### 3.1. Przygotowanie bazy

W Bash, w głównym katalogu repozytorium, z przygotowanym środowiskiem `uv`:

```bash
export TEST_DIR="$(mktemp -d)"
export MDOCS_DB_PATH="$TEST_DIR/test.sqlite3"
export MDOCS_CONFIG="$TEST_DIR/config.toml"
export MDOCS_SEMANTIC=false
export MDOCS_RERANK=false

mkdir "$TEST_DIR/docs"

printf 'The firewall controls traffic between network zones.\nservicemarkeralpha\n' \
  > "$TEST_DIR/docs/network.txt"

printf 'Storage uses redundant mirrors.\n' \
  > "$TEST_DIR/docs/storage.txt"

uv run --locked mdocs config init
uv run --locked mdocs db init
```

Przygotuj oddzielną powłokę na czas testu, aby te zmienne nie nadpisały ustawień właściwego środowiska. Pozostałe polecenia w tej sekcji wykonuj w tej samej sesji.

Wartość `baseline` w przykładzie jest tekstową etykietą wersji dokumentacji, a nie wersją samego programu.

### 3.2. Pierwsze i ponowne indeksowanie

```bash
uv run --locked mdocs index "$TEST_DIR/docs" \
  --source validation --version baseline
```

Wynik:

```json
{
  "source": "validation",
  "version": "baseline",
  "added": 2,
  "updated": 0,
  "unchanged": 0,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

Ponów to samo polecenie bez zmiany zawartości plików. Powinno zwrócić `added: 0`, `updated: 0` i `unchanged: 2`.

### 3.3. Wyszukiwanie i brak wyników

```bash
uv run --locked mdocs search --mode keyword \
  --source validation --version baseline -- firewall
```

W teście uzyskano jedno trafienie dla `network.txt`: `method: "bm25"`, `revision: 1` i `returned: 1`.

```bash
uv run --locked mdocs search --mode keyword \
  --source validation --version baseline -- absenttermxyz

echo "Exit status: $?"
```

Odpowiedź:

```json
{
  "results": [],
  "truncated": false,
  "returned": 0
}
```

Kod zakończenia: `3`. Jeżeli wykonujesz test w skrypcie z `set -e`, obsłuż kod `3` jawnie jako oczekiwany rezultat; w przeciwnym razie powłoka może zakończyć cały skrypt.

### 3.4. Zmiana treści i synchronizacja

Zmień pierwszy plik i usuń drugi, należący wyłącznie do przygotowanego zbioru testowego:

```bash
printf 'The firewall controls traffic between network zones.\nservicemarkerbeta\n' \
  > "$TEST_DIR/docs/network.txt"

rm "$TEST_DIR/docs/storage.txt"

uv run --locked mdocs index "$TEST_DIR/docs" \
  --source validation --version baseline --sync
```

Wynik:

```json
{
  "source": "validation",
  "version": "baseline",
  "added": 0,
  "updated": 1,
  "unchanged": 0,
  "removed": 1,
  "errors": [],
  "complete": true
}
```

```bash
uv run --locked mdocs db stats
```

Wynik:

```json
{
  "active_documents": 1,
  "revisions": 3,
  "chunks": 3,
  "embeddings": 0
}
```

Dwie rewizje należą do `network.txt`, jedna do usuniętego pliku `storage.txt`. Tylko nowa rewizja pierwszego dokumentu jest aktywna.

```bash
uv run --locked mdocs search --mode keyword \
  --source validation --version baseline -- servicemarkeralpha

uv run --locked mdocs search --mode keyword \
  --source validation --version baseline -- servicemarkerbeta
```

Pierwsze zapytanie zwraca pusty wynik, drugie jedno trafienie z `revision: 2`. W wykonanym teście starsza rewizja miała `doc_id = 1`, nowa `doc_id = 3`.

```bash
uv run --locked mdocs get 1
```

Wynik zawierał `revision: 1`, `active: 0` i dawny tekst `servicemarkeralpha`. Użyj rzeczywiście otrzymanego ID, jeżeli powtarzasz test na niepustej bazie.

Ten test potwierdza, że aktualizacja i usunięcie dokumentu ze źródła nie powodują fizycznego usunięcia historycznych rewizji z bazy.

### 3.5. Kopia kontrolna

Kontynuując w tym samym katalogu testowym:

```bash
uv run --locked mdocs db backup "$TEST_DIR/backup.sqlite3"
uv run --locked mdocs db rebuild

MDOCS_DB_PATH="$TEST_DIR/backup.sqlite3" \
  uv run --locked mdocs db stats
```

Wynikiem sprawdzenia kopii były te same wartości: jeden aktywny dokument, trzy rewizje, trzy chunki i zero embeddingów. Polecenie odbudowy zwróciło `FTS5 rebuilt`.

Wykonano kopię mechanizmem SQLite, nie kopię samego pliku bazy działającej w trybie WAL.

Zakończ powłokę testową po wykonaniu wszystkich sprawdzeń. Katalog tymczasowy możesz zachować do analizy lub usunąć ręcznie po upewnieniu się, że nie korzysta z niego żadna instancja aplikacji.

## 4. Testy indeksowania i ekstrakcji

Oprócz fixture HTTP i dokumentów tworzonych przez testy automatyczne podczas przygotowywania dokumentacji wykorzystano rzeczywiste pliki i źródła.

| Typ źródła | Automatyczny | Rzeczywisty | Co potwierdzono |
| --- | --- | --- | --- |
| TXT | Tak | Tak | Indeksowanie, wyszukiwanie i rewizje |
| Markdown | Tak | Tak | Nagłówki, chunki, wyszukiwanie |
| HTML przez WWW | Tak, w ramach Sphinx | Tak | Pobieranie i ekstrakcja tekstu |
| Sphinx | Tak | Tak | Inventory v2, strony i obiekty z URI |
| ZIP | Tak | Tak | Indeksacja obsługiwanych wpisów |
| TAR.GZ | Tak | Tak | Indeksacja plików w archiwum |
| PDF | Symulowany endpoint Tika | Tak | Wyodrębnienie i przeszukiwanie tekstu |
| DOCX, XLSX, PPTX | Nie osobno w zestawie automatycznym | Tak | Wyodrębnienie i przeszukiwanie tekstu |

Kryterium pomyślnego testu indeksacji nie sprowadza się do pojawienia się `added: 1`. Należy wykonać zapytanie o spodziewaną treść i sprawdzić, czy wynik wskazuje właściwe URI, przestrzeń nazw i wersję.

### 4.1. Sphinx Inventory

Podczas testów z rzeczywistą dokumentacją Python w wersji `3.13` sprawdzono pobieranie inventory i wyszukiwanie obiektów dokumentacji. Jedna z testowych przestrzeni nazw zawierała 77 aktywnych dokumentów generowanych ze stron i wpisów inventory przy ustalonym zakresie indeksowania.

Wynik ten nie oznacza, że pobrano 77 stron HTML ani całą dokumentację Pythona. Zindeksowane mogą być również poszczególne obiekty z zakotwiczonym URI.

Procedura: [Tutorial — Dokumentacja Sphinx](TUTORIAL_pl.md#5-dokumentacja-sphinx).

### 4.2. Archiwa

W testach rzeczywistych dokumenty z tych samych plików źródłowych zaindeksowano w niezależnych przestrzeniach nazw dla ZIP i TAR.GZ. Możliwość odnalezienia treści w obu przestrzeniach potwierdziła ekstrakcję dokumentów z obu typów archiwum.

W przypadku ZIP dodatkowy test automatyczny potwierdza odrzucenie niedozwolonej ścieżki elementu. Nie jest to równoznaczne z kompleksowym testem bezpieczeństwa wszystkich formatów archiwów.

Procedura: [Tutorial — Indeksowanie archiwów](TUTORIAL_pl.md#6-indeksowanie-archiwów).

### 4.3. PDF i Office przez Apache Tika

Rzeczywista usługa Tika pozwoliła zaindeksować tekst z PDF oraz plików DOCX, XLSX i PPTX. Sprawdzono wyszukiwanie treści w poszczególnych dokumentach, a nie tylko odpowiedź HTTP usługi.

W osobnym teście większego dokumentu PDF wykorzystano publiczną dokumentację VyOS `rolling` obejmującą 2561 stron. Baza przed tym testem zawierała jeden dokument Markdown i cztery chunki. Po indeksowaniu PDF otrzymano:

```json
{
  "active_documents": 2,
  "revisions": 2,
  "chunks": 1463,
  "embeddings": 0
}
```

PDF dostarczył 1459 chunków, które były następnie przeszukiwane przez MCP w trybie keyword. Brak embeddingów potwierdza, że wyszukiwanie tego dokumentu nie wymagało usługi modelowej.

Liczba chunków zależy od wydania PDF, tekstu zwracanego przez Tika oraz wartości `chunk_chars`. Przypadek ten nie stanowi pomiaru maksymalnego rozmiaru obsługiwanych dokumentów.

Test obejmował również niedostępność usługi Tika. Oczekiwane zachowanie polega na zwróceniu błędu indeksowania dla dokumentu wymagającego tej usługi, a nie na wygenerowaniu zastępczej, nieistniejącej treści.

Procedury:

- [Tutorial — PDF i Office przez Apache Tika](TUTORIAL_pl.md#7-pdf-i-office-przez-apache-tika).
- [Wdrożenie — Indeksowanie dokumentacji VyOS](DEPLOYMENT_pl.md#41-indeksowanie-dokumentacji-vyos).

## 5. Testy mechanizmów wyszukiwania

### 5.1. Porównanie trybów

Do testu wykorzystano dokument tekstowy zawierający zdanie:

```text
The HDD pool uses RAIDZ2 redundancy.
```

oraz zapytanie:

```text
resilience against simultaneous drive failures
```

Zapytanie nie zawiera terminu `RAIDZ2`, więc jest przydatne do sprawdzenia różnicy pomiędzy dopasowaniem słownym a wyszukiwaniem wektorowym.

| Przypadek | Zaobserwowany wynik |
| --- | --- |
| `keyword`, zapytanie `RAIDZ2` | Trafienie w dokumencie, `method: "bm25"` |
| `hybrid` z działającą usługą embeddingową i zgodnymi wektorami | Odnalezienie dokumentu mimo innego sformułowania zapytania |
| `hybrid` z włączonym i działającym rerankerem | `method: "rrf+rerank"`; dokument dotyczący RAIDZ2 najwyżej w przefiltrowanych wynikach |
| `hybrid` przy niedostępności wyszukiwania wektorowego | Przejście na listę kandydatów BM25; zapytanie może nie zwrócić trafień |
| `keyword` bez usług modelowych | Nadal działa lokalne wyszukiwanie pełnotekstowe |

Wynik wyszukiwania hybrydowego uzyskano zarówno z CLI bezpośrednio w kontenerze, jak i przez bramę MCP. Przykładowe wyniki zostały opisane w [Tutorialu](TUTORIAL_pl.md#9-wyszukiwanie-semantyczne-i-reranking) i [Wdrożeniu](DEPLOYMENT_pl.md#6-opcjonalne-wyszukiwanie-semantyczne-i-reranking).

W teście rerankera oprócz właściwego dokumentu pojawiły się fragmenty niezwiązane z RAIDZ2, o znacznie niższych wartościach rankingowych. Jest to oczekiwane przy braku minimalnego progu trafności: `limit` ogranicza liczbę wyników, ale nie odrzuca automatycznie wszystkich mało trafnych kandydatów.

Nie wykorzystujemy wartości `score` do porównywania dokładności BM25, RRF i rerankingu pomiędzy modelami.

### 5.2. Uzupełnianie embeddingów

W testach automatycznych i rzeczywistych sprawdzono następujący przebieg:

```mermaid
flowchart LR
    A["Indeksacja"] --> B["embed<br/>nowe wektory"]
    B --> C["embed ponownie<br/>0 nowych"]
    C --> D["Aktualizacja<br/>dokumentu"]
    D --> E["embed<br/>wektory nowej rewizji"]
```

Kryteria potwierdzające działanie:

- przy pierwszym wykonaniu `embed` dla aktywnych chunków powstają brakujące wektory;
- kolejne wykonanie bez zmian nie tworzy duplikatów wektorów dla tego samego `model_key`;
- po zmianie dokumentu można uzupełnić embeddingi dla nowej aktywnej rewizji bez przeliczania pozostałych zgodnych wektorów.

Ustawienie `semantic = true` samo w sobie nie jest wystarczające do wyszukiwania wektorowego w całym zbiorze. Dla każdej aktywnej rewizji muszą istnieć zgodne wektory.

Procedura: [Tutorial — Wyszukiwanie semantyczne i reranking](TUTORIAL_pl.md#9-wyszukiwanie-semantyczne-i-reranking).

### 5.3. Mechanizmy awaryjne

W przypadku niedostępnego endpointu embeddingowego rzeczywisty serwer emitował komunikat:

```text
WARNING mdocs.retrieval: Semantic retrieval unavailable (ConnectError); using BM25
```

Operacja MCP mogła mimo tego zakończyć się poprawną odpowiedzią z zerową liczbą wyników. Oznaczało to, że wyszukiwanie wykonało dostępną część pełnotekstową, ale zapytanie nie pasowało do słów w indeksie.

Przy sprawdzaniu trybu awaryjnego użyj typowego terminu istniejącego w dokumencie, aby móc potwierdzić wyszukiwanie BM25 również po utracie usługi embeddingowej. Nie wystarczy sprawdzić samo `isError: false`.

W przypadku awarii rerankera kryterium poprawnego działania jest zwrócenie dostępnego rankingu sprzed rerankingu, bez dodania członu `+rerank` do pola `method`.

Test automatyczny symuluje jednoczesną niedostępność obu usług i potwierdza wynik BM25. Nie jest oddzielnym pomiarem czasu oczekiwania ani testem wszystkich rodzajów awarii HTTP.

## 6. Testy MCP i integracji

### 6.1. Zakres narzędzi

Oba testy automatyczne MCP wykonują inicjalizację sesji, pobierają listę narzędzi i wywołują wszystkie cztery operacje:

| Narzędzie | Sprawdzenie |
| --- | --- |
| `list_sources` | Poprawna odpowiedź na wywołanie bez argumentów |
| `search_docs` | Wyszukanie istniejącego terminu, obecność schematu parametru `limit` i odrzucenie wartości powyżej dozwolonego zakresu |
| `get_document` | Odczyt treści zwróconego ID oraz błąd dla ID nieistniejącego |
| `document_history` | Poprawna odpowiedź dla istniejącego ID |

Dodatkowo sprawdzana jest odmowa użycia niezatwierdzonego `embedding_endpoint`. Test potwierdza, że zestaw narzędzi wykrytych przez SDK jest dokładnie zgodny z powyższą listą.

### 6.2. Macierz integracji

| Scenariusz | Transport do `mdocs` | Rodzaj testu | Wynik |
| --- | --- | --- | --- |
| Klient MCP SDK → proces aplikacji | STDIO | Automatyczny, rzeczywiste połączenie | PASS |
| Klient MCP SDK → proces aplikacji | Streamable HTTP | Automatyczny, rzeczywiste połączenie | PASS |
| MCP Inspector → aplikacja | STDIO | Rzeczywisty | PASS |
| MCP Inspector → samodzielny kontener | Streamable HTTP | Rzeczywisty | PASS |
| Klient Python → samodzielny kontener | Streamable HTTP | Rzeczywisty | PASS |
| Klient Python → proxy ToolHive → aplikacja | STDIO między ToolHive a aplikacją | Rzeczywisty | PASS |
| LiteLLM → proxy ToolHive → aplikacja | STDIO między ToolHive a aplikacją | Rzeczywisty | PASS |
| Open WebUI → bezpośredni serwer | Streamable HTTP | Rzeczywisty | PASS |

W przypadku ToolHive klient łączy się z jego proxy przez Streamable HTTP, podczas gdy proces `mdocs` działa w trybie STDIO. W przypadku LiteLLM sprawdzano również interfejs REST bramy, który wywołuje zarejestrowane narzędzia.

### 6.3. Samodzielny serwer i MCP Inspector

Test za pomocą MCP Inspector potwierdził wykrycie narzędzi i poprawne wywołania. Sprawdzono także m.in. narzędzie `get_document` z nieistniejącym ID, odrzucenie niedozwolonego nadpisania endpointu, wyszukiwanie hybrydowe i odczyt nieaktywnej rewizji.

Zrzuty z testów znajdują się w [Tutorialu — Testy MCP Inspector](TUTORIAL_pl.md#11-testy-mcp-inspector--stdio) oraz [sekcji Streamable HTTP](TUTORIAL_pl.md#12-testy-mcp-inspector--streamable-http).

Do powtórzenia testu bez interfejsu graficznego program dostarczany jest wraz z repozytorium:

```bash
uv run --locked python examples/mcp_client.py 127.0.0.1:8080
```

Przykładowe polecenia w kliencie:

```text
/sources
/source networking
/version 1.0
/mode keyword
firewall
```

Powyższy test zakłada, że wcześniej przygotowano dokument `network.md` oraz uruchomiono serwer według [Wdrożenia](DEPLOYMENT_pl.md#3-scenariusz-1--samodzielny-serwer-mcp). Przy odczycie `/get` i `/history` użyj ID faktycznie zwróconego przez wyszukiwanie.

### 6.4. ToolHive i LiteLLM

Podczas testu ToolHive zarządzał kontenerem programu. Potwierdzono:

- działający proces i osiągalny adres proxy;
- połączenie przez bezpośredni klient diagnostyczny;
- rejestrację serwera w LiteLLM i wykrycie czterech narzędzi;
- wywołanie wszystkich czterech narzędzi przez interfejs REST LiteLLM;
- wyszukiwanie keyword z wynikiem `bm25`;
- wyszukiwanie hybrydowe z wynikiem `rrf+rerank` po poprawnej konfiguracji usług modelowych;
- dostępność dodanej i zaktualizowanej dokumentacji podczas pracy serwera.

Kryterium pomyślnego testu nie było wyłącznie otrzymanie kodu HTTP `200`. Dla każdego wywołania sprawdzono dane zwrócone przez narzędzie, w tym `isError`, pola w `structuredContent` i metodę wyszukiwania.

Przykładowo `list_sources` zakończone poprawnie potwierdza komunikację z serwerem i dostęp do dokumentów. Nie potwierdza jeszcze dostępu `mdocs` do modeli.

Sposób wdrożenia i powtórzenia: [ToolHive i LiteLLM](DEPLOYMENT_pl.md#5-scenariusz-3--toolhive-i-litellm).

### 6.5. Open WebUI i rzeczywisty model AI

W testach bezpośredniej integracji z Open WebUI wykorzystano zaindeksowany PDF dokumentacji VyOS opisany w sekcji 4.3. Nie włączano embeddingów ani rerankingu.

Modelowi zadano pytanie o konfigurację WireGuard site-to-site VPN na podstawie dokumentacji z przestrzeni nazw `vyos`. Sprawdzono:

1. Nawiązanie połączenia i wykrycie narzędzi.
2. Włączenie narzędzia `mdocs` w rozmowie.
3. Wywołanie `search_docs` z filtrem `source = "vyos"`.
4. Dwa dodatkowe wywołania `get_document`.
5. Odpowiedź modelu odwołującą się do ID dokumentu i ordinali chunków.

Zrzuty konfiguracji i rzeczywistego przebiegu wywołań znajdują się w [Wdrożeniu — Integracja z Open WebUI](DEPLOYMENT_pl.md#4-scenariusz-2--integracja-z-open-webui).

Test potwierdza, że model może wyszukiwać fragmenty i odczytywać ich treść w kolejnych wywołaniach, wykorzystując jedynie wyszukiwanie BM25. Nie sprawdzano poprawności wygenerowanej konfiguracji VPN na działających routerach i nie traktujemy jej jako przetestowanego wdrożenia sieciowego.

Nie oceniano w sposób ilościowy kompletności odpowiedzi modeli językowych. Dobór narzędzi i liczba kolejnych wywołań zależą od klienta oraz modelu. Pozytywny wynik testu MCP nie gwarantuje prawidłowej odpowiedzi językowej.

## 7. Testy aktualizacji dokumentacji na żywo

Jeden z celów projektu to możliwość indeksacji i aktualizowania dokumentacji za pomocą osobnego procesu CLI bez restartowania działającego serwera MCP.

```mermaid
sequenceDiagram
    participant K as Klient MCP
    participant S as Serwer mdocs
    participant D as SQLite
    participant I as CLI index
    K->>S: search_docs (stary termin)
    S->>D: Odczyt rewizji 1
    D-->>S: Wynik
    S-->>K: Wynik przez MCP
    I->>D: Nowa rewizja, dezaktywacja starej
    K->>S: search_docs (nowy termin)
    S->>D: Odczyt rewizji 2
    D-->>S: Nowy wynik
    S-->>K: Nowy wynik przez MCP
    K->>S: document_history / get_document
    S->>D: Odczyt obu rewizji
    D-->>S: Historia i treść
    S-->>K: Historia i treść
```

W rzeczywistym środowisku test wykonano w przestrzeni nazw `deployment-live-test` z `version = "1.0"`. Początkowy dokument zawierał frazę `liveindexprobe`; po aktualizacji zastąpiono ją frazą `liveindexprobeupdated`.

| Czynność wykonywana bez restartu serwera | Zaobserwowany wynik |
| --- | --- |
| Pierwsza indeksacja | `added: 1`, `complete: true` |
| Wyszukanie `liveindexprobe` | Jedno trafienie, `revision: 1` |
| Zmiana i ponowne indeksowanie | `updated: 1`, `complete: true` |
| Wyszukanie starej frazy | `returned: 0` |
| Wyszukanie nowej frazy | `returned: 1`, `revision: 2` |
| Odczyt historii | Obie rewizje, z różnymi ID i oznaczeniem aktywności |
| Odczyt poprzedniej rewizji przez ID | Treść historyczna nadal dostępna |

Wykonany test zwrócił ID `95` dla rewizji pierwszej i `96` dla rewizji drugiej. Identyfikatory są zależne od konkretnej bazy i nie stanowią oczekiwanego wyniku liczbowego przy powtarzaniu na nowej bazie.

Wyszukiwanie przez LiteLLM po aktualizacji zwróciło:

```json
{
  "returned": 1,
  "truncated": false
}
```

Właściwy wynik zawierał `revision: 2`, `method: "bm25"` oraz nowy tekst. Powyżej pokazano wyłącznie pola podsumowania odpowiedzi.

Dodatkowo przy pomocy klienta Python odczytano obie rewizje i potwierdzono oznaczenia `active: 1` oraz `active: 0`.

Opisany przepływ potwierdza działanie jednego serwera korzystającego z bazy współdzielonej z procesem indeksującym. Nie zastępuje testu obciążeniowego wielu równocześnie zapisujących i odczytujących procesów.

Pełna procedura wraz z treścią plików i poleceniami: [Wdrożenie — Aktualizacja dokumentacji podczas pracy serwera](DEPLOYMENT_pl.md#7-aktualizacja-dokumentacji-podczas-pracy-serwera).

## 8. Kopia zapasowa i spójność bazy

W testach automatycznych sprawdzono:

- istnienie schematu bazy w wersji `1`;
- spójność indeksu FTS5 przy użyciu jego polecenia `integrity-check`;
- odnajdywanie treści po odbudowie FTS5;
- zgodność statystyk źródłowej bazy i kopii zapasowej.

Podczas rzeczywistego testowania CLI wykonywano również kopię i odbudowę indeksu. W sekcji 3.5 przedstawiono niezależny przykład możliwy do powtórzenia bez usług dodatkowych.

Warto sprawdzić nie tylko statystyki, lecz także odczyt zawartości reprezentatywnych dokumentów z kopii.

Przykładowe dodatkowe sprawdzenie kopii testowej z sekcji 3:

```bash
MDOCS_DB_PATH="$TEST_DIR/backup.sqlite3" \
  uv run --locked mdocs search --mode keyword \
  --source validation --version baseline -- servicemarkerbeta
```

W dodatkowym sprawdzeniu kopia zwróciła ten sam dokument, `doc_id = 3`, `revision: 2` i treść z terminem `servicemarkerbeta`, zgodnie ze stanem bazy źródłowej w momencie wykonania kopii.

W przypadku dostępności klienta SQLite można wykonać odczytowe sprawdzanie spójności pliku:

```bash
sqlite3 -readonly "$TEST_DIR/backup.sqlite3" 'PRAGMA integrity_check;'
```

Oczekiwany wynik dla spójnej bazy:

```text
ok
```

W przygotowanej kopii wynik `PRAGMA integrity_check` potwierdzono dodatkowo przez moduł `sqlite3` Pythona w trybie odczytu. Otrzymano `ok`.

Nie należy mylić tego sprawdzenia ze sprawdzeniem spójności indeksu FTS5. W osobnej kopii można zastosować procedury opisane w [Bazie danych](DATABASE_pl.md#9-odbudowa-indeksu-i-sprawdzanie-spójności).

Porównanie kilku statystyk nie jest pełnym dowodem równoważności danych obu baz, a odbudowa FTS5 nie naprawia dowolnego uszkodzenia SQLite.

## 9. Sprawdzanie zabezpieczeń i obsługi błędów

| Przypadek negatywny | Oczekiwane zachowanie | Potwierdzenie |
| --- | --- | --- |
| ZIP z wpisem `../escape.txt` | Odrzucenie niedozwolonej ścieżki | Automatyczny |
| Niepoprawny format Sphinx Inventory | Błąd odczytu inventory | Automatyczny |
| Przekroczenie limitu dekompresji inventory | Odrzucenie danych | Automatyczny |
| Adres spoza zakresu dokumentacji WWW | Brak indeksacji niedozwolonej strony | Automatyczny |
| Błąd skanu podczas lokalnego `--sync` | Brak dezaktywacji uprzednio zapisanych dokumentów z powodu niepełnego skanu | Automatyczny |
| `search_docs` z `limit = 999` | Odpowiedź narzędzia z błędem | Automatyczny |
| `get_document` z nieistniejącym ID | `isError: true` | Automatyczny i rzeczywisty |
| Niezatwierdzony `embedding_endpoint` | Odmowa nadpisania | Automatyczny i rzeczywisty |
| Niedostępne usługi modelowe | Wyszukiwanie dostępną metodą | Automatyczny i rzeczywisty |
| Katalog danych z niepoprawnym UID/GID | Błąd zapisu; po przygotowaniu właściciela poprawna inicjalizacja | Rzeczywisty |
| Niepoprawny klucz klienta bramy | Odmowa uwierzytelnienia na bramie | Rzeczywisty |

Test odmowy nadpisania adresu embeddingowego dotyczy jawnego argumentu narzędzia MCP. Nie jest pełnym audytem SSRF, bezpieczeństwa klientów HTTP ani systemu zarządzania kluczami.

Serwer `mdocs 0.1.1` nie zapewnia wbudowanego uwierzytelniania klientów HTTP ani osobnej kontroli dostępu do każdej przestrzeni nazw. W środowisku, w którym potrzebna jest autoryzacja, musi ją zapewnić odpowiednia warstwa zewnętrzna. Powyższe testy nie poświadczają bezpieczeństwa serwera dostępnego bezpośrednio z Internetu.

Przykłady komunikatów i metody diagnostyki opisano w [Rozwiązywaniu problemów](TROUBLESHOOTING_pl.md).

## 10. Testy CI i wydania

Repozytorium zawiera przykładową konfigurację automatycznych sprawdzeń Gitea Actions w pliku `.gitea/workflows/ci.yml`. Przewidziane są dwa zadania: testy aplikacji oraz budowa i kontrolne uruchomienie obrazu.

```mermaid
flowchart LR
    A["Push lub<br/>pull request"] --> B["Job: tests"]
    A --> C["Job: container"]
    B --> D["uv sync --locked<br/>ruff + pytest"]
    D --> E["uv build"]
    C --> F["Podman / Docker<br/>build"]
    F --> G["mdocs --version"]
```

Przygotowana konfiguracja uruchamia oba zadania niezależnie. Schemat nie oznacza, że druga gałąź oczekuje na ukończenie pierwszej, ani że automatycznie publikuje się obraz.

### 10.1. Sprawdzenia wykonane podczas przygotowania wydania

| Sprawdzenie | Wynik odnotowany 24 grudnia 2026 r. |
| --- | --- |
| `uv lock --offline` | Rozwiązano 60 pakietów |
| `uv sync --locked --offline` | Poprawne po wcześniejszym pobraniu zależności |
| `uv run --locked mdocs --help` | Poprawnie wyświetlono polecenia |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked pytest -q` | 14 passed, 1 warning |
| `uv build --offline` | Utworzono pakiety sdist i wheel |

Testy `pytest` i `ruff` ponowiono przy tworzeniu tego dokumentu, z wynikiem zgodnym z pierwszym sprawdzeniem. Nie powtarzano budowy paczek w tym etapie.

### 10.2. Budowanie obrazu

Budowa podstawowego obrazu kontenera z dostarczonego `Containerfile` i jego uruchamianie sprawdzono w rzeczywistym środowisku rootless Podman:

```bash
podman build -f Containerfile -t localhost/mdocs:0.1.1 .
podman run --rm localhost/mdocs:0.1.1 --version
```

Oczekiwany wynik:

```text
0.1.1
```

Samo wyświetlenie wersji dowodzi tylko możliwości uruchomienia aplikacji w obrazie. Dalszy test powinien obejmować inicjalizację, indeksowanie, wyszukiwanie i sesję MCP według [Wdrożenia](DEPLOYMENT_pl.md).

Przygotowano również wariant obrazu z narzędziami diagnostycznymi, wykorzystywany podczas ręcznych testów. Docelowy `Containerfile-tools` stanowi osobny praktyczny wariant obrazu, a nie dodatkowy warunek działania aplikacji.

Nie potwierdzono uruchomienia całej konfiguracji Gitea Actions na rzeczywistym runnerze ani publikowania artefaktów w rejestrze. Konfiguracja CI jest dostępna do wykorzystania we własnym środowisku.

## 11. Zakres jeszcze niezweryfikowany

Dotychczasowe testy obejmują podstawowe i zaawansowane funkcje aplikacji, lecz nie należy z nich wyciągać wniosków o skalowalności lub bezpieczeństwie całego wdrożenia.

| Obszar | Dalsze sprawdzenie |
| --- | --- |
| Wydajność | Porównanie czasu indeksowania, pamięci i opóźnień wyszukiwania dla różnych rozmiarów zbioru |
| Współbieżność | Wielu klientów i procesów zapisujących, test długotrwałego połączenia |
| Trwałość po awarii | Restart hosta, wznowienie usługi, przerwanie procesu podczas zapisu i odtworzenie z kopii w odrębnym środowisku |
| Zgodność modeli | Inne usługi embeddingowe, inne rerankery, granice rozmiaru żądań |
| Zgodność klientów | Inne wersje MCP SDK, ToolHive, LiteLLM i Open WebUI, inne aplikacje MCP |
| Ekstrakcja | PDF bez tekstu wymagający OCR, złożone tabele, nietypowe dokumenty i kodowanie |
| Zabezpieczenia | Rozbudowane testy negatywne transportu, archiwów, limitów, dostępu i izolacji sieciowej |
| CI | Wykonanie pipeline na docelowym runnerze i na dodatkowych środowiskach |
| Runtime | Inne rozkłady Linuksa, mapowania użytkowników, Docker oraz inne architektury procesorów |

Nie ma również pomiaru procentowego pokrycia kodu testami, niezależnego audytu bezpieczeństwa ani formalnego benchmarku jakości wyszukiwania. Rzeczywiste testy nie powinny być interpretowane jako gwarancja obsługi dowolnego dokumentu lub usługi modelowej.

### 11.1. Lista kontrolna kolejnego wydania

Przygotowując nową wersję aplikacji, warto powtórzyć co najmniej:

- [ ] Sprawdzenie statyczne kodu oraz cały aktualny zestaw testów automatycznych.
- [ ] Budowa pakietów i obrazu kontenera.
- [ ] Inicjalizacja nowej bazy i test pełnego cyklu dokumentu.
- [ ] Indeksacja istniejącej bazy utworzonej przez poprzednią wersję oraz kontrola kompatybilności schematu.
- [ ] Indeksacja przykładowej dokumentacji WWW, Sphinx, archiwów i plików binarnych.
- [ ] Wyszukiwanie keyword, hybrid, reranking i kontrolowane testy niedostępności usług.
- [ ] Stronnicowanie dokumentów i sprawdzenie historycznych rewizji.
- [ ] Połączenia STDIO i Streamable HTTP z klientem MCP.
- [ ] Połączenie przez ToolHive, LiteLLM i Open WebUI, jeśli dany scenariusz dotyczy wydania.
- [ ] Aktualizacja dokumentacji podczas pracy serwera.
- [ ] Wykonanie kopii zapasowej, odtworzenie testowe i sprawdzenie treści z kopii.
- [ ] Przegląd znanych ograniczeń i aktualizacja dokumentacji w obu wersjach językowych.

Jeżeli zewnętrzna usługa nie jest dostępna, należy odnotować brak możliwości wykonania odpowiedniego testu, zamiast uznawać go za zaliczony na podstawie pozytywnych wyników fixture HTTP.

## Dalsze informacje

- [Tutorial](TUTORIAL_pl.md) — praktyczne przykłady i testy funkcjonalne.
- [CLI Reference](CLI-REFERENCE_pl.md) — składnia poleceń, przełączniki i kody wyjścia.
- [Konfiguracja](CONFIGURATION_pl.md) — ustawienia i zakresy parametrów.
- [Architektura](ARCHITECTURE_pl.md) — sposób działania funkcji aplikacji.
- [Baza danych](DATABASE_pl.md) — schemat, rewizje, kopie zapasowe.
- [Dokumentacja MCP](MCP-REFERENCE_pl.md) — narzędzia, formaty danych i transport.
- [Wdrożenie](DEPLOYMENT_pl.md) — scenariusze wdrożenia i integracji.
- [Rozwiązywanie problemów](TROUBLESHOOTING_pl.md) — diagnozowanie ścieżek awaryjnych.
- [Mapa rozwoju](ROADMAP_pl.md) — znane ograniczenia i planowane rozszerzenia.

[Powrót do README](../README_pl.md)
