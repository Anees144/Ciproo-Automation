TEST_FILE_TEMPLATE = """import os
import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from webdriver_manager.firefox import GeckoDriverManager
from webdriver_manager.microsoft import EdgeChromiumDriverManager
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.edge.service import Service as EdgeService

BASE_URL = os.getenv("BASE_URL", "").strip()
BROWSER = os.getenv("BROWSER", "chrome").strip().lower()
HEADLESS = os.getenv("HEADLESS", "false").strip().lower() == "true"


def _build_driver():
    if BROWSER == "firefox":
        options = webdriver.FirefoxOptions()
        if HEADLESS:
            options.add_argument("-headless")
        return webdriver.Firefox(service=FirefoxService(GeckoDriverManager().install()), options=options)
    if BROWSER == "edge":
        options = webdriver.EdgeOptions()
        if HEADLESS:
            options.add_argument("--headless=new")
        return webdriver.Edge(service=EdgeService(EdgeChromiumDriverManager().install()), options=options)
    options = webdriver.ChromeOptions()
    if HEADLESS:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    return webdriver.Chrome(service=ChromeService(ChromeDriverManager().install()), options=options)


@pytest.fixture(scope="class")
def driver(request):
    drv = _build_driver()
    try:
        drv.maximize_window()
    except Exception:
        pass
    request.cls.driver = drv
    yield drv
    drv.quit()


@pytest.mark.usefixtures("driver")
class TestGeneratedSuite:
{tests}
"""
