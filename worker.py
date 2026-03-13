import os
import re
import json
import scrapy
from scrapy.crawler import CrawlerProcess
from scrapy.spiders import Spider
from rich.console import Console
from rich.table import Table
from dotenv import load_dotenv

load_dotenv()
console = Console()
folder_name = os.getenv("FOLDER_NAME")

class MarkdownSavePipeline:
    """Сохраняет текст в файлы .md"""
    def __init__(self, storage_path):
        self.storage_path = os.path.join(storage_path, "pages")
        os.makedirs(self.storage_path, exist_ok=True)

    @classmethod
    def from_crawler(cls, crawler):
        return cls(storage_path=crawler.settings.get("FILES_STORE", folder_name))

    def process_item(self, item, spider):
        filename = re.sub(r"https?://", "", item["url"])
        filename = re.sub(r"[^\w\-_\.]", "_", filename)
        if not filename:
            filename = "index"
        filepath = os.path.join(self.storage_path, f"{filename}.md")
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"SOURCE URL: {item['url']}\n")
            f.write(f"TITLE: {item['title']}\n")
            f.write("-" * 40 + "\n\n")
            f.write(item["content"])
        return item

class ApiSpider(Spider):
    name = "api_spider"
    allowed_domains = [os.getenv("DOMAIN_NAME")]

    def start_requests(self):
        start_url = os.getenv("START_URL")
        parts = start_url.split("/")
        if len(parts) < 8:
            console.log("[red]Неверный START_URL[/]")
            return
        project = parts[5]
        version = parts[6]
        menu_url = f"https://{self.allowed_domains[0]}/api/v2/documents/menu/ru-RU/{project}/{version}/admin"
        console.log(f"[blue]Запрашиваем меню: {menu_url}[/]")
        yield scrapy.Request(menu_url, callback=self.parse_menu)

    def parse_menu(self, response):
        try:
            data = json.loads(response.text)
        except json.JSONDecodeError:
            console.log("[red]Ошибка парсинга JSON меню[/]")
            return

        doc_ids = self.extract_ids(data)
        console.log(f"[green]Найдено {len(doc_ids)} документов[/]")
        for doc_id in doc_ids:
            # Формируем URL API документа
            doc_api_url = f"https://{self.allowed_domains[0]}/api/v2/documents/document/ru-RU/sb/latest/admin/{doc_id}"
            yield scrapy.Request(doc_api_url, callback=self.parse_document_api)

    def extract_ids(self, node):
        ids = []
        if isinstance(node, dict):
            if "id" in node:
                ids.append(node["id"])
            if "children" in node and isinstance(node["children"], list):
                for child in node["children"]:
                    ids.extend(self.extract_ids(child))
        elif isinstance(node, list):
            for item in node:
                ids.extend(self.extract_ids(item))
        return ids

    def parse_document_api(self, response):
        try:
            data = json.loads(response.text)
        except json.JSONDecodeError:
            console.log(f"[red]Ошибка парсинга JSON документа: {response.url}[/]")
            return

        # Предполагаем, что текст лежит в поле "content"
        content = data.get("content")
        if not content:
            console.log(f"[yellow]Нет контента в {response.url}[/]")
            return

        title = data.get("title", "Без названия")
        # Формируем "красивый" URL страницы (не API)
        doc_id = response.url.split("/")[-1]
        page_url = f"https://{self.allowed_domains[0]}/ru-RU/projects/sb/latest/admin/{doc_id}"

        console.log(f"[blue]Обработан: {page_url}[/]")
        yield {
            "url": page_url,
            "title": title,
            "content": content,
        }

# Настройки (Playwright больше не нужен)
SETTINGS = {
    "USER_AGENT": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "ROBOTSTXT_OBEY": False,
    "AUTOTHROTTLE_ENABLED": True,
    "AUTOTHROTTLE_START_DELAY": 0.5,
    "AUTOTHROTTLE_MAX_DELAY": 3,
    "CONCURRENT_REQUESTS": 8,
    "DOWNLOAD_DELAY": 0.5,
    "HTTPCACHE_ENABLED": False,
    "ITEM_PIPELINES": {
        "__main__.MarkdownSavePipeline": 1,
    },
    "FILES_STORE": folder_name,
    "LOG_LEVEL": "INFO",
}

def run():
    console.print("[bold blue]Запуск краулера через API (без Playwright)...[/]", justify="center")
    process = CrawlerProcess(SETTINGS)
    process.crawl(ApiSpider)
    process.start()
    console.print("\n[bold magenta]Работа завершена![/]")
    table = Table(title="Итоги работы")
    table.add_column("Параметр", style="cyan")
    table.add_column("Значение", style="white")
    table.add_row("Тексты", f"{folder_name}/pages/")
    table.add_row("Домен", os.getenv("DOMAIN_NAME"))
    console.print(table)

if __name__ == "__main__":
    run()