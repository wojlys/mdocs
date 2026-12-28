[Powrót do README](../README_pl.md)

# Mapa rozwoju — mdocs

Dokument przedstawia znane ograniczenia `mdocs 0.1.0` i możliwe kierunki dalszego rozwoju. Nie jest opisem funkcji dostępnych w aktualnej wersji ani harmonogramem wydań.

Trzy zadania dotyczące autoryzacji usług zewnętrznych zostały wskazane do realizacji. Pozostałe rozszerzenia są propozycjami do rozważenia.

## Spis treści

- [1. Założenia dalszego rozwoju](#1-założenia-dalszego-rozwoju)
- [2. Autoryzacja usług zewnętrznych](#2-autoryzacja-usług-zewnętrznych)
- [3. Wyszukiwanie i trafność wyników](#3-wyszukiwanie-i-trafność-wyników)
- [4. Podział i ekstrakcja dokumentów](#4-podział-i-ekstrakcja-dokumentów)
- [5. Indeksowanie źródeł](#5-indeksowanie-źródeł)
- [6. Zarządzanie bazą danych](#6-zarządzanie-bazą-danych)
- [7. Protokół MCP i klienci](#7-protokół-mcp-i-klienci)
- [8. Wdrożenie i jakość oprogramowania](#8-wdrożenie-i-jakość-oprogramowania)
- [9. Proponowana kolejność prac](#9-proponowana-kolejność-prac)

## 1. Założenia dalszego rozwoju

Rozwój aplikacji powinien zachować jej podstawowe założenia:

- lokalna baza SQLite, bez konieczności instalacji osobnego serwera bazodanowego;
- wyszukiwanie słów kluczowych bez dostępu do modeli AI;
- opcjonalna ekstrakcja przez Apache Tika oraz opcjonalne wyszukiwanie semantyczne i reranking;
- dowolne tekstowe wartości `source` i `version`, niezależne od systemu wersjonowania aplikacji;
- historia rewizji i możliwość cytowania fragmentów dokumentów;
- operacje administracyjne wykonywane przez CLI, a narzędzia MCP przeznaczone do odczytu;
- możliwość aktualizowania indeksu podczas pracy serwera MCP.

Rozszerzenia nie powinny wymuszać zmiany sposobu wdrożenia na użytkownikach korzystających wyłącznie z lokalnej dokumentacji.

## 2. Autoryzacja usług zewnętrznych

### 2.1. Stan w wersji 0.1.0

| Usługa      | Adres konfiguracyjny | Klucz API                                 |
| ----------- | -------------------- | ----------------------------------------- |
| Apache Tika | `tika_url`           | Brak dedykowanej konfiguracji autoryzacji |
| Embeddingi  | `embedding_url`      | Wspólny `api_key` lub `MDOCS_API_KEY`     |
| Reranking   | `rerank_url`         | Wspólny `api_key` lub `MDOCS_API_KEY`     |

Wspólny klucz jest wygodny, gdy oba modele są dostępne przez jedną bramę AI, ale utrudnia korzystanie z usług chronionych niezależnymi kluczami. Parametr `ca_bundle` dotyczy zaufania do certyfikatów TLS, a nie autoryzacji usług.

### 2.2. Zadania wskazane do realizacji

- [ ] **Autoryzacja Apache Tika** — możliwość skonfigurowania klucza API lub innego uzgodnionego mechanizmu autoryzacji, jeżeli usługa ekstrakcji jest chroniona np. przez bramę HTTP.
- [ ] **Osobny klucz API dla embeddingów** — możliwość skonfigurowania danych uwierzytelniających niezależnie od rerankera.
- [ ] **Osobny klucz API dla rerankera** — możliwość skonfigurowania danych uwierzytelniających niezależnie od modelu embeddingowego.

Docelowy podział odpowiedzialności:

```mermaid
flowchart LR
    M["mdocs"] --> T["Apache Tika<br/>Autoryzacja ekstrakcji"]
    M --> E["Model embeddingowy<br/>Osobny klucz API"]
    M --> R["Reranker<br/>Osobny klucz API"]
```

Nie oznacza to konieczności utrzymywania trzech fizycznie odrębnych serwerów. Wszystkie usługi mogą nadal korzystać z jednej bramy.

### 2.3. Proponowane zasady implementacji

- Niezależne dane uwierzytelniające dla każdej usługi, konfigurowalne przez TOML oraz odpowiadające mu zmienne środowiskowe.
- Zachowanie możliwości pracy bez kluczy API oraz jednoznaczne określenie zasad zgodności ze wspólnym `api_key`.
- Jednoznaczne zachowanie, gdy zmienna środowiskowa istnieje, ale zawiera pustą wartość.
- Maskowanie kluczy w `config show` oraz brak ich wartości w logach, komunikatach diagnostycznych i odpowiedziach MCP.
- Powiązanie danych uwierzytelniających z właściwą usługą i adresem. Zatwierdzenie alternatywnego adresu w `allowed_embedding_urls` lub `allowed_rerank_urls` nie powinno samo w sobie oznaczać zgody na przekazanie mu klucza innej usługi.

Sprawdzenie implementacji powinno objąć poprawne wywołania wszystkich trzech usług, brak autoryzacji, nieprawidłowe klucze i użycie alternatywnych adresów.

Szczegóły obecnych ustawień: [Konfiguracja](CONFIGURATION_pl.md).

## 3. Wyszukiwanie i trafność wyników

| Propozycja                   | Obecne ograniczenie                                                                          |
| ---------------------------- | -------------------------------------------------------------------------------------------- |
| Wyszukiwanie dosłowne        | Tryb `keyword` dzieli zapytanie na słowa; nie gwarantuje dopasowania dokładnej składni       |
| Grupowanie wyników           | Kilka chunków jednego dokumentu może zająć znaczną część listy wyników                       |
| Próg trafności               | Nie ma konfigurowalnego minimalnego progu trafności                                          |
| Niezależne limity kandydatów | `candidate_k` jest wykorzystywane przez oba mechanizmy wyszukiwania i połączenie ich wyników |

### 3.1. Wyszukiwanie dosłowne

Przy wyszukiwaniu dokumentacji technicznej znaki takie jak `--`, `_`, `.` i `/` mają znaczenie. W obecnym trybie `keyword` zapytanie o `--max-output-tokens` nie wymaga wystąpienia całego przełącznika w takiej postaci.

Warto dodać tryb wyszukiwania dosłownego, umożliwiający dopasowanie nazw parametrów CLI, ścieżek, identyfikatorów błędów oraz fragmentów kodu z zachowaniem znaków specjalnych.

Do ustalenia pozostaje uwzględnianie wielkości liter, białych znaków oraz sposób łączenia dopasowań dosłownych z rankingiem. Nowy tryb nie powinien zmieniać dotychczasowego zachowania trybów `keyword`, `hybrid` i `auto`.

### 3.2. Grupowanie i deduplikacja wyników

Przy dużych dokumentach i dokumentacji Sphinx wiele trafień może dotyczyć tej samej strony, tego samego modułu lub sąsiadujących chunków.

Proponowane jest opcjonalne grupowanie wyników według dokumentu i ograniczenie liczby niemal identycznych fragmentów. Powinny pozostać dostępne oryginalne identyfikatory dokumentów, `ordinal`, `source`, `version` i odnośniki do treści.

Nie należy utożsamiać tego mechanizmu z fizyczną deduplikacją danych pomiędzy przestrzeniami nazw. Identyczny dokument w dwóch różnych przestrzeniach może być świadomie indeksowany jako część dwóch zbiorów dokumentacji. Wartości `version` pozostają dowolnymi etykietami, a nie liczbami służącymi do automatycznego wyboru najnowszej wersji.

### 3.3. Próg trafności i ograniczenia modeli

Obecnie `limit` określa maksymalną liczbę wyników, a nie minimalny poziom ich trafności. Wyszukiwanie semantyczne może zwrócić również słabo powiązane fragmenty.

Ewentualny próg trafności powinien uwzględniać metodę rankingu. Wartości `score` z BM25, RRF i różnych rerankerów nie są bezpośrednio porównywalne.

Warto rozważyć niezależne limity kandydatów dla BM25, wyszukiwania wektorowego oraz rerankera. W `mdocs 0.1.0` liczba kandydatów jest wyznaczana przez `max(candidate_k, limit)`, a połączenie obu list ograniczane jest do tej samej liczby przed rerankingiem. Rzeczywista liczba trafień może być mniejsza.

Przyszła konfiguracja powinna pozwolić dostosować liczbę fragmentów przekazywanych rerankerowi do ograniczeń jego API i modelu, z jednoznacznym raportowaniem przyjętego limitu oraz zachowania w razie błędu usługi.

## 4. Podział i ekstrakcja dokumentów

### 4.1. Indywidualna konfiguracja chunkingu

Parametr `chunk_chars` jest obecnie wspólny dla indeksowanych źródeł. Dokument Markdown jest dzielony z uwzględnieniem nagłówków, natomiast aplikacja nie udostępnia indywidualnych ustawień rozmiaru, nakładania się fragmentów ani głębokości sekcji dla każdego źródła.

Proponowane rozszerzenia:

- konfiguracja rozmiaru chunka dla poszczególnych przestrzeni nazw lub definicji źródeł;
- opcjonalne nakładanie się sąsiednich fragmentów (overlap);
- określenie minimalnej wielkości chunka i głębokości uwzględnianych nagłówków;
- zachowanie spójności bloków kodu, list i tabel tam, gdzie format wejściowy na to pozwala.

Zmiana polityki chunkingu powinna wiązać się z kontrolowanym ponownym indeksowaniem wybranych źródeł i uzupełnieniem brakujących embeddingów dla nowych aktywnych chunków. Identyfikatory i treść zachowanych rewizji nie powinny być nadpisywane.

### 4.2. Struktura dokumentów binarnych

Apache Tika pozwala wydobywać tekst z wielu formatów bez użycia modelu AI. Nie gwarantuje jednak zachowania oryginalnego układu dokumentu.

Możliwe rozszerzenia obejmują:

- lepsze rozpoznawanie tabel, bloków kodu i podziału na sekcje;
- wykorzystanie numerów stron, nazw arkuszy i numerów slajdów, jeżeli ekstraktor dostarcza te informacje;
- sprawdzenie obsługi skanowanych dokumentów PDF z wykorzystaniem opcjonalnego OCR.

Celem jest uzyskanie fragmentów przydatnych do wyszukiwania oraz precyzyjniejszego cytowania źródeł, a nie odtwarzanie pełnego wyglądu pliku wejściowego.

## 5. Indeksowanie źródeł

### 5.1. Odkrywanie zakresu dokumentacji webowej i Sphinx

Obecnie administrator określa punkt początkowy indeksowania i, w razie potrzeby, dopuszczalne ścieżki `allowed_paths` oraz limity skanowania. Automatyczne proponowanie zakresów nie jest dostępne.

Warto rozważyć tryb rozpoznawania źródła, który przed indeksowaniem przedstawia wykryte prefiksy adresów, dostępność Sphinx Inventory, potencjalny zakres dokumentacji i powody pomijania zasobów. Automatycznie wykryte prefiksy nie powinny rozszerzać zakresu indeksowania bez decyzji administratora.

### 5.2. Kontrolowana synchronizacja zdalnych źródeł

W wersji `0.1.0` opcja `--sync` może oznaczyć brakujące dokumenty jako nieaktywne po zakończonym kompletnym skanowaniu lokalnego źródła. Usuwanie na podstawie skanowania zdalnego jest celowo wyłączone, ponieważ crawler nie może zagwarantować kompletności wyników.

Przed rozszerzeniem tej funkcji na zdalne źródła należy opracować mechanizm wiarygodnego stwierdzania kompletności ich zawartości. Brak dokumentu w odpowiedzi zdalnego serwera nie powinien automatycznie powodować dezaktywacji jego ostatniej poprawnej rewizji.

Dodatkowe propozycje:

- obsługa `robots.txt` i czytelne raportowanie ograniczeń dostępu;
- pobieranie warunkowe na podstawie znaczników HTTP, jeżeli serwer je udostępnia;
- dokładniejsze raportowanie pominiętych adresów, przekierowań i przyczyn niekompletnego skanowania.

### 5.3. Archiwa

Zagnieżdżone archiwa nie są automatycznie rozwijane. Ewentualna obsługa wielopoziomowych archiwów powinna zachować istniejące zabezpieczenia ścieżek oraz limity rozmiarów i liczby elementów.

Należy uwzględnić łączny zakres rozpakowywania wszystkich poziomów. Samo zastosowanie ograniczeń oddzielnie do każdego archiwum nie chroni przed nadmiernym zużyciem zasobów.

## 6. Zarządzanie bazą danych

### 6.1. Usuwanie przestrzeni nazw i czyszczenie historii

Historia rewizji jest zachowywana w bazie bez automatycznego czyszczenia. Nie istnieje dedykowane polecenie administracyjne pozwalające usunąć całą przestrzeń nazw lub ograniczyć historię rewizji.

Proponowane funkcje:

- usuwanie danych w zakresie wskazanego `source` i opcjonalnie `version`;
- czyszczenie nieaktywnych rewizji według jawnej polityki retencji;
- podgląd planowanych zmian bez ich wykonywania (tryb dry-run);
- raportowanie liczby dokumentów, chunków i embeddingów objętych operacją.

Implementacja powinna zachowywać spójność indeksu FTS5, powiązań rekordów oraz wektorów. Operacje nieodwracalnego usuwania danych powinny wymagać świadomej decyzji administratora i być poprzedzone kopią zapasową.

Należy odróżnić usunięcie danych od dezaktywowania dokumentu przez `--sync`, które zachowuje jego historię.

### 6.2. Zarządzanie embeddingami

Identyfikator modelu embeddingowego używany w bazie zależy obecnie od `embedding_url` oraz `embedding_model`. W trakcie wyszukiwania sprawdzana jest także zgodność wymiarów wektorów.

Zmiana modelu lub jego wersji po stronie dostawcy, bez zmiany adresu i nazwy skonfigurowanych w aplikacji, może pozostać niewykryta. Jednakowy wymiar wektorów nie gwarantuje ich zgodności.

Warto rozważyć:

- możliwość jawnego oznaczenia generacji lub wersji modelu embeddingowego;
- wymuszenie ponownego obliczenia wektorów dla wybranego zbioru danych;
- usuwanie niepotrzebnych generacji embeddingów z zachowaniem pozostałych danych;
- raportowanie liczby aktywnych chunków bez wektorów dla wybranego modelu.

Zmiana rerankera sama w sobie nie wymaga przeliczania zapisanych embeddingów, ponieważ reranker ocenia otrzymane fragmenty niezależnie od sposobu utworzenia ich wektorów.

### 6.3. Skalowanie wyszukiwania wektorowego

Wersja `0.1.0` przeszukuje wektory w partiach, wykonując skanowanie liniowe pasujących rekordów w SQLite. Liczba porównań wzrasta wraz z liczbą wektorów w przeszukiwanym zakresie.

Przed wyborem specjalizowanego indeksu ANN (Approximate Nearest Neighbour — przybliżone wyszukiwanie najbliższych wektorów) należy zmierzyć czas wyszukiwania, zużycie pamięci i wpływ na trafność na zbiorach o różnych rozmiarach.

Jeżeli wyniki pomiarów uzasadnią zmianę, indeks ANN może stanowić opcjonalny mechanizm przyspieszający wyszukiwanie. Nie powinien wymuszać zastąpienia SQLite zewnętrzną bazą wektorową we wszystkich wdrożeniach.

Szczegóły istniejącej struktury danych: [Baza danych](DATABASE_pl.md).

## 7. Protokół MCP i klienci

### 7.1. Uwierzytelnianie i dostęp do przestrzeni nazw

`mdocs 0.1.0` nie zapewnia wbudowanego uwierzytelniania klientów HTTP ani rozdzielania ich uprawnień według `source`. Listy `http_allowed_hosts` i `http_allowed_origins` stanowią element ochrony transportu, ale nie identyfikują użytkowników.

Możliwe kierunki rozwoju to opcjonalne uwierzytelnianie i kontrola dostępu do przestrzeni nazw. Wdrożenia korzystające z zewnętrznej bramy powinny zachować możliwość zarządzania dostępem na poziomie tej bramy.

Jeżeli zostanie wprowadzona autoryzacja przestrzeni nazw, musi obejmować wszystkie narzędzia:

| Narzędzie MCP      | Zakres kontroli                                                         |
| ------------------ | ----------------------------------------------------------------------- |
| `list_sources`     | Widoczność przestrzeni nazw i wersji                                    |
| `search_docs`      | Wyszukiwanie wyłącznie w dozwolonych źródłach                           |
| `get_document`     | Odczyt rewizji tylko z dozwolonego źródła, również przy znanym `doc_id` |
| `document_history` | Dostęp do historii wyłącznie uprawnionych dokumentów                    |

Filtry wyszukiwania nie powinny zastępować sprawdzania uprawnień. Nadal nie przewiduje się udostępniania operacji indeksowania ani usuwania dokumentów jako narzędzi MCP.

### 7.2. Limity odpowiedzi i stronnicowanie

Parametr `max_output_tokens` w obecnej wersji ogranicza rozmiar zwartej odpowiedzi JSON mierzonej w bajtach UTF-8. Nie określa liczby tokenów konkretnego modelu językowego.

Można rozważyć jednoznaczniejsze nazewnictwo tego parametru z zachowaniem zgodności dotychczasowego API lub opcjonalne liczenie tokenów na podstawie wskazanego tokenizera.

Narzędzia `list_sources`, `document_history` i `get_document` obsługują stronnicowanie. `search_docs` ogranicza liczbę wyników za pośrednictwem `limit` i budżetu odpowiedzi, ale nie udostępnia mechanizmu pobierania kolejnych stron wyników.

Ewentualne stronnicowanie wyszukiwania musi uwzględniać zmianę aktywnych rewizji pomiędzy żądaniami oraz zachowanie kolejności rankingu.

### 7.3. Diagnostyka integracji

Warto rozszerzyć raportowanie faktycznie wybranej metody wyszukiwania, użytych limitów, dostępności usług zewnętrznych i powodów przejścia na metodę zastępczą. Komunikaty nie powinny zawierać kluczy API ani niepotrzebnie ujawniać treści zapytań i dokumentów.

Przykładowy klient `examples/mcp_client.py` może otrzymać bardziej szczegółowy opis błędów połączenia i protokołu, w tym błędów zagnieżdżonych w grupach wyjątków.

Sposób prowadzenia wieloetapowych wywołań narzędzi przez model językowy zależy także od klienta MCP i konfiguracji modelu. Nie jest funkcją samego serwera `mdocs`.

Szczegóły aktualnego API: [Narzędzia MCP](MCP-REFERENCE_pl.md).

## 8. Wdrożenie i jakość oprogramowania

### 8.1. Przygotowanie dystrybucji

Przed publikacją repozytorium i kolejnych wersji należy sprawdzić, czy:

- domyślne wartości, przykładowe pliki konfiguracyjne i manifesty nie odwołują się do prywatnego środowiska autora; adresy usług opcjonalnych użytkownik podaje zgodnie ze swoim wdrożeniem;
- żadne klucze API, dane osobowe i dokumenty testowe zawierające dane prywatne nie są częścią dystrybucji;
- obrazy budowane z `Containerfile` i `Containerfile-tools` oraz środowisko przygotowywane przez `uv sync` odpowiadają opisowi w dokumentacji;
- obie wersje językowe dokumentacji opisują te same funkcje, wartości domyślne i ograniczenia.

### 8.2. Dalsze testy

| Obszar                | Zakres prac                                                                                             |
| --------------------- | ------------------------------------------------------------------------------------------------------- |
| Zgodność konfiguracji | Migracja bazy i konfiguracji z poprzednich wersji oraz sprawdzanie priorytetów CLI, ENV i TOML          |
| Wyszukiwanie          | Testy trafności, czasów odpowiedzi i wyników dla zbiorów o różnej wielkości                             |
| Modele                | Różne usługi, limity zapytań, błędna autoryzacja i niezgodne embeddingi                                 |
| Baza danych           | Współbieżny odczyt i zapis, odtwarzanie po przerwaniu operacji oraz odzyskiwanie z kopii zapasowej      |
| Indeksowanie          | Dokumenty o różnych formatach, duże archiwa, niekompletne źródła i błędy ekstrakcji                     |
| MCP                   | Zgodność klientów, błędne żądania, kontrola transportu oraz aktualizacja indeksu podczas pracy serwera  |
| Dystrybucja           | Uruchomienie procesów CI na docelowych wykonawcach i sprawdzenie dodatkowych środowisk uruchomieniowych |

Lista nie oznacza, że wszystkie te scenariusze zostały już sprawdzone. Zakres dotychczasowych testów oraz ich wyniki opisano w [Dokumentacji testów](VALIDATION_pl.md).

## 9. Proponowana kolejność prac

Poniższe grupy są propozycją organizacji dalszych prac, a nie harmonogramem wydań.

| Etap                    | Zakres                                                              | Kryterium zakończenia                                                        |
| ----------------------- | ------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| 1 — Dystrybucja         | Przegląd konfiguracji i materiałów publikowanych wraz z aplikacją   | Brak danych prywatnych i zależności od konkretnego środowiska testowego      |
| 2 — Integracja usług    | Autoryzacja Tika oraz osobne klucze API dla embeddingów i rerankera | Niezależna autoryzacja usług, sprawdzenie konfiguracji i przypadków błędnych |
| 3 — Jakość wyszukiwania | Wyszukiwanie dosłowne, grupowanie wyników, limity i progi trafności | Testy regresji oraz porównanie rezultatów na dokumentacji technicznej        |
| 4 — Cykl życia danych   | Chunking, zarządzanie embeddingami, retencja i usuwanie danych      | Zachowanie spójności bazy oraz możliwość kontrolowanej migracji              |
| 5 — Rozszerzenia        | Indeksowanie webowe, kontrola dostępu, skalowanie i diagnostyka     | Testy funkcjonalne i pomiary uzasadniające wprowadzenie funkcji              |

```mermaid
flowchart LR
    A["Przygotowanie<br/>dystrybucji"] --> B["Integracja<br/>usług"]
    B --> C["Jakość<br/>wyszukiwania"]
    B --> D["Cykl życia<br/>danych"]
    C --> E["Testy i ocena<br/>rozszerzeń"]
    D --> E
```

Poszczególne zadania mogą być realizowane niezależnie, jeżeli nie wymagają wcześniejszych zmian w konfiguracji lub strukturze danych.

## Więcej informacji

- [Architektura](ARCHITECTURE_pl.md) — aktualne mechanizmy działania aplikacji.
- [Konfiguracja](CONFIGURATION_pl.md) — dostępne parametry i ich wartości.
- [Baza danych](DATABASE_pl.md) — struktura indeksu, rewizje i utrzymanie.
- [Wdrożenie](DEPLOYMENT_pl.md) — sprawdzone scenariusze integracji.
- [Dokumentacja testów](VALIDATION_pl.md) — zakres wykonanych testów i dalsze sprawdzanie poprawności.

[Powrót do README](../README_pl.md)
