[Powrót do README](../README_pl.md)

# Wdrożenie — mdocs 0.1.0

Ten dokument przedstawia trzy sprawdzone scenariusze uruchomienia programu `mdocs`: samodzielny serwer MCP, bezpośrednią integrację z Open WebUI oraz wdrożenie zarządzane przez ToolHive z bramą LiteLLM. Każdy scenariusz korzysta z tego samego obrazu kontenera i tej samej struktury danych.

Nie potrzebujesz modelu AI, Apache Tika ani zewnętrznej bazy wektorowej, żeby uruchomić podstawowy serwer MCP i przeszukiwać dokumenty tekstowe.

## Spis treści

- [1. Wybór scenariusza](#1-wybór-scenariusza)
- [2. Przygotowanie środowiska](#2-przygotowanie-środowiska)
- [3. Scenariusz 1 — samodzielny serwer MCP](#3-scenariusz-1--samodzielny-serwer-mcp)
- [4. Scenariusz 2 — integracja z Open WebUI](#4-scenariusz-2--integracja-z-open-webui)
- [5. Scenariusz 3 — ToolHive i LiteLLM](#5-scenariusz-3--toolhive-i-litellm)
- [6. Opcjonalne wyszukiwanie semantyczne i reranking](#6-opcjonalne-wyszukiwanie-semantyczne-i-reranking)
- [7. Aktualizacja dokumentacji podczas pracy serwera](#7-aktualizacja-dokumentacji-podczas-pracy-serwera)
- [8. Podsumowanie i dalsze informacje](#8-podsumowanie-i-dalsze-informacje)

## 1. Wybór scenariusza

| Scenariusz | Dodatkowe komponenty | Transport | Zastosowanie |
| --- | --- | --- | --- |
| Samodzielny serwer MCP | Klient Python lub MCP Inspector | Streamable HTTP | Pierwsze uruchomienie, diagnostyka, własne aplikacje |
| Integracja z Open WebUI | Open WebUI i model obsługujący wywołania narzędzi | Streamable HTTP | Korzystanie z dokumentacji w rozmowie z modelem |
| ToolHive i LiteLLM | ToolHive, LiteLLM, klient MCP | STDIO, następnie Streamable HTTP przez proxy ToolHive | Zarządzanie serwerami MCP i scentralizowany dostęp przez bramę AI |

```mermaid
flowchart LR
    A["Własny klient<br/>lub Inspector"] -->|HTTP| D["mdocs<br/>samodzielny"]
    B["Open WebUI<br/>+ LLM"] -->|HTTP| D
    C["Klient AI"] --> E["LiteLLM"]
    E -->|HTTP| F["ToolHive"]
    F -->|STDIO| G["mdocs"]
    D --> H[("SQLite")]
    G --> I[("SQLite")]
```

Dwa wystąpienia programu `mdocs` na diagramie przedstawiają alternatywne warianty wdrożenia. Nie trzeba uruchamiać obu. Każda instancja może korzystać z własnego katalogu danych; współdzielenie katalogu jest świadomą decyzją administratora.

Wszystkie scenariusze można rozszerzyć o ekstrakcję dokumentów binarnych przez Apache Tika, embeddingi lub reranking. Opisane dalej przykłady nie wymagają uruchomienia wszystkich usług naraz.

### 1.1. Środowisko testowe

Przykłady zostały zweryfikowane w środowisku Linux z rootless Podman, dwoma hostami w prywatnej sieci i działającymi usługami opcjonalnymi.

| Komponent | Zastosowanie w testach |
| --- | --- |
| Host A | Podman, obraz `mdocs:0.1.0`, opcjonalnie ToolHive |
| Host B | Open WebUI, dostęp do modelu językowego, opcjonalnie LiteLLM i Apache Tika |
| `127.0.0.1:8080` | Pierwszy test lokalny na hoście A |
| `192.168.0.3:18088` | Przykładowy adres bezpośredniego serwera MCP dla Open WebUI |
| `192.168.0.3:18087` | Przykładowy adres proxy ToolHive |

Do testów wykorzystano ToolHive `0.80.0`, LiteLLM `1.115.0` oraz Apache Tika Server `3.4.0`. W innych wersjach interfejsy administracyjne i opcje narzędzi zewnętrznych mogą się różnić. Dwa podane adresy prywatne odpowiadają niezależnym przykładom, a nie wymaganiom dotyczącym adresacji.

> **Ważne:** bezpośredni HTTP programu `mdocs 0.1.0` nie zapewnia uwierzytelniania klientów. Przykład lokalny używa adresu loopback, a przykłady między hostami — zaufanego środowiska testowego. Prywatny adres IP nie stanowi mechanizmu autoryzacji. Nie udostępniaj niezabezpieczonego serwera publicznie. Konfiguracja routingu, firewalla, reverse proxy, uwierzytelniania i szyfrowania dostępu klientów wykracza poza zakres tego dokumentu.

## 2. Przygotowanie środowiska

Poniższe czynności wykonaj raz. Jeśli masz już zbudowany obraz i przygotowany katalog danych, przejdź do wybranego scenariusza.

W przykładach używamy Bash i rootless Podman. Polecenia wykonuj jako użytkownik, który będzie zarządzał kontenerami. Do samego działania serwera nie potrzebujesz uprawnień administratora systemu.

### 2.1. Budowanie obrazu

W głównym katalogu repozytorium:

```bash
export MDOCS_IMAGE=localhost/mdocs:0.1.0

podman build -f Containerfile -t "$MDOCS_IMAGE" .

podman run --rm --network none "$MDOCS_IMAGE" --version
```

Oczekiwany wynik:

```text
0.1.0
```

Program jest uruchamiany wewnątrz kontenera jako użytkownik `mdocs` o UID i GID równych `10001`. Domyślny entrypoint to `mdocs`, więc po nazwie obrazu podajemy bezpośrednio polecenia programu, np. `config init` albo `serve`.

Repozytorium przewiduje również wariant diagnostyczny `Containerfile-tools`, zawierający m.in. narzędzia `curl`, `jq`, `sqlite3` i `strace`, zachowujący ten sam entrypoint:

```bash
export MDOCS_TOOLS_IMAGE=localhost/mdocs-tools:0.1.0
podman build -f Containerfile-tools -t "$MDOCS_TOOLS_IMAGE" .
```

To wariant opcjonalny. Nie instaluj narzędzi diagnostycznych w działającym kontenerze tylko po to, aby wykonywać zwykłe zapytania MCP.

### 2.2. Katalogi i uprawnienia

Przygotuj trwały katalog bazy i konfiguracji oraz osobny katalog dokumentów przeznaczonych do indeksowania:

```bash
export DATA_DIR="$HOME/mdocs/data"
export DOCS_DIR="$HOME/mdocs/docs"

mkdir -p "$DATA_DIR" "$DOCS_DIR"
podman unshare chown 10001:10001 "$DATA_DIR"
```

W rootless Podman użytkownik hosta jest przy domyślnym mapowaniu widoczny jako UID `0` wewnątrz kontenera, natomiast aplikacja działa z UID `10001`. Utworzony przez użytkownika hosta katalog z prawami `755` nie jest zatem automatycznie zapisywalny przez aplikację. Polecenie `podman unshare chown` przygotowuje właściwego właściciela katalogu danych w przestrzeni użytkowników Podmana.

Sprawdzenie:

```bash
podman unshare stat -c '%n | UID=%u GID=%g | permissions=%a' "$DATA_DIR"
```

Przykładowy wynik:

```text
/home/user/mdocs/data | UID=10001 GID=10001 | permissions=755
```

Katalog dokumentów pozostaw dostępny do odczytu przez kontener. Nie zmieniaj właściciela całego katalogu domowego i nie stosuj praw `777` jako sposobu rozwiązania problemów z zapisem.

| Mechanizm | Funkcja |
| --- | --- |
| `podman unshare chown` | Przygotowanie właściciela plików przy domyślnym mapowaniu UID/GID rootless Podman |
| `:z` | Współdzielony kontekst SELinux dla katalogu montowanego w więcej niż jednym kontenerze |
| `:ro` | Montowanie źródłowych dokumentów tylko do odczytu |

W systemie bez aktywnego SELinux opcję `:z` można pominąć. Nie zastępuje ona praw dostępu do plików. Dla wdrożeń z innym runtime'em lub innym mapowaniem UID/GID przygotuj katalog zgodnie z mapowaniem stosowanym przez dany runtime.

### 2.3. Inicjalizacja konfiguracji i bazy

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" config init

podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" db init
```

Oczekiwane ścieżki:

```text
/data/config.toml
/data/mdocs.sqlite3
```

`config init` tworzy przykładową konfigurację i nie nadpisuje istniejącego pliku. `db init` tworzy schemat bazy SQLite, jeśli go jeszcze nie ma.

Plik konfiguracyjny można edytować z hosta w przestrzeni użytkowników Podmana:

```bash
podman unshare vi "$DATA_DIR/config.toml"
```

W podstawowym scenariuszu pozostaw `semantic = false` i `rerank = false`. Przykładowych adresów usług modelowych i Tika nie trzeba konfigurować, dopóki z nich nie korzystasz. Ustaw własne adresy przed włączeniem tych funkcji.

### 2.4. Pierwszy dokument

```bash
cat > "$DOCS_DIR/network.md" <<'DOC'
# Network documentation

## Firewall

The firewall controls traffic between network zones.

## DNS

DNS translates domain names into IP addresses.

## VPN

A VPN provides secure communication between remote networks.
DOC

podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -v "$DOCS_DIR:/docs:ro,z" \
  "$MDOCS_IMAGE" \
  index /docs --source networking --version 1.0
```

- `--source networking` przypisuje dokument do przestrzeni nazw `networking`.
- `--version 1.0` przypisuje dodatkowy filtr tekstowy, np. określoną wersję dokumentacji.
- `--network none` uniemożliwia połączenia sieciowe. Do lokalnego indeksowania Markdown sieć nie jest potrzebna.

Odpowiedź:

```json
{
  "source": "networking",
  "version": "1.0",
  "added": 1,
  "updated": 0,
  "unchanged": 0,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" db stats
```

```json
{
  "active_documents": 1,
  "revisions": 1,
  "chunks": 4,
  "embeddings": 0
}
```

Powstał jeden dokument i cztery chunki odpowiadające nagłówkom Markdown. Brak embeddingów nie jest błędem — podstawowe wyszukiwanie będzie realizowane przez SQLite FTS5 i BM25.

## 3. Scenariusz 1 — samodzielny serwer MCP

Najprostszy wariant nie potrzebuje bramy MCP ani LLM. Po zbudowaniu obrazu uruchamiasz serwer, a następnie testujesz go dowolnym kompatybilnym klientem.

```mermaid
flowchart LR
    A["Klient Python<br/>lub MCP Inspector"] -->|"HTTP /mcp"| B["mdocs<br/>Streamable HTTP"]
    B --> C[("SQLite")]
```

### 3.1. Uruchomienie serwera

W pierwszym terminalu:

```bash
podman run --rm \
  --name mdocs-standalone \
  -p 127.0.0.1:8080:8080 \
  -v "$DATA_DIR:/data:z" \
  "$MDOCS_IMAGE" \
  serve --transport streamable-http \
  --host 0.0.0.0 \
  --port 8080
```

| Parametr | Znaczenie |
| --- | --- |
| `--name mdocs-standalone` | Nazwa kontenera |
| `-p 127.0.0.1:8080:8080` | Publikacja portu `8080` kontenera na lokalnym interfejsie hosta |
| `serve` | Uruchomienie serwera MCP |
| `--transport streamable-http` | Transport MCP oparty na HTTP |
| `--host 0.0.0.0` | Adres nasłuchiwania w przestrzeni sieciowej kontenera |
| `--port 8080` | Port nasłuchiwania aplikacji w kontenerze |

Nie myl adresu w kontenerze z adresem wystawionym na hoście. W tym przykładzie serwer nasłuchuje wewnątrz kontenera na wszystkich interfejsach, ale port hosta jest publikowany tylko na `127.0.0.1`.

Serwer jest dostępny pod adresem:

```text
http://127.0.0.1:8080/mcp
```

Pozostaw pierwszy terminal otwarty. Do testów użyj drugiego terminala albo MCP Inspector. Zatrzymanie procesu, np. przez `Ctrl+C`, zatrzymuje usługę; baza pozostaje w katalogu hosta.

### 3.2. Klient diagnostyczny Python

Repozytorium udostępnia przykładowy program [`mcp_client.py`](../examples/mcp_client.py) korzystający z oficjalnego MCP SDK. Program sam inicjalizuje połączenie, wykrywa narzędzia i umożliwia ich interaktywne wywoływanie. Nie wymaga LLM, nie interpretuje wyników i nie modyfikuje zawartości bazy.

W katalogu repozytorium, z zainstalowanym `uv`:

```bash
uv sync
uv run python examples/mcp_client.py
```

Można podać adres na kilka sposobów:

```bash
uv run python examples/mcp_client.py 127.0.0.1 8080
uv run python examples/mcp_client.py 127.0.0.1:8080
uv run python examples/mcp_client.py http://127.0.0.1:8080/mcp
```

Jeżeli podasz sam adres hosta, domyślny port wynosi `8080`. Klient obsługuje również nazwy DNS i adresy IPv6. Pełny URL pozwala wskazać inny endpoint HTTP(S). Wariant demonstracyjny nie implementuje dodatkowego uwierzytelniania HTTP ani opcji wskazania własnego CA.

| Argument | Znaczenie |
| --- | --- |
| `address` | IP, nazwa hosta, `host:port` lub pełny URL |
| `port` | Opcjonalny osobny argument portu |
| `--source` | Początkowa przestrzeń nazw |
| `--version` | Początkowy filtr wersji |
| `--mode` | `auto`, `keyword` lub `hybrid` (domyślnie `auto`) |
| `--limit` | Liczba wyników `1–100` (domyślnie `5`) |
| `--timeout` | Limit oczekiwania na odpowiedź MCP w sekundach (domyślnie `60`) |
| `--query` | Wykonanie pojedynczego wyszukiwania i zakończenie pracy |
| `--help` | Pomoc klienta |

Przykładowy fragment rzeczywistej sesji z dokumentem z sekcji 2:

```text
Connecting to http://127.0.0.1:8080/mcp
Connected to mdocs. Available tools: search_docs, get_document, list_sources, document_history

Namespaces:
  networking | version: 1.0 | documents: 1

Query> firewall

Found 1 returned result(s).

[1] Network documentation
    Source: networking | Version: 1.0
    Document ID: 1 | Revision: 1 | Chunk: 1 (ID 2)
    Heading: Network documentation / Firewall
    URI: file:///docs/network.md
    Method: bm25 | Score: 1.402232927

## [Firewall]

The [firewall] controls traffic between network zones.
```

Wynik zawiera `snippet`, czyli skrót trafnego chunka. Nawiasy kwadratowe wskazują dopasowane terminy w wyniku BM25. `score` jest wartością rankingową, a nie prawdopodobieństwem poprawności odpowiedzi.

**Polecenia interaktywne**

| Polecenie | Działanie |
| --- | --- |
| `/sources` | Wyświetla przestrzenie nazw, wersje i liczbę dokumentów |
| `/source networking` | Ogranicza wyszukiwanie do `networking` |
| `/source *` | Usuwa filtr przestrzeni nazw |
| `/version 1.0` | Ustawia dodatkowy filtr wersji |
| `/version ""` | Wyszukuje w dokumentach z pustą etykietą wersji |
| `/version *` | Usuwa filtr wersji |
| `/mode keyword` | Włącza wyszukiwanie pełnotekstowe |
| `/mode hybrid` | Wymusza próbę wyszukiwania hybrydowego |
| `/mode auto` | Wykorzystuje konfigurację serwera |
| `/limit 3` | Zmienia maksymalną liczbę wyników |
| `/get 1` | Odczytuje dokument o ID `1` |
| `/get 1 1` | Rozpoczyna od chunka o `ordinal=1` |
| `/get 1 1 100` | Rozpoczyna od znaku `100` tego chunka |
| `/history 1` | Wyświetla historię rewizji |
| `/history 1 20` | Kontynuuje historię od pozycji `20`, jeżeli istnieje następna strona |
| `/help` | Wyświetla pomoc |
| `/quit` | Kończy pracę |

Pozostałe wpisy są traktowane jako zapytania wyszukujące, z wyjątkiem nieznanych poleceń rozpoczynających się od znaku `/`. Filtry pozostają aktywne do ich zmiany lub wyjścia z programu. Gdy odpowiedź `get_document` jest ograniczona przez budżet danych, klient informuje, jak kontynuować odczyt na podstawie `next_offset` i `next_char_offset`.

Tryb nieinteraktywny, przydatny do prostych testów:

```bash
uv run python examples/mcp_client.py 127.0.0.1:8080 \
  --source networking --version 1.0 --mode keyword --limit 3 \
  --query "firewall"
```

### 3.3. MCP Inspector — alternatywny klient

Jeżeli wolisz interfejs graficzny, użyj [MCP Inspector](https://github.com/modelcontextprotocol/inspector). To niezależne narzędzie do sprawdzania połączenia, schematów i odpowiedzi MCP. Do uruchomienia przez `npx` potrzebujesz Node.js i npm.

```bash
npx -y @modelcontextprotocol/inspector
```

Otwórz lokalny adres wskazany przez Inspector (z jego tokenem sesji, jeśli jest wymagany), wybierz transport **Streamable HTTP** i adres `http://127.0.0.1:8080/mcp`. Nawiąż połączenie i przejdź do widoku narzędzi.

Wybierz `search_docs` i podaj np.:

```json
{
  "query": "firewall",
  "source": "networking",
  "version": "1.0",
  "mode": "keyword",
  "limit": 3
}
```

Pozytywny wynik zawiera co najmniej jedno trafienie dla przygotowanego dokumentu. Szczegółowy opis czterech narzędzi i ich parametrów znajdziesz w [Dokumentacji MCP](MCP-REFERENCE_pl.md).

## 4. Scenariusz 2 — integracja z Open WebUI

Open WebUI obsługuje bezpośrednie połączenie z serwerem MCP Streamable HTTP. Model językowy może korzystać z narzędzi programu `mdocs` bez konieczności podłączania go przez ToolHive lub LiteLLM.

```mermaid
flowchart LR
    A["Użytkownik"] --> B["Open WebUI"]
    B <-->|"Wywołania narzędzi"| C["Model językowy"]
    B -->|"HTTP /mcp"| D["mdocs"]
    D --> E[("SQLite")]
```

W tej części wykorzystamy istniejące środowisko z sekcji 2 i rozbudujemy je o większy zbiór dokumentacji. Wymagana jest działająca instancja Open WebUI oraz model językowy obsługujący wywoływanie narzędzi.

### 4.1. Indeksowanie dokumentacji VyOS

Przykład wykorzystuje publicznie dostępną dokumentację [VyOS](https://docs.vyos.io/en/rolling/) w formacie PDF. W przeprowadzonym teście była to dokumentacja wydania `rolling` z 15 października 2026 r., obejmująca 2561 stron. Możesz użyć innego wydania lub własnego dokumentu PDF.

Zapisz pobrany dokument jako `$DOCS_DIR/vyos.pdf`. Przygotuj działającą usługę Apache Tika. Instrukcję jej opcjonalnego uruchomienia lokalnie przedstawia [tutorial: PDF i Office przez Apache Tika](TUTORIAL_pl.md#7-pdf-i-office-przez-apache-tika).

```bash
export MDOCS_TIKA_URL="http://tika.example.invalid:9998/tika"
# Zastąp przykładowy adres rzeczywistym URL usługi.

podman run --rm \
  -v "$DATA_DIR:/data:z" \
  -v "$DOCS_DIR:/docs:ro,z" \
  "$MDOCS_IMAGE" \
  index /docs/vyos.pdf \
  --source vyos \
  --version rolling \
  --kind auto \
  --extract-endpoint "$MDOCS_TIKA_URL"
```

W odróżnieniu od indeksowania Markdown nie używamy `--network none`: aplikacja przesyła plik do Tika, otrzymuje tekst, dzieli go na chunki i zapisuje w SQLite. Działający proces MCP nie uczestniczy w ekstrakcji.

Parametr `--kind auto` pozwala rozpoznać format na podstawie źródła, a `--extract-endpoint` wskazuje pełny URL usługi ekstrakcji. Alternatywnie można skonfigurować `tika_url` w TOML i pominąć ten przełącznik.

Wartość `rolling` jest przykładem nienumerycznego filtra `version`.

```bash
podman run --rm --network none \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" db stats
```

Rzeczywisty wynik dla dwóch dokumentów — Markdown z sekcji 2 oraz PDF:

```json
{
  "active_documents": 2,
  "revisions": 2,
  "chunks": 1463,
  "embeddings": 0
}
```

Z dokumentacji VyOS utworzono `1459` chunków. Liczba chunków nie musi odpowiadać liczbie stron; zależy od wyekstrahowanego tekstu i ustawień chunkingu. Inne wydanie PDF może dać inną liczbę wyników.

### 4.2. Udostępnienie serwera klientowi sieciowemu

Jeżeli Open WebUI działa na innym hoście albo w osobnym kontenerze, adres `127.0.0.1` tego klienta nie wskazuje na serwer MCP uruchomiony na hoście A.

W tym przykładzie używamy adresu `192.168.0.3:18088`. Dostosuj go do swojego środowiska.

Zatrzymaj poprzednią instancję standalone. Edytuj konfigurację:

```bash
podman unshare vi "$DATA_DIR/config.toml"
```

W głównej części TOML dodaj lub zmień poniższy parametr (przed ewentualnymi sekcjami `[[sources]]`):

```toml
http_allowed_hosts = ["192.168.0.3:18088"]
```

To lista dozwolonych wartości nagłówka HTTP `Host`, wykorzystywana przez mechanizm ochrony przed DNS rebindingiem. Nie jest to lista adresów IP klientów ani mechanizm autoryzacji. Gdy używasz nazwy DNS, podaj odpowiednią nazwę z portem zamiast adresu IP albo dodaj ją do listy, zgodnie z rzeczywistym adresem klienta.

Uruchom serwer ponownie z nową publikacją portu:

```bash
podman run --rm \
  --name mdocs-standalone \
  -p 192.168.0.3:18088:8080 \
  -v "$DATA_DIR:/data:z" \
  "$MDOCS_IMAGE" \
  serve --transport streamable-http --host 0.0.0.0 --port 8080
```

W drugim terminalu:

```bash
uv run python examples/mcp_client.py 192.168.0.3:18088
```

Polecenia interaktywne:

```text
/source vyos
/version rolling
/mode keyword
/limit 3
wireguard
```

W przeprowadzonym teście zwrócono trzy chunki dokumentacji VyOS. Najwyżej oceniony fragment pochodził z wykazu poleceń interfejsu WireGuard, gdzie termin występował wielokrotnie. BM25 ocenia dopasowanie słów, jednak najwyżej oceniony fragment nie zawsze zawiera całą procedurę konfiguracji. Klient może ponowić wyszukiwanie bardziej szczegółowym zapytaniem lub pobrać pełniejsze fragmenty przez `get_document`.

### 4.3. Dodanie serwera MCP

W Open WebUI, zalogowany jako administrator:

1. Otwórz ustawienia **Settings → Integrations**.
2. W obszarze **Tools → Connectors** wybierz przycisk `+` i typ **MCP Streamable HTTP**.
3. Ustaw nazwę `mdocs` oraz `Connection ID` na `mdocs`.
4. W polu URL wpisz `http://192.168.0.3:18088/mcp`. W zaufanym środowisku testowym bez dodatkowej warstwy uwierzytelniania wybierz `Auth: None`.
5. Użyj przycisku weryfikacji połączenia.
6. Powinien pojawić się komunikat `Connection successful`. Zapisz konfigurację przyciskiem **Save**.

![Dodawanie bezpośredniego połączenia MCP w Open WebUI](images/deployment/openwebui-connection.webp)

*Rysunek 1. Dodanie i weryfikacja połączenia. Numery na zrzucie odpowiadają czynnościom w instrukcji.*

Połączenie musi być osiągalne z miejsca, w którym działa Open WebUI. Jeśli weryfikacja nie powiedzie się, sprawdź adres, port, łączność sieciową oraz `http_allowed_hosts`. Szczegóły interfejsu mogą zmieniać się między wydaniami; zobacz [oficjalną instrukcję Open WebUI](https://docs.openwebui.com/features/tools/mcp/).

### 4.4. Aktywacja narzędzi i test z modelem

Rozpocznij nową rozmowę z modelem obsługującym wywoływanie narzędzi. Wybierz `+` → **Tools**, a następnie aktywuj `mdocs`. Na czas testu wyłącz inne połączenia z dokumentacją, aby móc jednoznacznie ustalić pochodzenie odpowiedzi.

Przykładowy prompt:

```text
Using the indexed VyOS documentation, explain how to
configure a WireGuard site-to-site VPN.

Find the relevant documentation in the vyos namespace.
Provide the required configuration commands and cite
the document ID and relevant chunk ordinals.

Use only information retrieved from the MCP server.
```

![Aktywacja narzędzia mdocs w rozmowie Open WebUI](images/deployment/openwebui-tools.webp)

*Rysunek 2. (1) Zapytanie użytkownika, (2) menu dodatkowych funkcji, (3) aktywacja narzędzia `mdocs`.*

W teście model wykonał `search_docs` z filtrem `source = "vyos"`, a następnie dwukrotnie użył `get_document` do pobrania dodatkowych fragmentów. Przygotował odpowiedź dotyczącą generowania kluczy, konfiguracji interfejsu i parametrów peera, wskazując ID dokumentu oraz numery chunków.

![Wielokrotne wywołania narzędzi MCP i odpowiedź modelu](images/deployment/openwebui-result.webp)

*Rysunek 3. Rozwinięty zapis wywołań narzędzi i odpowiedź modelu na podstawie dokumentacji VyOS.*

Ten test przeprowadzono bez embeddingów i modelu rerankingowego. Pokazuje, że klient posiadający LLM może łączyć lokalne wyszukiwanie BM25 z odczytem dodatkowych fragmentów, nawet gdy dokument ma ponad dwa tysiące stron.

Pomyślne wywołanie MCP nie oznacza automatycznie, że model przygotował kompletną lub poprawną konfigurację sieci. Serwer udostępnia dane źródłowe, a dobór narzędzi, liczbę ich wywołań oraz ostateczną odpowiedź kontroluje klient i model. Przed zastosowaniem wygenerowanych poleceń zweryfikuj je w odpowiedniej wersji dokumentacji.

## 5. Scenariusz 3 — ToolHive i LiteLLM

W większym środowisku można powierzyć zarządzanie serwerem MCP narzędziu ToolHive, a następnie zarejestrować usługę w LiteLLM. Klient korzysta wtedy z bramy MCP zamiast zarządzać połączeniem z każdym serwerem osobno.

```mermaid
flowchart LR
    A["Klient MCP<br/>lub REST"] --> B["LiteLLM"]
    B -->|"Streamable HTTP"| C["ToolHive<br/>proxy"]
    C -->|"STDIO"| D["mdocs"]
    D --> E[("SQLite")]
```

Zakładamy działający ToolHive skonfigurowany do korzystania z tego samego runtime'u Podman, w którym zbudowano obraz. Zakładamy również działający LiteLLM z możliwością rejestracji serwerów MCP. Instalacja tych usług nie jest częścią programu `mdocs`. Zobacz dokumentację [ToolHive](https://docs.stacklok.com/toolhive/) oraz [LiteLLM](https://docs.litellm.ai/).

### 5.1. Uruchomienie przez ToolHive

Katalog danych przygotuj jak w sekcji 2. Jeżeli jest używany w samodzielnym serwerze i przechodzisz na ToolHive, zatrzymaj poprzednią instancję. Do osobnego testu można użyć drugiego katalogu danych przygotowanego w identyczny sposób.

Przykład podstawowego serwera korzystającego tylko z lokalnego wyszukiwania:

```bash
thv run \
  --name mdocs \
  --transport stdio \
  --proxy-mode streamable-http \
  --host 192.168.0.3 \
  --proxy-port 18087 \
  --isolate-network=true \
  --permission-profile none \
  --volume "$DATA_DIR:/data" \
  "$MDOCS_IMAGE" -- serve --transport stdio
```

| Parametr ToolHive | Znaczenie |
| --- | --- |
| `--name mdocs` | Nazwa zarządzanego serwera |
| `--transport stdio` | Transport między ToolHive a procesem `mdocs` |
| `--proxy-mode streamable-http` | Transport udostępniany przez proxy ToolHive |
| `--host 192.168.0.3` | Adres nasłuchiwania proxy na hoście |
| `--proxy-port 18087` | Port nasłuchiwania proxy |
| `--isolate-network=true` | Izolacja ruchu wychodzącego kontenera w trybie sieciowym obsługiwanym przez ToolHive |
| `--permission-profile none` | Brak dozwolonych połączeń wychodzących do usług sieciowych |
| `--volume` | Montowanie trwałego katalogu danych do `/data` |

W tym scenariuszu aplikacja sama nie nasłuchuje na porcie HTTP. ToolHive komunikuje się z nią przez standardowe wejście i wyjście procesu, a połączenie HTTP wystawia jego proxy.

Opcje `http_host`, `http_port` i `http_allowed_hosts` programu `mdocs` nie służą do konfigurowania adresu proxy ToolHive w trybie STDIO. Ustawienia adresu i portu proxy podajemy do `thv run`.

Katalog danych został wcześniej przygotowany przez Podman (włącznie z kontekstem SELinux tam, gdzie jest wymagany). W testowanej wersji ToolHive opcja `--volume` nie przyjmuje flagi `:z` w taki sam sposób jak `podman run`.

Sprawdź stan:

```bash
thv list
thv logs mdocs
```

W razie potrzeby sprawdź rzeczywisty adres nasłuchiwania na hoście:

```bash
ss -ltn | grep ':18087'
```

W testowanej konfiguracji `thv list` prezentował URL z adresem loopback mimo nasłuchiwania proxy na wybranym interfejsie. W takim przypadku użyj rzeczywistego adresu proxy, pod którym klient może nawiązać połączenie.

Test niezależny od LiteLLM:

```bash
uv run python examples/mcp_client.py 192.168.0.3:18087
```

### 5.2. Rejestracja w LiteLLM

W panelu administracyjnym LiteLLM otwórz **MCP Servers** → **Add New MCP Server**.

| Pole | Przykładowa wartość |
| --- | --- |
| MCP Server Name | `mdocs` |
| Alias | `mdocs` |
| Description | `Multipurpose Documentation Service` |
| Transport Type | Streamable HTTP |
| MCP Server URL | `http://192.168.0.3:18087/mcp` |
| Authentication | None (wyłącznie dla tego zaufanego połączenia testowego) |

Zapisz serwer i przypisz dozwolone narzędzia oraz uprawnienia klientów zgodnie z konfiguracją LiteLLM. Opcja `Allow All LiteLLM Keys` ułatwia test w wydzielonym środowisku, ale udostępnia serwer wszystkim kluczom tej bramy. Nie jest wymagana — w środowisku wieloużytkownikowym nadaj dostęp jedynie odpowiednim kluczom lub grupom.

Po zapisaniu powinny być widoczne cztery narzędzia:

- `search_docs`,
- `get_document`,
- `list_sources`,
- `document_history`.

### 5.3. Sprawdzenie przez REST API LiteLLM

LiteLLM udostępnia dodatkowy interfejs REST do wywoływania zarejestrowanych narzędzi MCP. Nie jest to natywna ścieżka `/mcp` programu `mdocs`.

Przygotuj adres swojej bramy oraz klucz z dostępem do serwera MCP:

```bash
export LITELLM_URL="https://ai.example.invalid"
# Zastąp przykładową domenę właściwym adresem bramy.
read -rsp "LiteLLM API key: " LITELLM_API_KEY
echo
```

Test listy przestrzeni nazw:

```bash
curl -fsS \
  -X POST "$LITELLM_URL/mcp-rest/tools/call" \
  -H "Authorization: Bearer $LITELLM_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "server_id": "mdocs",
    "name": "list_sources",
    "arguments": {}
  }' | jq .structuredContent
```

Wyszukiwanie:

```bash
curl -fsS \
  -X POST "$LITELLM_URL/mcp-rest/tools/call" \
  -H "Authorization: Bearer $LITELLM_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "server_id": "mdocs",
    "name": "search_docs",
    "arguments": {
      "query": "firewall",
      "source": "networking",
      "version": "1.0",
      "mode": "keyword",
      "limit": 3
    }
  }' | jq .
```

Jeśli brama wykorzystuje prywatny CA, dodaj do `curl` opcję `--cacert /ścieżka/do/ca-bundle.crt`. Nie wyłączaj weryfikacji TLS. Po testach można usunąć zmienną przez `unset LITELLM_API_KEY`.

W odpowiedzi z LiteLLM zwróć uwagę na `isError: false`, `structuredContent.results` oraz `method: "bm25"`. Wartość `server_id` odpowiada nazwie zarejestrowanego serwera w testowanej wersji LiteLLM. Wykorzystując `doc_id` z wyniku można analogicznie wywołać `get_document` i `document_history`. W testach integracyjnych wszystkie cztery operacje zakończyły się poprawnie.

Kod HTTP `401` przy wywołaniu REST może wskazywać problem z kluczem klienta LiteLLM, niezależnie od konfiguracji `mdocs`. Przy diagnostyce pomiń opcję `-f`, aby zobaczyć również treść odpowiedzi HTTP, i najpierw sprawdź `list_sources`, które nie korzysta z usług modelowych. Sprawdź również, czy podczas kopiowania klucza nie wprowadzono niewidocznego znaku kontrolnego.

## 6. Opcjonalne wyszukiwanie semantyczne i reranking

To rozszerzenie każdego ze scenariuszy, a nie odrębna metoda wdrożenia. Można wykorzystać bramę AI (np. LiteLLM) albo bezpośrednie endpointy usług modelowych.

| Funkcja | Wymagana usługa |
| --- | --- |
| Embedding | Endpoint zgodny z OpenAI Embeddings API |
| Reranking | Endpoint zgodny z Cohere Rerank API |

W przeprowadzonych testach wykorzystano modele `Qwen3-Embedding-0.6b` (1024 wymiary w odpowiedzi testowej) i `Qwen3-Reranker-4b`. Nie są obowiązkowe. W konfiguracji należy wskazać rzeczywiste nazwy udostępniane przez wybraną usługę, łącznie z wielkością liter.

### 6.1. Konfiguracja i generowanie embeddingów

Edytuj istniejący plik:

```bash
podman unshare vi "$DATA_DIR/config.toml"
```

Przykładowe ustawienia (zastąp dotychczasowe wartości, nie twórz powtórzonych kluczy TOML):

```toml
semantic = true
embedding_url = "https://ai.example.invalid/v1/embeddings"
embedding_model = "Qwen3-Embedding-0.6b"

rerank = true
rerank_url = "https://ai.example.invalid/rerank"
rerank_model = "Qwen3-Reranker-4b"
```

Jeżeli endpointy wymagają klucza, aplikacja obsługuje wspólny parametr `api_key` lub zmienną środowiskową `MDOCS_API_KEY`. To klucz dostępu do usług embeddingowej i rerankingowej, nie klucz klienta MCP. W przypadku umieszczenia klucza w TOML zabezpiecz ten plik przed odczytem przez innych użytkowników i nie dodawaj go do repozytorium.

```bash
podman unshare chmod 600 "$DATA_DIR/config.toml"
```

Dla prywatnego CA można skopiować pakiet certyfikatów do katalogu danych:

```bash
podman unshare install -m 0644 "$HOME/ca-bundle.crt" \
  "$DATA_DIR/ca-bundle.crt"
```

I ustawić w TOML:

```toml
ca_bundle = "/data/ca-bundle.crt"
```

Pełna konfiguracja TLS, dostępne metody przekazywania kluczy i kolejność pierwszeństwa ustawień opisane są w [Konfiguracji](CONFIGURATION_pl.md).

Wygeneruj brakujące embeddingi dla aktywnych chunków:

```bash
podman run --rm \
  -v "$DATA_DIR:/data:z" "$MDOCS_IMAGE" embed
```

Kontener administracyjny musi mieć dostęp do usługi embeddingowej, dlatego nie stosujemy `--network none`. Samo ustawienie nazwy modelu ani `semantic = true` nie generuje automatycznie embeddingów. Możesz wykonać `embed` ponownie po aktualizacji dokumentacji albo skorzystać z opcji indeksowania `--embed`.

### 6.2. Dostęp sieciowy w ToolHive

Jeżeli uruchomiłeś samodzielny serwer (scenariusze 1–2), zapewnij mu dostęp do wybranych usług i uruchom go ponownie z nowym TOML.

W scenariuszu 3 profil `none` blokuje połączenia wychodzące do modeli. Zamiast wyłączać izolację można zastosować profil umożliwiający połączenie wyłącznie z pracującą usługą modelową.

Przykładowy plik `mdocs-network.json`:

```json
{
  "network": {
    "outbound": {
      "insecure_allow_all": false,
      "allow_host": ["ai.example.invalid"],
      "allow_port": [443]
    }
  }
}
```

Zastąp przykładową nazwę rzeczywistym hostem modelowym. Jeżeli usługi działają na różnych hostach, uwzględnij wszystkie wymagane hosty i porty.

Profil dotyczy ruchu **wychodzącego z kontenera MCP do usług modelowych**, a nie połączenia klienta z serwerem MCP. Nie zmienia transportu MCP na HTTPS.

Zatrzymaj poprzednią instancję ToolHive, usuń jej zapisane uruchomienie i utwórz je ponownie z nowym profilem:

```bash
thv stop mdocs
thv rm mdocs

thv run \
  --name mdocs \
  --transport stdio \
  --proxy-mode streamable-http \
  --host 192.168.0.3 \
  --proxy-port 18087 \
  --isolate-network=true \
  --permission-profile "$(pwd)/mdocs-network.json" \
  --volume "$DATA_DIR:/data" \
  "$MDOCS_IMAGE" -- serve --transport stdio
```

Powyższe polecenie zakłada, że profil zapisano w bieżącym katalogu oraz że katalog danych został zamontowany jako trwały bind mount. Nie usuwa on bazy znajdującej się w katalogu hosta. Zachowanie tej samej nazwy i URL proxy pozwala pozostawić dotychczasową rejestrację w LiteLLM.

Jeżeli używałeś nadpisań `MDOCS_SEMANTIC=false` lub `MDOCS_RERANK=false`, usuń je z konfiguracji ponownego uruchomienia. Zmienne środowiskowe mają pierwszeństwo przed odpowiadającymi im parametrami TOML.

Więcej informacji o dopuszczaniu ruchu: [izolacja sieciowa ToolHive](https://docs.stacklok.com/toolhive/guides-cli/network-isolation).

### 6.3. Sprawdzenie działania

Przykładowy test z klienta diagnostycznego, jeżeli w bazie znajduje się dokument Markdown z sekcji 2:

```bash
uv run python examples/mcp_client.py 192.168.0.3:18087 \
  --source networking --version 1.0 --mode hybrid --limit 3 \
  --query "isolating communication between security zones"
```

W samodzielnym scenariuszu zamiast adresu ToolHive użyj adresu bezpośredniego serwera.

| Metoda wyniku | Interpretacja |
| --- | --- |
| `rrf+rerank` | Wyszukiwanie hybrydowe z udaną ponowną oceną kandydatów |
| `rrf` | Wyszukiwanie hybrydowe bez końcowego rerankingu |
| `bm25+rerank` | Kandydaci BM25 z udanym rerankingiem, bez wykorzystania rankingu wektorowego |
| `bm25` | Wyszukiwanie pełnotekstowe |

Jeśli konfiguracja zawiera `semantic = true` i `rerank = true`, tryb `auto` korzysta z tych ustawień. Tryb `keyword` nadal pozwala wykonać lokalne wyszukiwanie bez połączeń do modeli. Gdy usługi zewnętrzne są niedostępne, aplikacja może zwrócić wyniki dostępnej metody; zapytanie oparte wyłącznie na znaczeniu może wtedy nie mieć trafień.

W testach integracyjnych potwierdzono `rrf+rerank` zarówno przy bezpośrednim uruchomieniu wyszukiwania wewnątrz kontenera, jak i przez ToolHive oraz LiteLLM. W razie problemu sprawdź rzeczywistą konfigurację działającego kontenera:

```bash
podman exec mdocs mdocs config show
```

Polecenie dotyczy kontenera o nazwie `mdocs` (dla samodzielnego serwera użyj `mdocs-standalone`). Maskuje wartość `api_key`, ale nie potwierdza, że istniejący proces serwera odczytał najnowszą wersję TOML. Po zmianie ustawień uruchom serwer ponownie. Nie trzeba tego robić po zwykłych zmianach zawartości bazy.

## 7. Aktualizacja dokumentacji podczas pracy serwera

Serwer MCP udostępnia narzędzia tylko do odczytu. Do indeksowania służy osobny proces CLI, który może korzystać z tego samego katalogu danych w czasie działania serwera.

```mermaid
flowchart LR
    A["Indeksowanie CLI<br/>kontener administracyjny"] -->|"Zapis"| B[("SQLite /data")]
    B -->|"Odczyt"| C["Działający serwer MCP"]
    C --> D["Klient MCP"]
```

Poniższy test można wykonać w każdym scenariuszu. Nie zatrzymuj serwera.

### 7.1. Dodanie dokumentu

```bash
mkdir -p "$DOCS_DIR/live"

cat > "$DOCS_DIR/live/status.md" <<'DOC'
# Live index test

The liveindexprobe service is operational.
Documentation can be updated while the MCP server is running.
DOC

podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -v "$DOCS_DIR/live:/docs:ro,z" \
  "$MDOCS_IMAGE" \
  index /docs/status.md \
  --source deployment-live-test --version 1.0
```

W nowym źródle oczekiwane są `added: 1`, `updated: 0` oraz `complete: true`.

W działającym kliencie MCP wpisz:

```text
/source deployment-live-test
/version 1.0
/mode keyword
liveindexprobe
```

Oczekuj jednego trafienia w aktualnym dokumencie. Uruchomiony wcześniej serwer nie wymaga restartu, aby je zobaczyć.

### 7.2. Zmiana treści

W sesji administracyjnej zamień treść pliku:

```bash
cat > "$DOCS_DIR/live/status.md" <<'DOC'
# Live index test

The liveindexprobeupdated service is operational.
This document has been updated without restarting the MCP server.
DOC

podman run --rm --network none \
  -v "$DATA_DIR:/data:z" \
  -v "$DOCS_DIR/live:/docs:ro,z" \
  "$MDOCS_IMAGE" \
  index /docs/status.md \
  --source deployment-live-test --version 1.0
```

Odpowiedź:

```json
{
  "source": "deployment-live-test",
  "version": "1.0",
  "added": 0,
  "updated": 1,
  "unchanged": 0,
  "removed": 0,
  "errors": [],
  "complete": true
}
```

Sprawdź w działającym kliencie:

```text
Query> liveindexprobe
Found 0 returned result(s).

Query> liveindexprobeupdated
Found 1 returned result(s).
```

W rzeczywistym teście przy większej bazie identyfikator pierwszej rewizji wynosił `95`, a nowej `96`. Odczyt historii zwrócił:

```text
Query> /history 96

History for document 96:
  ID 96 | revision 2 | active: 1 | fetched: 2026-12-27T19:29:02.291417+00:00
  ID 95 | revision 1 | active: 0 | fetched: 2026-12-27T19:27:58.253518+00:00
```

Użyj ID otrzymanego w swojej bazie, ponieważ identyfikatory zależą od kolejności indeksowania dokumentów.

Polecenie `/get 96` zwróciło aktualną treść ze słowem `liveindexprobeupdated`, natomiast `/get 95` nadal zwracało poprzednią treść ze słowem `liveindexprobe` oraz `active: 0`. Zwykłe wyszukiwanie uwzględnia wyłącznie aktywne rewizje. Podanie konkretnego ID nadal umożliwia odczyt nieaktywnej rewizji.

Jeśli korzystasz z wyszukiwania semantycznego, po aktualizacji uzupełnij brakujące embeddingi dla nowych aktywnych chunków za pomocą `embed` lub opcji `--embed` przy indeksowaniu. Wygenerowanie embeddingów również nie wymaga restartu serwera.

Szczegóły współdzielenia SQLite, rewizji, WAL i kopii zapasowych: [Baza danych](DATABASE_pl.md).

## 8. Podsumowanie i dalsze informacje

| Etap testu | Oczekiwane potwierdzenie |
| --- | --- |
| Budowa obrazu | `--version` zwraca `0.1.0` |
| Inicjalizacja | Powstają `config.toml` i `mdocs.sqlite3` |
| Lokalne indeksowanie | Jeden dokument Markdown, cztery chunki |
| Standalone | Klient łączy się i wykonuje wyszukiwanie BM25 |
| Open WebUI | Model wywołuje MCP i pobiera treść z dokumentacji |
| ToolHive / LiteLLM | Cztery narzędzia dostępne przez bramę |
| Opcjonalne modele | Wynik `rrf+rerank` przy dostępnych zgodnych embeddingach i rerankerze |
| Aktualizacja dokumentacji | Nowa rewizja widoczna bez restartowania MCP |

Praktyczne przykłady w tym dokumencie celowo koncentrują się na wdrożeniu i komunikacji z serwerem. Szczegóły pozostałych funkcji opisują:

- [Tutorial](TUTORIAL_pl.md) — indeksowanie różnych typów dokumentacji i testy funkcjonalne.
- [CLI Reference](CLI-REFERENCE_pl.md) — polecenia administracyjne i przełączniki.
- [Konfiguracja](CONFIGURATION_pl.md) — pełny opis TOML, zmiennych środowiskowych i limitów.
- [Dokumentacja MCP](MCP-REFERENCE_pl.md) — schematy narzędzi oraz odpowiedzi.
- [Architektura](ARCHITECTURE_pl.md) — przepływ danych i implementacja wyszukiwania.
- [Baza danych](DATABASE_pl.md) — SQLite, historia i kopie zapasowe.
- [Rozwiązywanie problemów](TROUBLESHOOTING_pl.md) — diagnostyka i znane ograniczenia.

[Powrót do README](../README_pl.md)
