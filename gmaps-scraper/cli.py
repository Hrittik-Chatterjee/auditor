import asyncio
import json
from pathlib import Path

import pandas as pd
import typer

from scraper import scrape, load_proxies

app = typer.Typer(help="Google Maps scraper — outputs CSV + JSON")


@app.command()
def main(
    query: str = typer.Option(..., "--query", "-q", help="Search term, e.g. 'coffee shops'"),
    location: str = typer.Option(..., "--location", "-l", help="Location, e.g. 'Dhaka'"),
    max_results: int = typer.Option(20, "--max", "-n", help="Max listings to scrape"),
    headless: bool = typer.Option(True, "--headless/--no-headless", help="Run browser headless"),
    proxies_file: str = typer.Option("proxies.txt", "--proxies-file", "-p", help="Path to file containing proxies (one per line, format: host:port)"),
    user_data_dir: str = typer.Option(None, "--user-data-dir", "-u", help="Path to persistent user data directory (optional)"),
    out: str = typer.Option("output/results", "--out", "-o", help="Output path (no extension)"),
):
    typer.echo(f"\nScraping: '{query}' in '{location}' (max {max_results})\n")

    # Load proxies from the specified file
    proxies = load_proxies(proxies_file) if proxies_file else None

    results = asyncio.run(scrape(
        query, 
        location, 
        max_results, 
        headless, 
        progress_callback=None,
        proxies=proxies,
        user_data_dir=user_data_dir,
    ))

    if not results:
        typer.echo("No results found.")
        raise typer.Exit(1)

    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # JSON
    json_file = out_path.with_suffix(".json")
    json_file.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    # CSV
    csv_file = out_path.with_suffix(".csv")
    df = pd.DataFrame(results)
    df.to_csv(csv_file, index=False, encoding="utf-8-sig")

    typer.echo(f"\nDone! {len(results)} results saved:")
    typer.echo(f"  {csv_file}")
    typer.echo(f"  {json_file}")


if __name__ == "__main__":
    app()
