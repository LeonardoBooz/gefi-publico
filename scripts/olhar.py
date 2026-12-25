"""Abre a aplicação num navegador de verdade, clica e conta o que viu.

Ferramenta de desenvolvimento, não de teste automatizado: serve para
inspecionar a tela e capturar os erros de console que não aparecem em
lugar nenhum quando se olha só o HTML servido — um SPA renderiza no
cliente, então `curl` mostra uma casca vazia.

    python scripts/olhar.py                       # percorre o fluxo padrão
    python scripts/olhar.py /contas               # abre uma rota específica
    python scripts/olhar.py --sem-login /entrar

As capturas vão para `var/telas/`. Exige a API em :8000 e o Vite em :5173.
"""

import argparse
import sys
import time
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as espera
from selenium.webdriver.support.ui import WebDriverWait

BASE = "http://localhost:5173"
SAIDA = Path(__file__).resolve().parents[1] / "var" / "telas"

CREDENCIAL = ("admin@gefi.dev", "GefiDev@12345")


def abrir(largura: int = 1440, altura: int = 900) -> webdriver.Chrome:
    opcoes = Options()
    opcoes.add_argument("--headless=new")
    opcoes.add_argument("--no-sandbox")
    opcoes.add_argument("--disable-gpu")
    opcoes.add_argument(f"--window-size={largura},{altura}")
    # Sem isto o headless herda a preferência do sistema e a captura sai
    # no tema errado sem aviso.
    opcoes.add_argument("--force-color-profile=srgb")
    navegador = webdriver.Chrome(options=opcoes)
    navegador.set_window_size(largura, altura)
    return navegador


def console(navegador: webdriver.Chrome) -> list[str]:
    """Erros e avisos do console do navegador.

    É o que mais importa aqui: um erro de JavaScript deixa o botão mudo
    sem nenhum sinal na interface, e é exatamente esse tipo de falha que
    não dá para ver inspecionando o HTML.
    """
    try:
        registros = navegador.get_log("browser")
    except Exception:
        return []
    return [
        f"[{r['level']}] {r['message']}"
        for r in registros
        if r["level"] in ("SEVERE", "WARNING")
    ]


def capturar(navegador: webdriver.Chrome, nome: str) -> Path:
    SAIDA.mkdir(parents=True, exist_ok=True)
    caminho = SAIDA / f"{nome}.png"
    # Captura a página inteira, não só o que cabe na janela.
    altura = navegador.execute_script(
        "return Math.max(document.body.scrollHeight,"
        " document.documentElement.scrollHeight)"
    )
    largura = navegador.get_window_size()["width"]
    navegador.set_window_size(largura, max(altura + 120, 900))
    time.sleep(0.4)
    navegador.save_screenshot(str(caminho))
    navegador.set_window_size(largura, 900)
    return caminho


def entrar(navegador: webdriver.Chrome, email: str, senha: str) -> None:
    navegador.get(f"{BASE}/entrar")
    aguardar = WebDriverWait(navegador, 15)
    aguardar.until(espera.presence_of_element_located((By.NAME, "email")))

    navegador.find_element(By.NAME, "email").send_keys(email)
    navegador.find_element(By.NAME, "senha").send_keys(senha)
    navegador.find_element(
        By.CSS_SELECTOR, "button[type='submit']"
    ).click()

    # A sidebar só existe depois que a sessão foi aceita.
    aguardar.until(espera.presence_of_element_located((By.TAG_NAME, "aside")))


def relatar(navegador: webdriver.Chrome, rotulo: str) -> None:
    problemas = console(navegador)
    caminho = capturar(navegador, rotulo)
    print(f"\n── {rotulo} ──")
    print(f"   url:    {navegador.current_url}")
    print(f"   tela:   {caminho}")
    if problemas:
        print("   console:")
        for linha in problemas:
            print(f"     {linha[:300]}")
    else:
        print("   console: limpo")


def fluxo_padrao(navegador: webdriver.Chrome) -> None:
    """Percorre as telas que existem hoje e tenta criar uma conta."""
    entrar(navegador, *CREDENCIAL)
    relatar(navegador, "01-contas")

    # O ponto que o usuário relatou como quebrado.
    try:
        botoes = navegador.find_elements(By.TAG_NAME, "button")
        novo = next(b for b in botoes if "Nova conta" in b.text)
        novo.click()
        time.sleep(0.6)

        campo = navegador.find_element(By.CSS_SELECTOR, "form input")
        campo.send_keys("Conta pelo Selenium")
        navegador.find_element(
            By.CSS_SELECTOR, "form button[type='submit']"
        ).click()
        time.sleep(1.5)
        relatar(navegador, "02-criar-conta")
    except (StopIteration, TimeoutException) as erro:
        print(f"\n!! não consegui chegar ao formulário de conta: {erro}")

    for rota, rotulo in [
        ("/transacoes", "03-transacoes"),
        ("/projetos", "04-projetos"),
        ("/decisoes", "05-decisoes"),
    ]:
        navegador.get(f"{BASE}{rota}")
        time.sleep(1.2)
        relatar(navegador, rotulo)


def main() -> int:
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("rota", nargs="?", help="rota a abrir (ex.: /contas)")
    analisador.add_argument(
        "--sem-login", action="store_true", help="não autentica antes"
    )
    analisador.add_argument("--email", default=CREDENCIAL[0])
    analisador.add_argument("--senha", default=CREDENCIAL[1])
    argumentos = analisador.parse_args()

    navegador = abrir()
    try:
        if argumentos.rota:
            if not argumentos.sem_login:
                entrar(navegador, argumentos.email, argumentos.senha)
            navegador.get(f"{BASE}{argumentos.rota}")
            time.sleep(1.2)
            relatar(navegador, argumentos.rota.strip("/").replace("/", "-") or "raiz")
        else:
            fluxo_padrao(navegador)
    finally:
        navegador.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
