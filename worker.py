import os
import re
import logging
import scrapy
import trafilatura
from tqdm import tqdm
from scrapy.spiders import CrawlSpider, Rule
from scrapy.linkextractors import LinkExtractor
from scrapy.crawler import CrawlerProcess

from rich.logging import RichHandler
from rich.console import Console
from rich.table import Table

from dotenv import load_dotenv

load_dotenv()

console = Console()

logging.basicConfig(
    level="INFO",
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(rich_tracebacks=True, console=console)],
)

folder_name = os.getenv("FOLDER_NAME")


class MarkdownSavePipeline:
    """Сохраняет очищенный текст в файлы"""

    def __init__(self, storage_path):
        self.storage_path = os.path.join(storage_path, "pages")

        os.makedirs(self.storage_path, exist_ok=True)

    @classmethod
    def from_crawler(cls, crawler):
        return cls(storage_path=crawler.settings.get("FILES_STORE", folder_name))

    def process_item(self, item, spider):

        if "markdown_content" not in item:
            return item

        filename = re.sub(r"https?://", "", item["url"])
        filename = re.sub(r"[^\w\-_\.]", "_", filename)

        if not filename:
            filename = "index"

        filepath = os.path.join(self.storage_path, f"{filename}.md")

        with open(filepath, "w", encoding="utf-8") as f:

            f.write(f"SOURCE URL: {item['url']}\n")
            f.write(f"TITLE: {item['title']}\n")
            f.write("-" * 40 + "\n\n")

            f.write(item["markdown_content"])

        return item


class UniversalSpider(CrawlSpider):

    name = "universal_spider"

    allowed_domains = [os.getenv("DOMAIN_NAME")]

    start_urls = [os.getenv("START_URL")]

    rules = (
        Rule(
            LinkExtractor(),
            callback="parse_item",
            follow=True,
        ),
    )

    def parse_start_url(self, response):
        return self.parse_item(response)

    def already_parsed(self, url):

        filename = re.sub(r"https?://", "", url)
        filename = re.sub(r"[^\w\-_\.]", "_", filename)

        filepath = os.path.join(folder_name, "pages", f"{filename}.md")

        return os.path.exists(filepath)

    def parse_item(self, response):

        if self.already_parsed(response.url):
            console.log(f"[yellow]Пропуск (уже есть):[/] {response.url}")
            return

        page_title = response.css("title::text").get(default="No Title").strip()

        html = response.text

        # ⭐ Trafilatura extraction
        extracted = trafilatura.extract(
            html,
            output_format="markdown",
            include_links=True,
            include_images=False,
            include_tables=True,
            favor_recall=True,
        )

        if not extracted:
            console.log(f"[yellow]Пустая страница после очистки:[/] {response.url}")
            return

        file_urls = []

        for link in response.css("a::attr(href)").getall():

            if link.lower().endswith((".pdf", ".zip", ".docx", ".xlsx")):
                file_urls.append(response.urljoin(link))

        console.log(f"[blue]Обработана:[/] {response.url}")

        yield {
            "url": response.url,
            "title": page_title,
            "markdown_content": extracted,
            "file_urls": file_urls,
        }


SETTINGS = {
    "USER_AGENT": "Mozilla/5.0",
    "ROBOTSTXT_OBEY": False,
    "AUTOTHROTTLE_ENABLED": True,
    "AUTOTHROTTLE_START_DELAY": 0.2,
    "AUTOTHROTTLE_MAX_DELAY": 3,
    "AUTOTHROTTLE_TARGET_CONCURRENCY": 10,
    "CONCURRENT_REQUESTS": 16,
    "CONCURRENT_REQUESTS_PER_DOMAIN": 8,
    "HTTPCACHE_ENABLED": True,
    "DOWNLOAD_DELAY": 0.2,
    "ITEM_PIPELINES": {
        "scrapy.pipelines.files.FilesPipeline": 1,
        "__main__.MarkdownSavePipeline": 2,
    },
    "FILES_STORE": folder_name,
    "LOG_LEVEL": "INFO",
}


def run():

    console.print(
        "[bold blue]Запуск краулера (Trafilatura extraction)...[/]",
        justify="center",
    )

    process = CrawlerProcess(SETTINGS)

    process.crawl(UniversalSpider)

    process.start()

    console.print("\n[bold magenta]Работа завершена![/]")

    table = Table(title="Итоги работы")

    table.add_column("Параметр", style="cyan")

    table.add_column("Значение", style="white")

    table.add_row("Файлы", f"{folder_name}/full/")
    table.add_row("Тексты", f"{folder_name}/pages/")
    table.add_row("Домен", *UniversalSpider.allowed_domains)

    console.print(table)


if __name__ == "__main__":
    run()
