[Powrót do README](../README_pl.md)

# Rozwiązywanie problemów — mdocs 0.1.1

Ten dokument pomaga ustalić, na którym etapie wystąpił problem: przy uruchamianiu kontenera, odczycie konfiguracji, indeksowaniu, wyszukiwaniu, komunikacji MCP czy korzystaniu z zewnętrznych usług.

Przykłady opierają się na zachowaniu `mdocs 0.1.1`, kodzie aplikacji i testach wykonanych podczas przygotowywania dokumentacji. Niektóre komunikaty zależą od wersji bibliotek, środowiska uruchomieniowego lub odpowiedzi zewnętrznego serwera.

## Spis treści

- [1. Od czego zacząć](#1-od-czego-zacząć)
- [2. Kontener i katalog danych](#2-kontener-i-katalog-danych)
- [3. Konfiguracja](#3-konfiguracja)
- [4. Indeksowanie dokumentacji](#4-indeksowanie-dokumentacji)
- [5. Wyszukiwanie i jakość wyników](#5-wyszukiwanie-i-jakość-wyników)
- [6. Usługi embeddingowe, rerankingowe i TLS](#6-usługi-embeddingowe-rerankingowe-i-tls)
- [7. Połączenie MCP i integracja z klientami](#7-połączenie-mcp-i-integracja-z-klientami)
- [8. Odczyt dokumentów i historia rewizji](#8-odczyt-dokumentów-i-historia-rewizji)
- [9. Baza SQLite](#9-baza-sqlite)
- [10. Przygotowanie zgłoszenia błędu](#10-przygotowanie-zgłoszenia-błędu)

## 1. Od czego zacząć

Nie rozpoczynaj diagnostyki od przebudowy bazy, ponownej indeksacji całej dokumentacji ani zmiany modelu. Najpierw wykonaj proste wyszukiwanie pełnotekstowe i porównaj jego wynik z odpowiedzią serwera MCP.

| Objaw | Gdzie sprawdzić w pierwszej kolejności |
| --- | --- |
| `Permission denied` podczas inicjalizacji | Właściciel i prawa katalogu danych, kontekst SELinux — [sekcja 2](#2-kontener-i-katalog-danych) |
| Ustawienia inne niż w TOML | Zmienne środowiskowe, ścieżka konfiguracji — [sekcja 3](#3-konfiguracja) |
| `complete: false`, błędy indeksowania | Źródło, limity, wybrany mechanizm ekstrakcji — [sekcja 4](#4-indeksowanie-dokumentacji) |
| `returned: 0` | Zawartość bazy, filtry i tryb wyszukiwania — [sekcja 5](#5-wyszukiwanie-i-jakość-wyników) |
| `method: "bm25"` zamiast oczekiwanego `rrf+rerank` | Konfiguracja modeli, istniejące embeddingi i łączność — [sekcja 6](#6-usługi-embeddingowe-rerankingowe-i-tls) |
| `HTTP 401`, błąd TLS | Uwierzytelnianie lub certyfikaty konkretnej usługi — [sekcja 6](#6-usługi-embeddingowe-rerankingowe-i-tls) |
| Brak połączenia z MCP albo brak narzędzi | Adres, transport, proxy i uprawnienia klienta — [sekcja 7](#7-połączenie-mcp-i-integracja-z-klientami) |
| Niepełna treść dokumentu | Budżet odpowiedzi i stronnicowanie — [sekcja 8](#8-odczyt-dokumentów-i-historia-rewizji) |
| Błąd SQLite | Ścieżka bazy, uprawnienia i spójność pliku — [sekcja 9](#9-baza-sqlite) |

```mermaid
flowchart TD
    A["Objaw"] --> B{"Lokalne wyszukiwanie<br/>keyword działa?"}
    B -->|Nie| C["Konfiguracja, baza,<br/>indeksowanie i filtry"]
    B -->|Tak| D{"Bezpośredni klient<br/>MCP działa?"}
    D -->|Nie| E["Transport, adres,<br/>port, HTTP Host"]
    D -->|Tak| F{"Problem dotyczy<br/>hybrid / rerank?"}
    F -->|Tak| G["Modele, embeddingi,<br/>TLS i sieć"]
    F -->|Nie| H["Bramy MCP, klient AI,<br/>wywołania narzędzi"]
```

Przejście jednego testu pozwala ograniczyć zakres poszukiwań, ale nie dowodzi poprawności wszystkich pozostałych funkcji.

### 1.1. Przygotowanie poleceń diagnostycznych

Przykłady zakładają środowisko rootless Podman z katalogami przygotowanymi według [Wdrożenia](DEPLOYMENT_pl.md). Dostosuj ścieżki i nazwy kontenerów do własnego środowiska.

```bash
export MDOCS_IMAGE=localhost/mdocs:0.1.1
export MDOCS_TOOLS_IMAGE=localhost/mdocs-tools:0.1.1
export DATA_DIR="$HOME/mdocs/data"
export DOCS_DIR="$HOME/mdocs/docs"

mdocs_local() {
  podman run --rm --network none \
    -v "$DATA_DIR:/data:z" \
    "$MDOCS_IMAGE" "$@"
}
```

Funkcja `mdocs_local` nadaje się do lokalnego wyszukiwania `keyword`, odczytu i administracji bazą. Nie wykorzystuj jej do operacji wymagających połączenia z Tika, usługą modelową ani zewnętrznym źródłem HTTP(S).

Jeżeli serwer już działa, funkcja uruchamia **osobny** kontener z dostępem do tego samego katalogu danych. Zakładamy, że katalog zawiera właściwą konfigurację i bazę.

```bash
mdocs_local --version
mdocs_local config show
mdocs_local db stats
mdocs_local sources
```

Sprawdź przede wszystkim `db_path`, liczbę aktywnych dokumentów oraz oczekiwaną parę `source` i `version`. W przypadku obrazu kontenerowego domyślną bazą jest `/data/mdocs.sqlite3`.

### 1.2. Test kontrolny

Jeżeli wykonałeś przykład z dokumentem `network.md` z instrukcji wdrożenia:

```bash
mdocs_local search \
  --source networking \
  --version 1.0 \
  --mode keyword \
  --limit 3 \
  -- "firewall"
```

Oczekuj wyniku z `method: "bm25"`. W istniejącej bazie wybierz termin, o którym wiesz, że występuje w danym dokumencie.

Zwróć uwagę na dwa niezależne wyniki: treść JSON na standardowym wyjściu oraz kod zakończenia procesu.

```bash
mdocs_local search --mode keyword -- "firewall"
echo "Exit status: $?"
```

| Kod CLI | Znaczenie |
| --- | --- |
| `0` | Polecenie zakończyło się poprawnie |
| `1` | Błąd wykonania, np. błędna konfiguracja |
| `2` | Błąd składni polecenia zgłoszony przez parser CLI |
| `3` | Wyszukiwanie nie znalazło kandydatów |
| `4` | Indeksowanie zakończyło się z błędami w raporcie źródła |

Kod `3` nie oznacza awarii bazy. Odpowiednik MCP zwraca pustą listę wyników, zwykle z `isError: false`. Kod `4` nie oznacza automatycznego wycofania dokumentów poprawnie zapisanych przed wystąpieniem błędu.

### 1.3. Logi i obraz diagnostyczny

Dodatkowe logi CLI można włączyć globalnym przełącznikiem `--verbose` (lub `-v`) przed nazwą polecenia:

```bash
mdocs_local --verbose search --mode keyword -- "firewall"
```

W przypadku uruchomionego serwera sprawdź logi właściwego procesu:

```bash
podman logs --tail 100 mdocs-standalone
# albo w przypadku ToolHive:
thv logs mdocs
```

Obraz podstawowy nie musi zawierać narzędzi takich jak `curl`, `jq` czy `sqlite3`. Do testów sieciowych i bazy użyj opcjonalnego obrazu zbudowanego z `Containerfile-tools`. Uruchom go jako osobny kontener z tą samą konfiguracją sieciową lub w odpowiedniej przestrzeni sieciowej badanego kontenera.

> Logi diagnostyczne mogą zawierać adresy usług, nazwy dokumentów i fragmenty odpowiedzi. Przed ich udostępnieniem usuń dane prywatne oraz dane uwierzytelniające.

## 2. Kontener i katalog danych

### 2.1. Permission denied

Przykład rzeczywiście napotkanego błędu podczas przygotowywania nowego katalogu:

```text
ERROR mdocs.cli: PermissionError: [Errno 13] Permission denied: '/data/config.toml'
```

Aplikacja wewnątrz obrazu działa jako UID/GID `10001:10001`. Przy domyślnym mapowaniu rootless Podman katalog utworzony przez użytkownika hosta może być widoczny jako należący do UID `0` w kontenerze. Prawo zapisu użytkownika hosta nie oznacza wtedy prawa zapisu dla procesu `mdocs`.

Sprawdź rzeczywiste mapowanie:

```bash
podman unshare stat -c '%n | UID=%u GID=%g | permissions=%a' "$DATA_DIR"
```

Przykład przed poprawką:

```text
/home/user/mdocs/data | UID=0 GID=0 | permissions=755
```

Dla nowo utworzonego katalogu danych wykonaj:

```bash
podman unshare chown 10001:10001 "$DATA_DIR"
podman unshare stat -c '%n | UID=%u GID=%g | permissions=%a' "$DATA_DIR"
```

Oczekiwany wynik:

```text
/home/user/mdocs/data | UID=10001 GID=10001 | permissions=755
```

Jeżeli katalog zawiera już pliki, sprawdź również ich właścicieli. Zmiana samego właściciela katalogu nie poprawia automatycznie praw do istniejącej bazy i konfiguracji. W uzasadnionym przypadku zmień właściciela również tych plików, po zatrzymaniu korzystających z nich procesów i wykonaniu kopii zapasowej.

Nie wykonuj rekursywnej zmiany właściciela katalogu domowego i nie rozwiązuj problemu poleceniem `chmod 777` lub uruchamianiem aplikacji jako `root`.

### 2.2. SELinux i montowanie katalogów

Przy poprawnych właścicielach plików kolejnym elementem do sprawdzenia jest kontekst SELinux.

```bash
ls -ldZ "$DATA_DIR" "$DOCS_DIR"
```

W środowisku z aktywnym SELinux, gdy katalog danych jest montowany w serwerze i osobnym kontenerze administracyjnym, stosuj `:z` przy montowaniu katalogu. Dla źródłowych dokumentów dodaj również `:ro`:

```bash
-v "$DATA_DIR:/data:z"
-v "$DOCS_DIR:/docs:ro,z"
```

Powyższe wiersze są opcjami polecenia `podman run`, a nie osobnymi poleceniami. W systemie bez aktywnego SELinux opcja `:z` nie jest potrzebna. Poprawny kontekst SELinux i poprawne prawa UID/GID to dwie niezależne rzeczy.

Jeżeli nadal występuje błąd, sprawdź wynik `podman inspect` w zakresie montowań, a także czy katalog nie został zamontowany tylko do odczytu. Nie publikuj całego wyniku inspekcji, ponieważ może zawierać zmienne z kluczami API.

### 2.3. Sprawdzenie z perspektywy kontenera

```bash
podman run --rm --network none \
  --entrypoint /bin/sh \
  -v "$DATA_DIR:/data:z" \
  "$MDOCS_IMAGE" \
  -c 'id; ls -ld /data; ls -l /data; test -w /data && echo writable'
```

Oczekuj UID `10001` i komunikatu `writable`. Jeżeli katalog jest zapisywalny, ale odczyt konkretnego pliku nadal się nie udaje, sprawdź prawa tego pliku.

Przy rootless Podman polecenia uruchamiaj na koncie właściciela danego środowiska kontenerowego. Uruchomienie Podmana jako administrator systemu może wskazywać inną pulę obrazów i inne kontenery.

## 3. Konfiguracja

### 3.1. Program nie korzysta z oczekiwanej konfiguracji

W obrazie kontenerowym ścieżkę konfiguracji wskazuje `MDOCS_CONFIG=/data/config.toml`, a ścieżkę bazy `MDOCS_DB_PATH=/data/mdocs.sqlite3`.

Kolejność pierwszeństwa poszczególnych ustawień:

```mermaid
flowchart LR
    A["Jawna opcja CLI"] --> B["Zmienna MDOCS_*"]
    B --> C["Wartość w TOML"]
    C --> D["Wartość domyślna"]
```

Strzałki prowadzą od najwyższego do najniższego priorytetu. Opcja CLI ma pierwszeństwo, o ile istnieje dla danego parametru i została podana.

```bash
mdocs_local config show
podman exec mdocs-standalone mdocs config show
```

Porównaj oba wyniki. Drugi dotyczy istniejącego kontenera i dziedziczy jego środowisko, lecz uruchamia nowy proces `mdocs`. Nie dowodzi, że działający proces serwera odczytał najnowszą wersję pliku lub używa dokładnie tych samych argumentów CLI.

Jeżeli używasz innego pliku konfiguracyjnego, przełącznik globalny `--config` musi znaleźć się przed poleceniem, np.:

```bash
mdocs --config /data/alternative.toml config show
```

Zmiana konfiguracji serwera wymaga jego ponownego uruchomienia. Zwykła aktualizacja dokumentacji w tej samej bazie nie wymaga restartu.

### 3.2. Puste zmienne środowiskowe

Samo istnienie zmiennej środowiskowej może zastąpić odpowiadający jej parametr TOML.

| Zmienna | Skutek ustawienia pustej wartości |
| --- | --- |
| `MDOCS_API_KEY=""` | Pusty klucz; żądania do usług modelowych nie otrzymają nagłówka Bearer z konfiguracji TOML |
| `MDOCS_SEMANTIC=""` | Błąd sprawdzania wartości logicznej |
| `MDOCS_CANDIDATE_K=""` | Błąd sprawdzania wartości liczbowej |
| `MDOCS_SOURCES=""` | Błąd odczytu listy w konfiguracji, nie poprawna pusta lista |
| `MDOCS_SOURCES='[]'` | Poprawna pusta lista, zastępująca wszystkie definicje `[[sources]]` |

Jeżeli konfiguracja ma pochodzić z TOML, usuń niepotrzebne nadpisania (`unset` dla zmiennych w aktualnej powłoce). Usuń je również z parametrów tworzenia kontenera, plików środowiskowych lub konfiguracji usługi, a następnie uruchom ponownie kontener.

Przykład sprawdzenia klucza bez wyświetlania jego wartości:

```bash
podman exec mdocs-standalone mdocs config show | jq '{
  semantic,
  rerank,
  embedding_model,
  rerank_model,
  ca_bundle,
  api_key_configured: ((.api_key // "") | length > 0)
}'
```

Wynik `api_key_configured: true` oznacza wyłącznie, że nowy proces odczytał niepusty klucz. Nie potwierdza jego poprawności ani uprawnień.

### 3.3. Błędy TOML i brak źródeł

Najczęstsze przyczyny:

- powtórzenie klucza TOML zamiast zastąpienia jego wcześniejszej wartości;
- wpisanie parametrów globalnych za nagłówkiem `[[sources]]`, przez co stają się częścią definicji źródła;
- wartość spoza dopuszczalnego zakresu lub niepoprawny typ;
- literówka w nazwie parametru;
- uruchomienie `mdocs index` bez jawnej lokalizacji, mimo braku pasujących źródeł w konfiguracji.

Typowy komunikat dla ostatniego przypadku:

```text
ValueError: no matching configured source; provide a location or edit config
```

Sprawdź listę `sources` w `config show`. Polecenie `sources` pokazuje natomiast dokumenty już obecne w bazie — nie listę definicji TOML oczekujących na indeksowanie.

Nie uruchamiaj ponownie `config init` w celu poprawienia istniejącej konfiguracji. Polecenie celowo nie nadpisuje istniejącego pliku.

Więcej: [Konfiguracja](CONFIGURATION_pl.md).

## 4. Indeksowanie dokumentacji

### 4.1. Interpretacja raportu

```json
{
  "source": "networking",
  "version": "1.0",
  "added": 0,
  "updated": 0,
  "unchanged": 1,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

Taki raport nie oznacza, że indeksowanie nie działa. W przykładzie dokument został ponownie przetworzony, ale jego wynikowa treść i podział na chunki odpowiadają zapisanej rewizji.

| Pole | Co sprawdzić |
| --- | --- |
| `added` | Czy nowy dokument został zapisany lub reaktywowano ostatnią nieaktywną rewizję o tej samej treści |
| `updated` | Czy powstała nowa rewizja |
| `unchanged` | Czy dokument był już aktywny i nie zmienił się wynik ekstrakcji oraz chunkingu |
| `removed` | Czy pełna synchronizacja lokalna oznaczyła brakujące dokumenty jako nieaktywne |
| `errors` | Szczegółowe przyczyny błędów; raport ogranicza liczbę i długość komunikatów |
| `complete` | Czy skan zakończył się bez stwierdzonych błędów lub pozostałych kwalifikujących się adresów poza limitem stron |

Sekcję raportu oceniaj łącznie z kodem wyjścia. Przykładowo `complete: false` może wynikać z limitu stron, nawet przy pustej liście `errors`.

### 4.2. Plik nie został zaindeksowany albo zmiana nie jest widoczna

Sprawdź, czy:

- źródłowy plik jest dostępny pod ścieżką wewnątrz kontenera, np. `/docs/network.md`, a nie wyłącznie pod ścieżką hosta;
- rozszerzenie pliku i wybrana metoda indeksowania są obsługiwane;
- plik zawiera tekst, który można poprawnie wyodrębnić;
- użyto tej samej pary `source` i `version` oraz tej samej lokalizacji URI;
- klient i proces indeksowania korzystają z tej samej fizycznej bazy;
- plik nie został zmieniony równolegle w czasie indeksowania.

```bash
podman run --rm --network none \
  --entrypoint /bin/sh \
  -v "$DOCS_DIR:/docs:ro,z" \
  "$MDOCS_IMAGE" \
  -c 'ls -la /docs'
```

Powtórne indeksowanie lokalnego dokumentu:

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -v "$DOCS_DIR:/docs:ro,z" \
  "$MDOCS_IMAGE" \
  index /docs/network.md --source networking --version 1.0
```

Jeżeli zmienisz przestrzeń nazw, `version` albo URI, może powstać osobny dokument zamiast nowej rewizji.

### 4.3. Limity plików, archiwów i pobierania

| Parametr | Wartość domyślna | Rola |
| --- | ---: | --- |
| `max_download_bytes` | `33554432` (32 MiB) | Limit odczytu pojedynczego wejścia i odpowiedzi HTTP, także odpowiedzi ekstrakcji i modeli |
| `max_archive_bytes` | `134217728` (128 MiB) | Limit rozpakowanej zawartości archiwum oraz dekompresji inventory Sphinx |
| `max_archive_members` | `2000` | Limit liczby elementów archiwum |
| `timeout` | `30.0` s | Limit operacji HTTP używany przez klienta sieciowego |

Komunikaty mogą zawierać `input exceeds ... bytes`, `HTTP response exceeds ... bytes`, `archive expansion limit exceeded` lub `archive member too large`.

Nie zwiększaj wszystkich limitów jednocześnie. Ustal, czy przekroczono limit wejścia, rozpakowanych danych, pojedynczego elementu lub odpowiedzi usługi. Niezależnie od rozmiaru, archiwa z niedozwolonymi ścieżkami, powtarzającymi się nazwami elementów lub niedozwolonymi typami wpisów mogą zostać odrzucone.

Więcej: [Parametry globalne](CONFIGURATION_pl.md#3-parametry-globalne) oraz [Tutorial](TUTORIAL_pl.md).

### 4.4. Strony HTTP(S) i Sphinx

Jeżeli zaindeksowano mniej dokumentów niż oczekiwano, sprawdź `kind`, `allowed_paths`, `max_pages` oraz `max_depth`.

- `kind = "web"` pobiera adres początkowy i znalezione odnośniki w dozwolonym zakresie.
- `kind = "sphinx"` dodatkowo odczytuje inventory `objects.inv` w formacie Sphinx v2.
- Puste `allowed_paths` oznacza automatycznie ustalony prefiks ścieżki źródła. Nie oznacza zgody na indeksowanie innych hostów.
- Przekierowanie poza dozwolony zakres może zakończyć się błędem.
- Wpis inventory może być widoczny w bazie bez pełnej treści odpowiedniej strony, jeżeli strona nie została pobrana lub nie znaleziono treści obiektu.

Jeżeli w wyszukiwanym fragmencie widnieje:

```text
Inventory entry only; retrieve linked source for full documentation.
```

nie jest to błąd odczytu SQLite. Oznacza, że zapisano informację z inventory, ale bez pełnej treści obiektu. Zmień zakres indeksowania lub limity po sprawdzeniu adresu źródłowego.

`complete: true` w przypadku skanu stron nie jest gwarancją, że pobrano wszystkie dokumenty dostępne na danej stronie WWW.

### 4.5. Ekstrakcja PDF i Office przez Apache Tika

Jeżeli indeksowanie Markdown działa, a PDF nie, sprawdź dostępność usługi Tika i jej adres. `--network none` uniemożliwia połączenie z Tika.

`mdocs 0.1.1` wysyła zawartość pliku metodą HTTP `PUT` na pełny URL `tika_url`. Oczekuje odpowiedzi tekstowej. Nie wysyła klucza `api_key` przeznaczonego dla modeli.

W środowisku diagnostycznym z dostępem do usługi oraz z zamontowanym testowym PDF:

```bash
export MDOCS_TIKA_URL="http://tika.example.invalid:9998/tika"

curl -fsS --max-time 30 \
  -X PUT \
  -H 'Accept: text/plain' \
  -H 'Content-Type: application/pdf' \
  --data-binary @/docs/sample.pdf \
  "$MDOCS_TIKA_URL" > /tmp/extracted.txt

wc -c /tmp/extracted.txt
```

Zastąp przykładowy adres i nazwę pliku rzeczywistymi wartościami. Wykonaj test z miejsca, w którym działa proces indeksowania, a nie tylko z hosta posiadającego inną łączność sieciową.

Jeżeli Tika zwraca tekst o niepoprawnej strukturze, sprawdź wynik ekstrakcji przed zmianą ustawień `chunk_chars`. Przeskanowany PDF może nie zawierać warstwy tekstowej, a dostępność OCR zależy od konfiguracji usługi Tika. Program nie wykonuje samodzielnie OCR ani nie odtwarza układu strony PDF.

Instrukcja uruchomienia i testu: [Tutorial — PDF i Office przez Apache Tika](TUTORIAL_pl.md#7-pdf-i-office-przez-apache-tika).

### 4.6. Dokument usunięto ze źródła, ale nadal znajduje się w bazie

Zwykłe `index` dodaje i aktualizuje dokumenty, nie oznacza brakujących dokumentów jako nieaktywnych. W przypadku lokalnego źródła służy do tego `--sync`, pod warunkiem zakończenia pełnego skanu bez błędów.

**Uwaga:** synchronizuj kompletną lokalizację odpowiadającą danej parze `source` i `version`, a nie tylko pojedynczy plik wybrany z większej przestrzeni nazw. Program porównuje zbiór znalezionych URI z aktywnymi dokumentami tej pary. Zbyt wąski zakres może oznaczyć inne dokumenty jako nieaktywne.

Synchronizacja nie usuwa fizycznie rewizji z bazy. W trybach `web` i `sphinx` automatyczne dezaktywowanie brakujących zdalnych dokumentów jest wyłączone.

## 5. Wyszukiwanie i jakość wyników

### 5.1. Pusty wynik nie musi być błędem

```json
{
  "results": [],
  "truncated": false,
  "returned": 0
}
```

Sprawdź kolejno:

1. Czy `db stats` wskazuje aktywne dokumenty.
2. Czy `sources` zawiera właściwą parę `source` i `version`.
3. Czy znana fraza zwraca wynik w trybie `keyword`.
4. Czy po pominięciu filtrów pojawia się wynik.
5. Czy klient korzysta z właściwej bazy i właściwego serwera MCP.

Filtr `version` jest dowolnym tekstem, np. `1.0`, `rolling` lub `stable`. Brak filtra oznacza wyszukiwanie we wszystkich dostępnych wersjach, nie wybór najnowszej. Pusty tekst `""` jest konkretną wartością filtra, a nie jego usunięciem.

W narzędziu MCP pomiń `source` lub `version` albo przekaż `null`, aby wyłączyć odpowiedni filtr. W kliencie diagnostycznym użyj `/source *` oraz `/version *`.

### 5.2. Słowa kluczowe a znaczenie zapytania

Przykład z testów: dokument zawiera zdanie `The HDD pool uses RAIDZ2 redundancy.`, a użytkownik szuka `resilience against simultaneous drive failures`.

Pierwszy test:

```bash
mdocs_local search --mode keyword -- "RAIDZ2"
```

Drugi test:

```bash
mdocs_local search --mode keyword -- "resilience against simultaneous drive failures"
```

Drugie zapytanie może nie zwrócić właściwego dokumentu, ponieważ BM25 ocenia terminy występujące w indeksie. Nie tłumaczy zapytań ani nie rozpoznaje samodzielnie wszystkich synonimów.

W `mdocs 0.1.1` zapytanie pełnotekstowe jest dzielone na maksymalnie 64 terminy przed usunięciem powtórzeń. Terminy są łączone operatorem `OR`, a indeks używa tokenizera SQLite FTS5 `porter unicode61`.

Jeżeli szukasz składni polecenia zawierającej opcje rozpoczynające się od `--`, oddziel zapytanie od przełączników CLI:

```bash
mdocs_local search --mode keyword -- "--prune --all"
```

Cudzysłowy powłoki i separator `--` chronią argument przed interpretacją przez CLI. Nie włączają wyszukiwania dosłownego ciągu znaków w indeksie FTS5.

### 5.3. Zbyt wiele wyników z jednego dokumentu

Wynikiem wyszukiwania jest `chunk`, a nie unikatowy dokument. Jeden duży PDF może zająć kilka lub wszystkie pozycje w odpowiedzi.

- `doc_id` identyfikuje rewizję dokumentu.
- `chunk_id` identyfikuje fragment w bazie.
- `ordinal` wskazuje kolejność fragmentu w danej rewizji.

Program nie wykonuje automatycznego grupowania wyników według dokumentu ani deduplikacji treści pomiędzy przestrzeniami nazw czy wersjami. Zawęź zapytanie, użyj filtrów albo pogrupuj odpowiedzi po `doc_id` po stronie klienta.

### 5.4. Wynik jest mało trafny mimo działającego rerankingu

`score` jest wartością rankingową właściwą dla wybranej metody, nie uniwersalnym wskaźnikiem pewności. Nie porównuj bezpośrednio wartości z `bm25`, `rrf` i `rrf+rerank`.

W `mdocs 0.1.1` nie ma automatycznego minimalnego progu trafności odrzucającego słabe dopasowania wektorowe lub rerankingowe. Przy żądaniu `limit = 3` możesz otrzymać jeden bardzo trafny wynik i dwa mało trafne. Klient powinien sprawdzić treść, zamiast uznawać każdy wynik za poprawną odpowiedź.

Zwiększanie `candidate_k` nie gwarantuje lepszych wyników. Domyślna wartość to `40`.

```mermaid
flowchart LR
    A["BM25<br/>maks. k"] --> C["RRF<br/>maks. k"]
    B["Wektory<br/>maks. k"] --> C
    C --> D["Reranker<br/>maks. k"]
    D --> E["limit + budżet<br/>odpowiedzi"]
```

Diagram dotyczy udanego wyszukiwania hybrydowego z włączonym rerankingiem. `k = max(candidate_k, limit)`. Dla `candidate_k = 25` i `limit = 3` oba wyszukiwania mogą dostarczyć po maksymalnie 25 kandydatów, po połączeniu RRF pozostaje maksymalnie 25, a nie 50. Dopiero te fragmenty trafiają do rerankera, który ponownie ocenia ich kolejność. Klient otrzymuje do 3 wyników, dodatkowo ograniczonych budżetem odpowiedzi.

Przy zbyt dużej wartości rośnie koszt obliczeń i wielkość żądania do rerankera. Fizyczne limity liczby dokumentów oraz tokenów zależą od konkretnej usługi modelowej. Jeżeli reranking zakończy się błędem, program zachowa kolejność sprzed rerankingu.

Więcej: [Konfiguracja wyszukiwania](CONFIGURATION_pl.md#6-wyszukiwanie-i-dobór-parametrów).

## 6. Usługi embeddingowe, rerankingowe i TLS

### 6.1. Oczekiwano rrf+rerank, ale wynik zawiera bm25

Rzeczywisty komunikat z jednego z testów:

```text
WARNING mdocs.retrieval: Semantic retrieval unavailable (ConnectError); using BM25
```

Oznacza, że wyszukiwanie wektorowe zakończyło się wyjątkiem. Program kontynuuje z kandydatami BM25. Jeżeli zapytanie nie pasuje słownie do dokumentów, taka odpowiedź może być pusta.

W przypadku nieudanego rerankingu można zobaczyć również np.:

```text
WARNING mdocs.retrieval: Reranking unavailable (ConnectError); preserving rrf order
```

| Ustawienie / tryb | Zachowanie |
| --- | --- |
| `mode = "keyword"` | Brak połączeń z usługami modelowymi |
| `mode = "auto"`, `semantic = false` | Brak próby wyszukiwania wektorowego |
| `mode = "hybrid"` | Próba wyszukiwania wektorowego również przy `semantic = false` |
| `rerank = true` | Próba rerankingu dostępnych kandydatów w trybie `auto` lub `hybrid` |
| `rerank = false` | Brak rerankingu |

Zacznij od sprawdzenia `config show`, dostępności właściwych endpointów i obecności zgodnych embeddingów. Jeżeli tryb `keyword` działa, nie rozpoczynaj diagnostyki od odbudowy FTS5.

### 6.2. Rozdzielenie dwóch rodzajów uwierzytelniania

W środowisku z bramą LiteLLM mogą istnieć dwa niezależne połączenia wymagające klucza.

```mermaid
flowchart LR
    A["Klient"] -->|"Klucz klienta"| B["LiteLLM<br/>MCP REST"]
    B --> C["mdocs MCP"]
    C -->|"api_key / MDOCS_API_KEY"| D["Usługa embeddingowa<br/>lub rerankingowa"]
```

Pierwszy klucz umożliwia klientowi wywołanie narzędzia przez bramę. Drugi jest używany przez `mdocs` przy wywołaniach usług modelowych. Mogą pochodzić z tej samej bramy, ale pełnią różne role.

Jeżeli wywołanie przez LiteLLM zwraca `HTTP 401`, najpierw sprawdź `list_sources` przy użyciu tego samego adresu i klucza klienta. Narzędzie nie korzysta z modeli. Jeżeli ono również otrzymuje `401`, generowanie embeddingów nie jest właściwą metodą naprawy.

Jeżeli `list_sources` działa, a wyszukiwanie hybrydowe nie daje oczekiwanych wyników, przejdź do sprawdzania dostępu do endpointów modelowych.

W jednym z testów przyczyną błędu uwierzytelniania był niewidoczny znak kontrolny przeniesiony podczas kopiowania klucza. W razie wątpliwości pobierz klucz z zaufanego źródła i wprowadź ponownie, bez wyświetlania go w terminalu.

### 6.3. TLS i niedostępne usługi

Błąd `ConnectError` nie identyfikuje jednoznacznie przyczyny. Może wynikać z DNS, odmowy połączenia, izolacji ruchu wychodzącego lub problemu TLS.

Dla własnego CA użyj poprawnego pakietu certyfikatów zaufanych przez klienta. W `mdocs 0.1.1` parametr `ca_bundle` powoduje utworzenie kontekstu TLS z podanym plikiem jako źródłem certyfikatów zaufanych. Jeżeli aplikacja ma korzystać także z publicznych usług HTTPS, uwzględnij potrzebne publiczne CA w tym pakiecie.

Przykład TOML:

```toml
ca_bundle = "/data/ca-bundle.crt"
```

Sprawdź, czy plik istnieje i jest czytelny wewnątrz kontenera. Adres usługi musi odpowiadać nazwom zawartym w certyfikacie. Nie rozwiązuj problemu przez wyłączenie sprawdzania TLS (np. przez `curl -k`).

Przy ToolHive sprawdź profil ruchu wychodzącego. Adres nasłuchiwania proxy `--host` nie konfiguruje połączeń modelowych wykonywanych przez kontener. Profil `none` w opisanym wdrożeniu lokalnym nie dopuszczał połączeń do usług modelowych. Jeśli są potrzebne, użyj odpowiedniego profilu ze wskazanymi hostami i portami.

Szczegóły: [Wdrożenie](DEPLOYMENT_pl.md#62-dostęp-sieciowy-w-toolhive) i [Konfiguracja](CONFIGURATION_pl.md#5-usługi-opcjonalne-tls-i-klucz-api).

### 6.4. Bezpośredni test modelu embeddingowego i rerankera

Testy wykonaj z tego samego środowiska sieciowego, z którego aplikacja rzeczywiście łączy się z usługami. Do wykonania poniższych poleceń potrzebne są `curl`, `jq` i powłoka Bash. Przykładowy adres musi zostać zastąpiony rzeczywistym URL.

```bash
export EMBEDDING_URL="https://ai.example.invalid/v1/embeddings"
export RERANK_URL="https://ai.example.invalid/rerank"

read -rsp "Model API key: " MODEL_API_KEY
echo
```

`read -rsp` nie wyświetla wpisywanych znaków. Wprowadzony w ten sposób klucz nie pojawia się jako oddzielne polecenie w historii powłoki. Nie włączaj śledzenia poleceń przez `set -x` podczas testów. W środowisku współdzielonym pamiętaj, że rozwinięta wartość nagłówka może być widoczna w argumentach procesu.

Embedding:

```bash
curl -fsS --max-time 30 \
  --cacert /data/ca-bundle.crt \
  -X POST "$EMBEDDING_URL" \
  -H "Authorization: Bearer $MODEL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen3-Embedding-0.6b",
    "input": ["resilience against simultaneous drive failures"]
  }' | jq '{
    model,
    count: (.data | length),
    dimensions: (.data[0].embedding | length),
    error
  }'
```

Nazwy modeli i opcję `--cacert` dostosuj do własnego środowiska (jeżeli korzystasz z zaufanego publicznego CA i systemowego pakietu certyfikatów, można pominąć `--cacert`). Jeżeli usługa nie wymaga klucza, pomiń nagłówek `Authorization`.

Przykładowy wynik zgodny z przeprowadzonym testem:

```json
{
  "model": "Qwen3-Embedding-0.6b",
  "count": 1,
  "dimensions": 1024,
  "error": null
}
```

Reranking:

```bash
curl -fsS --max-time 30 \
  --cacert /data/ca-bundle.crt \
  -X POST "$RERANK_URL" \
  -H "Authorization: Bearer $MODEL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen3-Reranker-4b",
    "query": "resilience against simultaneous drive failures",
    "documents": [
      "The firewall controls network traffic.",
      "The HDD pool uses RAIDZ2 redundancy.",
      "Python is a programming language."
    ],
    "top_n": 3
  }' | jq '.results'
```

W przeprowadzonym teście najwyższą ocenę uzyskał dokument o `index = 1` (drugi element tablicy, dotyczący RAIDZ2). Dokładne wartości `relevance_score` zależą od modelu i jego konfiguracji.

Przy stosowaniu potoków z `jq` użyj `set -o pipefail` w Bash, aby błąd `curl` nie został zasłonięty przez kod wyjścia ostatniego procesu. Przy błędach HTTP pomiń `-f` i usuń filtrowanie przez `jq`, jeśli utrudnia odczyt komunikatu. Status `401` wskazuje zwykle na problem uwierzytelnienia, `403` może wskazywać na brak odpowiedniego dostępu, a `404` na niepoprawny adres lub nazwę modelu — interpretuj je razem z treścią odpowiedzi danej usługi.

```bash
unset MODEL_API_KEY
```

Udany test `curl` nie potwierdza jeszcze, że serwer MCP odczytał właśnie te ustawienia. Wykonaj następnie w kontenerze aplikacji test CLI `mdocs search --mode hybrid -- ...`, korzystając z faktycznego zapytania i filtrów. Na końcu powtórz identyczny test przez MCP.

### 6.5. Brak lub niezgodność zapisanych embeddingów

Samo włączenie `semantic = true` oraz ustawienie `embedding_url` i `embedding_model` nie tworzy wektorów.

Aby uzupełnić brakujące embeddingi dla aktywnych chunków:

```bash
podman run --rm \
  -v "$DATA_DIR:/data:z" \
  "$MDOCS_IMAGE" embed
```

Polecenie wymaga połączenia z ustawioną usługą embeddingową. Po późniejszym indeksowaniu możesz je powtórzyć albo użyć `--embed` w poleceniu `index`.

Wektory identyfikowane są na podstawie `model_key`, wyliczanego z pełnego adresu `embedding_url` i nazwy `embedding_model`. Wyszukiwanie sprawdza dodatkowo wymiar wektora.

| Zmiana | Skutek |
| --- | --- |
| Inna nazwa modelu embeddingowego | Potrzebne nowe embeddingi |
| Inny URL embeddingowy | Inny `model_key`, nawet jeżeli usługa używa tego samego modelu |
| Inne wagi modelu pod tą samą nazwą i URL | Program może nie rozpoznać zmiany; zmień alias lub URL i wygeneruj embeddingi pod nowym kluczem |
| Inny reranker | Przeliczanie embeddingów nie jest wymagane |

Równa liczba wymiarów nie gwarantuje zgodności wektorów dwóch modeli. `embed` uzupełnia brakujące rekordy dla danego klucza modelu, a nie automatycznie wszystkie już istniejące wektory.

Liczba `embeddings` z `db stats` obejmuje wszystkie zapisane rekordy, również dla nieaktywnych rewizji i innych kluczy modeli. Nie świadczy sama w sobie o kompletności wektorów dla aktualnej konfiguracji.

Więcej: [Baza danych](DATABASE_pl.md) i [Architektura](ARCHITECTURE_pl.md).

## 7. Połączenie MCP i integracja z klientami

### 7.1. Nie można połączyć się z serwerem

W przeprowadzonym teście klient diagnostyczny przy próbie nawiązania połączenia ze złym adresem zgłaszał:

```text
Connection or MCP error: unhandled errors in a TaskGroup (1 sub-exception)
```

Jest to ogólny komunikat biblioteki klienta, a nie precyzyjna diagnoza. Sprawdź najpierw adres i port.

```bash
podman ps
podman port mdocs-standalone
ss -ltn | grep ':8080'
```

Następnie użyj klienta z repozytorium:

```bash
uv run python examples/mcp_client.py 127.0.0.1:8080
```

Przy bezpośrednim wdrożeniu sieciowym wybierz adres rzeczywiście dostępny z miejsca działania klienta. Adres `127.0.0.1` zawsze odnosi się do lokalnej przestrzeni sieciowej procesu, który nawiązuje połączenie.

Nie myl następujących adresów:

| Przykład | Znaczenie |
| --- | --- |
| `http://127.0.0.1:8080/mcp` | Samodzielny serwer MCP dostępny lokalnie |
| `http://192.168.0.3:18088/mcp` | Przykładowy bezpośredni serwer w sieci prywatnej |
| `http://192.168.0.3:18087/mcp` | Przykładowy proxy ToolHive dla serwera MCP |
| `https://ai.example.invalid/mcp-rest/tools/call` | Interfejs REST bramy LiteLLM, nie natywny endpoint `mdocs` |

### 7.2. Serwer HTTP odpowiada, ale klient nadal nie działa

Transport `streamable-http` nie jest zwykłym API zwracającym dokument po dowolnym żądaniu GET. Do wywołania narzędzia MCP potrzebna jest właściwa sekwencja komunikacji protokołu, w tym inicjalizacja połączenia i żądanie wywołania narzędzia. Pojedynczy `curl` bez odpowiednich nagłówków i danych JSON-RPC nie potwierdza poprawności ani awarii całej integracji.

Do testu wykorzystaj klienta Python lub MCP Inspector z [Wdrożenia](DEPLOYMENT_pl.md#3-scenariusz-1--samodzielny-serwer-mcp).

Jeżeli odpowiedź bezpośredniego serwera informuje o niedozwolonym nagłówku HTTP:

| Komunikat | Co sprawdzić |
| --- | --- |
| `421 Invalid Host header` | Adres rzeczywiście używany w nagłówku `Host`, parametr `http_allowed_hosts` |
| `403 Invalid Origin header` | Nagłówek `Origin` klienta, parametr `http_allowed_origins` |
| `400 Invalid Content-Type header` | Format żądania i użyty transport MCP |

Komunikaty pochodzą z mechanizmu ochrony transportu HTTP w MCP SDK. Inne usługi pośredniczące mogą zwracać te same kody z innych przyczyn.

Dla klienta używającego adresu przykładowego `http://192.168.0.3:18088/mcp`:

```toml
http_allowed_hosts = ["192.168.0.3:18088"]
```

Jeśli klient używa nazwy DNS lub reverse proxy, sprawdź faktyczny nagłówek `Host`. `http_allowed_hosts` nie jest listą uprawnionych klientów. Nie rozszerzaj list do dowolnych wartości tylko po to, aby pozbyć się błędu.

### 7.3. Diagnostyka ToolHive

Jeżeli bezpośredni serwer działał, a zarządzany przez ToolHive nie działa, sprawdź:

```bash
thv list
thv logs mdocs
podman ps
ss -ltn | grep ':18087'
```

W scenariuszu `--transport stdio` aplikacja komunikuje się z ToolHive przez standardowe wejście i wyjście; proxy ToolHive wystawia klientowi `streamable-http`. Parametry nasłuchiwania samego `mdocs` nie ustawiają wówczas portu proxy.

W testowanej wersji ToolHive wyświetlany przez `thv list` adres zawierał `127.0.0.1`, mimo że proxy nasłuchiwało na konkretnym interfejsie sieciowym. Sprawdzenie przez `ss` i rzeczywiste połączenie klienta rozstrzygnęło, którego adresu używać.

Jeżeli uruchamiasz testowy klient przez ToolHive, najpierw nawiąż połączenie bez udziału LiteLLM. Dopiero po pozytywnym wyniku testuj integrację bramy.

### 7.4. Endpoint override is not approved by the administrator

Rzeczywisty komunikat narzędzia MCP:

```text
Error executing tool search_docs: endpoint override is not approved by the administrator
```

Serwer celowo odrzucił niezatwierdzoną wartość `embedding_endpoint` lub `rerank_endpoint`. Nie oznacza to, że domyślny endpoint jest uszkodzony.

Pomiń te argumenty (lub ustaw je na `null`), aby wykorzystać skonfigurowane usługi. Jeżeli administrator chce udostępnić dodatkowy zaufany endpoint, może skonfigurować odpowiednio `allowed_embedding_urls` lub `allowed_rerank_urls`.

Dozwolony adres nie gwarantuje zgodności modelu ani obecności wektorów w bazie. Ponieważ klucz API jest przekazywany do wybranego endpointu modelowego, dopuszczaj tylko zaufane usługi. Szczegóły: [Konfiguracja dostępu MCP](CONFIGURATION_pl.md#7-dostęp-do-serwera-mcp).

### 7.5. Model AI nie kończy zadania mimo poprawnych odpowiedzi MCP

`mdocs` udostępnia cztery narzędzia tylko do odczytu. Nie jest samodzielnym agentem i nie decyduje, jakie kolejne narzędzia wywołać.

Jeżeli model wykonał `search_docs`, otrzymał wyniki, a następnie zakończył odpowiedź bez odczytania dokumentów, sprawdź:

- czy klient umożliwia wielokrotne wywołania narzędzi w ramach jednego żądania użytkownika;
- czy model obsługuje wywołania narzędzi i czy zostały udostępnione wszystkie cztery operacje;
- czy pośrednicząca brama przekazuje wyniki narzędzi do kolejnego wywołania modelu;
- czy klient nie osiągnął własnego limitu iteracji, czasu lub kontekstu;
- czy prompt jasno wymaga pobrania treści, historii i zakończenia zadania.

Przykładowe żądanie `list_sources` z pustym obiektem `{}` jest prawidłowe: narzędzie listuje przestrzenie nazw i nie wymaga `query`. Nie jest to kolejne wyszukiwanie.

Przykładowy proces, jeżeli zadanie polega na porównaniu rewizji:

```mermaid
flowchart LR
    A["search_docs"] --> B["document_history<br/>doc_id"]
    B --> C["get_document<br/>aktualna rewizja"]
    B --> D["get_document<br/>poprzednia rewizja"]
    C --> E["Porównanie<br/>przez klienta / model"]
    D --> E
```

Model może wykonać powyższe operacje w innej kolejności. Jeżeli wszystkie odpowiedzi uzyskane przez prostego klienta MCP są prawidłowe, a klient AI zatrzymuje się przed zakończeniem zadania, problem nie musi pochodzić z serwera `mdocs`. Porównaj ślad wywołań narzędzi w klientach, a nie tylko końcową odpowiedź tekstową modelu.

## 8. Odczyt dokumentów i historia rewizji

### 8.1. Document not found

Próba pobrania nieistniejącej rewizji może zwrócić:

```text
Error executing tool get_document: document 9999999 not found
```

W tym przypadku odpowiedź MCP posiada `isError: true`. Sprawdź, czy do `get_document` przekazano właściwe `doc_id` z wyniku wyszukiwania, a nie `chunk_id` lub numer `ordinal`.

`doc_id` jest lokalnym identyfikatorem konkretnej rewizji w bazie. Nie musi odpowiadać identyfikatorowi z innego wdrożenia, nawet jeżeli oba zawierają ten sam dokument.

### 8.2. Odpowiedź jest niepełna lub pusta pomimo istniejącego dokumentu

Przykładowa odpowiedź może zawierać:

```json
{
  "truncated": true,
  "next_offset": 4,
  "next_char_offset": 120
}
```

To wyłącznie fragment przykładowej odpowiedzi, wskazujący miejsce kontynuacji. Oznacza, że klient ma ponowić odczyt **tej samej rewizji** z wartościami `offset = 4` i `char_offset = 120`.

```json
{
  "doc_id": 2,
  "offset": 4,
  "char_offset": 120,
  "max_chunks": 5
}
```

Podany `doc_id` jest przykładowy — w rzeczywistym wywołaniu użyj otrzymanego identyfikatora. `offset` oznacza ordinal chunka, a `char_offset` pozycję znaku w tym chunku.

Program ogranicza rozmiar odpowiedzi przez `max_output_tokens`. Pomimo nazwy jest to w tej wersji budżet rozmiaru serializowanego JSON w bajtach UTF-8, a nie liczba tokenów modelu LLM. Żądanie klienta nie może podnieść limitu powyżej wartości skonfigurowanej przez administratora.

```mermaid
flowchart LR
    A["get_document<br/>doc_id"] --> B{"truncated?"}
    B -->|false| C["Odczyt zakończony"]
    B -->|true| D["Odczytaj next_offset<br/>i next_char_offset"]
    D --> E["Ponów dla tego samego ID"]
    E --> B
```

Jeżeli budżet jest zbyt mały nawet dla metadanych dokumentu lub pierwszego chunka, narzędzie może zwrócić błąd. W takim przypadku sprawdź konfigurację `max_output_tokens`.

Dla `search_docs` nie ma analogicznego kursora kontynuacji odciętego snippetu — zawęź zapytanie lub pobierz właściwy fragment przez `get_document`. Dla `list_sources` i `document_history` kontynuacja wykorzystuje `next_offset`.

### 8.3. Nieaktywna rewizja nie pojawia się w wyszukiwaniu

To oczekiwane zachowanie. Zwykłe wyszukiwanie uwzględnia wyłącznie rekordy `active = 1`.

```json
{
  "revisions": [
    {"id": 96, "revision": 2, "active": 1},
    {"id": 95, "revision": 1, "active": 0}
  ]
}
```

Powyżej skrócony przykład z testu aktualizacji dokumentacji na żywo. Narzędzie `document_history` zwraca również daty pobrania rewizji oraz informacje o kontynuacji listy. Wyszukanie starego terminu nie zwróci nieaktywnego dokumentu, ale `get_document` z jego konkretnym ID nadal pozwoli na odczyt.

Zmiana `version` nie jest zmianą rewizji. Rewizje odnoszą się do tej samej kombinacji `source`, `uri` i `version`.

## 9. Baza SQLite

### 9.1. Serwer i CLI widzą inną liczbę dokumentów

Sprawdź montowania katalogów i wartość `db_path`. W przypadku braku oczekiwanej bazy inicjalizacja może utworzyć pustą bazę pod inną ścieżką. Dlatego poprawnie działające polecenie `db stats` z zerami nie jest dowodem, że dotychczasowe dane zostały utracone.

Do diagnostyki można wykorzystać obraz z narzędziami, otwierając plik w trybie odczytu:

```bash
podman run --rm -it --network none \
  --entrypoint sqlite3 \
  -v "$DATA_DIR:/data:ro,z" \
  "$MDOCS_TOOLS_IMAGE" \
  -readonly /data/mdocs.sqlite3
```

W sesji SQLite:

```sql
.databases
.tables
SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name;
SELECT source, version, COUNT(*) AS documents
FROM documents
WHERE active = 1
GROUP BY source, version;
.quit
```

Polecenia rozpoczynające się od kropki (np. `.tables`) są poleceniami klienta SQLite i nie wymagają średnika. Zapytania SQL wymagają średnika.

Jeżeli odczyt działającej bazy WAL z montowania `:ro` nie jest możliwy z powodu wymaganych plików pomocniczych, sprawdź bazę na spójnej kopii wykonanej poleceniem `db backup`.

### 9.2. Liczba chunków i embeddingów nie odpowiada liczbie dokumentów

W trakcie testów baza zawierała m.in.:

```json
{
  "active_documents": 92,
  "revisions": 94,
  "chunks": 363,
  "embeddings": 362
}
```

Nie jest to samo w sobie oznaka uszkodzenia.

- `active_documents` — liczba aktywnych rewizji dokumentów.
- `revisions` — liczba wszystkich zapisanych rewizji.
- `chunks` — liczba fragmentów wszystkich rewizji.
- `embeddings` — liczba rekordów wektorów dla wszystkich zapisanych kluczy modeli.

Istniejące nieaktywne rewizje, ich chunki oraz embeddingi pozostają w bazie. Aby ustalić kompletność wektorów lub rozmiar historii, wykorzystaj zapytania przedstawione w [Bazie danych](DATABASE_pl.md#7-przykładowe-zapytania-diagnostyczne).

### 9.3. Database is locked lub błąd zapisu

SQLite pracuje w trybie WAL. Aplikacja używa `busy_timeout = 30000` ms. Jednoczesny odczyt i administracyjna aktualizacja dokumentacji są przewidziane, ale kilka długotrwałych procesów zapisujących może konkurować o blokadę zapisu.

Sprawdź, czy:

- nie działają równocześnie inne procesy indeksujące lub administracyjne;
- katalog danych i pliki należą do właściwego użytkownika oraz mają odpowiednie prawa;
- system plików ma wolne miejsce i właściwie obsługuje mechanizmy blokowania SQLite;
- żaden z procesów nie usuwa ani nie przenosi plików bazy w czasie pracy.

Nie kasuj ręcznie plików `mdocs.sqlite3-wal` i `mdocs.sqlite3-shm`, aby usunąć blokadę. Mogą być niezbędne do poprawnego odczytu danych.

### 9.4. Kopia zapasowa, sprawdzanie spójności i odbudowa FTS5

Przed operacjami naprawczymi wykonaj kopię zapasową:

```bash
mdocs_local db backup /data/backup-before-repair.sqlite3
```

Wybierz nieistniejącą ścieżkę docelową. Polecenie odmawia nadpisania istniejącego pliku i korzysta z mechanizmu kopii zapasowej SQLite.

Na kopii można bezpieczniej przeprowadzić odczytowe sprawdzanie spójności:

```bash
podman run --rm --network none \
  --entrypoint sqlite3 \
  -v "$DATA_DIR:/data:ro,z" \
  "$MDOCS_TOOLS_IMAGE" \
  -readonly /data/backup-before-repair.sqlite3 'PRAGMA integrity_check;'
```

Oczekiwany wynik:

```text
ok
```

Jeśli stwierdzono problem z indeksem pełnotekstowym, a właściwe tabele SQLite są spójne, można rozważyć:

```bash
mdocs_local db rebuild
```

Polecenie odbudowuje indeks FTS5 na podstawie tabeli chunków. Nie naprawia dowolnego uszkodzenia SQLite, nie generuje embeddingów, nie usuwa dawnych rewizji i nie pobiera ponownie dokumentów.

Nie edytuj ręcznie tabel ani indeksu w celu naprawienia niepełnego wyniku wyszukiwania. W `mdocs 0.1.1` nie ma dedykowanego polecenia do fizycznego usunięcia całej przestrzeni nazw lub oczyszczenia historii.

Procedury kopii, odtwarzania i sprawdzania indeksu: [Baza danych](DATABASE_pl.md#8-kopia-zapasowa-i-odtwarzanie-danych).

## 10. Przygotowanie zgłoszenia błędu

Jeżeli problem nadal występuje, przygotuj możliwie mały, powtarzalny przykład:

- wersja z `mdocs --version`, system operacyjny i runtime kontenerowy;
- użyty transport MCP i informacja, czy pomiędzy klientem a serwerem znajduje się proxy;
- polecenie indeksowania lub argumenty wywołania narzędzia;
- zanonimizowany wynik `config show`, `db stats` i `sources`;
- oczekiwany wynik oraz rzeczywista odpowiedź i kod zakończenia;
- komunikaty z logów dotyczące tego samego testu;
- jeśli problem zależy od treści — mały, niepoufny dokument pozwalający go odtworzyć;
- dla problemów z usługami modelowymi — nazwa modelu, zanonimizowany URL i wynik testu zgodności API.

Nie dołączaj prywatnych certyfikatów z kluczami, kluczy API, kompletnych zrzutów infrastruktury, produkcyjnej bazy danych ani dokumentów zawierających informacje poufne. Sam zanonimizowany test lokalny jest często wystarczający.

## Dalsze informacje

- [Tutorial](TUTORIAL_pl.md) — praktyczne przykłady indeksowania.
- [CLI Reference](CLI-REFERENCE_pl.md) — parametry poleceń i kody zakończenia.
- [Konfiguracja](CONFIGURATION_pl.md) — ustawienia i ich pierwszeństwo.
- [Dokumentacja MCP](MCP-REFERENCE_pl.md) — schematy, błędy i stronnicowanie odpowiedzi.
- [Architektura](ARCHITECTURE_pl.md) — sposób działania wyszukiwania i ekstrakcji.
- [Baza danych](DATABASE_pl.md) — administracja SQLite i rewizje.
- [Wdrożenie](DEPLOYMENT_pl.md) — testy standalone, Open WebUI oraz ToolHive i LiteLLM.

[Powrót do README](../README_pl.md)
