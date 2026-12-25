"""Envio por SMTP, contra um servidor mínimo levantado no próprio teste.

Não depende do Mailpit nem de rede: o objetivo é provar que o caminho de
`smtplib` fala o protocolo certo e entrega uma mensagem bem formada.
"""

import socket
import threading

import pytest

from src.notificacao import email as modulo_email


class ServidorSMTPFalso:
    """Fala o mínimo de SMTP para receber uma mensagem e guardá-la."""

    def __init__(self):
        self.recebidas: list[str] = []
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._socket.bind(("127.0.0.1", 0))
        self._socket.listen(1)
        self.porta = self._socket.getsockname()[1]
        self._thread = threading.Thread(target=self._atender, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *_):
        self._socket.close()

    def _atender(self):
        try:
            conexao, _ = self._socket.accept()
        except OSError:
            return

        with conexao:
            arquivo = conexao.makefile("rb")
            conexao.sendall(b"220 falso.local\r\n")
            corpo: list[str] = []
            lendo_dados = False

            for bruta in arquivo:
                linha = bruta.decode("utf-8", "replace").rstrip("\r\n")

                if lendo_dados:
                    if linha == ".":
                        self.recebidas.append("\n".join(corpo))
                        conexao.sendall(b"250 OK\r\n")
                        lendo_dados = False
                    else:
                        corpo.append(linha)
                    continue

                comando = linha.upper()
                if comando.startswith(("EHLO", "HELO")):
                    conexao.sendall(b"250-falso.local\r\n250 HELP\r\n")
                elif comando.startswith(("MAIL FROM", "RCPT TO")):
                    conexao.sendall(b"250 OK\r\n")
                elif comando == "DATA":
                    lendo_dados = True
                    conexao.sendall(b"354 Manda\r\n")
                elif comando == "QUIT":
                    conexao.sendall(b"221 Tchau\r\n")
                    return
                else:
                    conexao.sendall(b"250 OK\r\n")


@pytest.fixture
def smtp_falso(monkeypatch, tmp_path):
    with ServidorSMTPFalso() as servidor:
        monkeypatch.setattr(modulo_email, "SMTP_HOST", "127.0.0.1")
        monkeypatch.setattr(modulo_email, "SMTP_PORTA", servidor.porta)
        monkeypatch.setattr(modulo_email, "SMTP_TLS", False)
        monkeypatch.setattr(modulo_email, "SMTP_USUARIO", None)
        monkeypatch.setattr(modulo_email, "SMTP_SENHA", None)
        monkeypatch.setattr(
            modulo_email, "EMAIL_ARQUIVO", str(tmp_path / "emails.log")
        )
        yield servidor


def test_confirmacao_chega_ao_servidor(smtp_falso):
    modulo_email.enviar_confirmacao("ana@gefi.dev", "tok-123")

    assert len(smtp_falso.recebidas) == 1
    mensagem = smtp_falso.recebidas[0]
    assert "To: ana@gefi.dev" in mensagem
    assert "tok-123" in mensagem


def test_assunto_e_remetente_vao_na_mensagem(smtp_falso):
    modulo_email.enviar_redefinicao("bia@gefi.dev", "tok-456")

    mensagem = smtp_falso.recebidas[0]
    assert "Subject: Redefinicao de senha" in mensagem
    assert "From:" in mensagem
    assert "/auth/senha/redefinir?token=tok-456" in mensagem


def test_falha_de_envio_nao_propaga(monkeypatch, tmp_path):
    """SMTP fora do ar não pode derrubar o cadastro."""
    monkeypatch.setattr(modulo_email, "SMTP_HOST", "127.0.0.1")
    # Porta sem ninguém escutando.
    monkeypatch.setattr(modulo_email, "SMTP_PORTA", 1)
    monkeypatch.setattr(
        modulo_email, "EMAIL_ARQUIVO", str(tmp_path / "emails.log")
    )

    modulo_email.enviar_confirmacao("ana@gefi.dev", "tok-789")

    # O link continua registrado, então dá para recuperar.
    assert "tok-789" in (tmp_path / "emails.log").read_text()


def test_sem_smtp_host_apenas_registra(monkeypatch, tmp_path):
    monkeypatch.setattr(modulo_email, "SMTP_HOST", None)
    monkeypatch.setattr(
        modulo_email, "EMAIL_ARQUIVO", str(tmp_path / "emails.log")
    )

    modulo_email.enviar_confirmacao("ana@gefi.dev", "tok-000")

    assert "tok-000" in (tmp_path / "emails.log").read_text()


def test_arquivo_recebe_copia_mesmo_com_smtp(smtp_falso, tmp_path):
    modulo_email.enviar_confirmacao("ana@gefi.dev", "tok-copia")

    assert len(smtp_falso.recebidas) == 1
    assert "tok-copia" in (tmp_path / "emails.log").read_text()
