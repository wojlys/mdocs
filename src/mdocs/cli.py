"""Administrative CLI (stdout JSON for scripting, stderr logs)."""
from __future__ import annotations

# - json: serializes results to stdout as JSON so scripts can parse them.
# - logging: pushes warnings and errors to stderr.
# - dataclasses.asdict: flattens IndexReport into a plain dict for JSON output.
# - pathlib.Path: config and filesystem paths.
# - typing.Annotated, Optional: type hints for the CLI options.
import json
import logging
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Optional

# - typer: builds the CLI (arg parsing + auto help) on top of click using type hints.
import typer

from . import __version__
from .config import EXAMPLE_CONFIG, Settings, Source, config_path, load_settings
from .db import backup, init_db, rebuild, stats
from .ingest import index_source
from .retrieval import backfill, get_document, list_sources, search, search_payload
from .server import create_server

app = typer.Typer(no_args_is_help=True, help="Universal documentation MCP and index administration.")
db_app = typer.Typer(no_args_is_help=True, help="SQLite maintenance.")
config_app = typer.Typer(no_args_is_help=True, help="Inspect or initialize configuration.")
app.add_typer(db_app, name="db")
app.add_typer(config_app, name="config")


# JSON writer for CLI commands (config show, db stats, index, search, ...): emits
# one pretty-printed object per call so scripts can parse stdout.
def emit(obj) -> None:
    """Serializes obj to pretty JSON and prints it to stdout for scripting.

    Uses ``ensure_ascii=False`` so unicode stays readable, and a ``str`` fallback
    so odd objects still serialize. Returns nothing — it's a stdout writer only.
    """
    typer.echo(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


# Builds the Settings for a command from the ctx.obj config path plus any
# overrides callers pass (index, search, serve, ...).
def settings(ctx: typer.Context, **overrides) -> Settings:
    """Builds the effective Settings for a command.

    Pulls the config path from the callback context and layers any ``overrides``
    on top. Returns the resolved ``Settings`` instance.
    """
    return load_settings(ctx.obj["config"], overrides)


# Backs the eager --version flag wired into root.
def version_callback(value: bool) -> None:
    """Handles the eager ``--version`` flag.

    Prints the version and exits with code 0 when set. Takes the bool flag value,
    returns nothing (exits instead).
    """
    if value:
        typer.echo(__version__)
        raise typer.Exit()


# App entrypoint: runs first, sets logging + ctx.obj (config path, verbose) that
# every subcommand reads through the settings() helper.
@app.callback()
def root(ctx: typer.Context,
         config: Annotated[Optional[Path], typer.Option("--config", help="TOML config path")] = None,
         verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
         version: Annotated[bool, typer.Option("--version", callback=version_callback,
                                               is_eager=True)] = False):
    """Wires up logging and the shared context for all subcommands.

    Sets the log level from ``--verbose`` and stores the resolved config path plus
    the verbose flag in ``ctx.obj`` so every command can reach them. Returns nothing.
    """
    logging.basicConfig(level=logging.DEBUG if verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    ctx.obj = {"config": config or config_path(), "verbose": verbose}


# config init command — writes the example TOML to the config path in ctx.obj,
# the same path config show and the other commands read from. "x" mode means
# it never clobbers an existing config file.
@config_app.command("init")
def config_init(ctx: typer.Context):
    """Write the example TOML config to the resolved config path.

    Creates parent directories if needed and writes EXAMPLE_CONFIG using
    open("x") so an existing config is never overwritten. Echoes the written path
    to stdout; returns nothing.
    """
    path = ctx.obj["config"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        f.write(EXAMPLE_CONFIG)
    typer.echo(str(path))


# config show command — dumps the effective Settings (secrets masked) to stdout.
@config_app.command("show")
def config_show(ctx: typer.Context):
    """Emit the effective configuration as JSON with secret values masked.

    Loads settings from ctx.obj (env/TOML merge), dumps to JSON, and writes via
    emit(). Returns nothing.
    """
    emit(settings(ctx).model_dump(mode="json"))


# db init command — creates the SQLite DB and schema at cfg.db_path.
@db_app.command("init")
def db_init(ctx: typer.Context):
    """Initialize the SQLite database at the configured path, creating the schema.

    Resolves cfg from ctx, runs init_db, and echoes the DB path to stdout.
    Returns nothing.
    """
    cfg = settings(ctx)
    init_db(cfg.db_path)
    typer.echo(str(cfg.db_path))


# db stats command — prints index counts (documents, revisions, chunks, embeddings).
@db_app.command("stats")
def db_stats(ctx: typer.Context):
    """Print index statistics (active documents, revisions, chunks, embeddings).

    Calls stats() on the DB and emits the dict as JSON. Returns nothing.
    """
    cfg = settings(ctx)
    init_db(cfg.db_path)
    emit(stats(cfg.db_path))


# db rebuild command — rebuilds the FTS5 full-text index from current chunks.
@db_app.command("rebuild")
def db_rebuild(ctx: typer.Context):
    """Rebuild the FTS5 full-text search index from stored chunks.

    Emits "FTS5 rebuilt" to stdout on success. Returns nothing.
    """
    cfg = settings(ctx)
    init_db(cfg.db_path)
    rebuild(cfg.db_path)
    typer.echo("FTS5 rebuilt")


# db backup command — copies the SQLite DB to a destination path.
@db_app.command("backup")
def db_backup(ctx: typer.Context, destination: Path):
    """Back up the SQLite database to the given destination path.

    Raises FileExistsError if the destination exists, echoes it on success.
    Returns nothing.
    """
    cfg = settings(ctx)
    init_db(cfg.db_path)
    backup(cfg.db_path, destination)
    typer.echo(str(destination))


# index command — indexes a location (file/dir/URL) or a named/all configured
# source from config.py's Source list; drives ingest.index_source. --embed
# backfills embeddings via retrieval.backfill afterward.
@app.command()
def index(
    ctx: typer.Context,
    location: Annotated[Optional[str], typer.Argument(help="File, directory or HTTP(S) URL")] = None,
    source: Annotated[Optional[str], typer.Option("--source", "-s")] = None,
    kind: Annotated[str, typer.Option(help="auto/local/web/sphinx")] = "auto",
    version: Annotated[str, typer.Option("--version", help="Documentation version label")] = "",
    sync: Annotated[bool, typer.Option(help="Deactivate missing files after complete local scan")] = False,
    extract_endpoint: Annotated[Optional[str], typer.Option(help="Full Tika-compatible PUT URL")] = None,
    max_pages: Annotated[int, typer.Option(min=1, max=10000)] = 100,
    max_depth: Annotated[int, typer.Option(min=0, max=20)] = 2,
    allowed_path: Annotated[Optional[list[str]], typer.Option("--allowed-path")] = None,
    embed: Annotated[bool, typer.Option(help="Backfill embeddings after indexing")] = False,
    embedding_endpoint: Annotated[Optional[str], typer.Option()] = None,
):
    """Index an explicit location or a named/all configured source.

    Resolves sources from --location or config (config.py), runs ingest.index_source
    per source, emits a per-source report, and optionally backfills embeddings when
    --embed is set. Exits with code 4 if any source errored.
    """
    cfg = settings(ctx, tika_url=extract_endpoint, embedding_url=embedding_endpoint)
    if location:
        sources = [Source(name=source or location, location=location, kind=kind, version=version,
                          max_pages=max_pages, max_depth=max_depth, allowed_paths=allowed_path or [])]
    else:
        sources = [s for s in cfg.sources if source is None or s.name == source]
        if not sources:
            raise ValueError("no matching configured source; provide a location or edit config")
    failed = False
    for item in sources:
        report = index_source(cfg, item, sync)
        emit({"source": item.name, "version": item.version, **asdict(report)})
        failed |= bool(report.errors)
    if embed:
        emit({"embeddings_created": backfill(cfg)})
    if failed:
        raise typer.Exit(4)


# search command — runs the same search() as the MCP server, limited to active
# docs; exits 3 when nothing matches.
@app.command("search")
def search_cli(
    ctx: typer.Context, query: str,
    limit: Annotated[int, typer.Option(min=1, max=100)] = 10,
    source: Optional[str] = None, version: Optional[str] = None,
    mode: str = "auto",
    max_output_tokens: Annotated[Optional[int], typer.Option(min=512, max=30000)] = None,
    embedding_endpoint: Optional[str] = None, rerank_endpoint: Optional[str] = None,
):
    """Search active documents using the same retrieval library as the MCP server.

    Applies source/version filters and the search mode, emits the budget-trimmed
    payload via search_payload(), and exits with code 3 when there are no results.
    """
    cfg = settings(ctx, embedding_url=embedding_endpoint, rerank_url=rerank_endpoint)
    result = search(cfg, query, limit, source, version, mode)
    emit(search_payload(result, min(max_output_tokens or cfg.max_output_tokens, cfg.max_output_tokens)))
    if not result:
        raise typer.Exit(3)


# get command — fetches a single document revision by id from the DB.
@app.command("get")
def get_cli(ctx: typer.Context, doc_id: int, offset: int = 0, char_offset: int = 0,
            max_chunks: Annotated[int, typer.Option(min=1, max=100)] = 20,
            max_output_tokens: Annotated[Optional[int], typer.Option(min=512, max=30000)] = None):
    """Read a single document revision by id.

    Streams the doc's chunks to stdout via emit, respecting the output token budget
    and pagination cursor. Returns nothing.
    """
    cfg = settings(ctx)
    emit(get_document(cfg, doc_id, offset, char_offset, max_chunks,
                      min(max_output_tokens or cfg.max_output_tokens, cfg.max_output_tokens)))


# sources command — lists indexed source names and versions.
@app.command("sources")
def sources_cli(ctx: typer.Context):
    """List indexed source names and versions as JSON.

    Calls list_sources() and emits the result. Returns nothing.
    """
    emit(list_sources(settings(ctx)))


# embed command — backfills embeddings for documents missing them.
@app.command("embed")
def embed_cli(ctx: typer.Context, embedding_endpoint: Optional[str] = None):
    """Backfill embeddings for current documents missing them.

    Calls retrieval.backfill() with an optional endpoint override and emits the
    count created. Returns nothing.
    """
    emit({"embeddings_created": backfill(settings(ctx, embedding_url=embedding_endpoint))})


# serve command — starts the MCP server (stdio for ToolHive, streamable-http for
# direct use) via server.create_server.
@app.command("serve")
def serve(ctx: typer.Context, transport: str = "stdio", host: Optional[str] = None,
          port: Annotated[Optional[int], typer.Option(min=1, max=65535)] = None):
    """Run the official MCP SDK over stdio (ToolHive) or streamable-http (direct).

    Validates the transport, resolves cfg (with host/port overrides) from ctx, and
    runs the server created by server.create_server. Returns nothing.
    """
    if transport not in ("stdio", "streamable-http"):
        raise ValueError("transport must be stdio or streamable-http")
    cfg = settings(ctx, http_host=host, http_port=port)
    create_server(cfg).run(transport=transport)


# CLI entrypoint (invoked by __main__ / the mdocs console script): runs the Typer
# app in non-standalone mode and maps results and errors to process exit codes.
def main():
    """Run the Typer app and map results and errors to exit codes.

    Re-raises typer.Exit and click.ClickException with their codes, prints other
    click errors, logs unexpected errors, and exits 1 on failure.
    """
    try:
        code = app(standalone_mode=False)
        if isinstance(code, int):
            raise SystemExit(code)
    except typer.Exit as exc:
        raise SystemExit(exc.exit_code) from None
    except Exception as exc:
        import click

        if isinstance(exc, click.ClickException):
            exc.show()
            raise SystemExit(exc.exit_code) from None
        logging.getLogger(__name__).error("%s: %s", type(exc).__name__, exc)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
