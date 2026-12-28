[Powrót do README](../README_pl.md)

# Architektura programu — mdocs 0.1.0

Dokument opisuje wewnętrzne działanie `mdocs`: pobieranie i przetwarzanie dokumentacji, podział tekstu na chunki, zapis w SQLite, wyszukiwanie tekstowe i semantyczne oraz przekazywanie wyników klientom MCP.

Opis dotyczy implementacji `mdocs 0.1.0`, a nie funkcji planowanych w kolejnych wydaniach.

## Spis treści

- [1. Architektura logiczna](#1-architektura-logiczna)
- [2. Pobieranie i przetwarzanie dokumentów](#2-pobieranie-i-przetwarzanie-dokumentów)
- [3. Chunking](#3-chunking)
- [4. Identyfikacja dokumentu i rewizje](#4-identyfikacja-dokumentu-i-rewizje)
- [5. Przechowywanie danych i aktualizacja indeksu](#5-przechowywanie-danych-i-aktualizacja-indeksu)
- [6. Wyszukiwanie tekstowe](#6-wyszukiwanie-tekstowe)
- [7. Wyszukiwanie semantyczne](#7-wyszukiwanie-semantyczne)
- [8. Łączenie i ponowna ocena wyników](#8-łączenie-i-ponowna-ocena-wyników)
- [9. Interfejs MCP i budżet odpowiedzi](#9-interfejs-mcp-i-budżet-odpowiedzi)
- [10. Współbieżność i obsługa błędów](#10-współbieżność-i-obsługa-błędów)
- [11. Granice odpowiedzialności i bezpieczeństwo](#11-granice-odpowiedzialności-i-bezpieczeństwo)
- [12. Moduły programu](#12-moduły-programu)

## 1. Architektura logiczna

`mdocs` jest serwerem wyszukiwania dokumentacji, a nie modelem generującym odpowiedzi. Jego zadaniem jest dostarczenie klientowi odpowiednich fragmentów tekstu wraz z informacją o ich pochodzeniu.

Program rozdziela dwa rodzaje operacji:

- **Indeksowanie i administracja** — pobieranie dokumentacji, ekstrakcja tekstu, tworzenie chunków, zapisywanie rewizji, uzupełnianie embeddingów i konserwacja bazy. Operacje wykonuje administrator za pomocą CLI.
- **Odczyt i wyszukiwanie** — dostęp do zapisanej dokumentacji przez CLI lub narzędzia MCP. Oba interfejsy wykorzystują tę samą bibliotekę wyszukiwania.

```mermaid
flowchart LR
    A["Pliki lokalne / HTTP(S)<br/>Sphinx / archiwa"] --> B["Pobieranie<br/>i ekstrakcja"]
    T["Apache Tika<br/>(opcjonalnie)"] <--> B
    B --> C["Chunking"]
    C --> D[("SQLite<br/>dokumenty, chunki, FTS5, embeddingi")]
    D <--> E["Wyszukiwanie<br/>i odczyt"]
    E <--> F["CLI / MCP"]
    F <--> G["Klient AI"]
```

Apache Tika jest potrzebny do ekstrakcji dokumentów binarnych, ale nie do wyszukiwania zapisanej treści. Modele embeddingowe i rerankingowe są dodatkowymi usługami wykorzystywanymi w wyszukiwaniu, opisanymi w dalszej części dokumentu.

Minimalne środowisko może działać bez sieci, bez Apache Tika i bez jakiegokolwiek modelu AI: wystarczą lokalne dokumenty tekstowe oraz SQLite z FTS5.

### 1.1. Rozdzielenie procesów i danych

```mermaid
flowchart LR
    A["Administrator"] --> B["mdocs index / embed"]
    B --> D[("Wspólny katalog danych<br/>SQLite + WAL")]
    C["Klient MCP"] <--> E["mdocs serve"]
    D <--> E
    F["Administrator"] <--> G["mdocs search / get"]
    D <--> G
```

Indeksator i serwer MCP mogą działać w osobnych procesach lub kontenerach. Warunkiem współdzielenia indeksu jest dostęp do tego samego pliku bazy oraz plików pomocniczych SQLite w tym samym katalogu danych.

Serwer nie przechowuje całej dokumentacji w pamięci na stałe. Odczytuje dane z SQLite podczas obsługi żądań. Dzięki temu dokumenty zapisane przez oddzielny proces indeksowania są dostępne podczas kolejnych wyszukiwań bez restartowania serwera.

## 2. Pobieranie i przetwarzanie dokumentów

### 2.1. Wybór źródła

Punktem wejścia jest polecenie `mdocs index`. Źródło można podać bezpośrednio w CLI lub zdefiniować w tabeli `[[sources]]` pliku TOML.

Parametr `kind` określa sposób dotarcia do dokumentu, a nie jego format.

| Wartość `kind` | Sposób działania |
| --- | --- |
| `auto` | Wybiera `web` dla adresów rozpoczynających się od `http://` lub `https://`, w przeciwnym razie wybiera `local`. |
| `local` | Odczytuje plik albo rekurencyjnie skanuje katalog. |
| `web` | Pobiera zasób HTTP(S) i może odwiedzać odnośniki znalezione w dokumentach HTML. |
| `sphinx` | Odczytuje inventory Sphinx i wykorzystuje wskazane w nim strony oraz obiekty dokumentacji. |

Nie istnieje osobny typ `kind = "binary"` ani `kind = "https"`. Plik PDF może być zarówno dokumentem lokalnym, jak i zasobem pobieranym przez HTTP(S). Dopiero po uzyskaniu danych wybierana jest metoda ekstrakcji tekstu.

Bez podania lokalizacji polecenie `mdocs index` przechodzi kolejno przez źródła z konfiguracji. Opcjonalny argument `--source` ogranicza wówczas wybór do definicji o danej nazwie. W przypadku jawnej lokalizacji argument ten nadaje przestrzeń nazw nowemu indeksowanemu zasobowi.

### 2.2. Ekstrakcja tekstu

```mermaid
flowchart LR
    A["Dane wejściowe"] --> B{"Archiwum?"}
    B -->|Tak| C["Odczyt elementów<br/>bez wypakowywania na dysk"]
    B -->|Nie| D{"Format dokumentu"}
    C --> D
    D -->|Tekst / Markdown| E["Dekodowanie tekstu"]
    D -->|HTML| F["Ekstrakcja treści HTML"]
    D -->|Binarny| G["HTTP PUT do Apache Tika"]
    E --> H["Document<br/>URI, tytuł, tekst, typ Markdown"]
    F --> H
    G --> H
```

| Format | Przetwarzanie | Wynik |
| --- | --- | --- |
| TXT, Markdown i inne obsługiwane pliki tekstowe | Bezpośrednie dekodowanie UTF-8 (również z BOM) lub UTF-16 z BOM | Tekst dokumentu; dla Markdown zachowana struktura nagłówków. |
| HTML | Biblioteki Trafilatura i lxml | Wyodrębniona treść, zwykle przekonwertowana do Markdown. Jeżeli ekstrakcja Trafilatura nie daje treści, używany jest tekst z drzewa HTML po odrzuceniu wybranych elementów nawigacyjnych i technicznych. |
| PDF, DOCX, XLSX, PPTX i inne obsługiwane formaty binarne | Zewnętrzny serwer Apache Tika | Tekst zwrócony przez usługę jako `text/plain`. |
| ZIP i obsługiwane archiwa TAR | Odczyt poszczególnych obsługiwanych plików, następnie ich ekstrakcja zgodnie z formatem | Osobne dokumenty z URI zawierającymi ścieżkę elementu archiwum. |

Struktura pliku wejściowego nie zawsze jest zachowana. Na przykład w pliku XLSX Apache Tika może zwrócić wiersze z kolumnami oddzielonymi tabulatorami, ale `mdocs` nie identyfikuje komórek, nagłówków tabel ani relacji pomiędzy arkuszami. Nie zapewnia też zachowania granic stron PDF lub slajdów PPTX. Obsługa OCR, jeśli dostępna, zależy od konfiguracji zewnętrznego ekstraktora.

### 2.3. Źródła HTTP(S) i Sphinx

W trybie `web` program stosuje kolejkę adresów i przeszukuje strony poziomami (BFS). Limit `max_depth` określa głębokość podążania za odnośnikami, a `max_pages` ogranicza liczbę odwiedzanych adresów. `allowed_paths` ogranicza dopuszczalne ścieżki w obrębie tego samego schematu, hosta i portu. Zakres obowiązuje również przy przekierowaniach.

Sphinx udostępnia plik `objects.inv`, zawierający inwentarz obiektów dokumentacji, np. modułów, klas, funkcji i metod oraz odnośników do nich. To nie jest kopia całej dokumentacji.

```mermaid
flowchart LR
    A["objects.inv<br/>spis obiektów"] --> B["Adresy stron<br/>i kotwice HTML"]
    B --> C["Pobieranie<br/>stron HTML"]
    C --> D["Dokument całej strony"]
    B --> E["Powiązanie obiektu<br/>z kotwicą HTML"]
    C --> E
    E --> F{"Znaleziono treść?"}
    F -->|Tak| G["Dokument obiektu<br/>z treścią"]
    F -->|Nie| H["Dokument obiektu<br/>z metadanymi inventory"]
```

W trybie `sphinx` program obsługuje inventory w wersji 2, rozpakowuje jego zawartość skompresowaną przez zlib i kieruje adresy obiektów do kolejki na głębokości `0`. Zależnie od punktu wejścia zwykła strona początkowa również może znajdować się w kolejce. W trakcie pobierania obowiązują ograniczenia zakresu i liczby stron.

Po pobraniu HTML program próbuje odnaleźć element o identyfikatorze wskazanym przez kotwicę, np. `#pathlib.PurePath.joinpath`. W przypadku definicji typu `dt` dołącza treść następującego za nią elementu `dd`, jeśli istnieje. Jeżeli strona nie została pobrana lub kotwicy nie znaleziono, dokument obiektu może zawierać tylko metadane inventory i odnośnik.

W rezultacie jedna strona HTML może odpowiadać wielu dokumentom w SQLite: pełnemu tekstowi strony oraz wybranym obiektom. Te dokumenty mają różne URI. Limit `max_pages` dotyczy odwiedzanych adresów, a nie liczby utworzonych dokumentów.

Przydatność tej architektury potwierdził test dokumentacji Python `3.13`: w przestrzeni nazw `python-sphinx-test` zapisano 77 dokumentów, wśród nich osobny dokument metody `PurePath.joinpath` oraz dokument całej strony `pathlib.html`.

### 2.4. Archiwa i limity

Archiwum nie jest wypakowywane do katalogu roboczego. Program odczytuje zawartość elementów bezpośrednio z archiwum i nadaje im własne URI, np.:

```text
file:///archives/homelab.zip!/storage.txt
file:///archives/homelab.tar.gz!/storage.txt
```

Kontrolowane są liczba elementów (`max_archive_members`), łączny deklarowany rozmiar po rozpakowaniu (`max_archive_bytes`) oraz rozmiar wejścia i pojedynczego odczytywanego elementu (`max_download_bytes`). Program odrzuca m.in. niebezpieczne ścieżki i dowiązania symboliczne, a zagnieżdżone archiwa pomija.

Nie są to limity całkowitego zużycia pamięci. Szczegóły wartości konfiguracyjnych i zakres ich działania: [Konfiguracja](CONFIGURATION_pl.md).

## 3. Chunking

Chunk to fragment tekstu przygotowany podczas indeksowania, jeszcze przed pojawieniem się jakiegokolwiek zapytania. Stanowi podstawową jednostkę wyszukiwania tekstowego, wyszukiwania wektorowego oraz ponownej oceny trafności.

`mdocs 0.1.0` stosuje podział strukturalny dla Markdown i podział według długości tekstu. Nie wykorzystuje modelu AI do wybierania miejsc podziału.

### 3.1. Podział Markdown

Przykładowy dokument:

```markdown
# Wstęp

Opis dokumentacji.

# Rozdział 1

Opis rozdziału.

## Sekcja 1

Opis sekcji.

### Podsekcja 1

Szczegóły.

# Rozdział 2

Opis kolejnego rozdziału.
```

Przy domyślnym `chunk_chars = 3600` powstanie pięć chunków:

| `ordinal` | `heading` | Treść (w skrócie) |
| --- | --- | --- |
| `0` | Wstęp | Nagłówek i opis dokumentacji |
| `1` | Rozdział 1 | Nagłówek i opis rozdziału |
| `2` | Rozdział 1 / Sekcja 1 | Nagłówek i opis sekcji |
| `3` | Rozdział 1 / Sekcja 1 / Podsekcja 1 | Nagłówek i szczegóły |
| `4` | Rozdział 2 | Nagłówek i opis kolejnego rozdziału |

`ordinal` to numer kolejnego chunka w obrębie jednej rewizji dokumentu, liczony od `0`. `heading` zapisuje hierarchię nagłówków, a w treści pozostaje również odpowiedni wiersz nagłówka Markdown.

Rozpoznawane są nagłówki ATX od `#` do `######`. Każdy rozpoznany nagłówek rozpoczyna nową sekcję, niezależnie od poziomu zagnieżdżenia. Nagłówki wewnątrz rozpoznanych bloków kodu nie są traktowane jako początek sekcji. Nie jest to pełny parser standardu Markdown.

### 3.2. Podział długiej sekcji

```mermaid
flowchart LR
    A["Sekcja Markdown<br/>lub tekst dokumentu"] --> B{"Długość tekstu<br/>≤ chunk_chars?"}
    B -->|Tak| C["Zapis pozostałego<br/>tekstu jako chunk"]
    B -->|Nie| D["Szukaj końca wiersza<br/>w granicach limitu"]
    D --> E{"Granica w drugiej<br/>połowie limitu?"}
    E -->|Tak| F["Podziel tekst"]
    E -->|Nie| G["Szukaj spacji;<br/>w ostateczności tnij na limicie"]
    G --> F
    F --> H["Zapis chunka"]
    H -->|Pozostały tekst| B
```

Domyślny limit `chunk_chars` wynosi `3600` znaków, a nie tokenów. Długa sekcja jest dzielona na kolejne fragmenty, z preferencją dla końca wiersza lub spacji. Jeśli odpowiednia granica nie istnieje, tekst jest dzielony po osiągnięciu limitu. Początkowe i końcowe białe znaki fragmentów są usuwane.

Każdy fragment tej samej sekcji dziedziczy jej `heading`, lecz nie otrzymuje automatycznie kopii wiersza nagłówka w polu `text`. Chunki nie mają konfigurowalnego nakładania się treści (overlap). Podział nie gwarantuje zachowania całego bloku kodu, wiersza tabeli czy zdania w jednym fragmencie.

Zmiana `chunk_chars` nie modyfikuje zapisanych rekordów. Aby nowy limit zastosować do wcześniej zapisanych dokumentów, trzeba je ponownie zaindeksować. Jeżeli wynik podziału ulegnie zmianie, zostanie utworzona nowa rewizja.

## 4. Identyfikacja dokumentu i rewizje

Dokument logiczny jest identyfikowany przez kombinację trzech pól:

- `source` — przestrzeń nazw;
- `uri` — położenie dokumentu lub obiektu;
- `version` — dowolna tekstowa etykieta, pozwalająca np. rozróżnić wydania lub migawki dokumentacji.

W ramach tej kombinacji `revision` określa kolejną zapisaną rewizję. `doc_id` jest identyfikatorem konkretnej rewizji, a nie całej historii dokumentu.

```mermaid
flowchart LR
    A["homelab<br/>storage.txt"] --> B["version: 1.0"]
    A --> C["version: 2.0"]
    B --> D["revision: 1<br/>active: 0<br/>doc_id: 1"]
    B --> E["revision: 2<br/>active: 1<br/>doc_id: 91"]
    C --> F["revision: 1<br/>active: 1<br/>doc_id: 92"]
```

Diagram wykorzystuje identyfikatory z testu lokalnego. Wersje `1.0` i `2.0` są niezależne i obie mogą zawierać aktywne dokumenty. Przy wyszukiwaniu bez filtra `version` program może zwrócić wyniki z obu wersji. Nie interpretuje etykiet jako liczb i nie wybiera automatycznie najnowszego wydania.

### 4.1. Ponowne indeksowanie

Podczas indeksowania obliczany jest skrót SHA-256 z tytułu dokumentu, wyodrębnionego tekstu i wyniku podziału na chunki. Program porównuje go z najnowszą rewizją o tym samym `source`, `uri` i `version`.

```mermaid
flowchart LR
    A["Dokument po ekstrakcji<br/>i chunkingu"] --> B{"Istnieje<br/>rewizja?"}
    B -->|Nie| C["Nowy dokument<br/>revision = 1"]
    B -->|Tak| D{"Identyczny<br/>skrót?"}
    D -->|Nie| E["Dezaktywuj poprzednią<br/>i zapisz nową rewizję"]
    D -->|Tak| F{"active = 1?"}
    F -->|Tak| G["Odśwież metadane<br/>unchanged"]
    F -->|Nie| H["Przywróć aktywność<br/>added"]
```

Zmiana czasu modyfikacji pliku sama w sobie nie powoduje powstania nowej rewizji. Decyduje zawartość skrótu. Program nie wyszukuje identycznej treści globalnie ani w starszych rewizjach. Powrót do treści sprzed kilku zmian spowoduje więc zapis kolejnej rewizji, jeżeli treść różni się od najnowszej.

### 4.2. Synchronizacja źródła

Opcja `--sync` pozwala oznaczyć jako nieaktywne dokumenty, których nie odnaleziono podczas kompletnego skanowania lokalnego źródła. Nie usuwa ich fizycznie z bazy.

Synchronizacja obejmuje całą kombinację `source` i `version`, dlatego uruchomienie jej na pojedynczym pliku zamiast na całym wcześniej indeksowanym katalogu może dezaktywować pozostałe dokumenty tej samej przestrzeni nazw i wersji.

W przypadku niekompletnego skanowania lokalnego lub źródeł zdalnych dezaktywacja brakujących dokumentów nie jest wykonywana.

## 5. Przechowywanie danych i aktualizacja indeksu

SQLite przechowuje wszystkie elementy potrzebne do wyszukiwania. Nie jest wymagana osobna baza wektorowa ani oddzielna usługa wyszukiwania pełnotekstowego.

```mermaid
erDiagram
    documents ||--o{ chunks : zawiera
    chunks ||--o{ embeddings : posiada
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
        int chunk_id PK, FK
        string model_key PK
        int dim
        blob vector
    }
```

Diagram przedstawia główne relacje, a nie pełny schemat kolumn. Obok tych tabel istnieją indeks pełnotekstowy `chunks_fts`, jego wewnętrzne tabele pomocnicze oraz `schema_version`.

### 5.1. Indeks FTS5

FTS5 jest modułem SQLite do wyszukiwania pełnotekstowego. Wirtualna tabela `chunks_fts` wykorzystuje `chunks` jako zewnętrzne źródło treści. Wyzwalacze SQLite (triggers) automatycznie aktualizują indeks po dodaniu, zmianie lub fizycznym usunięciu chunka.

Zmiana `documents.active` nie usuwa tekstu z FTS5. Wyszukiwanie dołącza tabelę `documents` i ogranicza wyniki do aktywnych rewizji. Historyczne chunki pozostają częścią indeksu i mogą wpływać na statystyki częstości słów wykorzystywane przez BM25.

### 5.2. Dostęp do zapisanych dokumentów

Wyszukiwanie operuje tylko na aktywnych rewizjach (`active = 1`). Odczyt konkretnego dokumentu przez `doc_id` oraz historia rewizji mogą obejmować również rekordy nieaktywne.

SQLite przechowuje tekst po ekstrakcji i chunkingu, a nie kompletną kopię oryginalnego pliku PDF, dokumentu Office czy strony HTML. Baza nie jest archiwum umożliwiającym odtworzenie oryginalnego dokumentu wraz z formatowaniem i obrazami.

Szczegółowy schemat, przykłady SQL oraz administracja: [Baza danych](DATABASE_pl.md).

## 6. Wyszukiwanie tekstowe

Wyszukiwanie słów wykorzystuje SQLite FTS5 i algorytm BM25. Nie wymaga połączenia z usługą zewnętrzną.

```mermaid
flowchart LR
    A["Zapytanie"] --> B["Podział na słowa<br/>i połączenie OR"]
    B --> C["SQLite FTS5"]
    D["Filtry: active,<br/>source, version"] --> C
    C --> E["Ranking BM25"]
    E --> F["Najlepsze k chunków"]
```

Zapytanie jest dzielone na ciągi znaków alfanumerycznych Unicode. Program bierze maksymalnie pierwsze `64` wystąpienia słów, usuwa powtórzenia i buduje zapytanie FTS5, łącząc słowa operatorem `OR`. Do odczytu trafiają wyłącznie chunki należące do wybranego zakresu aktywnych dokumentów.

Przykład:

```text
Zapytanie: PurePath.joinpath
Zapytanie FTS5: "PurePath" OR "joinpath"
```

Podobnie zapytanie `--prune --all` jest analizowane jako dwa słowa, a nie dosłowny ciąg znaków. W CLI bezpieczna forma przekazania takiego zapytania to:

```bash
mdocs search --mode keyword -- "--prune --all"
```

Separator `--` kończy interpretację opcji CLI. Nie zmienia zasad wyszukiwania FTS5.

Indeks używa tokenizera `porter unicode61`, który m.in. rozpoznaje słowa Unicode i stosuje angielską redukcję wyrazów do tematu. Nie jest specjalistycznym analizatorem języka polskiego.

### 6.1. Ocena BM25

BM25 ocenia trafność na podstawie m.in. częstości wystąpień wyszukiwanych słów i długości fragmentu. W `mdocs 0.1.0` pola indeksu mają różne wagi:

| Pole | Waga |
| --- | --- |
| `title` | `3.0` |
| `heading` | `2.0` |
| `text` | `1.0` |

Dzięki temu wystąpienie słowa w tytule lub nagłówku ma większe znaczenie niż samo wystąpienie w tekście, przy pozostałych porównywalnych warunkach.

SQLite zwraca rangę BM25 z odwróconym znakiem względem typowej interpretacji algorytmu. Program zmienia znak tej wartości na potrzeby odpowiedzi, aby większy `score` odpowiadał lepszej pozycji. Nie jest to prawdopodobieństwo ani procent trafności.

## 7. Wyszukiwanie semantyczne

Embedding to wektor liczb reprezentujący treść tekstu w przestrzeni danego modelu. Pozwala wyszukiwać fragmenty podobne znaczeniowo, nawet jeśli nie zawierają tych samych słów co zapytanie.

### 7.1. Tworzenie embeddingów dokumentów

```mermaid
flowchart LR
    A[("SQLite<br/>aktywne chunki")] --> B["Wybierz brakujące wektory<br/>dla model_key"]
    B --> C["title + heading + text<br/>partia embedding_batch"]
    C --> D["Model embeddingowy"]
    D --> E["Sprawdzenie i normalizacja<br/>wektorów"]
    E --> F[("SQLite<br/>embeddings")]
    F -.->|Następna partia| B
```

Polecenie `mdocs embed` albo opcja `mdocs index --embed` uruchamia uzupełnianie brakujących embeddingów dla wszystkich aktywnych chunków w bazie, dla aktualnego endpointu i modelu. Operacja nie ogranicza się do bieżącego indeksowanego źródła.

Model otrzymuje połączenie tytułu, nagłówka i pełnego tekstu każdego chunka. Domyślna wielkość partii `embedding_batch` wynosi `16`. Program sprawdza poprawność liczby i indeksów zwróconych wektorów, wymiar, skończoność wartości i niezerową normę, a następnie normalizuje wektory.

W SQLite wektor jest zapisywany jako `BLOB` zawierający liczby `float32` w kolejności little-endian. Przy wymiarze `1024` (jak w testowanym modelu `Qwen3-Embedding-0.6b`) sam wektor zajmuje `4096` bajtów, bez narzutu tabeli i indeksów.

Włączenie `semantic = true` samo w sobie nie tworzy embeddingów. Zwykłe `mdocs index` nie generuje ich automatycznie.

### 7.2. Zgodność modelu

Zapisany wektor jest powiązany z `chunk_id` oraz `model_key`. Klucz jest skrótem SHA-256 pełnego adresu `embedding_url` i nazwy `embedding_model`, oddzielonych znakiem NUL.

- Zmiana adresu lub nazwy modelu tworzy inny klucz. Należy uzupełnić embeddingi dla nowej konfiguracji.
- Wektory poprzedniego modelu pozostają zapisane w bazie.
- Równy wymiar wektorów nie wystarcza do zapewnienia zgodności ich znaczenia.
- Zmiana wag modelu pod tą samą nazwą i adresem nie zmienia klucza. Program nie wykrywa takiej podmiany automatycznie. Samo ponowne wykonanie `mdocs embed` nie zastąpi już istniejących wektorów przypisanych do tego samego klucza. Bezpiecznym rozwiązaniem jest użycie osobnej nazwy modelu lub ponowne przygotowanie indeksu embeddingów w kontrolowanym zakresie.

### 7.3. Porównanie zapytania z zapisanymi wektorami

```mermaid
flowchart LR
    A["Zapytanie"] --> B["Model embeddingowy"]
    B --> C["Wektor zapytania"]
    D[("SQLite<br/>aktywne embeddingi")] --> E["Filtr model_key,<br/>wymiaru, source i version"]
    E --> F["Podobieństwo cosinusowe<br/>iloczyn skalarny"]
    C --> F
    F --> G["Najlepsze k chunków"]
```

Każde wyszukiwanie semantyczne wymaga uzyskania wektora zapytania. Nawet przy komplecie embeddingów dokumentów w bazie nie można wykonać tej operacji bez działającego endpointu embeddingowego.

Program pobiera pasujące wektory partiami po `256` rekordów i porównuje je za pomocą NumPy. Ponieważ wektory są znormalizowane, ich iloczyn skalarny odpowiada podobieństwu cosinusowemu z dokładnością reprezentacji zmiennoprzecinkowej.

Nie jest wykorzystywany indeks ANN (Approximate Nearest Neighbor). Program przegląda wszystkie wektory w wybranym zakresie, a w pamięci utrzymuje m.in. bieżącą partię i kopiec najlepszych kandydatów. Koszt obliczeń rośnie wraz z liczbą kwalifikujących się embeddingów i ich wymiarem. Ograniczanie wyszukiwania przez `source` i `version` może zmniejszać ten koszt.

## 8. Łączenie i ponowna ocena wyników

### 8.1. Przepływ wyszukiwania

```mermaid
flowchart LR
    A["Zapytanie"] --> B["BM25<br/>maks. k kandydatów"]
    A --> C{"Tryb hybrydowy?"}
    C -->|Tak| D["Wyszukiwanie wektorowe<br/>maks. k kandydatów"]
    B --> E["RRF<br/>jeśli są wyniki wektorowe"]
    D --> E
    B -->|Bez wyników wektorowych| F["Lista BM25"]
    E --> G["Lista do k kandydatów"]
    F --> G
    G --> H{"Reranking aktywny<br/>i tryb ≠ keyword?"}
    H -->|Tak| I["Model rerankingowy"]
    H -->|Nie| J["Wybór do limit wyników"]
    I --> J
    J --> K["Budżet odpowiedzi"]
```

Wyszukiwanie tekstowe jest wykonywane zawsze. Wyszukiwanie wektorowe jest wykonywane dodatkowo dla `mode = "hybrid"` lub dla `mode = "auto"`, jeśli ustawiono `semantic = true`. W trybie `keyword` nie ma wywołań usług modelowych.

### 8.2. RRF — Reciprocal Rank Fusion

BM25 i podobieństwo wektorowe mają różne skale. Zamiast dodawać ich wartości bezpośrednio, program łączy pozycje w obu rankingach za pomocą RRF:

```text
RRF = suma 1 / (60 + pozycja w rankingu)
```

Pozycje są liczone od `1` w każdej liście, a stała `60` jest zaszyta w implementacji. Jeżeli ten sam chunk występuje w obu listach, jego dwa składniki są sumowane. Chunki wspólne są rozpoznawane przez `chunk_id`, a nie przez podobieństwo treści.

Po połączeniu list program zachowuje maksymalnie `k` kandydatów. Dwa różne chunki zawierające ten sam tekst mogą pozostać w wynikach (np. po indeksowaniu tej samej dokumentacji w różnych przestrzeniach nazw).

### 8.3. Reranking

Model embeddingowy tworzy reprezentacje tekstów do porównania, natomiast reranker otrzymuje bezpośrednio zapytanie i tekst wybranych chunków. Ocenia ich trafność względem zapytania.

Reranker nie modyfikuje zapisanych embeddingów i nie wymaga ich ponownego obliczania przy zmianie modelu rerankingowego.

Program wysyła do usługi rerankingowej zapytanie, pełną treść wybranych chunków (pole `text`), nazwę modelu oraz `top_n` równy liczbie przekazanych kandydatów. Wyniki są sortowane według zwróconego `relevance_score`. Usługa może zwrócić mniej pozycji, niż otrzymała.

Liczba kandydatów do każdego wyszukiwania jest wyznaczana jako:

```text
k = max(candidate_k, limit)
```

Przykład: przy `candidate_k = 25` i `limit = 3` obie metody wyszukiwania mogą zwrócić po 25 chunków. RRF może połączyć do 50 różnych chunków, ale do rerankera trafia maksymalnie 25 z nich. Klient otrzyma maksymalnie 3 wyniki. Jeżeli ustawiony `limit` jest większy niż `candidate_k`, program używa większej wartości jako `k`.

Nie istnieje automatyczne dopasowanie liczby kandydatów do limitów tokenów konkretnego modelu rerankingowego. Dobór parametrów opisuje [Konfiguracja — candidate_k i limit wyników](CONFIGURATION_pl.md#63-candidate_k-i-limit-wyników).

### 8.4. Znaczenie metody i oceny

| `method` | Źródło kolejności i wartości `score` |
| --- | --- |
| `bm25` | Ranking tekstowy BM25 |
| `rrf` | RRF, gdy wyszukiwanie wektorowe zwróciło kandydatów |
| `bm25+rerank` | Ocena rerankera na kandydatach BM25 |
| `rrf+rerank` | Ocena rerankera na kandydatach RRF |

Dla metod zakończonych `+rerank` wartość `score` pochodzi z rerankera, a nie z sumowania oceny rerankera i RRF. Nie należy porównywać bezpośrednio wartości liczbowych zwracanych przez różne metody ani traktować ich jako prawdopodobieństwa.

## 9. Interfejs MCP i budżet odpowiedzi

Serwer wykorzystuje oficjalny Python SDK MCP i klasę FastMCP. Udostępnia cztery narzędzia: `list_sources`, `search_docs`, `get_document` i `document_history`. CLI wykorzystuje tę samą bibliotekę wyszukiwania i odczytu.

```mermaid
sequenceDiagram
    participant K as Klient AI / MCP
    participant M as mdocs
    participant D as SQLite
    K->>M: search_docs(query, source, version)
    M->>D: Wyszukaj aktywne chunki
    D-->>M: Kandydaci
    M-->>K: Metadane, snippet, doc_id, ordinal
    K->>M: get_document(doc_id, offset)
    M->>D: Odczytaj zapisaną rewizję
    D-->>M: Tekst chunków
    M-->>K: Treść i informacje o stronnicowaniu
```

Diagram przedstawia minimalną ścieżkę odszukania i odczytu fragmentu. W trybie hybrydowym dochodzą wywołania odpowiednich usług modelowych przed zwróceniem wyników wyszukiwania.

`snippet` jest skrótem treści utworzonym na potrzeby odpowiedzi wyszukiwania. Dla wyników FTS5 zawiera zwykle wyróżnione słowa w nawiasach kwadratowych. Dla wyników wektorowych bez odpowiednika FTS5 jest to początkowy fragment tekstu chunka. Pełny tekst można odczytać przez `get_document`.

Parametr `max_output_tokens` ogranicza rozmiar danych odpowiedzi, ale jego nazwa jest umowna: w implementacji `mdocs 0.1.0` rozmiar jest liczony w bajtach zwartego JSON zakodowanego w UTF-8. Nie jest to licznik tokenów konkretnego modelu ani limit całej wiadomości MCP wraz z obudową protokołu.

W razie przekroczenia budżetu program może skrócić `snippet` lub zwrócić mniej wyników. Odczyt dokumentu obsługuje stronnicowanie na poziomie chunków i znaków w obrębie chunka, co pozwala klientowi pobrać kolejną część tekstu przy następnym wywołaniu.

Szczegółowe argumenty, struktury odpowiedzi i transporty: [Dokumentacja MCP](MCP-REFERENCE_pl.md).

## 10. Współbieżność i obsługa błędów

### 10.1. Aktualizacja podczas pracy serwera

SQLite jest inicjalizowany w trybie WAL (Write-Ahead Logging). Każda zapisywana rewizja dokumentu wraz z jej chunkami jest zapisywana w jednej transakcji. Wyzwalacze FTS5 aktualizują indeks jako część tej samej transakcji.

```mermaid
sequenceDiagram
    participant I as Indeksator
    participant D as SQLite (WAL)
    participant S as Serwer MCP
    I->>D: BEGIN IMMEDIATE
    I->>D: Dezaktywuj starą rewizję
    I->>D: Zapisz nową rewizję i chunki
    S->>D: Wyszukiwanie przed COMMIT
    D-->>S: Ostatni zatwierdzony stan
    I->>D: COMMIT
    S->>D: Nowe wyszukiwanie
    D-->>S: Nowa aktywna rewizja
```

WAL pozwala na równoczesny odczyt i zapis, ale SQLite nadal dopuszcza tylko jednego aktywnego zapisującego. `mdocs` ustawia czas oczekiwania na blokadę na `30000` ms.

Transakcja obejmuje jeden dokument, a nie całe skanowanie wszystkich źródeł. W trakcie indeksowania klient może widzieć część dokumentów już zaktualizowanych i część jeszcze nieprzetworzonych. Wyszukiwanie tekstowe, wektorowe i kolejne strony odczytu także nie korzystają z jednej wspólnej transakcji obejmującej wszystkie żądania klienta.

Zalecane jest uruchamianie jednego zadania administracyjnego indeksującego w danym zakresie naraz. Konkurencyjne skanowania z `--sync` mogą mieć różne listy odnalezionych plików.

### 10.2. Błędy usług zewnętrznych

```mermaid
flowchart LR
    A["Wyszukiwanie"] --> B["BM25"]
    B --> C{"Próba semantyczna<br/>zwraca kandydatów?"}
    C -->|Tak| D["RRF"]
    C -->|Nie / błąd / wyłączona| E["BM25"]
    D --> F{"Reranking<br/>włączony i są wyniki?"}
    E --> F
    F -->|Nie| G["Zachowaj bieżącą listę"]
    F -->|Tak| H{"Reranking<br/>udany?"}
    H -->|Tak| I["Zwróć bm25+rerank<br/>lub rrf+rerank"]
    H -->|Nie| G
```

| Awaria | Zachowanie programu |
| --- | --- |
| Niedostępny serwer dokumentacji | Błąd pobierania, raport indeksowania niekompletny. Już zapisane dokumenty pozostają w bazie. |
| Niedostępny Apache Tika | Nieudana ekstrakcja wymagającego tej usługi dokumentu. Inne dokumenty mogą zostać przetworzone. |
| Niedostępny endpoint embeddingowy w trakcie `mdocs embed` | Operacja uzupełniania kończy się błędem; wcześniej zapisane partie wektorów pozostają w bazie. |
| Niedostępny endpoint embeddingowy podczas wyszukiwania | Pozostaje lista BM25. Jeżeli reranking jest włączony i dostępny, nadal może ocenić kandydatów BM25. |
| Niedostępny endpoint rerankingowy | Zachowana zostaje kolejność BM25 lub RRF. |

Wyszukiwanie może zakończyć się poprawną, pustą listą, jeżeli nie odnaleziono dopasowań. Gdy wyszukiwanie semantyczne jest niedostępne i żadne słowo zapytania nie znajduje dopasowania w FTS5, mechanizm awaryjny BM25 również może dać pusty wynik.

Nie wszystkie błędy są obsługiwane jako przejście na alternatywną metodę. Na przykład nieprawidłowe zapytanie, błąd bazy lub niezgodna wersja schematu mogą zakończyć całe wywołanie błędem.

## 11. Granice odpowiedzialności i bezpieczeństwo

```mermaid
flowchart LR
    A["Administrator<br/>CLI i konfiguracja"] --> B["Zaufany proces mdocs"]
    C["Klient MCP"] -->|Narzędzia odczytu| B
    B <--> D[("SQLite")]
    B -->|Indeksowanie| E["Źródła dokumentacji<br/>i Apache Tika"]
    B -->|Tekst / zapytanie| F["Usługi embeddingowe<br/>i rerankingowe"]
```

- Klient MCP nie ma narzędzi do indeksowania, zmiany konfiguracji ani wykonywania dowolnych instrukcji SQL. Może jednak odczytać nieaktywne rewizje po identyfikatorze.
- `source` i `version` są filtrami wyszukiwania, a nie mechanizmem autoryzacji lub izolacji danych pomiędzy użytkownikami.
- Zmiana adresu usługi modelowej przez klienta MCP jest możliwa tylko wtedy, gdy adres jest równy skonfigurowanemu endpointowi lub znajduje się na odpowiedniej liście `allowed_embedding_urls` / `allowed_rerank_urls`. Mechanizm nie sprawdza zgodności faktycznie działającego modelu z zapisanymi wektorami.
- Podczas uzupełniania embeddingów treść chunków jest przekazywana do endpointu embeddingowego. Podczas wyszukiwania przekazywane jest do niego zapytanie, a do rerankera również tekst kandydatów. Dokument binarny jest przekazywany do Apache Tika w postaci danych wejściowych. Należy używać zaufanych usług.
- `api_key` konfiguruje wspólny klucz wychodzących żądań do usług embeddingowych i rerankingowych. Nie jest kluczem chroniącym dostęp do MCP i nie jest używany do uwierzytelniania w Apache Tika.
- Ograniczenia hostów i originów transportu HTTP służą m.in. ochronie przed DNS rebindingiem. Nie zastępują uwierzytelniania, autoryzacji ani zabezpieczeń sieciowych.
- Treść dokumentów jest niezaufanym materiałem referencyjnym. Serwer informuje o tym klientów MCP w instrukcjach, ale nie jest w stanie samodzielnie zagwarantować odporności klienta AI na instrukcje osadzone w dokumentacji (prompt injection).

`mdocs` może bezpośrednio komunikować się z usługami modelowymi zgodnymi z wymaganymi formatami API. LiteLLM jako brama AI jest rozwiązaniem opcjonalnym; ToolHive również nie jest warunkiem lokalnego działania programu.

Więcej: [Konfiguracja](CONFIGURATION_pl.md), [Wdrożenie](DEPLOYMENT_pl.md).

## 12. Moduły programu

Kod źródłowy programu znajduje się w katalogu `src/mdocs/`.

| Moduł | Odpowiedzialność |
| --- | --- |
| `cli.py` | Polecenia administracyjne, argumenty CLI, uruchamianie serwera i zwracanie wyników. |
| `config.py` | Model konfiguracji, wczytywanie TOML i zmiennych środowiskowych, sprawdzanie parametrów. |
| `ingest.py` | Pobieranie plików, obsługa HTTP(S), Sphinx, archiwów i ekstrakcji tekstu przez Tika. |
| `chunking.py` | Podział treści dokumentu na fragmenty z uwzględnieniem nagłówków Markdown. |
| `db.py` | Inicjalizacja SQLite, schemat, zapis dokumentów i rewizji, wyzwalacze FTS5, statystyki, kopia zapasowa i odbudowa FTS5. |
| `retrieval.py` | BM25, embeddingi, podobieństwo wektorów, RRF, reranking, budżet odpowiedzi i odczyt chunków. |
| `server.py` | Definicje narzędzi MCP, ich argumentów, ograniczeń i konfiguracji FastMCP. |

```mermaid
flowchart LR
    A["cli.py"] --> B["ingest.py"]
    A --> C["retrieval.py"]
    A --> D["server.py"]
    B --> E["chunking.py"]
    B --> F["db.py"]
    D --> C
    D --> F
    C --> F
    G["config.py"] -.-> A
    G -.-> B
    G -.-> C
    G -.-> D
```

Diagram pokazuje główne zależności logiczne, nie wszystkie importy Pythona.

Opis poleceń: [Dokumentacja CLI](CLI-REFERENCE_pl.md). Zakres przeprowadzonych testów: [Dokumentacja testów](VALIDATION_pl.md). Ograniczenia i planowane rozszerzenia: [Mapa rozwoju](ROADMAP_pl.md).

---

[Powrót do README](../README_pl.md)
