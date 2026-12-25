"""Confere a tela de reporte de problema num navegador de verdade.

Não cobre a captura de tela: `getDisplayMedia` abre o seletor de janela do
navegador, que é justamente o consentimento que não dá (nem deve dar) para
automatizar. O que se verifica aqui é o resto — o botão discreto, o
diálogo modal, o aviso, e o relato chegando ao disco.

    python scripts/ver_reporte.py
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from selenium.webdriver.common.by import By  # noqa: E402

from scripts.olhar import abrir, console, capturar, entrar  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]


def main() -> int:
    navegador = abrir()
    try:
        entrar(navegador, "ana@gefi.dev", "Gefi@Demo123")
        time.sleep(1.0)

        botao = navegador.find_element(
            By.CSS_SELECTOR, "button[aria-label='Reportar um problema']"
        )
        print(f"1. botão presente: {botao.is_displayed()}")
        opacidade = navegador.execute_script(
            "return getComputedStyle(arguments[0]).opacity", botao
        )
        print(f"   opacidade parado: {opacidade}")

        botao.click()
        time.sleep(0.6)

        aberto = navegador.execute_script(
            "return document.querySelector('dialog[open]') !== null"
        )
        modal = navegador.execute_script(
            "const d = document.querySelector('dialog[open]');"
            "return d ? d.matches(':modal') : false"
        )
        print(f"2. diálogo aberto: {aberto} · modal de verdade: {modal}")

        aviso = navegador.execute_script(
            "const d = document.querySelector('dialog[open]');"
            "const a = d.querySelector('[role=alert]');"
            "return a ? a.innerText.slice(0, 90) : null"
        )
        print(f"3. aviso visível: {aviso!r}")

        enviar = navegador.execute_script(
            "const d = document.querySelector('dialog[open]');"
            "return d.querySelector(\"button[type='submit']\").disabled"
        )
        print(f"4. enviar bloqueado com formulário vazio: {enviar}")

        campo = navegador.find_element(
            By.CSS_SELECTOR, "dialog[open] input[type='text']"
        )
        campo.send_keys("Teste pelo Selenium")
        area = navegador.find_element(By.CSS_SELECTOR, "dialog[open] textarea")
        area.send_keys("Relato gerado pelo script de verificação.")
        time.sleep(0.3)

        enviar_agora = navegador.find_element(
            By.CSS_SELECTOR, "dialog[open] button[type='submit']"
        )
        print(f"5. enviar liberado: {not enviar_agora.get_property('disabled')}")
        enviar_agora.click()
        time.sleep(1.5)

        recibo = navegador.execute_script(
            "const d = document.querySelector('dialog[open]');"
            "return d ? d.innerText.slice(0, 160) : null"
        )
        print(f"6. recibo: {recibo!r}")

        capturar(navegador, "reporte-dialogo")

        pasta = RAIZ / "var" / "reportes"
        gravados = sorted(pasta.iterdir()) if pasta.exists() else []
        print(f"7. relatos em disco: {len(gravados)}")
        if gravados:
            print(f"   último: {gravados[-1].name}")
            for arquivo in sorted(gravados[-1].iterdir()):
                print(f"     {arquivo.name} ({arquivo.stat().st_size} bytes)")

        problemas = console(navegador)
        print(f"8. console: {problemas if problemas else 'limpo'}")
    finally:
        navegador.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
